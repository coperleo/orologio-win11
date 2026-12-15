"""Modern Sober Matrix clock renderer.

Lightweight HiDPI implementation:
- Pre-renders the foreground clock text + dark readability halo + emerald glow into a
  cached HiDPI QPixmap ONCE per second (eliminating ~100 text draws per animation frame).
- Runs calm, clearly visible digital rain at ~15 FPS with pre-allocated QFont/QColor tables.
- Pauses animation completely when hidden (0% CPU).
"""

from __future__ import annotations

import math
import random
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
    QPen,
    QPixmap,
)

from .base import ClockStyleRenderer

# Sober glyph set (half-width katakana + hex + digits, rendered with native OS fonts)
RAIN_GLYPHS = "0123456789ABCDEFｦｧｨｩｪｫｬｭｮｯｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄﾅﾆﾇﾈﾉ"

# Pre-allocated color palette for rain trail (avoids per-glyph QColor allocations)
_RAIN_HEAD_COLOR = QColor(185, 255, 218, 175)
_RAIN_SECOND_COLOR = QColor(82, 238, 156, 130)
_RAIN_TAIL_COLORS = tuple(
    QColor(34, 198, 114, max(24, int(110 * (1.0 - i / 8.0))))
    for i in range(9)
)
_LINE_COLOR = QColor(82, 245, 168, 22)


def _choose_mono_font() -> str:
    available = set(QFontDatabase.families())
    for candidate in ("Cascadia Mono", "Consolas", "Segoe UI Mono", "Courier New"):
        if candidate in available:
            return candidate
    return "Consolas"


def _choose_rain_font() -> str:
    available = set(QFontDatabase.families())
    for candidate in ("Yu Gothic UI", "Meiryo UI", "Consolas", "Segoe UI"):
        if candidate in available:
            return candidate
    return "Consolas"


@dataclass
class _RainColumn:
    x_norm: float       # 0.0 .. 1.0 horizontal position
    head_row: float     # current vertical position in rows
    speed: float        # rows per second
    trail_len: int      # 5 .. 8 characters
    chars: list[str]
    mutate_acc: float = 0.0


