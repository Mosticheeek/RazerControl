"""Main desktop application window, system tray controller, and entry point for Razer Control."""

from __future__ import annotations

import ctypes
import json
import logging
import os
import sys

if sys.platform == "win32":
    import ctypes.wintypes
    import winreg

from PySide6.QtCore import QEasingCurve, QEvent, QPointF, QPropertyAnimation, QTimer, Qt
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QSpinBox,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from assets import create_app_icon, create_window_icon
from hid_driver import MouseWorkerThread
from osd import RazerSynapseOsd
from themes import (
    ACCENT_PALETTES,
    APP_VERSION,
    CONFIG_PATH,
    DEFAULT_PRESETS,
    POLLING_HINTS,
    POLLING_MS,
    POLLING_RATES,
    STAGE_PALETTES,
    THEME_DEFAULT_ACCENT,
    build_stylesheet,
    configure_logging,
    dpi_to_slider,
    get_font,
    get_theme_tokens,
    pick_ui_font,
    set_ui_font,
    set_win_high_res_timer,
    slider_to_dpi,
)
from ui_widgets import (
    ActionGlowButton,
    BatteryBadge,
    CLOCK,
    ColorSwatchBtn,
    ExitLagToggle,
    FluentGlowButton,
    MouseShowcaseWidget,
    PresetCard,
    SettingsToggleRow,
    SidebarLogo,
    SidebarNavBtn,
    SmoothDpiSlider,
    StageBadgeButton,
    StageRowFrame,
    ThemedBackgroundCanvas,
    TileButton,
    TopIconBtn,
)


def get_autostart() -> bool:
    if sys.platform != "win32":
        return False
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_READ
        ) as k:
            winreg.QueryValueEx(k, "RazerControl")
            return True
    except FileNotFoundError:
        return False
    except Exception as exc:
        logging.debug('Autostart registry read failed: %s', exc)
        return False


