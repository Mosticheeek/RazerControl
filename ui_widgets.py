"""Custom PySide6 animated UI widgets, 120-FPS clock, live themed canvas, and sliders."""

from __future__ import annotations

import base64
import logging
import math
import random
import time

from PySide6.QtCore import QObject, QPointF, QRectF, QTimer, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from assets import MOUSE_PNG_B64
from themes import (
    POLLING_MS,
    TICK_DPIS,
    dpi_to_slider,
    get_font,
    get_theme_tokens,
    lerp_color,
    set_win_high_res_timer,
    smooth_damp,
)


class SmoothClock(QObject):
    def __init__(self):
        super().__init__()
        self._subs: set = set()
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(8)
        self._timer.timeout.connect(self._tick)
        self._last = time.perf_counter()

    def subscribe(self, fn):
        if fn not in self._subs:
            self._subs.add(fn)
            if not self._timer.isActive():
                set_win_high_res_timer(True)
                self._last = time.perf_counter()
                self._timer.start()

    def unsubscribe(self, fn):
        self._subs.discard(fn)
        if not self._subs and self._timer.isActive():
            self._timer.stop()
            set_win_high_res_timer(False)

    def stop_all(self):
        self._subs.clear()
        self._timer.stop()
        set_win_high_res_timer(False)

    def _tick(self):
        now = time.perf_counter()
        dt = min(0.035, max(0.002, now - self._last))
        self._last = now
        for fn in list(self._subs):
            try:
                fn(dt)
            except Exception as exc:
                logging.debug('SmoothClock subscriber failed: %s', exc)
                self._subs.discard(fn)
        if not self._subs:
            self._timer.stop()
            set_win_high_res_timer(False)


CLOCK = SmoothClock()