class MatrixClockRenderer(ClockStyleRenderer):
    """Lightweight sober Matrix digital clock with visible ambient rain."""

    name = "matrix"
    display_name = "Matrix (Sobrio)"

    def __init__(self) -> None:
        self._rng = random.Random(202604)
        self._mono_font_name: str | None = None
        self._rain_font_name: str | None = None
        self._columns: list[_RainColumn] = []
        self._init_columns(20)

        # Cached rain QFont per scale
        self._rain_font_scale: float | None = None
        self._rain_qfont: QFont | None = None

        # Cached HiDPI QPixmap for foreground clock text (updated only once per second)
        self._text_cache_key: tuple[str, int, int, float, float] | None = None
        self._text_pixmap: QPixmap | None = None

    def _init_columns(self, count: int) -> None:
        self._columns.clear()
        for i in range(count):
            x_norm = (i + 0.5) / count
            trail_len = self._rng.randint(5, 8)
            chars = [self._rng.choice(RAIN_GLYPHS) for _ in range(18)]
            self._columns.append(
                _RainColumn(
                    x_norm=x_norm,
                    head_row=self._rng.uniform(-2.0, 10.5),
                    speed=self._rng.uniform(2.4, 4.8),
                    trail_len=trail_len,
                    chars=chars,
                )
            )

    def _get_mono_font_name(self) -> str:
        if self._mono_font_name is None:
            self._mono_font_name = _choose_mono_font()
        return self._mono_font_name

    def _get_rain_qfont(self, scale: float) -> QFont:
        s = round(scale, 3)
        if self._rain_font_scale != s or self._rain_qfont is None:
            if self._rain_font_name is None:
                self._rain_font_name = _choose_rain_font()
            f = QFont(self._rain_font_name)
            f.setPixelSize(max(9, int(round(10.5 * scale))))
            f.setWeight(QFont.Weight.Medium)
            self._rain_qfont = f
            self._rain_font_scale = s
        return self._rain_qfont

    def backdrop_colors(self) -> tuple[QColor, QColor, QColor]:
        return (
            QColor(9, 15, 12),
            QColor(6, 10, 8),
            QColor(255, 255, 255, 235),
        )

    def preferred_size(self, scale: float, show_seconds: bool) -> QSize:
        base_w = 296.0 if show_seconds else 212.0
        base_h = 94.0
        return QSize(int(round(base_w * scale)), int(round(base_h * scale)))

    def update(self, now: datetime, dt: float, show_seconds: bool) -> bool:
        step = min(dt, 0.12)
        max_rows = 10.5
        for col in self._columns:
            col.head_row += col.speed * step
            if col.head_row - col.trail_len > max_rows:
                col.head_row = self._rng.uniform(-2.2, -0.2)
                col.speed = self._rng.uniform(2.4, 4.8)
                col.trail_len = self._rng.randint(5, 8)

            col.mutate_acc += step
            if col.mutate_acc >= 0.35:
                col.mutate_acc = 0.0
                idx = self._rng.randrange(len(col.chars))
                col.chars[idx] = self._rng.choice(RAIN_GLYPHS)
        return True

    def needs_animation_timer(self) -> bool:
        return True

    def _get_cached_clock_pixmap(
        self,
        time_str: str,
        width: int,
        height: int,
        scale: float,
        dpr: float,
    ) -> QPixmap:
        key = (time_str, width, height, round(scale, 3), round(dpr, 2))
        if self._text_cache_key == key and self._text_pixmap is not None:
            return self._text_pixmap

        pw = max(1, int(math.ceil(width * dpr)))
        ph = max(1, int(math.ceil(height * dpr)))
        pm = QPixmap(pw, ph)
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.GlobalColor.transparent)

        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        rect = QRectF(0.0, 0.0, float(width), float(height))

        # Very light center depth vignette + subtle framing hairlines (baked into cache!)
        scrim = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        scrim.setColorAt(0.0, QColor(6, 11, 8, 16))
        scrim.setColorAt(0.32, QColor(6, 11, 8, 58))
        scrim.setColorAt(0.68, QColor(6, 11, 8, 58))
        scrim.setColorAt(1.0, QColor(6, 11, 8, 16))
        p.fillRect(rect, scrim)

        p.setPen(QPen(_LINE_COLOR, 1.0))
        p.drawLine(
            QPointF(14.0 * scale, 9.0 * scale),
            QPointF(width - 14.0 * scale, 9.0 * scale),
        )
        p.drawLine(
            QPointF(14.0 * scale, height - 9.0 * scale),
            QPointF(width - 14.0 * scale, height - 9.0 * scale),
        )

        digit_font = QFont(self._get_mono_font_name())
        digit_font.setPixelSize(max(18, int(round(46.0 * scale))))
        digit_font.setWeight(QFont.Weight.DemiBold)
        digit_font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
        p.setFont(digit_font)

        fm = QFontMetricsF(digit_font)
        cell_w = max(fm.horizontalAdvance("0"), fm.horizontalAdvance("8"))
        colon_w = cell_w * 0.52
        total_w = sum(colon_w if c == ":" else cell_w for c in time_str)
        tight_ref = fm.tightBoundingRect("08")
        baseline_y = rect.center().y() - (tight_ref.top() + tight_ref.height() / 2.0)
        start_x = rect.center().x() - total_w / 2.0

        # Localized dark halo strictly around digits for crisp readability over visible rain
        p.setPen(QColor(5, 9, 7, 200))
        for dx, dy in (
            (-2.0 * scale, 0.0),
            (2.0 * scale, 0.0),
            (0.0, -2.0 * scale),
            (0.0, 2.0 * scale),
            (-1.4 * scale, -1.4 * scale),
            (1.4 * scale, -1.4 * scale),
            (-1.4 * scale, 1.4 * scale),
            (1.4 * scale, 1.4 * scale),
        ):
            self._draw_tabular_text(p, fm, time_str, start_x + dx, baseline_y + dy, cell_w, colon_w)

        # Subtle phosphor halo
        p.setPen(QColor(22, 200, 118, 48))
        for dx, dy in (
            (-1.2 * scale, 0.0),
            (1.2 * scale, 0.0),
            (0.0, -1.2 * scale),
            (0.0, 1.2 * scale),
        ):
            self._draw_tabular_text(p, fm, time_str, start_x + dx, baseline_y + dy, cell_w, colon_w)

        # Razor-sharp emerald foreground
        self._draw_tabular_text(
            p,
            fm,
            time_str,
            start_x,
            baseline_y,
            cell_w,
            colon_w,
            digit_color=QColor(132, 255, 196),
            colon_color=QColor(82, 224, 156, 215),
        )
        p.end()

        self._text_cache_key = key
        self._text_pixmap = pm
        return pm

    def paint(
        self,
        painter: QPainter,
        rect: QRectF,
        now: datetime,
        scale: float,
        show_seconds: bool,
        options: dict[str, Any],
    ) -> None:
        # 1. Lightweight Matrix rain in background (outer container already clips to rounded rect)
        rain_font = self._get_rain_qfont(scale)
        rain_px = rain_font.pixelSize()
        painter.setFont(rain_font)

        row_h = max(9.5, 10.2 * scale)
        visible_rows = int(rect.height() / row_h) + 1
        left = rect.left()
        top = rect.top()
        width = rect.width()

        for col in self._columns:
            x = left + col.x_norm * width - rain_px * 0.4
            head_int = int(col.head_row)
            chars = col.chars
            n_chars = len(chars)
            trail_len = col.trail_len

            for offset in range(trail_len):
                row_idx = head_int - offset
                if row_idx < 0 or row_idx > visible_rows:
                    continue
                if offset == 0:
                    painter.setPen(_RAIN_HEAD_COLOR)
                elif offset == 1:
                    painter.setPen(_RAIN_SECOND_COLOR)
                else:
                    painter.setPen(_RAIN_TAIL_COLORS[min(offset, len(_RAIN_TAIL_COLORS) - 1)])
                painter.drawText(QPointF(x, top + row_idx * row_h + rain_px), chars[row_idx % n_chars])

        # 2. Single blit of cached foreground clock digits (re-rendered only 1x/second!)
        time_str = (
            f"{now.hour:02d}:{now.minute:02d}:{now.second:02d}"
            if show_seconds
            else f"{now.hour:02d}:{now.minute:02d}"
        )
        dpr = float(painter.device().devicePixelRatioF()) if painter.device() else 1.0
        clock_pm = self._get_cached_clock_pixmap(
            time_str, int(round(rect.width())), int(round(rect.height())), scale, dpr
        )
        painter.drawPixmap(rect.topLeft(), clock_pm)

    def _draw_tabular_text(
        self,
        painter: QPainter,
        fm: QFontMetricsF,
        text: str,
        start_x: float,
        baseline_y: float,
        cell_w: float,
        colon_w: float,
        digit_color: QColor | None = None,
        colon_color: QColor | None = None,
    ) -> None:
        x = start_x
        for ch in text:
            w = colon_w if ch == ":" else cell_w
            adv = fm.horizontalAdvance(ch)
            cx = x + (w - adv) / 2.0
            if digit_color is not None:
                painter.setPen(colon_color if ch == ":" else digit_color)
            painter.drawText(QPointF(cx, baseline_y), ch)
            x += w
