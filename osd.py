"""Theme-adaptive On-Screen Display (OSD) overlay for DPI, preset, and theme changes."""

from __future__ import annotations

import ctypes
import logging
import sys

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, QTimer, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QApplication, QWidget

from themes import dpi_to_slider, get_font, get_theme_tokens, smooth_damp
from ui_widgets import CLOCK, FluentGlowButton


class RazerSynapseOsd(QWidget):
    def __init__(self):
        super().__init__(None)
        self.setFixedSize(356, 160)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self.tokens = get_theme_tokens("m3", "#10D98B", "mint")
        self.dpi_value = 800
        self.display_ratio = dpi_to_slider(800) / 1000.0
        self._target_ratio = self.display_ratio
        self._sheen_t = 1.5
        self.header_text = "ПРОКРУТКА УРОВНЕЙ\nЧУВСТВИТЕЛЬНОСТИ ВПЕРЕД"
        self.device_label = "Razer DeathAdder V3 Pro"
        self._hiding = False

        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.setInterval(2100)
        self.hide_timer.timeout.connect(self._fade_out)

        self.fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self.fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.fade_anim.finished.connect(self._on_fade_done)

        self.slide_anim = QPropertyAnimation(self, b"pos", self)
        self.slide_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def set_theme_tokens(self, tokens: dict):
        self.tokens = tokens
        if self.isVisible():
            self.update()

    def _on_fade_done(self):
        if self._hiding and self.windowOpacity() <= 0.02:
            CLOCK.unsubscribe(self._on_bar_tick)
            self.hide()

    def _on_bar_tick(self, dt: float):
        dirty = False
        self.display_ratio, m = smooth_damp(self.display_ratio, self._target_ratio, 18.0, dt, eps=0.001)
        dirty |= m
        if self._sheen_t < 1.35:
            self._sheen_t = min(1.35, self._sheen_t + dt * 1.9)
            dirty = True
        if dirty:
            self.update()
        else:
            CLOCK.unsubscribe(self._on_bar_tick)

    def show_dpi(
        self,
        dpi: int,
        direction: str = "up",
        preset_name: str | None = None,
        custom_header: str | None = None,
    ):
        self.dpi_value = max(100, min(30000, int(dpi)))
        if custom_header:
            self.header_text = custom_header
        elif preset_name:
            self.header_text = f"АКТИВИРОВАН ПРОФИЛЬ\n{preset_name.upper()}"
        elif direction == "down":
            self.header_text = "ПРОКРУТКА УРОВНЕЙ\nЧУВСТВИТЕЛЬНОСТИ НАЗАД"
        elif direction == "set":
            self.header_text = "ИЗМЕНЕНИЕ УРОВНЯ\nЧУВСТВИТЕЛЬНОСТИ"
        else:
            self.header_text = "ПРОКРУТКА УРОВНЕЙ\nЧУВСТВИТЕЛЬНОСТИ ВПЕРЕД"

        self._target_ratio = dpi_to_slider(self.dpi_value) / 1000.0
        self._sheen_t = -0.35 if FluentGlowButton.fx_enabled else 1.5
        CLOCK.subscribe(self._on_bar_tick)

        scr = QApplication.primaryScreen()
        tp = (
            QPoint(scr.availableGeometry().right() - self.width() - 18, scr.availableGeometry().bottom() - self.height() - 18)
            if scr
            else QPoint(100, 100)
        )
        self._hiding = False
        self.fade_anim.stop()
        self.slide_anim.stop()
        self.update()
        if not self.isVisible():
            self.move(tp + QPoint(24, 0))
            self.setWindowOpacity(0.0)
            self.show()
            if sys.platform == "win32":
                try:
                    hw = int(self.winId())
                    ctypes.windll.user32.SetWindowLongW(hw, -20, ctypes.windll.user32.GetWindowLongW(hw, -20) | 0x080800A0)
                except Exception as exc:
                    logging.debug('OSD click-through style failed: %s', exc)
            self.fade_anim.setDuration(150)
            self.fade_anim.setStartValue(0.0)
            self.fade_anim.setEndValue(1.0)
            self.fade_anim.start()
            self.slide_anim.setDuration(200)
            self.slide_anim.setStartValue(tp + QPoint(24, 0))
            self.slide_anim.setEndValue(tp)
            self.slide_anim.start()
        else:
            self.move(tp)
            self.setWindowOpacity(1.0)
        self.hide_timer.start()

    def _fade_out(self):
        self._hiding = True
        self.fade_anim.stop()
        self.fade_anim.setDuration(280)
        self.fade_anim.setStartValue(self.windowOpacity())
        self.fade_anim.setEndValue(0.0)
        self.fade_anim.start()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        t = self.tokens
        theme = t["theme"]
        is_light = t["is_light"]
        ac = QColor(t["accent"])
        on_ac = QColor(t["on_accent"])
        txt_col = QColor(t["text"])
        sub_col = QColor(t["subtext"])

        m = 6.0
        rect = QRectF(m, m, self.width() - m * 2.0, self.height() - m * 2.0)
        rad = {"m3": 12.0, "oled": 6.0, "sakura": 14.0, "crimson": 11.0}.get(theme, 10.0)

        # Мягкая тень под карточкой OSD
        p.setPen(Qt.PenStyle.NoPen)
        for exp, al in ((5.0, 14 if is_light else 20), (2.5, 28 if is_light else 38)):
            p.setBrush(QBrush(QColor(0, 0, 0, al)))
            p.drawRoundedRect(rect.adjusted(-exp, -exp + 1.5, exp, exp + 1.5), rad + exp * 0.35, rad + exp * 0.35)

        clip = QPainterPath()
        clip.addRoundedRect(rect, rad, rad)
        p.save()
        p.setClipPath(clip)

        # Фон и фирменный декор в стиле выбранной темы
        if theme == "oled":
            p.fillPath(clip, QBrush(QColor(0, 0, 0, 252)))
            glow = QRadialGradient(QPointF(rect.right() - 40, rect.top() + 30), 170)
            glow.setColorAt(0.0, QColor(ac.red(), ac.green(), ac.blue(), 34))
            glow.setColorAt(1.0, QColor(ac.red(), ac.green(), ac.blue(), 0))
            p.fillRect(rect, glow)
            # Деликатные звёздочки OLED-космоса справа
            for sx, sy, sr, sa in (
                (rect.right() - 28, rect.top() + 22, 1.5, 175),
                (rect.right() - 56, rect.top() + 38, 1.1, 120),
                (rect.right() - 18, rect.top() + 58, 1.8, 150),
                (rect.right() - 44, rect.top() + 72, 1.0, 95),
            ):
                p.setBrush(QBrush(QColor(ac.red(), ac.green(), ac.blue(), sa)))
                p.drawEllipse(QPointF(sx, sy), sr, sr)

        elif theme == "sakura":
            bg = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.bottom())
            bg.setColorAt(0.0, QColor(32, 16, 32, 248))
            bg.setColorAt(1.0, QColor(20, 11, 20, 248))
            p.fillPath(clip, QBrush(bg))
            glow = QRadialGradient(QPointF(rect.right() - 35, rect.top() + 28), 185)
            glow.setColorAt(0.0, QColor(ac.red(), ac.green(), ac.blue(), 52))
            glow.setColorAt(1.0, QColor(ac.red(), ac.green(), ac.blue(), 0))
            p.fillRect(rect, glow)
            # Нежные лепестки сакуры в правом верхнем углу
            for px, py, ps, prot, pa in (
                (rect.right() - 26, rect.top() + 24, 11.0, 28.0, 115),
                (rect.right() - 48, rect.top() + 44, 8.5, -35.0, 82),
                (rect.right() - 20, rect.top() + 62, 7.0, 62.0, 70),
            ):
                p.save()
                p.translate(px, py)
                p.rotate(prot)
                p.setBrush(QBrush(QColor(ac.red(), ac.green(), ac.blue(), pa)))
                petal = QPainterPath()
                petal.moveTo(-ps * 0.55, 0)
                petal.quadTo(0, -ps * 0.42, ps * 0.55, 0)
                petal.quadTo(0, ps * 0.36, -ps * 0.55, 0)
                p.drawPath(petal)
                p.restore()

        elif theme == "crimson":
            # Чисто бело-кровавый стиль (без розового налёта)
            p.fillPath(clip, QBrush(QColor(255, 255, 255, 252)))
            blood_dark = QColor("#8B0000") if ac.name().lower() == "#c40000" else ac.darker(130)
            bar_g = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.top())
            bar_g.setColorAt(0.0, ac)
            bar_g.setColorAt(0.7, blood_dark)
            bar_g.setColorAt(1.0, QColor(ac.red(), ac.green(), ac.blue(), 40))
            p.fillRect(QRectF(rect.left(), rect.top(), rect.width(), 3.2), bar_g)
            # Чёткие рубиновые осколки-ромбы в правом углу
            for dx, dy, ds, drot, da in (
                (rect.right() - 24, rect.top() + 26, 7.5, 18.0, 190),
                (rect.right() - 44, rect.top() + 46, 5.2, -24.0, 145),
                (rect.right() - 20, rect.top() + 62, 4.4, 38.0, 125),
            ):
                p.save()
                p.translate(dx, dy)
                p.rotate(drot)
                p.setBrush(QBrush(QColor(ac.red(), ac.green(), ac.blue(), da)))
                dpath = QPainterPath()
                dpath.moveTo(0, -ds * 0.72)
                dpath.lineTo(ds * 0.38, 0)
                dpath.lineTo(0, ds * 0.72)
                dpath.lineTo(-ds * 0.38, 0)
                dpath.closeSubpath()
                p.drawPath(dpath)
                p.restore()

        else:
            # Material M3 Dark
            bg = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.bottom())
            bg.setColorAt(0.0, QColor(17, 19, 25, 248))
            bg.setColorAt(1.0, QColor(11, 12, 16, 248))
            p.fillPath(clip, QBrush(bg))
            glow = QRadialGradient(QPointF(rect.right() - 42, rect.top() + 26), 175)
            glow.setColorAt(0.0, QColor(ac.red(), ac.green(), ac.blue(), 42))
            glow.setColorAt(1.0, QColor(ac.red(), ac.green(), ac.blue(), 0))
            p.fillRect(rect, glow)
            # Тонкий фрагмент геометрической паутины справа
            pts = [
                QPointF(rect.right() - 18, rect.top() + 18),
                QPointF(rect.right() - 54, rect.top() + 34),
                QPointF(rect.right() - 26, rect.top() + 66),
                QPointF(rect.right() - 68, rect.top() + 70),
            ]
            p.setPen(QPen(QColor(ac.red(), ac.green(), ac.blue(), 58), 0.9))
            for a_i, b_i in ((0, 1), (1, 2), (0, 2), (1, 3), (2, 3)):
                p.drawLine(pts[a_i], pts[b_i])
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(QColor(ac.red(), ac.green(), ac.blue(), 120)))
            for pt in pts:
                p.drawEllipse(pt, 1.8, 1.8)

        p.restore()

        # Контур рамки карточки
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(ac, 1.75 if is_light else 1.5))
        p.drawRoundedRect(rect, rad, rad)

        # Круглый значок мыши слева сверху
        ix, iy = rect.left() + 18.0, rect.top() + 17.0
        p.setBrush(QBrush(ac))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(ix, iy, 23.0, 23.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(on_ac, 1.8))
        p.drawRoundedRect(QRectF(ix + 7.5, iy + 5.0, 8.0, 13.0), 4.0, 4.0)
        p.setBrush(QBrush(on_ac))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(ix + 10.5, iy + 7.5, 2.0, 4.0), 1.0, 1.0)

        # Двухстрочный заголовок в акцентном цвете темы
        p.setPen(ac)
        p.setFont(get_font(9, QFont.Weight.Bold, 0.25))
        p.drawText(
            QRectF(rect.left() + 50.0, rect.top() + 11.0, rect.width() - 66.0, 38.0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.header_text,
        )

        # Крупное значение DPI + подпись DPI
        p.setFont(get_font(26, QFont.Weight.DemiBold if is_light else QFont.Weight.Normal))
        p.setPen(txt_col)
        ns = str(self.dpi_value)
        p.drawText(QRectF(rect.left() + 48.0, rect.top() + 51.0, 180.0, 42.0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom, ns)
        nw = p.fontMetrics().horizontalAdvance(ns)
        p.setFont(get_font(12, QFont.Weight.Medium))
        p.setPen(sub_col)
        p.drawText(QRectF(rect.left() + 48.0 + nw + 8.0, rect.top() + 55.0, 56.0, 34.0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom, "DPI")

        # Анимированная шкала DPI в цветах темы
        bx, by, bw, bh = rect.left() + 50.0, rect.top() + 101.0, rect.width() - 72.0, 9.0
        track_col = QColor(t["track_bg"]) if is_light else QColor(ac.red(), ac.green(), ac.blue(), 46)
        p.setBrush(QBrush(track_col))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(bx, by, bw, bh), 4.5, 4.5)

        kcx = bx + 6.5 + max(0.0, min(1.0, self.display_ratio)) * (bw - 13.0)
        fw = max(bh, kcx - bx)
        fill_rect = QRectF(bx, by, fw, bh)
        fg = QLinearGradient(fill_rect.left(), by, fill_rect.right(), by)
        fg.setColorAt(0.0, ac.darker(125))
        fg.setColorAt(1.0, ac)
        p.setBrush(QBrush(fg))
        p.drawRoundedRect(fill_rect, 4.5, 4.5)

        # Световой импульс вдоль полосы при появлении
        if FluentGlowButton.fx_enabled and -0.34 < self._sheen_t < 1.34:
            p.save()
            fclip = QPainterPath()
            fclip.addRoundedRect(fill_rect, 4.5, 4.5)
            p.setClipPath(fclip)
            sx = fill_rect.left() + self._sheen_t * fw
            beam = QLinearGradient(sx - 34, by, sx + 34, by)
            beam.setColorAt(0.0, QColor(255, 255, 255, 0))
            beam.setColorAt(0.5, QColor(255, 255, 255, 165))
            beam.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillRect(fill_rect, QBrush(beam))
            p.restore()

        # Ореол + бегунок шкалы
        au = QRadialGradient(QPointF(kcx, by + bh / 2.0), 12.5)
        au.setColorAt(0.0, QColor(ac.red(), ac.green(), ac.blue(), 95 if is_light else 135))
        au.setColorAt(1.0, QColor(ac.red(), ac.green(), ac.blue(), 0))
        p.setBrush(QBrush(au))
        p.drawEllipse(QPointF(kcx, by + bh / 2.0), 12.5, 12.5)

        p.setBrush(QBrush(QColor("#FFFFFF") if is_light else ac.lighter(125)))
        p.setPen(QPen(ac, 2.2) if is_light else QPen(QColor("#FFFFFF"), 1.4))
        p.drawEllipse(QPointF(kcx, by + bh / 2.0), 6.5, 6.5)

        # Название устройства снизу
        p.setPen(sub_col if is_light else txt_col)
        p.setFont(get_font(9, QFont.Weight.DemiBold if is_light else QFont.Weight.Normal))
        p.drawText(
            QRectF(rect.left() + 50.0, rect.top() + 117.0, rect.width() - 70.0, 22.0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.device_label,
        )
        p.end()