def set_autostart(enabled: bool):
    if sys.platform != "win32":
        return
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE
        ) as k:
            if enabled:
                cmd = (
                    f'"{sys.executable}" --minimized'
                    if getattr(sys, "frozen", False)
                    else f'"{sys.executable}" "{os.path.abspath(__file__)}" --minimized'
                )
                winreg.SetValueEx(k, "RazerControl", 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(k, "RazerControl")
                except FileNotFoundError:
                    logging.debug('Autostart registry entry already absent')
    except Exception as exc:
        logging.debug('Autostart registry write failed: %s', exc)


class RazerControlWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.osd, self.drag_pos, self._closing_anim = RazerSynapseOsd(), None, False
        self.presets = [dict(p, dpi_stages=list(p["dpi_stages"])) for p in DEFAULT_PRESETS]
        self.active_preset_id, self.polling_rate = "fps", 2000
        self.dpi_stages, self.active_stage = [400, 800, 1600, 3200, 6400], 1
        self.connected, self.device_name = False, "Не подключено"
        self.battery_level, self.is_charging = None, False
        self.theme_name, self.accent_override = "m3", "mint"
        self.osd_enabled, self.fx_enabled, self.sleep_guard_sec = True, True, 45
        self._last_style_key = None
        self._last_icon_key = None

        self._load_config()
        FluentGlowButton.fx_enabled = self.fx_enabled

        self.win_fade = QPropertyAnimation(self, b"windowOpacity", self)
        self.win_fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.win_fade.finished.connect(lambda: self.hide() if self._closing_anim and self.windowOpacity() <= 0.02 else None)

        self.dpi_debounce = QTimer(self)
        self.dpi_debounce.setSingleShot(True)
        self.dpi_debounce.setInterval(180)
        self.dpi_debounce.timeout.connect(self._push_dpi_to_mouse)

        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(1000)
        self.save_timer.timeout.connect(self._save_config_now)

        self.worker = MouseWorkerThread(self)
        self.worker.sleep_guard_sec = self.sleep_guard_sec
        self.worker.connected_state.connect(self._on_worker_connected)
        self.worker.dpi_changed.connect(self._on_hw_dpi)
        self.worker.status_updated.connect(self._on_hw_status)

        self._init_tray()
        self._init_ui()
        QApplication.instance().installEventFilter(self)
        self.worker.start()
        self.worker.post_reconnect()

    def eventFilter(self, obj, event):
        if self.fx_enabled and self.isVisible() and isinstance(obj, QWidget) and obj.window() is self:
            et = event.type()
            if et == QEvent.Type.MouseMove:
                gpos = event.globalPosition().toPoint()
                local = self.root_card.mapFromGlobal(gpos)
                if self.root_card.rect().contains(local):
                    self.root_card.set_cursor_local(QPointF(local))
                else:
                    self.root_card.set_cursor_local(None)
            elif et == QEvent.Type.Leave and obj is self:
                self.root_card.set_cursor_local(None)
        return super().eventFilter(obj, event)

    def _get_preset(self, pid: str | None) -> dict:
        return next((p for p in self.presets if p["id"] == pid), self.presets[2])

    def _tokens(self) -> dict:
        return get_theme_tokens(self.theme_name, self._get_preset(self.active_preset_id)["accent"], self.accent_override)

    def _load_config(self):
        if not os.path.exists(CONFIG_PATH):
            return
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                d = json.load(f)
            self.polling_rate = int(d.get("polling_rate", self.polling_rate))
            st = d.get("dpi_stages")
            if isinstance(st, list) and len(st) == 5:
                self.dpi_stages = [max(100, min(30000, int(x))) for x in st]
            self.active_stage = max(0, min(4, int(d.get("active_stage", self.active_stage))))
            self.active_preset_id = d.get("active_preset_id", self.active_preset_id)
            self.osd_enabled = bool(d.get("osd_enabled", True))
            self.fx_enabled = bool(d.get("fx_enabled", d.get("waves_enabled", True)))
            self.sleep_guard_sec = int(d.get("sleep_guard_sec", 45))
            if d.get("theme_name") in ("m3", "oled", "sakura", "crimson"):
                self.theme_name = d["theme_name"]
            else:
                self.theme_name = "m3"
            if isinstance(d.get("accent_override"), str):
                self.accent_override = d["accent_override"]
            sp_list = d.get("presets")
            if isinstance(sp_list, list) and len(sp_list) == 4:
                self.presets = [
                    {
                        **dp,
                        "polling_rate": int(sp.get("polling_rate", dp["polling_rate"])),
                        "dpi_stages": [max(100, min(30000, int(x))) for x in sp.get("dpi_stages", dp["dpi_stages"])][:5],
                        "active_stage": max(0, min(4, int(sp.get("active_stage", dp["active_stage"])))),
                    }
                    for dp, sp in zip(DEFAULT_PRESETS, sp_list)
                ]
        except Exception as exc:
            logging.warning("Config load failed: %s", exc)

    def _schedule_save(self):
        self.save_timer.start()

    def _save_config_now(self):
        self.save_timer.stop()
        try:
            tmp = CONFIG_PATH + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "polling_rate": self.polling_rate,
                        "dpi_stages": self.dpi_stages,
                        "active_stage": self.active_stage,
                        "active_preset_id": self.active_preset_id,
                        "theme_name": self.theme_name,
                        "accent_override": self.accent_override,
                        "osd_enabled": self.osd_enabled,
                        "fx_enabled": self.fx_enabled,
                        "sleep_guard_sec": self.sleep_guard_sec,
                        "presets": [
                            {
                                "id": p["id"],
                                "polling_rate": p["polling_rate"],
                                "dpi_stages": p["dpi_stages"],
                                "active_stage": p["active_stage"],
                            }
                            for p in self.presets
                        ],
                    },
                    f,
                    indent=2,
                    ensure_ascii=False,
                )
            os.replace(tmp, CONFIG_PATH)
        except Exception as exc:
            logging.warning("Config save failed: %s", exc)

    def _init_ui(self):
        self.setWindowTitle("Razer Control")
        self.setFixedSize(1044, 718)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.window_icon = create_window_icon()
        self.setWindowIcon(self.window_icon)

        self.root_card = ThemedBackgroundCanvas()
        root_row = QHBoxLayout(self.root_card)
        root_row.setContentsMargins(12, 12, 12, 12)
        root_row.setSpacing(0)

        # --- LEFT SIDEBAR ---
        sidebar = QWidget()
        sidebar.setFixedWidth(66)
        sb_lay = QVBoxLayout(sidebar)
        sb_lay.setContentsMargins(1, 10, 1, 12)
        sb_lay.setSpacing(6)

        self.sb_logo = SidebarLogo()
        self.nav_mouse = SidebarNavBtn("mouse", "Управление мышью")
        self.nav_mouse.clicked.connect(lambda: self._switch_page(0))
        self.nav_settings = SidebarNavBtn("settings", "Настройки и темы")
        self.nav_settings.clicked.connect(lambda: self._switch_page(1))

        lbl_ver = QLabel(APP_VERSION)
        lbl_ver.setObjectName("VersionLbl")
        lbl_ver.setAlignment(Qt.AlignmentFlag.AlignCenter)

        sb_lay.addWidget(self.sb_logo)
        sb_lay.addSpacing(8)
        sb_lay.addWidget(self.nav_mouse)
        sb_lay.addWidget(self.nav_settings)
        sb_lay.addStretch()
        sb_lay.addWidget(lbl_ver)
        root_row.addWidget(sidebar)

        # --- RIGHT WORKSPACE ---
        right_col = QVBoxLayout()
        right_col.setContentsMargins(16, 12, 16, 14)
        right_col.setSpacing(12)
        root_row.addLayout(right_col, 1)

        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        top_bar.setFixedHeight(48)
        tb_lay = QHBoxLayout(top_bar)
        tb_lay.setContentsMargins(14, 0, 10, 0)
        tb_lay.setSpacing(12)

        self.top_osd_toggle = ExitLagToggle(self.osd_enabled)
        self.top_osd_toggle.setToolTip("Вкл/Выкл уведомления Razer Synapse")
        self.top_osd_toggle.toggled.connect(self._toggle_osd)

        osd_lbl = QLabel("OSD Synapse")
        osd_lbl.setObjectName("HintText")

        self.top_sep = QFrame()
        self.top_sep.setFixedSize(1, 20)

        self.device_status_lbl = QLabel("● Поиск устройства...")
        self.device_status_lbl.setObjectName("StatusOffline")

        self.battery_badge = BatteryBadge()
        self.btn_refresh = TopIconBtn("refresh", "Переподключить мышь")
        self.btn_refresh.clicked.connect(self.reconnect_device)
        self.btn_min = TopIconBtn("min", "Свернуть в трей")
        self.btn_min.clicked.connect(self.animated_hide)
        self.btn_close = TopIconBtn("close", "Скрыть в трей")
        self.btn_close.clicked.connect(self.animated_hide)

        tb_lay.addWidget(self.top_osd_toggle)
        tb_lay.addWidget(osd_lbl)
        tb_lay.addWidget(self.top_sep)
        tb_lay.addWidget(self.device_status_lbl)
        tb_lay.addStretch()
        tb_lay.addWidget(self.battery_badge)
        tb_lay.addWidget(self.btn_refresh)
        tb_lay.addWidget(self.btn_min)
        tb_lay.addWidget(self.btn_close)
        right_col.addWidget(top_bar)

        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_mouse_dashboard())
        self.pages.addWidget(self._build_settings_page())
        right_col.addWidget(self.pages, 1)

        self.setCentralWidget(self.root_card)
        self._sync_ui(animate=False)

    def _build_mouse_dashboard(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(2, 0, 2, 0)
        lay.setSpacing(10)

        title_row = QHBoxLayout()
        title = QLabel("Razer DeathAdder V3 Pro")
        title.setObjectName("PageTitle")
        self.btn_save_preset = ActionGlowButton("Сохранить в пресет")
        self.btn_save_preset.clicked.connect(self._save_to_preset)
        title_row.addWidget(title)
        title_row.addStretch()
        title_row.addWidget(self.btn_save_preset)
        lay.addLayout(title_row)

        cols = QHBoxLayout()
        cols.setSpacing(14)

        # LEFT: Real Photo Mouse Showcase Card
        mouse_card = QFrame()
        mouse_card.setObjectName("PanelCard")
        mouse_card.setFixedWidth(296)
        mc_lay = QVBoxLayout(mouse_card)
        mc_lay.setContentsMargins(8, 8, 8, 8)
        self.mouse_showcase = MouseShowcaseWidget()
        self.mouse_showcase.clicked.connect(lambda: self.select_dpi_stage((self.active_stage + 1) % 5))
        mc_lay.addWidget(self.mouse_showcase)
        cols.addWidget(mouse_card)

        # RIGHT: Presets + Polling Rate + Spaced 5 DPI Stages
        ctrl_col = QVBoxLayout()
        ctrl_col.setSpacing(10)

        preset_card = QFrame()
        preset_card.setObjectName("PanelCard")
        pl = QVBoxLayout(preset_card)
        pl.setContentsMargins(14, 10, 14, 12)
        pl.setSpacing(6)
        ph = QHBoxLayout()
        pt = QLabel("ПРЕСЕТЫ ПРОФИЛЕЙ")
        pt.setObjectName("SectionTitle")
        ph_hint = QLabel("Переключение в один клик")
        ph_hint.setObjectName("HintText")
        ph.addWidget(pt)
        ph.addStretch()
        ph.addWidget(ph_hint)
        pl.addLayout(ph)

        pgrid = QGridLayout()
        pgrid.setSpacing(6)
        self.preset_cards: dict[str, PresetCard] = {}
        for idx, p in enumerate(self.presets):
            card = PresetCard(p)
            card.clicked.connect(lambda _=False, pid=p["id"]: self.apply_preset(pid))
            self.preset_cards[p["id"]] = card
            pgrid.addWidget(card, idx // 2, idx % 2)
        pl.addLayout(pgrid)
        ctrl_col.addWidget(preset_card)

        poll_card = QFrame()
        poll_card.setObjectName("PanelCard")
        fl = QVBoxLayout(poll_card)
        fl.setContentsMargins(14, 10, 14, 10)
        fl.setSpacing(6)
        fh = QHBoxLayout()
        ft = QLabel("ЧАСТОТА ОПРОСА (HYPERPOLLING)")
        ft.setObjectName("SectionTitle")
        self.poll_hint_lbl = QLabel("")
        self.poll_hint_lbl.setObjectName("HintText")
        fh.addWidget(ft)
        fh.addStretch()
        fh.addWidget(self.poll_hint_lbl)
        fl.addLayout(fh)

        frow = QHBoxLayout()
        frow.setSpacing(4)
        self.poll_buttons: dict[int, TileButton] = {}
        for hz in POLLING_RATES:
            b = TileButton(str(hz), POLLING_MS[hz], height=46)
            b.clicked.connect(lambda _=False, r=hz: self.select_polling_rate(r))
            self.poll_buttons[hz] = b
            frow.addWidget(b)
        fl.addLayout(frow)
        ctrl_col.addWidget(poll_card)

        # Sensitivity card with generous 10px spacing between every single DPI row
        dpi_card = QFrame()
        dpi_card.setObjectName("PanelCard")
        dl = QVBoxLayout(dpi_card)
        dl.setContentsMargins(14, 12, 14, 12)
        dl.setSpacing(10)
        dh = QHBoxLayout()
        dt = QLabel("ЧУВСТВИТЕЛЬНОСТЬ (DPI)")
        dt.setObjectName("SectionTitle")
        ds = QLabel("Клик по строке активирует уровень (100-30000)")
        ds.setObjectName("HintText")
        dh.addWidget(dt)
        dh.addStretch()
        dh.addWidget(ds)
        dl.addLayout(dh)

        self.stage_frames, self.stage_btns, self.dpi_spins, self.dpi_sliders = [], [], [], []
        for i in range(5):
            rf = StageRowFrame(i, self.select_dpi_stage)
            row = QHBoxLayout(rf)
            row.setContentsMargins(8, 3, 10, 3)
            row.setSpacing(10)
            sb = StageBadgeButton(i + 1, STAGE_PALETTES["m3"][i])
            sb.clicked.connect(lambda _=False, idx=i: self.select_dpi_stage(idx))
            sp = QSpinBox()
            sp.setObjectName("DpiSpin")
            sp.setFont(get_font(9, QFont.Weight.Bold))
            sp.setRange(100, 30000)
            sp.setSingleStep(50)
            sp.setFixedSize(72, 26)
            sp.setAlignment(Qt.AlignmentFlag.AlignCenter)
            sp.valueChanged.connect(lambda v, idx=i: self._on_spin(idx, v))
            sl = SmoothDpiSlider(STAGE_PALETTES["m3"][i])
            sl.valueChanged.connect(lambda v, idx=i: self._on_slider(idx, v))
            sl.interacted.connect(lambda idx=i: self._activate_stage_silently(idx))
            row.addWidget(sb)
            row.addWidget(sp)
            row.addWidget(sl)
            dl.addWidget(rf)
            self.stage_frames.append(rf)
            self.stage_btns.append(sb)
            self.dpi_spins.append(sp)
            self.dpi_sliders.append(sl)
        ctrl_col.addWidget(dpi_card, 1)

        cols.addLayout(ctrl_col, 1)
        lay.addLayout(cols, 1)
        return page

    def _build_settings_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(2, 0, 2, 0)
        lay.setSpacing(12)

        title = QLabel("Настройки")
        title.setObjectName("PageTitle")
        lay.addWidget(title)

        cols = QHBoxLayout()
        cols.setSpacing(14)

        left = QVBoxLayout()
        left.setSpacing(12)

        tc = QFrame()
        tc.setObjectName("PanelCard")
        tl = QVBoxLayout(tc)
        tl.setContentsMargins(16, 14, 16, 14)
        tl.setSpacing(10)
        tt = QLabel("ТЕМА ОФОРМЛЕНИЯ И ФОН")
        tt.setObjectName("SectionTitle")
        tl.addWidget(tt)

        tgrid = QGridLayout()
        tgrid.setSpacing(8)
        self.theme_buttons: dict[str, TileButton] = {}
        for idx, (tid, nm, sub) in enumerate(
            [
                ("m3", "Material M3", "Мятная • Паутина"),
                ("oled", "OLED Black", "Небо • Космос"),
                ("sakura", "Sakura UI", "Сакура • Лепестки"),
                ("crimson", "Crimson Snow", "Кровь • Снег и искры"),
            ]
        ):
            b = TileButton(nm, sub, height=62)
            b.clicked.connect(lambda _=False, m=tid: self._set_theme(m))
            self.theme_buttons[tid] = b
            tgrid.addWidget(b, idx // 2, idx % 2)
        tl.addLayout(tgrid)
        left.addWidget(tc)

        cc = QFrame()
        cc.setObjectName("PanelCard")
        cl = QVBoxLayout(cc)
        cl.setContentsMargins(16, 14, 16, 14)
        cl.setSpacing(10)
        ct = QLabel("ЦВЕТОВАЯ ГАММА (АКЦЕНТ)")
        ct.setObjectName("SectionTitle")
        cl.addWidget(ct)
        crow = QHBoxLayout()
        crow.setSpacing(4)
        self.swatch_buttons: dict[str, ColorSwatchBtn] = {}
        for aid, nm, hx in ACCENT_PALETTES:
            sw = ColorSwatchBtn(aid, nm, hx)
            sw.clicked.connect(lambda _=False, a=aid: self._set_accent(a))
            self.swatch_buttons[aid] = sw
            crow.addWidget(sw)
        cl.addLayout(crow)
        left.addWidget(cc)
        left.addStretch()
        cols.addLayout(left, 1)

        right = QVBoxLayout()
        right.setSpacing(12)

        oc = QFrame()
        oc.setObjectName("PanelCard")
        ol = QVBoxLayout(oc)
        ol.setContentsMargins(16, 14, 16, 14)
        ol.setSpacing(12)
        ot = QLabel("СИСТЕМА И ВИЗУАЛЬНЫЕ ЭФФЕКТЫ")
        ot.setObjectName("SectionTitle")
        ol.addWidget(ot)

        self.row_fx = SettingsToggleRow(
            "Живой фон темы и анимации (120 FPS)",
            "Паутина, космос, лепестки сакуры или алые искры по теме",
            self.fx_enabled,
        )
        self.row_fx.toggled.connect(self._on_fx_toggled)

        self.row_osd = SettingsToggleRow(
            "Уведомления Razer Synapse (OSD)",
            "Всплывающая плашка в стиле выбранной темы при смене DPI и пресетов",
            self.osd_enabled,
        )
        self.row_osd.toggled.connect(self._toggle_osd)

        self.row_auto = SettingsToggleRow(
            "Запускать вместе с Windows",
            "Автозапуск приложения свёрнутым в системный трей",
            get_autostart(),
        )
        self.row_auto.toggled.connect(set_autostart)

        ol.addWidget(self.row_fx)
        ol.addWidget(self.row_osd)
        ol.addWidget(self.row_auto)
        right.addWidget(oc)

        sc = QFrame()
        sc.setObjectName("PanelCard")
        sl = QVBoxLayout(sc)
        sl.setContentsMargins(16, 14, 16, 14)
        sl.setSpacing(10)
        st = QLabel("ЗАЩИТА СНА МЫШИ (ПАУЗА ОПРОСА ПРИ ПРОСТОЕ)")
        st.setObjectName("SectionTitle")
        sl.addWidget(st)
        sh = QLabel("Останавливает фоновые USB-запросы при простое ПК, чтобы мышь спокойно уходила в сон.")
        sh.setObjectName("HintText")
        sh.setWordWrap(True)
        sl.addWidget(sh)

        srow = QHBoxLayout()
        srow.setSpacing(6)
        self.sleep_buttons: dict[int, TileButton] = {}
        for sec, lbl in [(30, "30 сек"), (45, "45 сек"), (60, "60 сек"), (0, "Выкл")]:
            b = TileButton(lbl, "", height=44)
            b.clicked.connect(lambda _=False, v=sec: self._set_sleep(v))
            self.sleep_buttons[sec] = b
            srow.addWidget(b)
        sl.addLayout(srow)
        right.addWidget(sc)
        right.addStretch()
        cols.addLayout(right, 1)

        lay.addLayout(cols, 1)
        return page

    # -------------------- NAVIGATION & SETTINGS --------------------
    def _switch_page(self, idx: int):
        self.pages.setCurrentIndex(idx)
        t = self._tokens()
        self.nav_mouse.set_state(t, idx == 0)
        self.nav_settings.set_state(t, idx == 1)
        dash_vis = (idx == 0) and self.isVisible()
        self.mouse_showcase.set_state(
            t,
            self.dpi_stages[self.active_stage],
            self.polling_rate,
            t["stage_colors"][self.active_stage],
            self.connected,
            self.battery_level,
            self.is_charging,
            dash_vis,
        )
        for sl in self.dpi_sliders:
            sl.set_window_visible(dash_vis)

    def _set_theme(self, mode: str):
        self.theme_name = mode
        if mode in THEME_DEFAULT_ACCENT:
            self.accent_override = THEME_DEFAULT_ACCENT[mode]
        self._schedule_save()
        self._sync_ui(True)
        theme_titles = {
            "m3": "MATERIAL M3",
            "oled": "OLED BLACK",
            "sakura": "SAKURA UI",
            "crimson": "CRIMSON SNOW",
        }
        self._trigger_osd(custom_header=f"ТЕМА ОФОРМЛЕНИЯ\n{theme_titles.get(mode, mode.upper())}")

    def _set_accent(self, aid: str):
        self.accent_override = aid
        self._schedule_save()
        self._sync_ui(True)
        acc_name = next((nm for i, nm, _ in ACCENT_PALETTES if i == aid), aid).upper()
        self._trigger_osd(custom_header=f"ЦВЕТОВОЙ АКЦЕНТ\n{acc_name}")

    def _on_fx_toggled(self, ch: bool):
        self.fx_enabled = ch
        FluentGlowButton.fx_enabled = ch
        self._schedule_save()
        self._sync_ui(False)

    def _set_sleep(self, sec: int):
        self.sleep_guard_sec = sec
        self.worker.sleep_guard_sec = sec
        self._schedule_save()
        self._sync_ui(True)

    def animated_show(self):
        self._closing_anim = False
        self.win_fade.stop()
        if not self.isVisible():
            self.setWindowOpacity(0.0)
            self.show()
        self.raise_()
        self.activateWindow()
        t = self._tokens()
        self.root_card.set_theme_tokens(t, self.fx_enabled, True)
        dash_vis = self.pages.currentIndex() == 0
        self.mouse_showcase.set_state(
            t,
            self.dpi_stages[self.active_stage],
            self.polling_rate,
            t["stage_colors"][self.active_stage],
            self.connected,
            self.battery_level,
            self.is_charging,
            dash_vis,
        )
        for sl in self.dpi_sliders:
            sl.set_window_visible(dash_vis)
        self.win_fade.setDuration(190)
        self.win_fade.setStartValue(self.windowOpacity())
        self.win_fade.setEndValue(1.0)
        self.win_fade.start()

    def animated_hide(self):
        self._closing_anim = True
        self.root_card.stop_fx()
        self.mouse_showcase.stop_fx()
        for sl in self.dpi_sliders:
            sl.set_window_visible(False)
        self.win_fade.stop()
        self.win_fade.setDuration(150)
        self.win_fade.setStartValue(self.windowOpacity())
        self.win_fade.setEndValue(0.0)
        self.win_fade.start()

    # -------------------- TRAY --------------------
    def _init_tray(self):
        self.tray = QSystemTrayIcon(create_app_icon(False), self)
        self.tray.activated.connect(
            lambda r: (self.animated_hide() if self.isVisible() else self.animated_show())
            if r in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick)
            else None
        )
        self.tray_menu = QMenu()
        self.tray_header_act = QAction("Razer Control", self)
        self.tray_header_act.setEnabled(False)
        self.tray_menu.addAction(self.tray_header_act)
        self.tray_menu.addSeparator()

        pg, self.tray_preset_actions = QActionGroup(self), {}
        for p in self.presets:
            a = QAction(p["name"], self, checkable=True)
            a.triggered.connect(lambda _=False, pid=p["id"]: self.apply_preset(pid))
            pg.addAction(a)
            self.tray_menu.addAction(a)
            self.tray_preset_actions[p["id"]] = a
        self.tray_menu.addSeparator()

        self.poll_submenu = self.tray_menu.addMenu("Частота опроса")
        fg, self.tray_poll_actions = QActionGroup(self), {}
        for hz in POLLING_RATES:
            a = QAction(f"{hz} Гц ({POLLING_MS[hz]})", self, checkable=True)
            a.triggered.connect(lambda _=False, r=hz: self.select_polling_rate(r))
            fg.addAction(a)
            self.poll_submenu.addAction(a)
            self.tray_poll_actions[hz] = a

        self.dpi_submenu = self.tray_menu.addMenu("Уровень DPI")
        dg, self.tray_dpi_actions = QActionGroup(self), []
        for i in range(5):
            a = QAction(f"Уровень {i + 1}: {self.dpi_stages[i]} DPI", self, checkable=True)
            a.triggered.connect(lambda _=False, idx=i: self.select_dpi_stage(idx))
            dg.addAction(a)
            self.dpi_submenu.addAction(a)
            self.tray_dpi_actions.append(a)
        self.tray_menu.addSeparator()

        self.act_osd_toggle = QAction("Уведомления Razer Synapse", self, checkable=True)
        self.act_osd_toggle.setChecked(self.osd_enabled)
        self.act_osd_toggle.triggered.connect(self._toggle_osd)
        self.tray_menu.addAction(self.act_osd_toggle)
        a_show = QAction("Открыть окно", self)
        a_show.triggered.connect(self.animated_show)
        self.tray_menu.addAction(a_show)
        a_quit = QAction("Выход", self)
        a_quit.triggered.connect(self._quit_app)
        self.tray_menu.addAction(a_quit)
        self.tray.setContextMenu(self.tray_menu)
        self.tray.show()

    def _toggle_osd(self, ch: bool):
        self.osd_enabled = ch
        self.act_osd_toggle.blockSignals(True)
        self.act_osd_toggle.setChecked(ch)
        self.act_osd_toggle.blockSignals(False)
        self.top_osd_toggle.setChecked(ch, animate=True)
        if hasattr(self, "row_osd"):
            self.row_osd.toggle.setChecked(ch, animate=True)
        self._schedule_save()

    def _trigger_osd(self, direction: str = "up", preset_name: str | None = None, custom_header: str | None = None):
        if self.osd_enabled:
            self.osd.set_theme_tokens(self._tokens())
            self.osd.show_dpi(self.dpi_stages[self.active_stage], direction, preset_name, custom_header)

    # -------------------- WORKER SIGNALS & ACTIONS --------------------
    def _on_worker_connected(self, ok: bool, name: str, rate, stages, active_idx, bat, chg: bool):
        self.dpi_debounce.stop()
        self.connected, self.device_name = ok, name
        if ok:
            if rate in POLLING_RATES:
                self.polling_rate = rate
            if stages is not None and active_idx is not None:
                self.dpi_stages, self.active_stage = list(stages), active_idx
            self.battery_level, self.is_charging = bat, chg
        else:
            self.battery_level, self.is_charging = None, False
        self._sync_ui(False)

    def _on_hw_dpi(self, stages: list[int], idx: int):
        if self.dpi_debounce.isActive() or any(sl.is_dragging() for sl in self.dpi_sliders):
            return
        prev_idx, prev_dpi = self.active_stage, self.dpi_stages[self.active_stage]
        self.dpi_stages, self.active_stage = list(stages), idx
        nd = self.dpi_stages[idx]
        d = "up" if (idx == (prev_idx + 1) % 5 or nd > prev_dpi) else ("down" if nd < prev_dpi else "set")
        self._schedule_save()
        self._sync_ui(True)
        self._trigger_osd(d)

    def _on_hw_status(self, rate, bat, chg: bool):
        changed = False
        if rate in POLLING_RATES and rate != self.polling_rate:
            self.polling_rate, changed = rate, True
        if bat is not None and (bat != self.battery_level or chg != self.is_charging):
            self.battery_level, self.is_charging, changed = bat, chg, True
        if changed:
            self._sync_ui(True)

    def reconnect_device(self):
        self.device_status_lbl.setText("● Поиск устройства...")
        self.worker.post_reconnect()

    def apply_preset(self, pid: str):
        self.dpi_debounce.stop()
        p = self._get_preset(pid)
        self.active_preset_id, self.polling_rate = pid, p["polling_rate"]
        self.dpi_stages, self.active_stage = list(p["dpi_stages"]), p["active_stage"]
        self._schedule_save()
        self._sync_ui(True)
        self._trigger_osd("set", p["name"])
        self.worker.post_preset(self.polling_rate, self.dpi_stages, self.active_stage)

    def _save_to_preset(self):
        p = self._get_preset(self.active_preset_id)
        p["polling_rate"], p["dpi_stages"], p["active_stage"] = self.polling_rate, list(self.dpi_stages), self.active_stage
        self._schedule_save()
        self._sync_ui(False)
        self.btn_save_preset.setText("Сохранено")
        QTimer.singleShot(1200, lambda: self.btn_save_preset.setText("Сохранить в пресет"))

    def _quit_app(self):
        app = QApplication.instance()
        if app:
            app.removeEventFilter(self)
        self._save_config_now()
        CLOCK.stop_all()
        self.worker.stop()
        self.osd.hide()
        self.tray.hide()
        set_win_high_res_timer(False)
        QApplication.quit()

    # -------------------- CACHED UI SYNC --------------------
    def _apply_theme_if_needed(self, t: dict):
        style_key = (t["theme"], t["surface"], t["card"], t["accent"], t["border"])
        if style_key != self._last_style_key:
            self._last_style_key = style_key
            ss = build_stylesheet(t)
            self.setStyleSheet(ss)
            self.tray_menu.setStyleSheet(ss)
            self.poll_submenu.setStyleSheet(ss)
            self.dpi_submenu.setStyleSheet(ss)
            self.top_sep.setStyleSheet(f"background: {t['border']};")
            self.sb_logo.set_accent(t["accent"])
            self.btn_save_preset.set_theme(t)
            self.btn_refresh.set_theme(t)
            self.btn_min.set_theme(t)
            self.btn_close.set_theme(t)
            self.top_osd_toggle.set_theme(t["accent"], t["toggle_off"])
            self.row_fx.toggle.set_theme(t["accent"], t["toggle_off"])
            self.row_osd.toggle.set_theme(t["accent"], t["toggle_off"])
            self.row_auto.toggle.set_theme(t["accent"], t["toggle_off"])
            self.osd.set_theme_tokens(t)

        icon_key = (self.connected, t["accent"])
        if icon_key != self._last_icon_key:
            self._last_icon_key = icon_key
            self.tray.setIcon(create_app_icon(self.connected, t["accent"]))

        self.root_card.set_theme_tokens(t, self.fx_enabled, self.isVisible())
        self.battery_badge.set_state(self.connected, self.battery_level, self.is_charging, t["is_light"])
        cur_page = self.pages.currentIndex()
        self.nav_mouse.set_state(t, cur_page == 0)
        self.nav_settings.set_state(t, cur_page == 1)

    def _update_live_numbers(self):
        t = self._tokens()
        dpi = self.dpi_stages[self.active_stage]
        self.mouse_showcase.set_state(
            t,
            dpi,
            self.polling_rate,
            t["stage_colors"][self.active_stage],
            self.connected,
            self.battery_level,
            self.is_charging,
            self.isVisible() and self.pages.currentIndex() == 0,
        )
        bt = f" | {self.battery_level}%" if self.battery_level is not None else ""
        self.tray.setToolTip(f"Razer Control | {dpi} DPI | {self.polling_rate} Гц{bt}")

    def _sync_ui(self, animate: bool = True):
        t = self._tokens()
        self._apply_theme_if_needed(t)

        if self.connected:
            self.device_status_lbl.setText(f"● {self.device_name}")
            self.device_status_lbl.setObjectName("StatusOnline")
            bs = f" | {self.battery_level}%" if self.battery_level is not None else ""
            self.tray_header_act.setText(f"{self.device_name}{bs}")
        else:
            self.device_status_lbl.setText("● Мышь не найдена (демо-режим)")
            self.device_status_lbl.setObjectName("StatusOffline")
            self.tray_header_act.setText("Мышь не подключена")
        self.device_status_lbl.style().unpolish(self.device_status_lbl)
        self.device_status_lbl.style().polish(self.device_status_lbl)

        self._update_live_numbers()

        for p in self.presets:
            cur = p["id"] == self.active_preset_id
            st = p["dpi_stages"][p["active_stage"]]
            pa = p["accent"] if (self.accent_override == "auto" and t["theme"] in ("m3", "oled")) else t["accent"]
            self.preset_cards[p["id"]].set_data(p["name"], f"{p['polling_rate']} Гц • {st} DPI", cur, t, pa, animate=animate)
            self.tray_preset_actions[p["id"]].setText(f"{p['name']} ({p['polling_rate']} Гц / {st})")
            self.tray_preset_actions[p["id"]].setChecked(cur)

        for hz, b in self.poll_buttons.items():
            b.set_data(str(hz), POLLING_MS[hz], hz == self.polling_rate, t, solid=True, animate=animate)
        self.poll_hint_lbl.setText(POLLING_HINTS.get(self.polling_rate, ""))
        if self.polling_rate in self.tray_poll_actions:
            self.tray_poll_actions[self.polling_rate].setChecked(True)

        for i in range(5):
            col, is_act = t["stage_colors"][i], (i == self.active_stage)
            qc = QColor(col)
            if is_act:
                if t["is_light"]:
                    row_ss = f"QFrame#StageRow {{ background-color: #FFFFFF; border: 1.8px solid {col}; border-radius: 10px; }}"
                else:
                    row_ss = f"QFrame#StageRow {{ background-color: rgba({qc.red()},{qc.green()},{qc.blue()},0.13); border: 1.4px solid {col}; border-radius: 10px; }}"
            else:
                row_ss = f"QFrame#StageRow {{ background-color: {t['tile']}; border: 1px solid {t['border']}; border-radius: 10px; }}"
            self.stage_frames[i].setStyleSheet(row_ss)
            self.stage_btns[i].set_state(is_act, col, t)
            self.dpi_sliders[i].set_theme(col, t["track_bg"], t["is_light"])
            self.dpi_sliders[i].set_active(is_act)
            self.dpi_spins[i].blockSignals(True)
            self.dpi_spins[i].setValue(self.dpi_stages[i])
            self.dpi_spins[i].blockSignals(False)
            self.dpi_sliders[i].blockSignals(True)
            self.dpi_sliders[i].setValue(dpi_to_slider(self.dpi_stages[i]), animate)
            self.dpi_sliders[i].blockSignals(False)
            self.tray_dpi_actions[i].setText(f"Уровень {i + 1}: {self.dpi_stages[i]} DPI")
            self.tray_dpi_actions[i].setChecked(is_act)

        for tid, (nm, sub, col) in {
            "m3": ("Material M3", "Мятная • Паутина", "#10D98B"),
            "oled": ("OLED Black", "Небо • Космос", "#38BDF8"),
            "sakura": ("Sakura UI", "Сакура • Лепестки", "#FF7EB6"),
            "crimson": ("Crimson Snow", "Кровь • Снег и искры", "#C40000"),
        }.items():
            self.theme_buttons[tid].set_data(nm, sub, tid == self.theme_name, t, col, animate=animate)

        for aid, sw in self.swatch_buttons.items():
            sw.set_state(aid == self.accent_override, t)

        for sec, b in self.sleep_buttons.items():
            b.set_data(f"{sec} сек" if sec > 0 else "Выкл", "", sec == self.sleep_guard_sec, t, solid=True, animate=animate)

    # -------------------- INPUT HANDLERS --------------------
    def select_polling_rate(self, hz: int):
        self.polling_rate = hz
        self._schedule_save()
        self._sync_ui(True)
        self.worker.post_polling_rate(hz)

    def select_dpi_stage(self, idx: int):
        self.dpi_debounce.stop()
        pi, pd = self.active_stage, self.dpi_stages[self.active_stage]
        self.active_stage = idx
        d = "up" if (idx == (pi + 1) % 5 or self.dpi_stages[idx] >= pd) else "down"
        self._schedule_save()
        self._sync_ui(True)
        self._trigger_osd(d)
        self.worker.post_dpi_stages(self.dpi_stages, self.active_stage)

    def _activate_stage_silently(self, idx: int):
        if self.active_stage != idx:
            self.active_stage = idx
            self._sync_ui(False)

    def _on_slider(self, idx: int, sv: int):
        dpi = slider_to_dpi(sv)
        self.dpi_stages[idx] = dpi
        self.dpi_spins[idx].blockSignals(True)
        self.dpi_spins[idx].setValue(dpi)
        self.dpi_spins[idx].blockSignals(False)
        self.tray_dpi_actions[idx].setText(f"Уровень {idx + 1}: {dpi} DPI")
        self._update_live_numbers()
        self.dpi_debounce.start()

    def _on_spin(self, idx: int, dpi: int):
        self.dpi_stages[idx] = dpi
        self.dpi_sliders[idx].blockSignals(True)
        self.dpi_sliders[idx].setValue(dpi_to_slider(dpi), True)
        self.dpi_sliders[idx].blockSignals(False)
        self.tray_dpi_actions[idx].setText(f"Уровень {idx + 1}: {dpi} DPI")
        self._update_live_numbers()
        self.dpi_debounce.start()

    def _push_dpi_to_mouse(self):
        self._schedule_save()
        self.worker.post_dpi_stages(self.dpi_stages, self.active_stage)
        self._trigger_osd("set")

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self.drag_pos is not None and e.buttons() == Qt.MouseButton.LeftButton:
            self.move(e.globalPosition().toPoint() - self.drag_pos)

    def mouseReleaseEvent(self, e):
        self.drag_pos = None

    def nativeEvent(self, eventType, message):
        if sys.platform == "win32" and eventType in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            try:
                msg = ctypes.wintypes.MSG.from_address(int(message))
                if msg.message == WM_SHOW_RAZER_CONTROL:
                    QTimer.singleShot(0, self.animated_show)
                    return True, 0
            except Exception as exc:
                logging.debug('nativeEvent message handling failed: %s', exc)
        return super().nativeEvent(eventType, message)

    def closeEvent(self, e):
        e.ignore()
        self.animated_hide()


WM_SHOW_RAZER_CONTROL = 0x8000 + 101  # WM_APP + 101


def ensure_single_instance() -> bool:
    if sys.platform != "win32":
        return True
    m = ctypes.windll.kernel32.CreateMutexW(None, False, "Global\\RazerControlDAV3ProMutex")
    if ctypes.windll.kernel32.GetLastError() == 183:
        try:
            hwnd = ctypes.windll.user32.FindWindowW(None, "Razer Control")
            if hwnd:
                ctypes.windll.user32.PostMessageW(hwnd, WM_SHOW_RAZER_CONTROL, 0, 0)
        except Exception as exc:
            logging.debug('Single-instance PostMessageW failed: %s', exc)
        return False
    ensure_single_instance._mutex = m
    return True


def set_windows_app_id() -> None:
    """Set explicit Windows AppUserModelID so the taskbar uses Razer Control's logo instead of Python's."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Mosticheeek.RazerControl.App.2.4")
    except Exception as exc:
        logging.debug("SetCurrentProcessExplicitAppUserModelID failed: %s", exc)


def run_app() -> None:
    configure_logging()
    if not ensure_single_instance():
        sys.exit(0)
    set_windows_app_id()
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(create_window_icon())
    app.aboutToQuit.connect(lambda: set_win_high_res_timer(False))
    set_ui_font(pick_ui_font())
    app.setFont(get_font(10))
    win = RazerControlWindow()
    if "--minimized" not in sys.argv:
        win.animated_show()
    sys.exit(app.exec())


if __name__ == "__main__":
    run_app()