class ThemedBackgroundCanvas(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.tokens = get_theme_tokens("m3", "#10D98B", "auto")
        self.fx_enabled = True
        self.cursor_pos = QPointF(-500.0, -500.0)
        self.cursor_inside = False
        self._time = 0.0
        self._accum_dt = 0.0

        # 1. Spiderweb nodes (Material M3 & delicate scarlet web on Crimson)
        self._nodes = [
            {
                "x": random.uniform(82.0, 1020.0),
                "y": random.uniform(24.0, 678.0),
                "vx": random.uniform(-22.0, 22.0),
                "vy": random.uniform(-18.0, 18.0),
                "r": random.uniform(1.6, 2.8),
            }
            for _ in range(34)
        ]

        # 2. OLED Starfield particles
        self._stars = [
            {
                "x": random.uniform(82.0, 1020.0),
                "y": random.uniform(20.0, 680.0),
                "vx": random.uniform(-6.0, 6.0),
                "vy": random.uniform(-10.0, -3.0),
                "r": random.uniform(1.0, 2.3),
                "phase": random.uniform(0.0, math.pi * 2.0),
                "spd": random.uniform(1.8, 4.2),
            }
            for _ in range(52)
        ]

        # 3. Sakura petals + soft bokeh orbs
        self._petals = [
            {
                "x": random.uniform(80.0, 1020.0),
                "y": random.uniform(20.0, 680.0),
                "s": random.uniform(6.0, 12.5),
                "vy": random.uniform(24.0, 52.0),
                "vx": random.uniform(-16.0, 14.0),
                "rot": random.uniform(0.0, 360.0),
                "vr": random.uniform(-48.0, 48.0),
                "a": random.randint(65, 145),
                "shade": random.choice(["#FF9AC4", "#FFB8D7", "#F472B6", "#FBCFE8"]),
            }
            for _ in range(24)
        ]
        self._bokeh = [
            {
                "x": random.uniform(110.0, 990.0),
                "y": random.uniform(60.0, 640.0),
                "r": random.uniform(45.0, 105.0),
                "vx": random.uniform(-8.0, 8.0),
                "vy": random.uniform(-6.0, 6.0),
                "a": random.randint(14, 28),
            }
            for _ in range(7)
        ]

        # 4. Crimson Snow rising blood-ink embers / petals
        self._embers = [
            {
                "x": random.uniform(84.0, 1020.0),
                "y": random.uniform(20.0, 680.0),
                "vx": random.uniform(-14.0, 14.0),
                "vy": random.uniform(-36.0, -14.0),
                "s": random.uniform(3.0, 7.5),
                "rot": random.uniform(0.0, 360.0),
                "vr": random.uniform(-55.0, 55.0),
                "a": random.randint(55, 130),
            }
            for _ in range(22)
        ]

    def set_cursor_local(self, pos: QPointF | None):
        if pos is None:
            self.cursor_inside = False
        else:
            self.cursor_inside = True
            self.cursor_pos = pos

    def set_theme_tokens(self, tokens: dict, fx_enabled: bool, visible: bool):
        self.tokens, self.fx_enabled = tokens, fx_enabled
        if visible and fx_enabled:
            CLOCK.subscribe(self._on_tick)
        else:
            CLOCK.unsubscribe(self._on_tick)
        self.update()

    def stop_fx(self):
        CLOCK.unsubscribe(self._on_tick)

    def _on_tick(self, dt: float):
        self._accum_dt += dt
        if self._accum_dt < 0.0155:
            return
        dt = self._accum_dt
        self._accum_dt = 0.0
        self._time += dt
        left, top = 78.0, 16.0
        right, bottom = max(200.0, self.width() - 16.0), max(200.0, self.height() - 16.0)
        cx, cy = self.cursor_pos.x(), self.cursor_pos.y()
        theme = self.tokens["theme"]

        if theme in ("m3", "crimson"):
            for n in self._nodes:
                n["x"] += n["vx"] * dt
                n["y"] += n["vy"] * dt
                if self.cursor_inside:
                    dx, dy = cx - n["x"], cy - n["y"]
                    d2 = dx * dx + dy * dy
                    if 900.0 < d2 < 28000.0:
                        inv = 1.0 / math.sqrt(d2)
                        n["x"] += dx * inv * 12.0 * dt
                        n["y"] += dy * inv * 12.0 * dt
                if n["x"] < left:
                    n["x"], n["vx"] = left, abs(n["vx"])
                elif n["x"] > right:
                    n["x"], n["vx"] = right, -abs(n["vx"])
                if n["y"] < top:
                    n["y"], n["vy"] = top, abs(n["vy"])
                elif n["y"] > bottom:
                    n["y"], n["vy"] = bottom, -abs(n["vy"])

        if theme == "crimson":
            for em in self._embers:
                em["y"] += em["vy"] * dt
                em["x"] += (em["vx"] + math.sin(em["y"] * 0.02 + self._time) * 12.0) * dt
                em["rot"] = (em["rot"] + em["vr"] * dt) % 360.0
                if em["y"] < top - 12:
                    em["y"], em["x"] = bottom + 10.0, random.uniform(left, right)
                if em["x"] < left:
                    em["x"] = right - 6.0
                elif em["x"] > right:
                    em["x"] = left + 6.0

        elif theme == "oled":
            for st in self._stars:
                st["x"] += st["vx"] * dt
                st["y"] += st["vy"] * dt
                st["phase"] = (st["phase"] + st["spd"] * dt) % (2.0 * math.pi)
                if st["y"] < top:
                    st["y"], st["x"] = bottom, random.uniform(left, right)
                if st["x"] < left:
                    st["x"] = right
                elif st["x"] > right:
                    st["x"] = left

        elif theme == "sakura":
            for bk in self._bokeh:
                bk["x"] += bk["vx"] * dt
                bk["y"] += bk["vy"] * dt
                if bk["x"] < left or bk["x"] > right:
                    bk["vx"] = -bk["vx"]
                if bk["y"] < top or bk["y"] > bottom:
                    bk["vy"] = -bk["vy"]
            for pt in self._petals:
                pt["y"] += pt["vy"] * dt
                pt["x"] += (pt["vx"] + math.sin(pt["y"] * 0.018 + self._time * 1.4) * 16.0) * dt
                pt["rot"] = (pt["rot"] + pt["vr"] * dt) % 360.0
                if self.cursor_inside:
                    dx, dy = pt["x"] - cx, pt["y"] - cy
                    d2 = dx * dx + dy * dy
                    if 100.0 < d2 < 16000.0:
                        inv = 1.0 / math.sqrt(d2)
                        pt["x"] += dx * inv * 24.0 * dt
                if pt["y"] > bottom + 14:
                    pt["y"], pt["x"] = top - 10.0, random.uniform(left, right)
                if pt["x"] < left - 12:
                    pt["x"] = right + 8.0
                elif pt["x"] > right + 12:
                    pt["x"] = left - 8.0

        self.update()

    def _paint_spiderweb(self, p: QPainter, ac: QColor, line_alpha: int, cursor_alpha: int, node_alpha: int):
        nodes = self._nodes
        n_count = len(nodes)
        max_dist = 148.0
        max_dist2 = max_dist * max_dist
        ar, ag, ab = ac.red(), ac.green(), ac.blue()

        for i in range(n_count):
            ni = nodes[i]
            xi, yi = ni["x"], ni["y"]
            for j in range(i + 1, n_count):
                nj = nodes[j]
                dx, dy = xi - nj["x"], yi - nj["y"]
                d2 = dx * dx + dy * dy
                if d2 < max_dist2:
                    ratio = 1.0 - math.sqrt(d2) / max_dist
                    alpha = int(line_alpha * (ratio * ratio))
                    if alpha > 3:
                        p.setPen(QPen(QColor(ar, ag, ab, alpha), 0.9))
                        p.drawLine(QPointF(xi, yi), QPointF(nj["x"], nj["y"]))

        if self.cursor_inside:
            cx, cy = self.cursor_pos.x(), self.cursor_pos.y()
            c_max = 185.0
            c_max2 = c_max * c_max
            for n in nodes:
                dx, dy = cx - n["x"], cy - n["y"]
                d2 = dx * dx + dy * dy
                if d2 < c_max2:
                    ratio = 1.0 - math.sqrt(d2) / c_max
                    alpha = int(cursor_alpha * ratio)
                    if alpha > 4:
                        p.setPen(QPen(QColor(ar, ag, ab, alpha), 1.15))
                        p.drawLine(QPointF(cx, cy), QPointF(n["x"], n["y"]))

        p.setPen(Qt.PenStyle.NoPen)
        for n in nodes:
            p.setBrush(QBrush(QColor(ar, ag, ab, node_alpha)))
            p.drawEllipse(QPointF(n["x"], n["y"]), n["r"], n["r"])

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        m = 12.0
        rad = float(self.tokens["r_root"])
        is_light = self.tokens["is_light"]
        p.setPen(Qt.PenStyle.NoPen)
        for step, alpha in ((10, 8 if is_light else 10), (7, 14 if is_light else 18), (4, 22 if is_light else 30), (2, 32 if is_light else 46)):
            sr = QRectF(m - step, m - step + 3, self.width() - (m - step) * 2, self.height() - (m - step) * 2)
            p.setBrush(QBrush(QColor(0, 0, 0, alpha)))
            p.drawRoundedRect(sr, rad + step * 0.4, rad + step * 0.4)

        rect = QRectF(m, m, self.width() - m * 2, self.height() - m * 2)
        clip = QPainterPath()
        clip.addRoundedRect(rect, rad, rad)
        p.setClipPath(clip)

        p.fillPath(clip, QBrush(QColor(self.tokens["surface"])))

        ac = QColor(self.tokens["accent"])
        theme = self.tokens["theme"]

        # --- THEME-SPECIFIC BACKDROP & ANIMATION ---
        if theme == "m3":
            glow = QRadialGradient(QPointF(rect.left() + rect.width() * 0.58, rect.top() + 90), 420)
            glow.setColorAt(0.0, QColor(ac.red(), ac.green(), ac.blue(), 34))
            glow.setColorAt(1.0, QColor(ac.red(), ac.green(), ac.blue(), 0))
            p.fillRect(rect, glow)
            if self.fx_enabled:
                self._paint_spiderweb(p, ac, line_alpha=68, cursor_alpha=125, node_alpha=95)

        elif theme == "oled":
            # Чисто чёрный OLED + звёздный космос + тонкий неоновый луч у курсора
            if self.fx_enabled:
                ar, ag, ab = ac.red(), ac.green(), ac.blue()
                if self.cursor_inside:
                    cg = QRadialGradient(self.cursor_pos, 170)
                    cg.setColorAt(0.0, QColor(ar, ag, ab, 26))
                    cg.setColorAt(1.0, QColor(ar, ag, ab, 0))
                    p.fillRect(rect, cg)
                p.setPen(Qt.PenStyle.NoPen)
                for st in self._stars:
                    twinkle = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(st["phase"]))
                    a = int(170 * twinkle)
                    col = QColor(ar, ag, ab, a) if st["r"] > 1.75 else QColor(235, 245, 255, int(a * 0.7))
                    p.setBrush(QBrush(col))
                    p.drawEllipse(QPointF(st["x"], st["y"]), st["r"], st["r"])
                    if st["r"] > 1.9:
                        p.setBrush(QBrush(QColor(ar, ag, ab, int(36 * twinkle))))
                        p.drawEllipse(QPointF(st["x"], st["y"]), st["r"] * 3.2, st["r"] * 3.2)

        elif theme == "sakura":
            # Мягкий градиент сакуры + воздушные боке-сферы + падающие лепестки (без паутины)
            bg_g = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.bottom())
            bg_g.setColorAt(0.0, QColor("#1D0E1D"))
            bg_g.setColorAt(0.55, QColor("#140B14"))
            bg_g.setColorAt(1.0, QColor("#211022"))
            p.fillRect(rect, bg_g)

            top_glow = QRadialGradient(QPointF(rect.right() - 140, rect.top() + 80), 420)
            top_glow.setColorAt(0.0, QColor(255, 126, 182, 48))
            top_glow.setColorAt(1.0, QColor(255, 126, 182, 0))
            p.fillRect(rect, top_glow)

            if self.fx_enabled:
                p.setPen(Qt.PenStyle.NoPen)
                for bk in self._bokeh:
                    bg_orb = QRadialGradient(QPointF(bk["x"], bk["y"]), bk["r"])
                    bg_orb.setColorAt(0.0, QColor(255, 155, 200, bk["a"]))
                    bg_orb.setColorAt(1.0, QColor(255, 155, 200, 0))
                    p.setBrush(QBrush(bg_orb))
                    p.drawEllipse(QPointF(bk["x"], bk["y"]), bk["r"], bk["r"])

                for pt in self._petals:
                    p.save()
                    p.translate(pt["x"], pt["y"])
                    p.rotate(pt["rot"])
                    s = pt["s"]
                    c = QColor(pt["shade"])
                    c.setAlpha(pt["a"])
                    p.setBrush(QBrush(c))
                    petal = QPainterPath()
                    petal.moveTo(-s * 0.55, 0)
                    petal.quadTo(0, -s * 0.42, s * 0.55, 0)
                    petal.quadTo(0, s * 0.36, -s * 0.55, 0)
                    p.drawPath(petal)
                    p.restore()

        elif theme == "crimson":
            # Чисто бело-кровавый фон: снежно-белое полотно + глубокая алая паутина + насыщенные кровавые осколки (без розовой дымки)
            blood_dark = QColor("#8B0000") if ac.name().lower() == "#c40000" else ac.darker(130)
            blood_vivid = QColor("#C40000") if ac.name().lower() == "#c40000" else ac

            # Тонкая графичная красная полоса-акцент по верхнему краю окна
            edge_grad = QLinearGradient(rect.left() + 66, rect.top(), rect.right(), rect.top())
            edge_grad.setColorAt(0.0, QColor(blood_vivid.red(), blood_vivid.green(), blood_vivid.blue(), 190))
            edge_grad.setColorAt(0.55, QColor(blood_dark.red(), blood_dark.green(), blood_dark.blue(), 120))
            edge_grad.setColorAt(1.0, QColor(blood_vivid.red(), blood_vivid.green(), blood_vivid.blue(), 0))
            p.fillRect(QRectF(rect.left() + 66, rect.top(), rect.width() - 66, 2.5), edge_grad)

            if self.fx_enabled:
                self._paint_spiderweb(p, blood_dark, line_alpha=82, cursor_alpha=175, node_alpha=145)
                p.setPen(Qt.PenStyle.NoPen)
                for em in self._embers:
                    p.save()
                    p.translate(em["x"], em["y"])
                    p.rotate(em["rot"])
                    s = em["s"]
                    # Насыщенно-красный цвет с высокой плотностью (никакого бледно-розового)
                    c_em = blood_vivid if em["s"] > 5.0 else blood_dark
                    p.setBrush(QBrush(QColor(c_em.red(), c_em.green(), c_em.blue(), min(230, em["a"] + 85))))
                    diamond = QPainterPath()
                    diamond.moveTo(0, -s * 0.72)
                    diamond.lineTo(s * 0.36, 0)
                    diamond.lineTo(0, s * 0.72)
                    diamond.lineTo(-s * 0.36, 0)
                    diamond.closeSubpath()
                    p.drawPath(diamond)
                    p.restore()

        # Левая боковая панель
        sb_rect = QRectF(rect.left(), rect.top(), 66.0, rect.height())
        p.fillRect(sb_rect, QBrush(QColor(self.tokens["sidebar"])))
        p.setPen(QPen(QColor(self.tokens["border"]), 1.0))
        p.drawLine(QPointF(sb_rect.right(), sb_rect.top()), QPointF(sb_rect.right(), sb_rect.bottom()))

        p.setClipping(False)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(self.tokens["border"]), 1.2))
        p.drawRoundedRect(rect, rad, rad)
        p.end()


