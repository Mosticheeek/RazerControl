"""Application constants, theme tokens, color/math helpers, and Qt stylesheet builder."""

from __future__ import annotations

import ctypes
import logging
import math
import os
import sys
from typing import Any

from PySide6.QtGui import QColor, QFont, QFontDatabase

APP_VERSION: str = "v2.4.0"
APP_DIR: str = os.path.join(os.getenv("APPDATA") or os.path.expanduser("~"), "RazerControl")
os.makedirs(APP_DIR, exist_ok=True)
CONFIG_PATH: str = os.path.join(APP_DIR, "config.json")
LOG_PATH: str = os.path.join(APP_DIR, "debug.log")

STAGE_PALETTES: dict[str, list[str]] = {
    "m3": ["#FF7A85", "#10D98B", "#60A5FA", "#38BDF8", "#FACC15"],
    "oled": ["#FF4D5A", "#38BDF8", "#60A5FA", "#22D3EE", "#FACC15"],
    "sakura": ["#FF8FB8", "#FFB3D1", "#F472B6", "#E879F9", "#FDA4AF"],
    "crimson": ["#780000", "#9E0000", "#C40000", "#DC0808", "#F01414"],
}

THEME_DEFAULT_ACCENT: dict[str, str] = {
    "m3": "mint",
    "oled": "sky",
    "sakura": "sakura",
    "crimson": "crimson",
}

POLLING_RATES: list[int] = [125, 500, 1000, 2000, 4000, 8000]
POLLING_MS: dict[int, str] = {
    125: "8.0 ms",
    500: "2.0 ms",
    1000: "1.0 ms",
    2000: "0.5 ms",
    4000: "0.25 ms",
    8000: "0.125 ms",
}
POLLING_HINTS: dict[int, str] = {
    125: "Макс. автономность • Офис и браузер",
    500: "Экономия заряда • Рабочий стол",
    1000: "Классический стандарт • До ~85 ч",
    2000: "Золотая середина • Плавность и заряд",
    4000: "Шутеры • Идеально для 240+ Гц",
    8000: "Макс. отклик • Выше нагрузка на ЦП",
}

ACCENT_PALETTES: list[tuple[str, str, str]] = [
    ("auto", "Авто", "#10D98B"),
    ("razer", "Razer", "#44D62C"),
    ("mint", "Мята", "#10D98B"),
    ("crimson", "Кровь", "#C40000"),
    ("sky", "Небо", "#38BDF8"),
    ("sakura", "Сакура", "#FF7EB6"),
    ("amber", "Янтарь", "#F97316"),
]

DEFAULT_PRESETS: list[dict[str, Any]] = [
    {
        "id": "work",
        "name": "Работа",
        "icon": "work",
        "accent": "#38BDF8",
        "polling_rate": 500,
        "dpi_stages": [400, 800, 1600, 2400, 3200],
        "active_stage": 2,
    },
    {
        "id": "balance",
        "name": "Баланс",
        "icon": "balance",
        "accent": "#A78BFA",
        "polling_rate": 1000,
        "dpi_stages": [400, 800, 1600, 3200, 6400],
        "active_stage": 1,
    },
    {
        "id": "fps",
        "name": "Шутеры",
        "icon": "fps",
        "accent": "#10D98B",
        "polling_rate": 2000,
        "dpi_stages": [400, 800, 1600, 3200, 6400],
        "active_stage": 1,
    },
    {
        "id": "pro",
        "name": "Киберспорт",
        "icon": "pro",
        "accent": "#F97316",
        "polling_rate": 4000,
        "dpi_stages": [400, 800, 1600, 3200, 6400],
        "active_stage": 2,
    },
]

SLIDER_STOPS: list[tuple[int, int]] = [(0, 100), (250, 800), (500, 1600), (750, 6400), (1000, 30000)]
TICK_DPIS: list[int] = [400, 800, 1600, 3200, 6400]

UI_FONT: str = "Segoe UI"
_FONT_CACHE: dict[tuple[str, int, int, float], QFont] = {}
_WIN_HI_RES_ACTIVE: bool = False


def configure_logging() -> None:
    r"""Configure local file logging in %APPDATA%\RazerControl\debug.log."""
    logging.basicConfig(
        filename=LOG_PATH,
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )


def set_win_high_res_timer(enable: bool) -> None:
    """Toggle Windows 1 ms multimedia timer period while UI animations are running."""
    global _WIN_HI_RES_ACTIVE
    if sys.platform != "win32" or enable == _WIN_HI_RES_ACTIVE:
        return
    try:
        if enable:
            ctypes.windll.winmm.timeBeginPeriod(1)
        else:
            ctypes.windll.winmm.timeEndPeriod(1)
        _WIN_HI_RES_ACTIVE = enable
    except Exception as exc:
        logging.debug("Failed to toggle Windows high-res timer (%s): %s", enable, exc)


def smooth_damp(cur: float, target: float, speed: float, dt: float, eps: float = 0.002) -> tuple[float, bool]:
    """Exponentially damp a scalar value toward target over dt seconds."""
    diff = target - cur
    if abs(diff) <= eps:
        return target, False
    nxt = cur + diff * (1.0 - math.exp(-speed * dt))
    if abs(target - nxt) <= eps:
        return target, False
    return nxt, True


def slider_to_dpi(val: int) -> int:
    """Map piecewise-linear slider position [0..1000] to DPI [100..30000] in steps of 50."""
    for (s0, d0), (s1, d1) in zip(SLIDER_STOPS, SLIDER_STOPS[1:]):
        if s0 <= val <= s1:
            t = (val - s0) / (s1 - s0)
            return max(100, min(30000, int(round((d0 + t * (d1 - d0)) / 50.0) * 50)))
    return 800


def dpi_to_slider(dpi: int) -> int:
    """Map DPI [100..30000] back to slider position [0..1000]."""
    dpi = max(100, min(30000, dpi))
    for (s0, d0), (s1, d1) in zip(SLIDER_STOPS, SLIDER_STOPS[1:]):
        if d0 <= dpi <= d1:
            return int(round(s0 + (dpi - d0) / (d1 - d0) * (s1 - s0)))
    return 250


def lerp_color(c1: QColor, c2: QColor, t: float) -> QColor:
    """Linearly interpolate between two QColor instances."""
    t = max(0.0, min(1.0, t))
    return QColor(
        int(c1.red() + (c2.red() - c1.red()) * t),
        int(c1.green() + (c2.green() - c1.green()) * t),
        int(c1.blue() + (c2.blue() - c1.blue()) * t),
        int(c1.alpha() + (c2.alpha() - c1.alpha()) * t),
    )


def pick_ui_font() -> str:
    """Select the preferred available UI font family installed on the system."""
    fams = set(QFontDatabase.families())
    for name in ("Inter", "Manrope", "Rubik", "Segoe UI"):
        if name in fams:
            return name
    return "Segoe UI"


def set_ui_font(name: str) -> None:
    """Set the active UI font family and clear cached QFont objects."""
    global UI_FONT
    UI_FONT = name
    _FONT_CACHE.clear()


def get_font(size: int, weight: QFont.Weight = QFont.Weight.Normal, spacing: float = 0.0) -> QFont:
    """Return a cached antialiased QFont with the given point size, weight, and letter spacing."""
    key = (UI_FONT, size, int(weight), spacing)
    f = _FONT_CACHE.get(key)
    if f is None:
        f = QFont(UI_FONT, size, weight)
        f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        if spacing:
            f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
        _FONT_CACHE[key] = f
    return f


