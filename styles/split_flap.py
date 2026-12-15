"""Modern Split-Flap Display clock renderer (station/airport aesthetic).

Lightweight HiDPI implementation:
- Pre-renders crisp device-pixel-ratio QPixmap halves per digit ('0'-'9') so static
  and flipping cards require zero per-frame font shaping, clipping, or gradient rebuilds.
- Mechanical 3D-projected flip animation (210 ms) at ~30 FPS only while a digit changes.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QTransform,
)

from .base import ClockStyleRenderer

FLIP_DURATION_SEC = 0.21


def _choose_flap_font_family() -> str:
    available = set(QFontDatabase.families())
    for candidate in (
        "Bahnschrift SemiCondensed",
        "Bahnschrift",
        "Segoe UI Variable Display",
        "Segoe UI",
        "Arial",
    ):
        if candidate in available:
            return candidate
    return "Segoe UI"


@dataclass
class _FlapSlot:
    prev_char: str = "0"
    curr_char: str = "0"
    progress: float = 1.0  # 1.0 = idle / settled

    def set_char(self, new_char: str, animate: bool = True) -> bool:
        if new_char == self.curr_char:
            return False
        if not animate:
            self.prev_char = new_char
            self.curr_char = new_char
            self.progress = 1.0
            return True
        self.prev_char = self.curr_char
        self.curr_char = new_char
        self.progress = 0.0
        return True

    def advance(self, dt: float) -> bool:
        if self.progress >= 1.0:
            return False
        self.progress = min(1.0, self.progress + max(0.0, dt) / FLIP_DURATION_SEC)
        if self.progress >= 1.0:
            self.prev_char = self.curr_char
        return True


def _ease_in_out_cubic(t: float) -> float:
    if t < 0.5:
        return 4.0 * t * t * t
    return 1.0 - pow(-2.0 * t + 2.0, 3) / 2.0


class SplitFlapRenderer(ClockStyleRenderer):
    """Lightweight HiDPI Split-Flap clock with cached half-card pixmaps."""

    name = "split_flap"
    display_name = "Split-Flap (Stazione)"

    def __init__(self) -> None:
        self._slots = [_FlapSlot() for _ in range(6)]
        self._initialized = False
        self._font_family: str | None = None

        # Lightweight HiDPI cache keyed by (scale, dpr)
        self._cache_key: tuple[float, float] | None = None
        self._half_cache: dict[tuple[str, bool], QPixmap] = {}
        self._frame_overlay: QPixmap | None = None

    def _get_font_family(self) -> str:
        if self._font_family is None:
            self._font_family = _choose_flap_font_family()
        return self._font_family

    def backdrop_colors(self) -> tuple[QColor, QColor, QColor]:
        return (
            QColor(18, 19, 23),
            QColor(11, 12, 15),
            QColor(255, 255, 255, 235),
        )

    def preferred_size(self, scale: float, show_seconds: bool) -> QSize:
        pad_x = 18.0 * scale
        pad_y = 16.0 * scale
        card_w = 44.0 * scale
        card_h = 66.0 * scale
        pair_gap = 4.5 * scale
        sep_w = 16.0 * scale

        groups = 3 if show_seconds else 2
        total_w = (
            pad_x * 2.0
            + groups * (card_w * 2.0 + pair_gap)
            + (groups - 1) * sep_w
        )
        total_h = pad_y * 2.0 + card_h
        return QSize(int(round(total_w)), int(round(total_h)))

    def reset_state(self, now: datetime) -> None:
        digits = f"{now.hour:02d}{now.minute:02d}{now.second:02d}"
        for slot, ch in zip(self._slots, digits):
            slot.set_char(ch, animate=False)
        self._initialized = True

    def update(self, now: datetime, dt: float, show_seconds: bool) -> bool:
        digits = f"{now.hour:02d}{now.minute:02d}{now.second:02d}"
        changed = False
        if not self._initialized:
            self.reset_state(now)
            return True

        active_count = 6 if show_seconds else 4
        for idx, ch in enumerate(digits):
            animate = idx < active_count
            if self._slots[idx].set_char(ch, animate=animate):
                if idx < active_count:
                    changed = True

        for idx in range(active_count):
            if self._slots[idx].advance(dt):
                changed = True

        return changed

    def needs_animation_timer(self) -> bool:
        return any(slot.progress < 1.0 for slot in self._slots)

    def _ensure_cache(self, scale: float, dpr: float) -> None:
        key = (round(scale, 3), round(dpr, 2))
        if self._cache_key == key:
            return
        self._cache_key = key
        self._half_cache.clear()

        card_w = 44.0 * scale
        card_h = 66.0 * scale
        radius = 6.5 * scale
        half_h = card_h / 2.0

        pw = max(1, int(math.ceil(card_w * dpr)))
        ph_half = max(1, int(math.ceil(half_h * dpr)))
        ph_full = max(1, int(math.ceil(card_h * dpr)))

        font = QFont(self._get_font_family())
        font.setPixelSize(max(14, int(round(52.0 * scale))))
        font.setWeight(QFont.Weight.Bold)
        font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        fm = QFontMetricsF(font)

        card_local = QRectF(0.0, 0.0, card_w, card_h)
        card_path = QPainterPath()
        card_path.addRoundedRect(card_local, radius, radius)

        top_grad = QLinearGradient(0.0, 0.0, 0.0, half_h)
        top_grad.setColorAt(0.0, QColor(36, 39, 46))
        top_grad.setColorAt(1.0, QColor(27, 30, 36))

        bot_grad = QLinearGradient(0.0, half_h, 0.0, card_h)
        bot_grad.setColorAt(0.0, QColor(24, 27, 33))
        bot_grad.setColorAt(1.0, QColor(19, 21, 26))

        for digit in "0123456789":
            tight = fm.tightBoundingRect(digit)
            tx = card_w / 2.0 - (tight.left() + tight.width() / 2.0)
            ty = card_h / 2.0 - (tight.top() + tight.height() / 2.0)

            for is_top in (True, False):
                pm = QPixmap(pw, ph_half)
                pm.setDevicePixelRatio(dpr)
                pm.fill(Qt.GlobalColor.transparent)

                p = QPainter(pm)
                p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
                if not is_top:
                    p.translate(0.0, -half_h)

                p.setClipPath(card_path)
                half_rect = QRectF(0.0, 0.0 if is_top else half_h, card_w, half_h)
                p.fillRect(half_rect, top_grad if is_top else bot_grad)
                p.setFont(font)
                p.setPen(QColor(242, 245, 250) if is_top else QColor(226, 230, 238))
                p.drawText(QPointF(tx, ty), digit)
                p.end()

                self._half_cache[(digit, is_top)] = pm

        # Pre-render static card rim + center split seam + metallic micro-hinges once
        overlay = QPixmap(pw, ph_full)
        overlay.setDevicePixelRatio(dpr)
        overlay.fill(Qt.GlobalColor.transparent)
        po = QPainter(overlay)
        po.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        po.setPen(QPen(QColor(255, 255, 255, 18), 1.0))
        po.setBrush(Qt.BrushStyle.NoBrush)
        po.drawPath(card_path)

        cy = half_h
        seam_h = max(1.4, 1.8 * scale)
        po.fillRect(QRectF(0.5, cy - seam_h / 2.0, card_w - 1.0, seam_h), QColor(7, 8, 10, 245))
        po.fillRect(QRectF(1.0, cy + seam_h / 2.0, card_w - 2.0, 0.8), QColor(255, 255, 255, 16))

        hinge_w = max(2.2, 2.8 * scale)
        hinge_h = max(5.0, 6.5 * scale)
        po.setPen(Qt.PenStyle.NoPen)
        po.setBrush(QColor(42, 46, 54, 230))
        po.drawRoundedRect(QRectF(0.8, cy - hinge_h / 2.0, hinge_w, hinge_h), 1.0, 1.0)
        po.drawRoundedRect(QRectF(card_w - hinge_w - 0.8, cy - hinge_h / 2.0, hinge_w, hinge_h), 1.0, 1.0)
        po.end()
        self._frame_overlay = overlay

    def paint(
        self,
        painter: QPainter,
        rect: QRectF,
        now: datetime,
        scale: float,
        show_seconds: bool,
        options: dict[str, Any],
    ) -> None:
        if not self._initialized:
            self.reset_state(now)

        dpr = float(painter.device().devicePixelRatioF()) if painter.device() else 1.0
        self._ensure_cache(scale, dpr)

        card_w = 44.0 * scale
        card_h = 66.0 * scale
        pair_gap = 4.5 * scale
        sep_w = 16.0 * scale
        groups = 3 if show_seconds else 2

        content_w = groups * (card_w * 2.0 + pair_gap) + (groups - 1) * sep_w
        start_x = rect.center().x() - content_w / 2.0
        top_y = rect.center().y() - card_h / 2.0

        cursor_x = start_x
        for g in range(groups):
            slot_a = self._slots[g * 2]
            slot_b = self._slots[g * 2 + 1]

            self._draw_flap_card(
                painter, QRectF(cursor_x, top_y, card_w, card_h), slot_a, scale
            )
            cursor_x += card_w + pair_gap

            self._draw_flap_card(
                painter, QRectF(cursor_x, top_y, card_w, card_h), slot_b, scale
            )
            cursor_x += card_w

            if g < groups - 1:
                self._draw_separator(
                    painter,
                    QRectF(cursor_x, top_y, sep_w, card_h),
                    scale,
                )
                cursor_x += sep_w

    def _draw_separator(self, painter: QPainter, rect: QRectF, scale: float) -> None:
        cx = rect.center().x()
        cy = rect.center().y()
        r = max(1.6, 2.3 * scale)
        offset = 10.5 * scale

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(216, 222, 232, 165))
        painter.drawEllipse(QPointF(cx, cy - offset), r, r)
        painter.drawEllipse(QPointF(cx, cy + offset), r, r)

    def _draw_flap_card(
        self,
        painter: QPainter,
        card: QRectF,
        slot: _FlapSlot,
        scale: float,
    ) -> None:
        x0 = card.left()
        y0 = card.top()
        half_h = card.height() / 2.0
        cy = y0 + half_h

        # Fast path: settled static card = 2 cached pixmap blits + 1 cached frame overlay
        if slot.progress >= 1.0:
            top_pm = self._half_cache.get((slot.curr_char, True))
            bot_pm = self._half_cache.get((slot.curr_char, False))
            if top_pm is not None:
                painter.drawPixmap(QPointF(x0, y0), top_pm)
            if bot_pm is not None:
                painter.drawPixmap(QPointF(x0, cy), bot_pm)
            if self._frame_overlay is not None:
                painter.drawPixmap(QPointF(x0, y0), self._frame_overlay)
            return

        eased = _ease_in_out_cubic(slot.progress)

        if eased < 0.5:
            t = eased * 2.0
            sy = max(0.02, math.cos(t * math.pi * 0.5))

            # Background halves
            painter.drawPixmap(QPointF(x0, y0), self._half_cache[(slot.curr_char, True)])
            painter.drawPixmap(QPointF(x0, cy), self._half_cache[(slot.prev_char, False)])

            # Folding upper flap
            painter.save()
            tr = QTransform()
            tr.translate(0.0, cy)
            tr.scale(1.0, sy)
            tr.translate(0.0, -cy)
            painter.setTransform(tr, combine=True)
            painter.drawPixmap(QPointF(x0, y0), self._half_cache[(slot.prev_char, True)])
            painter.fillRect(QRectF(x0, y0, card.width(), half_h), QColor(0, 0, 0, int(125 * t)))
            painter.restore()
        else:
            t = (eased - 0.5) * 2.0
            sy = max(0.02, math.sin(t * math.pi * 0.5))

            # Background halves
            painter.drawPixmap(QPointF(x0, y0), self._half_cache[(slot.curr_char, True)])
            painter.drawPixmap(QPointF(x0, cy), self._half_cache[(slot.prev_char, False)])
            painter.fillRect(
                QRectF(x0, cy, card.width(), half_h),
                QColor(0, 0, 0, int(80 * (1.0 - t))),
            )

            # Unfolding lower flap
            painter.save()
            tr = QTransform()
            tr.translate(0.0, cy)
            tr.scale(1.0, sy)
            tr.translate(0.0, -cy)
            painter.setTransform(tr, combine=True)
            painter.drawPixmap(QPointF(x0, cy), self._half_cache[(slot.curr_char, False)])
            painter.fillRect(
                QRectF(x0, cy, card.width(), half_h),
                QColor(0, 0, 0, int(90 * (1.0 - t))),
            )
            painter.restore()

        if self._frame_overlay is not None:
            painter.drawPixmap(QPointF(x0, y0), self._frame_overlay)