# =====================================================================
#  FLUENT REVEAL BUTTON BASE (No Waves - Spotlight + Specular Border)
# =====================================================================
class FluentGlowButton(QPushButton):
    fx_enabled = True

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self._hover_t, self._hover_target = 0.0, 0.0
        self._press_t, self._press_target = 0.0, 0.0
        self._active_t, self._active_target = 0.0, 0.0
        self._sheen_t = 1.5
        self._pulse_t = 1.0
        self._click_pos = QPointF()
        self._cursor_pos = QPointF(-100.0, -100.0)
        self._cursor_smooth = QPointF(-100.0, -100.0)
        self._hovered = False

    def set_active_anim(self, active: bool, animate: bool = True):
        self._active_target = 1.0 if active else 0.0
        if not animate or not FluentGlowButton.fx_enabled or not self.isVisible():
            self._active_t = self._active_target
            self.update()
        else:
            CLOCK.subscribe(self._on_tick)

    def _on_tick(self, dt: float):
        dirty = False
        self._hover_t, m = smooth_damp(self._hover_t, self._hover_target, 15.0, dt)
        dirty |= m
        self._press_t, m = smooth_damp(self._press_t, self._press_target, 24.0, dt)
        dirty |= m
        self._active_t, m = smooth_damp(self._active_t, self._active_target, 14.0, dt)
        dirty |= m

        if self._hovered:
            cx, mx = smooth_damp(self._cursor_smooth.x(), self._cursor_pos.x(), 22.0, dt, eps=0.2)
            cy, my = smooth_damp(self._cursor_smooth.y(), self._cursor_pos.y(), 22.0, dt, eps=0.2)
            if mx or my:
                self._cursor_smooth = QPointF(cx, cy)
                dirty = True

        if self._sheen_t < 1.35:
            self._sheen_t = min(1.35, self._sheen_t + dt * 2.2)
            dirty = True
        if self._pulse_t < 1.0:
            self._pulse_t = min(1.0, self._pulse_t + dt * 2.7)
            dirty = True

        if dirty:
            self.update()
        else:
            CLOCK.unsubscribe(self._on_tick)

    def enterEvent(self, e):
        self._hovered = True
        self._cursor_pos = e.position()
        self._cursor_smooth = e.position()
        self._hover_target = 1.0
        if FluentGlowButton.fx_enabled:
            self._sheen_t = -0.35
        CLOCK.subscribe(self._on_tick)
        super().enterEvent(e)

    def mouseMoveEvent(self, e):
        self._cursor_pos = e.position()
        if self._hovered:
            CLOCK.subscribe(self._on_tick)
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        self._hovered = False
        self._hover_target = 0.0
        self._press_target = 0.0
        CLOCK.subscribe(self._on_tick)
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._press_target = 1.0
            self._click_pos = e.position()
            if FluentGlowButton.fx_enabled:
                self._pulse_t = 0.0
            CLOCK.subscribe(self._on_tick)
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        self._press_target = 0.0
        CLOCK.subscribe(self._on_tick)
        super().mouseReleaseEvent(e)

    def _apply_motion(self, p: QPainter, cx: float, cy: float):
        if not FluentGlowButton.fx_enabled:
            return
        dy = -1.2 * self._hover_t + 1.3 * self._press_t
        sc = 1.0 + 0.014 * self._hover_t - 0.024 * self._press_t
        p.translate(cx, cy + dy)
        p.scale(sc, sc)
        p.translate(-cx, -cy)

    def _paint_reveal(self, p: QPainter, rect: QRectF, radius: float, accent: QColor, solid_active: float = 0.0, is_light: bool = False):
        ht = self._hover_t
        if ht <= 0.005 and self._sheen_t >= 1.34 and self._pulse_t >= 1.0:
            return

        clip = QPainterPath()
        clip.addRoundedRect(rect, radius, radius)
        p.save()
        p.setClipPath(clip)

        if ht > 0.005:
            rad = max(rect.width(), rect.height()) * 0.8
            spot = QRadialGradient(self._cursor_smooth, rad)
            if solid_active > 0.5:
                spot.setColorAt(0.0, QColor(255, 255, 255, int(62 * ht)))
                spot.setColorAt(1.0, QColor(255, 255, 255, 0))
            elif is_light:
                spot.setColorAt(0.0, QColor(0, 0, 0, int(14 * ht)))
                spot.setColorAt(1.0, QColor(0, 0, 0, 0))
            else:
                spot.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), int(54 * ht)))
                spot.setColorAt(1.0, QColor(accent.red(), accent.green(), accent.blue(), 0))
            p.fillRect(rect, QBrush(spot))

        if FluentGlowButton.fx_enabled and -0.34 < self._sheen_t < 1.34:
            sx = rect.left() + self._sheen_t * rect.width()
            sheen = QLinearGradient(sx - 34, rect.top(), sx + 34, rect.bottom())
            a = int((38 if is_light else 46) * (1.0 - abs(self._sheen_t - 0.5) * 0.6))
            sh_col = accent if (is_light and solid_active <= 0.5) else QColor(255, 255, 255)
            sheen.setColorAt(0.0, QColor(sh_col.red(), sh_col.green(), sh_col.blue(), 0))
            sheen.setColorAt(0.5, QColor(sh_col.red(), sh_col.green(), sh_col.blue(), max(0, a)))
            sheen.setColorAt(1.0, QColor(sh_col.red(), sh_col.green(), sh_col.blue(), 0))
            p.fillRect(rect, QBrush(sheen))

        if self._pulse_t < 1.0:
            ease = 1.0 - (1.0 - self._pulse_t) ** 3
            cur_r = max(2.0, math.hypot(rect.width(), rect.height()) * 0.72 * ease)
            al = int(110 * (1.0 - ease))
            ring = QRadialGradient(self._click_pos, cur_r)
            ring.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), 0))
            ring.setColorAt(0.7, QColor(accent.red(), accent.green(), accent.blue(), int(al * 0.42)))
            ring_edge = accent if (is_light and solid_active <= 0.5) else QColor(255, 255, 255)
            ring.setColorAt(0.92, QColor(ring_edge.red(), ring_edge.green(), ring_edge.blue(), int(al * 0.72)))
            ring.setColorAt(1.0, QColor(ring_edge.red(), ring_edge.green(), ring_edge.blue(), 0))
            p.setBrush(QBrush(ring))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(self._click_pos, cur_r, cur_r)

        p.restore()

        if ht > 0.01 and FluentGlowButton.fx_enabled:
            bg = QRadialGradient(self._cursor_smooth, max(rect.width(), rect.height()) * 0.65)
            core = accent if is_light else QColor(255, 255, 255)
            bg.setColorAt(0.0, QColor(core.red(), core.green(), core.blue(), int((165 if is_light else 135) * ht)))
            bg.setColorAt(0.5, QColor(accent.red(), accent.green(), accent.blue(), int(115 * ht)))
            bg.setColorAt(1.0, QColor(accent.red(), accent.green(), accent.blue(), 0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QBrush(bg), 1.35))
            p.drawRoundedRect(rect, radius, radius)


# =====================================================================
#  EXITLAG-STYLE SIDEBAR NAV BUTTON & MASTER PILL TOGGLE
# =====================================================================
class SidebarNavBtn(FluentGlowButton):
    def __init__(self, kind: str, tooltip: str, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.active = False
        self.tokens = get_theme_tokens("m3", "#10D98B", "auto")
        self.setFixedSize(64, 46)
        self.setToolTip(tooltip)

    def set_state(self, tokens: dict, active: bool):
        self.tokens, self.active = tokens, active
        self.set_active_anim(active, animate=True)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        ac = QColor(self.tokens["accent"])
        at = self._active_t
        ht = self._hover_t

        if at > 0.02:
            bar_h = 22.0 * at
            p.setBrush(QBrush(ac))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(0.0, (self.height() - bar_h) / 2.0, 3.2, bar_h), 1.6, 1.6)

        bg_rect = QRectF(12.0, 5.0, 40.0, 36.0)
        bg_alpha = int((28 if self.tokens["is_light"] else 34) * at + 18 * ht * (1.0 - at * 0.5))
        if bg_alpha > 1:
            p.setBrush(QBrush(QColor(ac.red(), ac.green(), ac.blue(), bg_alpha)))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(bg_rect, 10.0, 10.0)

        fg = lerp_color(
            lerp_color(QColor(self.tokens["subtext"]), QColor(self.tokens["text_hover"]), ht),
            ac,
            at,
        )
        cx, cy = self.width() / 2.0, self.height() / 2.0
        p.setPen(QPen(fg, 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)

        if self.kind == "mouse":
            p.drawRoundedRect(QRectF(cx - 6.5, cy - 9.5, 13.0, 19.0), 6.5, 6.5)
            p.setBrush(QBrush(fg))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(cx - 1.3, cy - 5.5, 2.6, 5.2), 1.3, 1.3)
        elif self.kind == "settings":
            p.drawEllipse(QPointF(cx, cy), 3.6, 3.6)
            for k in range(6):
                a = k * math.pi / 3.0
                p.drawLine(
                    QPointF(cx + math.cos(a) * 5.6, cy + math.sin(a) * 5.6),
                    QPointF(cx + math.cos(a) * 8.2, cy + math.sin(a) * 8.2),
                )
        p.end()