def get_theme_tokens(theme: str, preset_accent: str, accent_override: str) -> dict[str, Any]:
    """Build the color and geometry token dictionary for the selected theme and accent."""
    eff_accent_id = THEME_DEFAULT_ACCENT.get(theme, "mint") if accent_override == "auto" else accent_override
    base_accent = next(
        (hx for aid, _, hx in ACCENT_PALETTES if aid == eff_accent_id and aid != "auto"),
        preset_accent,
    )
    if theme == "oled":
        return {
            "theme": "oled",
            "is_light": False,
            "surface": "#000000",
            "sidebar": "#050506",
            "topbar": "rgba(10, 11, 14, 234)",
            "card": "rgba(9, 10, 13, 224)",
            "tile": "#111318",
            "border": "#1F222A",
            "accent": base_accent,
            "on_accent": "#030B12",
            "text": "#F8FAFC",
            "text_hover": "#FFFFFF",
            "subtext": "#8B93A1",
            "track_bg": "#181B22",
            "toggle_off": "#232732",
            "r_root": 16,
            "r_card": 14,
            "r_tile": 10,
            "stage_colors": STAGE_PALETTES["oled"],
        }
    if theme == "sakura":
        return {
            "theme": "sakura",
            "is_light": False,
            "surface": "#140B14",
            "sidebar": "#1B0F1B",
            "topbar": "rgba(34, 19, 34, 226)",
            "card": "rgba(31, 17, 31, 214)",
            "tile": "#2E1A2E",
            "border": "#4D2C4D",
            "accent": base_accent,
            "on_accent": "#1E0815",
            "text": "#FFF1F7",
            "text_hover": "#FFFFFF",
            "subtext": "#CCA0B8",
            "track_bg": "#190E19",
            "toggle_off": "#3E243E",
            "r_root": 18,
            "r_card": 16,
            "r_tile": 12,
            "stage_colors": STAGE_PALETTES["sakura"],
        }
    if theme == "crimson":
        return {
            "theme": "crimson",
            "is_light": True,
            "surface": "#FAFAFA",
            "sidebar": "#F1F1F2",
            "topbar": "rgba(255, 255, 255, 246)",
            "card": "rgba(255, 255, 255, 240)",
            "tile": "#F3F3F4",
            "border": "#DCDCE0",
            "accent": base_accent,
            "on_accent": "#FFFFFF",
            "text": "#111113",
            "text_hover": "#000000",
            "subtext": "#595962",
            "track_bg": "#E3E3E7",
            "toggle_off": "#CFCFD5",
            "r_root": 18,
            "r_card": 15,
            "r_tile": 11,
            "stage_colors": STAGE_PALETTES["crimson"],
        }

    # Material M3 Dark (default mint accent)
    return {
        "theme": "m3",
        "is_light": False,
        "surface": "#0B0C10",
        "sidebar": "#0F1014",
        "topbar": "rgba(20, 22, 27, 232)",
        "card": "rgba(19, 21, 26, 222)",
        "tile": "#191C23",
        "border": "#262A34",
        "accent": base_accent,
        "on_accent": "#06150E",
        "text": "#F1F5F9",
        "text_hover": "#FFFFFF",
        "subtext": "#8E96A4",
        "track_bg": "#14161C",
        "toggle_off": "#242834",
        "r_root": 18,
        "r_card": 14,
        "r_tile": 11,
        "stage_colors": STAGE_PALETTES["m3"],
    }


def build_stylesheet(t: dict[str, Any]) -> str:
    """Generate the Qt stylesheet for top bar, cards, labels, spinboxes, and tray menus."""
    return f"""
    * {{ font-family: "{UI_FONT}"; }}
    QFrame#TopBar {{
        background-color: {t['topbar']};
        border: 1px solid {t['border']};
        border-radius: 13px;
    }}
    QFrame#PanelCard {{
        background-color: {t['card']};
        border: 1px solid {t['border']};
        border-radius: {t['r_card']}px;
    }}
    QLabel#PageTitle {{
        color: {t['text']};
        font-size: 20px;
        font-weight: 800;
        letter-spacing: 0.2px;
    }}
    QLabel#SectionTitle {{
        color: {t['subtext']};
        font-size: 10px;
        font-weight: 800;
        letter-spacing: 1.1px;
    }}
    QLabel#RowTitle {{
        color: {t['text']};
        font-size: 12px;
        font-weight: 700;
    }}
    QLabel#HintText {{
        color: {t['subtext']};
        font-size: 11px;
        font-weight: 500;
    }}
    QLabel#StatusOnline {{
        color: {t['accent']};
        font-size: 12px;
        font-weight: 700;
    }}
    QLabel#StatusOffline {{
        color: {'#B80000' if t['is_light'] else '#F87171'};
        font-size: 12px;
        font-weight: 700;
    }}
    QLabel#VersionLbl {{
        color: {t['subtext']};
        font-size: 10px;
        font-weight: 600;
    }}
    QSpinBox#DpiSpin {{
        background-color: {t['surface']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: 8px;
        padding: 2px 5px;
        font-size: 12px;
        font-weight: 700;
    }}
    QSpinBox#DpiSpin:focus {{
        border: 1.5px solid {t['accent']};
    }}
    QSpinBox#DpiSpin::up-button, QSpinBox#DpiSpin::down-button {{
        width: 0px;
        border: none;
    }}
    QMenu {{
        background-color: {t['surface']};
        color: {t['text']};
        border: 1px solid {t['border']};
        border-radius: 12px;
        padding: 6px;
        font-size: 12px;
    }}
    QMenu::item {{
        padding: 6px 22px 6px 14px;
        border-radius: 8px;
    }}
    QMenu::item:selected {{
        background-color: {t['accent']};
        color: {t['on_accent']};
        font-weight: 700;
    }}
    QMenu::separator {{
        height: 1px;
        background: {t['border']};
        margin: 5px 8px;
    }}
    """
