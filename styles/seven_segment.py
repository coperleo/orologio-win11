"""Modern Minimalist 7-Segment vector clock renderer.

Features:
- Precision geometric chamfered vector polygons with anti-aliased QPainter rendering.
- Barely perceptible inactive ghost segments and crisp active segments with subtle glow.
- Three curated sober palettes: Bianco Ghiaccio, Ambra Tenue, Verde Smeraldo.
- Zero idle CPU usage (repaints only when displayed time changes).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QTransform

from .base import ClockStyleRenderer

# Segment bitmask layout:
#   -- A --
#  |       |
#  F       B
#  |       |
#   -- G --
#  |       |
#  E       C
#  |       |
#   -- D --
DIGIT_SEGMENTS: dict[str, tuple[str, ...]] = {
    "0": ("A", "B", "C", "D", "E", "F"),
    "1": ("B", "C"),
    "2": ("A", "B", "G", "E", "D"),
    "3": ("A", "B", "G", "C", "D"),
    "4": ("F", "G", "B", "C"),
    "5": ("A", "F", "G", "C", "D"),
    "6": ("A", "F", "G", "E", "C", "D"),
    "7": ("A", "B", "C"),
    "8": ("A", "B", "C", "D", "E", "F", "G"),
    "9": ("A", "B", "C", "D", "F", "G"),
}

ALL_SEGMENTS = ("A", "B", "C", "D", "E", "F", "G")

SEVEN_SEG_PALETTES: dict[str, dict[str, Any]] = {
    "ice_white": {
        "label": "Bianco Ghiaccio",
        "active": QColor(236, 244, 255),
        "glow_inner": QColor(140, 195, 255, 42),
        "glow_outer": QColor(90, 165, 255, 18),
        "inactive": QColor(255, 255, 255, 13),
    },
    "warm_amber": {
        "label": "Ambra Tenue",
        "active": QColor(248, 192, 108),
        "glow_inner": QColor(235, 152, 54, 44),
        "glow_outer": QColor(204, 118, 28, 18),
        "inactive": QColor(255, 210, 150, 13),
    },
    "emerald": {
        "label": "Verde Smeraldo",
        "active": QColor(96, 232, 174),
        "glow_inner": QColor(42, 204, 138, 42),
        "glow_outer": QColor(20, 160, 104, 18),
        "inactive": QColor(160, 255, 215, 13),
    },
}


class SevenSegmentRenderer(ClockStyleRenderer):
    """Precision vector 7-segment clock with subtle instrument aesthetics."""

    name = "seven_segment"
    display_name = "7-Segmenti (Minimal)"

    def __init__(self) -> None:
        self._last_time_key: str = ""

    def backdrop_colors(self) -> tuple[QColor, QColor, QColor]:
        return (
            QColor(17, 19, 24),
            QColor(12, 13, 17),
            QColor(255, 255, 255, 235),
        )

    def preferred_size(self, scale: float, show_seconds: bool) -> QSize:
        pad_x = 22.0 * scale
        pad_y = 18.0 * scale
        digit_w = 34.0 * scale
        digit_h = 60.0 * scale
        pair_gap = 10.0 * scale
        sep_w = 18.0 * scale

        groups = 3 if show_seconds else 2
        total_w = (
            pad_x * 2.0
            + groups * (digit_w * 2.0 + pair_gap)
            + (groups - 1) * sep_w
        )
        total_h = pad_y * 2.0 + digit_h
        return QSize(int(round(total_w)), int(round(total_h)))

    def reset_state(self, now: datetime) -> None:
        self._last_time_key = f"{now.hour:02d}{now.minute:02d}{now.second:02d}"

    def update(self, now: datetime, dt: float, show_seconds: bool) -> bool:
        key = (
            f"{now.hour:02d}{now.minute:02d}{now.second:02d}"
            if show_seconds
            else f"{now.hour:02d}{now.minute:02d}"
        )
        if key != self._last_time_key:
            self._last_time_key = key
            return True
        return False

    def needs_animation_timer(self) -> bool:
        return False

    def paint(
        self,
        painter: QPainter,
        rect: QRectF,
        now: datetime,
        scale: float,
        show_seconds: bool,
        options: dict[str, Any],
    ) -> None:
        palette_key = options.get("seven_seg_color", "ice_white")
        palette = SEVEN_SEG_PALETTES.get(palette_key, SEVEN_SEG_PALETTES["ice_white"])

        digit_w = 34.0 * scale
        digit_h = 60.0 * scale
        pair_gap = 10.0 * scale
        sep_w = 18.0 * scale
        groups = 3 if show_seconds else 2

        content_w = groups * (digit_w * 2.0 + pair_gap) + (groups - 1) * sep_w
        start_x = rect.center().x() - content_w / 2.0
        top_y = rect.center().y() - digit_h / 2.0

        digits = f"{now.hour:02d}{now.minute:02d}{now.second:02d}"

        cursor_x = start_x
        for g in range(groups):
            self._draw_digit(
                painter,
                QRectF(cursor_x, top_y, digit_w, digit_h),
                digits[g * 2],
                scale,
                palette,
            )
            cursor_x += digit_w + pair_gap

            self._draw_digit(
                painter,
                QRectF(cursor_x, top_y, digit_w, digit_h),
                digits[g * 2 + 1],
                scale,
                palette,
            )
            cursor_x += digit_w

            if g < groups - 1:
                self._draw_colon(
                    painter,
                    QRectF(cursor_x, top_y, sep_w, digit_h),
                    scale,
                    palette,
                )
                cursor_x += sep_w

    def _build_segment_polygons(
        self, w: float, h: float, t: float, gap: float
    ) -> dict[str, QPolygonF]:
        """Build clean chamfered hexagonal polygons for segments A..G in local (0..w, 0..h)."""
        half_t = t / 2.0
        mid_y = h / 2.0

        def h_seg(x0: float, x1: float, yc: float) -> QPolygonF:
            return QPolygonF(
                [
                    QPointF(x0, yc),
                    QPointF(x0 + half_t, yc - half_t),
                    QPointF(x1 - half_t, yc - half_t),
                    QPointF(x1, yc),
                    QPointF(x1 - half_t, yc + half_t),
                    QPointF(x0 + half_t, yc + half_t),
                ]
            )

        def v_seg(xc: float, y0: float, y1: float) -> QPolygonF:
            return QPolygonF(
                [
                    QPointF(xc, y0),
                    QPointF(xc + half_t, y0 + half_t),
                    QPointF(xc + half_t, y1 - half_t),
                    QPointF(xc, y1),
                    QPointF(xc - half_t, y1 - half_t),
                    QPointF(xc - half_t, y0 + half_t),
                ]
            )

        return {
            "A": h_seg(half_t + gap, w - half_t - gap, half_t),
            "G": h_seg(half_t + gap, w - half_t - gap, mid_y),
            "D": h_seg(half_t + gap, w - half_t - gap, h - half_t),
            "F": v_seg(half_t, half_t + gap, mid_y - gap),
            "B": v_seg(w - half_t, half_t + gap, mid_y - gap),
            "E": v_seg(half_t, mid_y + gap, h - half_t - gap),
            "C": v_seg(w - half_t, mid_y + gap, h - half_t - gap),
        }

    def _draw_digit(
        self,
        painter: QPainter,
        box: QRectF,
        char: str,
        scale: float,
        palette: dict[str, Any],
    ) -> None:
        thickness = max(3.2, 5.2 * scale)
        gap = max(1.1, 1.65 * scale)
        polys = self._build_segment_polygons(box.width(), box.height(), thickness, gap)
        active_set = set(DIGIT_SEGMENTS.get(char, ()))

        painter.save()
        # Subtle 4.5-degree sleek italic slant centered on the digit box
        cx = box.center().x()
        cy = box.center().y()
        transform = QTransform()
        transform.translate(cx, cy)
        transform.shear(-0.075, 0.0)
        transform.translate(-box.width() / 2.0, -box.height() / 2.0)
        painter.setTransform(transform, combine=True)

        # 1. Inactive ghost segments
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(palette["inactive"])
        for seg_id in ALL_SEGMENTS:
            if seg_id not in active_set:
                painter.drawPolygon(polys[seg_id])

        # 2. Restrained multi-pass soft outer glow for active segments
        outer_pen = QPen(palette["glow_outer"], 4.8 * scale)
        outer_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        inner_pen = QPen(palette["glow_inner"], 2.1 * scale)
        inner_pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(outer_pen)
        for seg_id in active_set:
            painter.drawPolygon(polys[seg_id])

        painter.setPen(inner_pen)
        for seg_id in active_set:
            painter.drawPolygon(polys[seg_id])

        # 3. Crisp solid active segments
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(palette["active"])
        for seg_id in active_set:
            painter.drawPolygon(polys[seg_id])

        painter.restore()

    def _draw_colon(
        self,
        painter: QPainter,
        box: QRectF,
        scale: float,
        palette: dict[str, Any],
    ) -> None:
        dot = max(3.2, 4.6 * scale)
        cx = box.center().x()
        cy = box.center().y()
        dy = 11.5 * scale

        painter.save()
        transform = QTransform()
        transform.translate(cx, cy)
        transform.shear(-0.075, 0.0)
        painter.setTransform(transform, combine=True)

        rects = [
            QRectF(-dot / 2.0, -dy - dot / 2.0, dot, dot),
            QRectF(-dot / 2.0, dy - dot / 2.0, dot, dot),
        ]

        # Subtle glow
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(palette["glow_outer"], 3.6 * scale, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        for r in rects:
            painter.drawRoundedRect(r, 1.0, 1.0)

        painter.setPen(Qt.PenStyle.NoPen)
        active = QColor(palette["active"])
        active.setAlpha(210)
        painter.setBrush(active)
        for r in rects:
            painter.drawRoundedRect(r, 1.1, 1.1)

        painter.restore()