class ExitLagToggle(QWidget):
    toggled = Signal(bool)

    def __init__(self, checked: bool = False, accent_hex: str = "#10D98B", parent=None):
        super().__init__(parent)
        self._checked = checked
        self._t = 1.0 if checked else 0.0
        self._target = self._t
        self.accent = QColor(accent_hex)
        self.off_bg = QColor("#242834")
        self.setFixedSize(42, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_theme(self, accent_hex: str, off_hex: str = "#242834"):
        self.accent = QColor(accent_hex)
        self.off_bg = QColor(off_hex)
        self.update()

    def setChecked(self, checked: bool, animate: bool = True):
        self._checked = bool(checked)
        self._target = 1.0 if checked else 0.0
        if animate and self.isVisible() and FluentGlowButton.fx_enabled:
            CLOCK.subscribe(self._on_tick)
        else:
            self._t = self._target
            self.update()

    def _on_tick(self, dt: float):
        self._t, m = smooth_damp(self._t, self._target, 18.0, dt)
        self.update()
        if not m:
            CLOCK.unsubscribe(self._on_tick)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._checked = not self._checked
            self._target = 1.0 if self._checked else 0.0
            CLOCK.subscribe(self._on_tick)
            self.toggled.emit(self._checked)
            e.accept()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = self._t
        bg = lerp_color(self.off_bg, self.accent, t)
        p.setBrush(QBrush(bg))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0), 10.5, 10.5)

        kx = 11.0 + t * (self.width() - 22.0)
        p.setBrush(QBrush(QColor("#FFFFFF")))
        p.drawEllipse(QPointF(kx, self.height() / 2.0), 7.6, 7.6)
        p.end()


# =====================================================================
#  EXITLAG-STYLE PRESET CARD
# =====================================================================
class PresetCard(FluentGlowButton):
    def __init__(self, preset: dict, parent=None):
        super().__init__(parent)
        self.preset_id = preset["id"]
        self.icon_kind = preset["icon"]
        self.title_text = preset["name"]
        self.sub_text = ""
        self.accent_col = QColor(preset["accent"])
        self.tokens = get_theme_tokens("m3", "#10D98B", "auto")
        self.active = False
        self.setFixedHeight(58)

    def set_data(self, title: str, sub: str, active: bool, tokens: dict, accent_hex: str, animate: bool = True):
        self.title_text, self.sub_text, self.active, self.tokens = title, sub, active, tokens
        self.accent_col = QColor(accent_hex)
        self.set_active_anim(active, animate=animate)
        self.update()

    def _draw_preset_icon(self, p: QPainter, rect: QRectF, col: QColor, active_t: float):
        is_light = self.tokens["is_light"]
        if is_light:
            box_bg = lerp_color(QColor("#FFFFFF"), col, active_t)
            box_bd = col
            fg = lerp_color(col, QColor("#FFFFFF"), active_t)
        else:
            box_bg = QColor(col.red(), col.green(), col.blue(), int(32 + 24 * active_t))
            box_bd = QColor(col.red(), col.green(), col.blue(), int(110 + 70 * active_t))
            fg = col

        p.setBrush(QBrush(box_bg))
        p.setPen(QPen(box_bd, 1.1))
        p.drawRoundedRect(rect, 9.0, 9.0)

        cx, cy = rect.center().x(), rect.center().y()
        p.setPen(QPen(fg, 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)

        if self.icon_kind == "work":
            p.drawRoundedRect(QRectF(cx - 7, cy - 5, 14, 10), 2.0, 2.0)
            p.drawLine(QPointF(cx - 3, cy + 7.5), QPointF(cx + 3, cy + 7.5))
        elif self.icon_kind == "balance":
            # Чёткий векторный символ Инь и Янь
            r = 8.0
            yy = QPainterPath()
            yy.setFillRule(Qt.FillRule.OddEvenFill)
            yy.moveTo(cx, cy - r)
            yy.arcTo(QRectF(cx - r, cy - r, r * 2.0, r * 2.0), 90.0, -180.0)
            yy.arcTo(QRectF(cx - r * 0.5, cy, r, r), -90.0, -180.0)
            yy.arcTo(QRectF(cx - r * 0.5, cy - r, r, r), -90.0, 180.0)
            yy.closeSubpath()
            # Верхняя точка (внутри светлой/пустой половины) и нижняя точка-вырез (внутри залитой половины)
            dot_r = r * 0.21
            yy.addEllipse(QPointF(cx, cy - r * 0.5), dot_r, dot_r)
            yy.addEllipse(QPointF(cx, cy + r * 0.5), dot_r, dot_r)
            p.setBrush(QBrush(fg))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawPath(yy)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(fg, 1.35))
            p.drawEllipse(QPointF(cx, cy), r, r)
        elif self.icon_kind == "fps":
            p.drawEllipse(QPointF(cx, cy), 6.2, 6.2)
            p.drawLine(QPointF(cx - 9, cy), QPointF(cx - 4, cy))
            p.drawLine(QPointF(cx + 4, cy), QPointF(cx + 9, cy))
            p.drawLine(QPointF(cx, cy - 9), QPointF(cx, cy - 4))
            p.drawLine(QPointF(cx, cy + 4), QPointF(cx, cy + 9))
        else:
            bolt = QPainterPath()
            for i, (x, y) in enumerate([(cx + 1.5, cy - 8), (cx - 4.5, cy + 0.5), (cx, cy + 0.5), (cx - 1.5, cy + 8), (cx + 4.5, cy - 0.5), (cx, cy - 0.5)]):
                bolt.moveTo(x, y) if i == 0 else bolt.lineTo(x, y)
            bolt.closeSubpath()
            p.setBrush(QBrush(fg))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawPath(bolt)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._apply_motion(p, self.width() / 2.0, self.height() / 2.0)

        rect = QRectF(3.0, 3.0, self.width() - 6.0, self.height() - 6.0)
        rad = float(self.tokens["r_tile"])
        ac = self.accent_col
        at = self._active_t
        ht = self._hover_t
        is_light = self.tokens["is_light"]

        act_tint = QColor("#FFFFFF") if is_light else QColor(ac.red(), ac.green(), ac.blue(), 30)
        bg = lerp_color(QColor(self.tokens["tile"]), act_tint, at)
        bd = lerp_color(lerp_color(QColor(self.tokens["border"]), ac, ht * 0.65), ac, at)
        p.setBrush(QBrush(bg))
        p.setPen(QPen(bd, 1.0 + (0.75 if is_light else 0.45) * at))
        p.drawRoundedRect(rect, rad, rad)
        self._paint_reveal(p, rect, rad, ac, is_light=is_light)

        self._draw_preset_icon(p, QRectF(rect.left() + 11, rect.top() + 9, 34, 34), ac, at)

        text_x = rect.left() + 55
        text_w = rect.width() - 110
        p.setPen(lerp_color(QColor(self.tokens["text"]), QColor(self.tokens["text_hover"]), max(at, ht)))
        p.setFont(get_font(10, QFont.Weight.Bold))
        p.drawText(QRectF(text_x, rect.top() + 7, text_w, 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.title_text)

        sub_act = ac if is_light else ac.lighter(115)
        p.setPen(lerp_color(QColor(self.tokens["subtext"]), sub_act, at * 0.85))
        p.setFont(get_font(8, QFont.Weight.Medium))
        p.drawText(QRectF(text_x, rect.top() + 26, text_w, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.sub_text)

        sw_w, sw_h = 38.0, 20.0
        sx = rect.right() - sw_w - 13.0
        sy = rect.center().y() - sw_h / 2.0
        sw_bg = lerp_color(QColor(self.tokens["toggle_off"]), ac, at)
        p.setBrush(QBrush(sw_bg))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(sx, sy, sw_w, sw_h), sw_h / 2.0, sw_h / 2.0)

        kx = sx + 10.0 + at * (sw_w - 20.0)
        p.setBrush(QBrush(QColor("#FFFFFF")))
        p.drawEllipse(QPointF(kx, sy + sw_h / 2.0), 6.8, 6.8)
        p.end()


# =====================================================================
#  REAL PHOTO SHOWCASE - RAZER DEATHADDER V3 PRO + DYNAMIC DPI LED
# =====================================================================
class MouseShowcaseWidget(QWidget):
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.tokens = get_theme_tokens("m3", "#10D98B", "auto")
        self.dpi_value = 800
        self.polling_rate = 2000
        self.stage_color = QColor("#34D399")
        self.connected = False
        self.battery_level: int | None = None
        self.is_charging = False
        self._pulse = 0.0
        self._hover_t = 0.0
        self._hover_target = 0.0
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Нажмите на мышь, чтобы переключить ступень DPI")

        # Загружаем встроенную прозрачную фотографию DeathAdder V3 Pro
        self._mouse_pm = QPixmap()
        try:
            self._mouse_pm.loadFromData(base64.b64decode(MOUSE_PNG_B64), "PNG")
        except Exception as exc:
            logging.warning("Mouse PNG decode failed: %s", exc)

    def set_state(self, tokens: dict, dpi: int, hz: int, stage_hex: str, connected: bool, bat: int | None, chg: bool, visible: bool):
        self.tokens = tokens
        self.dpi_value = dpi
        self.polling_rate = hz
        self.stage_color = QColor(stage_hex)
        self.connected = connected
        self.battery_level = bat
        self.is_charging = chg
        if visible and FluentGlowButton.fx_enabled:
            CLOCK.subscribe(self._on_tick)
        else:
            CLOCK.unsubscribe(self._on_tick)
        self.update()

    def stop_fx(self):
        CLOCK.unsubscribe(self._on_tick)

    def _on_tick(self, dt: float):
        self._pulse = (self._pulse + dt * 2.1) % (2.0 * math.pi)
        self._hover_t, _ = smooth_damp(self._hover_t, self._hover_target, 12.0, dt)
        self.update()

    def enterEvent(self, e):
        self._hover_target = 1.0
        CLOCK.subscribe(self._on_tick)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover_target = 0.0
        CLOCK.subscribe(self._on_tick)
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(e)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        w, h = self.width(), self.height()
        ac = QColor(self.tokens["accent"])
        sc = self.stage_color
        is_light = self.tokens["is_light"]
        breath = 0.5 + 0.5 * math.sin(self._pulse)

        cx = w / 2.0
        top_zone = 32.0
        bot_zone = h - 72.0
        avail_h = max(120.0, bot_zone - top_zone)
        cy = top_zone + avail_h * 0.5 - 3.0 * self._hover_t

        # Мягкое атмосферное свечение позади мыши (на светлой кровавой теме - без розовой дымки, чёткие алые кольца)
        if is_light:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(ac.red(), ac.green(), ac.blue(), int(110 + 45 * breath)), 1.5))
            p.drawEllipse(QPointF(cx, cy), 106.0 + 3.0 * breath + 4.0 * self._hover_t, 106.0 + 3.0 * breath + 4.0 * self._hover_t)
            p.setPen(QPen(QColor(sc.red(), sc.green(), sc.blue(), 75), 1.0, Qt.PenStyle.DashLine))
            p.drawEllipse(QPointF(cx, cy), 116.0, 116.0)
        else:
            aura_r = 122.0 + 10.0 * breath + 10.0 * self._hover_t
            aura = QRadialGradient(QPointF(cx, cy), aura_r)
            aura.setColorAt(0.0, QColor(sc.red(), sc.green(), sc.blue(), int(48 + 16 * breath)))
            aura.setColorAt(0.55, QColor(ac.red(), ac.green(), ac.blue(), int(20 + 8 * breath)))
            aura.setColorAt(1.0, QColor(ac.red(), ac.green(), ac.blue(), 0))
            p.setBrush(QBrush(aura))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(cx, cy), aura_r, aura_r)

            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(ac.red(), ac.green(), ac.blue(), 34), 1.0, Qt.PenStyle.DashLine))
            p.drawEllipse(QPointF(cx, cy), 104.0, 104.0)

        # Рисуем реальную фотографию мыши Razer DeathAdder V3 Pro
        if not self._mouse_pm.isNull():
            pm_w, pm_h = float(self._mouse_pm.width()), float(self._mouse_pm.height())
            max_h = min(avail_h * 0.92, 370.0)
            max_w = (w - 36.0)
            scale = min(max_w / pm_w, max_h / pm_h) * (1.0 + 0.025 * self._hover_t)
            dw, dh = pm_w * scale, pm_h * scale
            dst = QRectF(cx - dw / 2.0, cy - dh / 2.0, dw, dh)

            # Мягкая студийная тень под мышью
            sh_r = QRectF(dst.left() + dw * 0.06, dst.bottom() - dh * 0.16, dw * 0.88, dh * 0.22)
            sh_g = QRadialGradient(sh_r.center(), sh_r.width() * 0.55)
            sh_g.setColorAt(0.0, QColor(0, 0, 0, 58 if is_light else 110))
            sh_g.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.setBrush(QBrush(sh_g))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(sh_r)

            p.drawPixmap(dst, self._mouse_pm, QRectF(0, 0, pm_w, pm_h))

            # Динамический LED-индикатор активного уровня DPI прямо поверх диода на фото (0.4942, 0.0542)
            led_x = dst.left() + dw * 0.4942
            led_y = dst.top() + dh * 0.0542
            led_w = max(7.0, dw * 0.058)
            led_h = max(3.0, dh * 0.013)

            lg = QRadialGradient(QPointF(led_x, led_y), max(14.0, led_w * 2.1))
            lg.setColorAt(0.0, QColor(sc.red(), sc.green(), sc.blue(), int(185 + 60 * breath)))
            lg.setColorAt(1.0, QColor(sc.red(), sc.green(), sc.blue(), 0))
            p.setBrush(QBrush(lg))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(led_x, led_y), max(14.0, led_w * 2.1), max(12.0, led_w * 1.7))

            p.setBrush(QBrush(sc.lighter(128)))
            p.drawRoundedRect(QRectF(led_x - led_w / 2.0, led_y - led_h / 2.0, led_w, led_h), led_h / 2.0, led_h / 2.0)

        # Верхний бейдж характеристик
        p.setPen(QColor(self.tokens["subtext"]))
        p.setFont(get_font(8, QFont.Weight.Bold, 1.1))
        p.drawText(QRectF(10, 8, w - 20, 18), Qt.AlignmentFlag.AlignCenter, "FOCUS PRO 30K  •  63G WIRELESS")

        # Нижняя строка телеметрии
        info_y = h - 56
        cols = [
            ("DPI", str(self.dpi_value), self.stage_color),
            ("ЧАСТОТА", f"{self.polling_rate} Гц", QColor(self.tokens["text"])),
            ("ОТКЛИК", POLLING_MS.get(self.polling_rate, "--"), ac),
        ]
        cw = (w - 20) / 3.0
        for idx, (cap, val, col) in enumerate(cols):
            rx = 10.0 + idx * cw
            box = QRectF(rx + 3, info_y, cw - 6, 48)
            p.setBrush(QBrush(QColor(self.tokens["tile"])))
            p.setPen(QPen(QColor(self.tokens["border"]), 1.0))
            p.drawRoundedRect(box, 10.0, 10.0)
            p.setPen(QColor(self.tokens["subtext"]))
            p.setFont(get_font(7, QFont.Weight.Bold, 0.7))
            p.drawText(QRectF(box.left(), box.top() + 5, box.width(), 14), Qt.AlignmentFlag.AlignCenter, cap)
            p.setPen(col)
            p.setFont(get_font(10, QFont.Weight.ExtraBold))
            p.drawText(QRectF(box.left(), box.top() + 21, box.width(), 20), Qt.AlignmentFlag.AlignCenter, val)

        p.end()


# =====================================================================
#  120-FPS SILK PULSE DPI SLIDER
# =====================================================================
class SmoothDpiSlider(QWidget):
    valueChanged = Signal(int)
    interacted = Signal()

    def __init__(self, color_hex: str, parent=None) -> None:
        super().__init__(parent)
        self.color, self.is_light, self.active = QColor(color_hex), False, False
        self._value = 250
        self._visual_val = 250.0
        self._hover_t, self._hover_target = 0.0, 0.0
        self._drag_t, self._drag_target = 0.0, 0.0
        self._active_t, self._active_target = 0.0, 0.0
        self._pulse_pos = -0.3
        self._breath_phase = random.uniform(0.0, math.pi * 2.0)
        self._ring_t = 1.0
        self._vel_glow = 0.0
        self._vel_dir = 0.0
        self._dragging = False
        self._win_vis = True
        self.track_bg = QColor("#14161C")
        self._sparks = [
            {
                "u": random.uniform(0.0, 1.0),
                "spd": random.uniform(0.24, 0.52),
                "y_off": random.uniform(-1.9, 1.9),
                "r": random.uniform(1.0, 1.85),
            }
            for _ in range(6)
        ]
        self.setFixedHeight(30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

    def set_theme(self, color_hex: str, track_bg_hex: str, is_light: bool = False) -> None:
        self.color, self.track_bg, self.is_light = QColor(color_hex), QColor(track_bg_hex), is_light
        self.update()

    def set_active(self, active: bool):
        if active and not self.active and self.isVisible() and FluentGlowButton.fx_enabled:
            self._ring_t = 0.0
        self.active = active
        self._active_target = 1.0 if active else 0.0
        if not self.isVisible() or not FluentGlowButton.fx_enabled:
            self._active_t = self._active_target
        self._sync_clock()
        self.update()

    def is_dragging(self) -> bool:
        return self._dragging

    def set_window_visible(self, visible: bool) -> None:
        self._win_vis = visible
        self._sync_clock()

    def _sync_clock(self):
        need = self._win_vis and (
            (FluentGlowButton.fx_enabled and (self.active or self._hover_t > 0.01 or self._dragging or self._ring_t < 1.0 or self._vel_glow > 0.01))
            or abs(self._visual_val - self._value) > 0.35
            or abs(self._hover_t - self._hover_target) > 0.003
            or abs(self._drag_t - self._drag_target) > 0.003
            or abs(self._active_t - self._active_target) > 0.003
        )
        CLOCK.subscribe(self._on_tick) if need else CLOCK.unsubscribe(self._on_tick)

    def _on_tick(self, dt: float):
        if not self._win_vis:
            CLOCK.unsubscribe(self._on_tick)
            return
        dirty = False
        prev_vis = self._visual_val
        self._visual_val, m = smooth_damp(self._visual_val, float(self._value), 22.0, dt, eps=0.35)
        dirty |= m

        # Скорость движения бегунка для светящегося шлейфа
        inst_vel = (self._visual_val - prev_vis) / max(0.004, dt)
        vel_mag = min(1.0, abs(inst_vel) / 950.0)
        if vel_mag > 0.04:
            self._vel_dir = 1.0 if inst_vel > 0 else -1.0
        self._vel_glow, mv = smooth_damp(self._vel_glow, vel_mag, 12.0 if vel_mag < self._vel_glow else 28.0, dt, eps=0.005)
        dirty |= mv

        self._hover_t, m = smooth_damp(self._hover_t, self._hover_target, 16.0, dt)
        dirty |= m
        self._drag_t, m = smooth_damp(self._drag_t, self._drag_target, 22.0, dt)
        dirty |= m
        self._active_t, m = smooth_damp(self._active_t, self._active_target, 14.0, dt)
        dirty |= m

        if self._ring_t < 1.0:
            self._ring_t = min(1.0, self._ring_t + dt * 2.45)
            dirty = True

        if FluentGlowButton.fx_enabled and (self.active or self._hover_t > 0.01 or self._dragging):
            self._breath_phase = (self._breath_phase + dt * 3.1) % (2.0 * math.pi)
            spd = 1.05 if (self._dragging or self._hover_t > 0.2) else 0.56
            self._pulse_pos += dt * spd
            if self._pulse_pos > 1.55:
                self._pulse_pos = -0.35
            spark_mult = 1.7 if (self._dragging or self._hover_t > 0.2) else 0.95
            for sp in self._sparks:
                sp["u"] += dt * sp["spd"] * spark_mult
                if sp["u"] > 1.02:
                    sp["u"] = -0.05
                    sp["y_off"] = random.uniform(-1.9, 1.9)
            dirty = True

        if dirty:
            self.update()
        else:
            CLOCK.unsubscribe(self._on_tick)

    def setValue(self, val: int, animate: bool = True):
        val = max(0, min(1000, int(val)))
        self._value = val
        if not animate or self._dragging:
            self._visual_val = float(val)
            self.update()
        else:
            self._sync_clock()

    def _pos_to_val(self, x: float) -> int:
        return int(round(max(0.0, min(1.0, (x - 12.0) / max(1.0, self.width() - 24.0))) * 1000.0))

    def enterEvent(self, e):
        self._hover_target = 1.0
        self._sync_clock()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover_target = 0.0
        self._sync_clock()
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._drag_target = 1.0
            if FluentGlowButton.fx_enabled:
                self._ring_t = 0.0
            self.interacted.emit()
            nv = self._pos_to_val(e.position().x())
            self._value = nv
            self.valueChanged.emit(nv)
            self._sync_clock()

    def mouseMoveEvent(self, e):
        if self._dragging and (e.buttons() & Qt.MouseButton.LeftButton):
            nv = self._pos_to_val(e.position().x())
            if nv != self._value:
                delta = nv - self._value
                self._vel_dir = 1.0 if delta > 0 else -1.0
                self._vel_glow = min(1.0, max(self._vel_glow, abs(delta) / 38.0))
                self._value = nv
                self._visual_val = float(nv)
                self.valueChanged.emit(nv)
                self._sync_clock()
                self.update()

    def mouseReleaseEvent(self, e):
        if self._dragging:
            self._dragging = False
            self._drag_target = 0.0
            self._sync_clock()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pad, w, cy = 12.0, self.width(), self.height() / 2.0
        usable = max(1.0, w - pad * 2.0)
        kx = pad + max(0.0, min(1.0, self._visual_val / 1000.0)) * usable
        col = self.color
        col_hi = col.lighter(132) if not self.is_light else col.lighter(120)
        col_lo = col.darker(135)
        boost = max(self._hover_t, self._drag_t)
        act = self._active_t
        breath = 0.5 + 0.5 * math.sin(self._breath_phase)

        # 1. Базовая дорожка трека
        th = 6.6 + 1.4 * act + 2.0 * boost
        p.setBrush(QBrush(self.track_bg))
        p.setPen(QPen(QColor(0, 0, 0, 24) if self.is_light else QColor(255, 255, 255, 18), 0.8))
        p.drawRoundedRect(QRectF(pad, cy - th / 2.0, usable, th), th / 2.0, th / 2.0)

        # 2. Реактивные точки-ориентиры DPI
        p.setPen(Qt.PenStyle.NoPen)
        base_dot = QColor(110, 110, 120, 95) if self.is_light else QColor(148, 163, 184, 72)
        for td in TICK_DPIS:
            tx = pad + (dpi_to_slider(td) / 1000.0) * usable
            prox = max(0.0, 1.0 - abs(tx - kx) / 56.0)
            p.setBrush(QBrush(lerp_color(base_dot, col, prox)))
            tr = 1.3 + 1.15 * prox
            p.drawEllipse(QPointF(tx, cy), tr, tr)

        # 3. Заполненная полоса с живым энергетическим потоком и микро-искрами
        fw = max(0.0, kx - pad)
        if fw > 2.0:
            fr = QRectF(pad, cy - th / 2.0, fw, th)
            clip = QPainterPath()
            clip.addRoundedRect(fr, th / 2.0, th / 2.0)

            # Мягкое неоновое свечение вокруг активной полосы
            glow_str = max(act, boost)
            if glow_str > 0.04:
                g_alpha = int(((24 if self.is_light else 38) + 14 * breath) * glow_str + 28 * boost)
                p.setBrush(QBrush(QColor(col.red(), col.green(), col.blue(), min(115, g_alpha))))
                p.drawRoundedRect(fr.adjusted(0, -2.5, 0, 2.5), (th + 5.0) / 2.0, (th + 5.0) / 2.0)

            # Глубокий переливающийся градиент заливки
            g = QLinearGradient(fr.left(), cy, fr.right(), cy)
            c_start = lerp_color(col_lo, col, 0.35 + 0.25 * breath)
            c_end = lerp_color(col, col_hi, 0.35 * act + 0.35 * boost)
            g.setColorAt(0.0, c_start)
            g.setColorAt(0.75, col)
            g.setColorAt(1.0, c_end)
            p.setBrush(QBrush(g))
            p.drawPath(clip)

            # Бегущий световой импульс + поток микро-частиц внутри полосы
            if FluentGlowButton.fx_enabled and glow_str > 0.04:
                p.save()
                p.setClipPath(clip)

                # Плавный световой луч-комета
                if -0.28 < self._pulse_pos < 1.28:
                    px = fr.left() + self._pulse_pos * fw
                    beam_w = 42.0 + 18.0 * boost
                    beam = QLinearGradient(px - beam_w, cy, px + beam_w * 0.6, cy)
                    a = int((110 * act + 70 * boost) * 0.95)
                    beam.setColorAt(0.0, QColor(255, 255, 255, 0))
                    beam.setColorAt(0.6, QColor(255, 255, 255, min(200, a)))
                    beam.setColorAt(1.0, QColor(255, 255, 255, 0))
                    p.fillRect(fr, QBrush(beam))

                # Живые микро-искры, плывущие к бегунку
                if fw > 24.0:
                    for sp in self._sparks:
                        if 0.0 < sp["u"] < 0.98:
                            sx = fr.left() + sp["u"] * fw
                            sy = cy + sp["y_off"] * (0.7 + 0.4 * boost)
                            fade = math.sin(sp["u"] * math.pi)
                            sa = int((160 * act + 90 * boost) * fade)
                            if sa > 8:
                                p.setBrush(QBrush(QColor(255, 255, 255, min(230, sa))))
                                p.drawEllipse(QPointF(sx, sy), sp["r"], sp["r"])

                # Верхний стеклянный блик вдоль полосы
                gloss = QLinearGradient(fr.left(), fr.top(), fr.left(), fr.bottom())
                gloss.setColorAt(0.0, QColor(255, 255, 255, int(68 * glow_str)))
                gloss.setColorAt(0.45, QColor(255, 255, 255, 0))
                p.fillRect(fr, QBrush(gloss))
                p.restore()

        # 4. Светящийся скоростной шлейф за бегунком при перелёте
        if FluentGlowButton.fx_enabled and self._vel_glow > 0.04:
            tail_len = 36.0 * self._vel_glow
            tx0 = kx
            tx1 = max(pad, min(w - pad, kx - self._vel_dir * tail_len))
            tgrad = QLinearGradient(tx0, cy, tx1, cy)
            tgrad.setColorAt(0.0, QColor(col.red(), col.green(), col.blue(), int(130 * self._vel_glow)))
            tgrad.setColorAt(1.0, QColor(col.red(), col.green(), col.blue(), 0))
            p.setPen(QPen(QBrush(tgrad), th + 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(tx0, cy), QPointF(tx1, cy))

        # 5. Расходящееся световое кольцо при клике или активации уровня
        if FluentGlowButton.fx_enabled and self._ring_t < 1.0:
            ease = 1.0 - (1.0 - self._ring_t) ** 3
            ring_r = 6.5 + 11.5 * ease
            ring_a = int(190 * (1.0 - ease))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(col.red(), col.green(), col.blue(), ring_a), 2.0 - 1.1 * ease))
            p.drawEllipse(QPointF(kx, cy), ring_r, ring_r)

        # 6. Дышащий ореол вокруг бегунка
        ar = (9.5 + 2.8 * act + 2.0 * breath * act) + 4.8 * boost
        au = QRadialGradient(QPointF(kx, cy), max(1.0, ar))
        au_a = int((45 + 65 * act + 20 * breath * act) + 55 * boost)
        au.setColorAt(0.0, QColor(col.red(), col.green(), col.blue(), min(200, au_a)))
        au.setColorAt(1.0, QColor(col.red(), col.green(), col.blue(), 0))
        p.setBrush(QBrush(au))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(kx, cy), ar, ar)

        # 7. Кинетический бегунок с цветным ядром при наведении/перетаскивании
        r = 6.2 + 0.7 * act + 1.5 * boost
        knob_fill = QColor("#FFFFFF") if (self.active or boost > 0.15 or self.is_light) else QColor("#CBD5E1")
        p.setBrush(QBrush(knob_fill))
        p.setPen(QPen(col, 2.2))
        p.drawEllipse(QPointF(kx, cy), r, r)

        core_str = max(act * 0.65, boost)
        if core_str > 0.08:
            cr = 2.1 + 1.1 * self._drag_t
            p.setBrush(QBrush(QColor(col.red(), col.green(), col.blue(), int(235 * core_str))))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(kx, cy), cr, cr)

        p.end()


class SidebarLogo(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(64, 54)
        self.accent = QColor("#10D98B")

    def set_accent(self, hx: str):
        self.accent = QColor(hx)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        ac = self.accent
        p.setBrush(QBrush(QColor(ac.red(), ac.green(), ac.blue(), 28)))
        p.setPen(QPen(QColor(ac.red(), ac.green(), ac.blue(), 130), 1.2))
        p.drawRoundedRect(QRectF(cx - 17, cy - 17, 34, 34), 10, 10)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(ac, 1.9))
        p.drawRoundedRect(QRectF(cx - 6.5, cy - 10, 13, 20), 6.5, 6.5)
        p.setBrush(QBrush(ac))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(cx - 1.4, cy - 6, 2.8, 5.5), 1.4, 1.4)
        p.end()


class BatteryBadge(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(92, 30)
        self.connected, self.level, self.charging, self.is_light = False, None, False, False

    def set_state(self, conn: bool, lvl: int | None, chg: bool, is_light: bool = False):
        if (self.connected, self.level, self.charging, self.is_light) != (conn, lvl, chg, is_light):
            self.connected, self.level, self.charging, self.is_light = conn, lvl, chg, is_light
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.connected:
            if self.is_light:
                bg, bd, tc = QColor("#FFFFFF"), QColor("#C40000"), QColor("#B00000")
            else:
                bg, bd, tc = QColor(42, 18, 22, 210), QColor(135, 50, 58, 175), QColor("#F87171")
            lbl = "OFFLINE"
        else:
            lv = self.level or 0
            if self.charging or lv > 45:
                if self.is_light:
                    bg, bd, tc = QColor(16, 185, 129, 26), QColor(5, 150, 105, 115), QColor("#047857")
                else:
                    bg, bd, tc = QColor(14, 38, 26, 210), QColor(16, 217, 139, 125), QColor("#10D98B")
            elif lv > 20:
                if self.is_light:
                    bg, bd, tc = QColor(245, 158, 11, 28), QColor(217, 119, 6, 125), QColor("#B45309")
                else:
                    bg, bd, tc = QColor(44, 34, 14, 210), QColor(250, 204, 21, 135), QColor("#FACC15")
            else:
                if self.is_light:
                    bg, bd, tc = QColor("#FFFFFF"), QColor("#C40000"), QColor("#B00000")
                else:
                    bg, bd, tc = QColor(46, 18, 22, 210), QColor(248, 113, 113, 145), QColor("#F87171")
            lbl = f"{self.level}%" if self.level is not None else "--%"

        p.setBrush(QBrush(bg))
        p.setPen(QPen(bd, 1.0))
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 9.0, 9.0)

        if self.connected and self.level is not None:
            bx, by, bw, bh = 10.0, 9.5, 21.0, 11.0
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(tc, 1.3))
            p.drawRoundedRect(QRectF(bx, by, bw, bh), 2.5, 2.5)
            p.setBrush(QBrush(tc))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(bx + bw + 1.2, by + 3.0, 2.2, 5.0), 1.0, 1.0)
            p.drawRoundedRect(QRectF(bx + 2.0, by + 2.0, max(2.0, (bw - 4.0) * (self.level / 100.0)), bh - 4.0), 1.2, 1.2)
            tx = 44 if self.charging else 37
            if self.charging:
                bp = QPainterPath()
                for i, (x, y) in enumerate([(41, 8.5), (37, 15.5), (40, 15.5), (38.5, 21.5), (43.5, 14), (40.5, 14)]):
                    bp.moveTo(x, y) if i == 0 else bp.lineTo(x, y)
                bp.closeSubpath()
                p.setBrush(QBrush(QColor("#D97706" if self.is_light else "#FACC15")))
                p.drawPath(bp)
            p.setPen(tc)
            p.setFont(get_font(9, QFont.Weight.Bold))
            p.drawText(QRectF(tx, 0, self.width() - tx - 5, self.height()), Qt.AlignmentFlag.AlignCenter, f"{self.level}%")
        else:
            p.setPen(tc)
            p.setFont(get_font(8, QFont.Weight.Bold))
            p.drawText(QRectF(0, 0, self.width(), self.height()), Qt.AlignmentFlag.AlignCenter, lbl)
        p.end()


class TopIconBtn(FluentGlowButton):
    def __init__(self, kind: str, tooltip: str, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.tokens = get_theme_tokens("m3", "#10D98B", "auto")
        self.setFixedSize(32, 32)
        self.setToolTip(tooltip)

    def set_theme(self, tokens: dict):
        self.tokens = tokens
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        self._apply_motion(p, cx, cy)
        ac = QColor("#C40000") if self.kind == "close" else QColor(self.tokens["accent"])
        rect = QRectF(2, 2, self.width() - 4, self.height() - 4)
        p.setBrush(QBrush(QColor(self.tokens["tile"])))
        p.setPen(QPen(QColor(self.tokens["border"]), 1.0))
        p.drawRoundedRect(rect, 8.0, 8.0)
        self._paint_reveal(p, rect, 8.0, ac, is_light=self.tokens["is_light"])

        fg = lerp_color(QColor(self.tokens["subtext"]), QColor(self.tokens["text_hover"]), self._hover_t)
        p.setPen(QPen(fg, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        if self.kind == "min":
            p.drawLine(int(cx - 5), int(cy), int(cx + 5), int(cy))
        elif self.kind == "close":
            p.drawLine(int(cx - 4.5), int(cy - 4.5), int(cx + 4.5), int(cy + 4.5))
            p.drawLine(int(cx + 4.5), int(cy - 4.5), int(cx - 4.5), int(cy + 4.5))
        elif self.kind == "refresh":
            p.drawArc(QRectF(cx - 6, cy - 6, 12, 12), 40 * 16, 290 * 16)
            p.drawLine(QPointF(cx + 4.5, cy - 5.5), QPointF(cx + 6.5, cy - 2.0))
            p.drawLine(QPointF(cx + 4.5, cy - 5.5), QPointF(cx + 1.5, cy - 4.5))
        p.end()


class TileButton(FluentGlowButton):
    def __init__(self, title: str, sub: str = "", height: int = 50, parent=None):
        super().__init__(parent)
        self.title_text, self.sub_text, self.active, self.solid = title, sub, False, False
        self.tokens, self.custom_accent = get_theme_tokens("m3", "#10D98B", "auto"), None
        self.setFixedHeight(height)

    def set_data(self, title: str, sub: str, active: bool, tokens: dict, custom_accent: str | None = None, solid: bool = False, animate: bool = True):
        self.title_text, self.sub_text, self.active, self.tokens, self.custom_accent, self.solid = (
            title,
            sub,
            active,
            tokens,
            custom_accent,
            solid,
        )
        self.set_active_anim(active, animate=animate)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._apply_motion(p, self.width() / 2.0, self.height() / 2.0)

        rect = QRectF(3.0, 3.0, self.width() - 6.0, self.height() - 6.0)
        ac = QColor(self.custom_accent or self.tokens["accent"])
        rad = float(self.tokens["r_tile"])
        at = self._active_t
        ht = self._hover_t
        is_light = self.tokens["is_light"]

        if at > 0.02:
            p.setPen(Qt.PenStyle.NoPen)
            for exp, al in ((2.6, 16 if is_light else 20), (1.3, 28 if is_light else 34)):
                p.setBrush(QBrush(QColor(ac.red(), ac.green(), ac.blue(), int(al * at))))
                p.drawRoundedRect(rect.adjusted(-exp, -exp, exp, exp), rad + exp * 0.4, rad + exp * 0.4)

        base_bg = QColor(self.tokens["tile"])
        base_bd = lerp_color(QColor(self.tokens["border"]), ac, ht * 0.75)
        base_tc = lerp_color(QColor(self.tokens["text"]), QColor(self.tokens["text_hover"]), ht)
        base_sc = lerp_color(QColor(self.tokens["subtext"]), ac, ht * 0.85)

        if self.solid:
            act_bg, act_bd = ac, ac.lighter(115)
            act_tc, act_sc = QColor(self.tokens["on_accent"]), QColor(self.tokens["on_accent"])
            act_sc.setAlpha(215)
        else:
            act_bg = QColor("#FFFFFF") if is_light else QColor(ac.red(), ac.green(), ac.blue(), 42)
            act_bd = ac
            act_tc = ac if is_light else QColor(self.tokens["text_hover"])
            act_sc = ac if is_light else ac.lighter(115)

        p.setBrush(QBrush(lerp_color(base_bg, act_bg, at)))
        p.setPen(QPen(lerp_color(base_bd, act_bd, at), 1.0 + 0.5 * at))
        p.drawRoundedRect(rect, rad, rad)
        self._paint_reveal(p, rect, rad, ac, at if self.solid else 0.0, is_light=is_light)

        tc = lerp_color(base_tc, act_tc, at)
        sc = lerp_color(base_sc, act_sc, at)
        if self.sub_text:
            p.setPen(tc)
            p.setFont(get_font(10 if self.title_text.isdigit() else 9, QFont.Weight.Bold))
            p.drawText(QRectF(rect.left() + 4, rect.top() + 5, rect.width() - 8, 20), Qt.AlignmentFlag.AlignCenter, self.title_text)
            p.setPen(sc)
            p.setFont(get_font(8, QFont.Weight.Medium))
            p.drawText(QRectF(rect.left() + 4, rect.top() + 24, rect.width() - 8, 16), Qt.AlignmentFlag.AlignCenter, self.sub_text)
        else:
            p.setPen(tc)
            p.setFont(get_font(9, QFont.Weight.Bold))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.title_text)
        p.end()


class ActionGlowButton(FluentGlowButton):
    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self._lbl = text
        self.tokens = get_theme_tokens("m3", "#10D98B", "auto")
        self.setFixedHeight(34)
        self.setMinimumWidth(148)

    def setText(self, text: str):
        self._lbl = text
        self.update()

    def set_theme(self, tokens: dict):
        self.tokens = tokens
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._apply_motion(p, self.width() / 2.0, self.height() / 2.0)
        r = QRectF(2.5, 2.5, self.width() - 5.0, self.height() - 5.0)
        ac = QColor(self.tokens["accent"])
        p.setBrush(QBrush(QColor(self.tokens["tile"])))
        p.setPen(QPen(lerp_color(QColor(self.tokens["border"]), ac, self._hover_t), 1.0))
        p.drawRoundedRect(r, 9.0, 9.0)
        self._paint_reveal(p, r, 9.0, ac, is_light=self.tokens["is_light"])
        p.setPen(lerp_color(QColor(self.tokens["text"]), QColor(self.tokens["text_hover"]), self._hover_t))
        p.setFont(get_font(9, QFont.Weight.DemiBold))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, self._lbl)
        p.end()


class ColorSwatchBtn(FluentGlowButton):
    def __init__(self, aid: str, name: str, hx: str, parent=None):
        super().__init__(parent)
        self.aid, self.name, self.col, self.selected = aid, name, QColor(hx), False
        self.tokens = get_theme_tokens("m3", "#10D98B", "auto")
        self.setFixedHeight(54)

    def set_state(self, sel: bool, tokens: dict):
        self.selected = sel
        self.tokens = tokens
        self.set_active_anim(sel, animate=True)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        self._apply_motion(p, cx, cy)
        r = QRectF(3, 3, self.width() - 6, self.height() - 6)
        at = self._active_t
        is_light = self.tokens["is_light"]
        if is_light:
            bg = lerp_color(QColor(self.tokens["tile"]), QColor("#FFFFFF"), at)
            bd_off = QColor(self.tokens["border"])
        else:
            bg = QColor(255, 255, 255, int(10 + 14 * at))
            bd_off = QColor(255, 255, 255, 28)

        p.setBrush(QBrush(bg))
        p.setPen(QPen(lerp_color(bd_off, self.col, at), 1.0 + 0.6 * at))
        p.drawRoundedRect(r, 11, 11)
        self._paint_reveal(p, r, 11.0, self.col, is_light=is_light)

        p.setBrush(QBrush(self.col))
        p.setPen(QPen(QColor(self.tokens["text_hover"]), 1.5) if self.selected else Qt.PenStyle.NoPen)
        p.drawEllipse(QPointF(cx, r.top() + 17), 9.0 + 0.8 * at, 9.0 + 0.8 * at)
        p.setPen(lerp_color(QColor(self.tokens["subtext"]), QColor(self.tokens["text_hover"]), max(at, self._hover_t)))
        p.setFont(get_font(8, QFont.Weight.Bold if self.selected else QFont.Weight.Medium))
        p.drawText(QRectF(r.left(), r.bottom() - 16, r.width(), 14), Qt.AlignmentFlag.AlignCenter, self.name)
        p.end()


class StageBadgeButton(FluentGlowButton):
    def __init__(self, num: int, hx: str, parent=None):
        super().__init__(parent)
        self.num, self.col, self.active = num, QColor(hx), False
        self.tokens = get_theme_tokens("m3", "#10D98B", "auto")
        self.setFixedSize(28, 28)

    def set_state(self, act: bool, hx: str, tokens: dict):
        self.active, self.col, self.tokens = act, QColor(hx), tokens
        self.set_active_anim(act, animate=True)
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._apply_motion(p, 14.0, 14.0)
        r = QRectF(3, 3, 22, 22)
        at = self._active_t
        is_light = self.tokens["is_light"]
        bg = lerp_color(QColor(self.col.red(), self.col.green(), self.col.blue(), 20 if is_light else 24), self.col, at)
        fg_idle = lerp_color(QColor(self.tokens["text"]), QColor(self.tokens["text_hover"]), self._hover_t)
        fg_act = QColor("#FFFFFF") if is_light else QColor("#050806")
        fg = lerp_color(fg_idle, fg_act, at)
        p.setBrush(QBrush(bg))
        p.setPen(QPen(self.col, 1.5))
        p.drawEllipse(r)
        self._paint_reveal(p, r, 11.0, self.col, at, is_light=is_light)
        p.setPen(fg)
        p.setFont(get_font(8, QFont.Weight.Bold))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, str(self.num))
        p.end()


class StageRowFrame(QFrame):
    def __init__(self, idx: int, on_select, parent=None):
        super().__init__(parent)
        self.idx, self.on_select = idx, on_select
        self.setObjectName("StageRow")
        self.setFixedHeight(38)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.on_select(self.idx)
        super().mousePressEvent(e)


class SettingsToggleRow(QWidget):
    toggled = Signal(bool)

    def __init__(self, title: str, subtitle: str, checked: bool, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 4)
        lay.setSpacing(12)
        tc = QVBoxLayout()
        tc.setSpacing(1)
        self.lbl_title = QLabel(title)
        self.lbl_title.setObjectName("RowTitle")
        self.lbl_sub = QLabel(subtitle)
        self.lbl_sub.setObjectName("HintText")
        tc.addWidget(self.lbl_title)
        tc.addWidget(self.lbl_sub)
        self.toggle = ExitLagToggle(checked)
        self.toggle.toggled.connect(self.toggled.emit)
        lay.addLayout(tc)
        lay.addStretch()
        lay.addWidget(self.toggle)

