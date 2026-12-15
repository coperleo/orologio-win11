"""Abstract base class for high-DPI vector clock style renderers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any

from PySide6.QtCore import QRectF, QSize
from PySide6.QtGui import QColor, QPainter


class ClockStyleRenderer(ABC):
    """Interface implemented by each visual clock style."""

    name: str = ""
    display_name: str = ""

    @abstractmethod
    def preferred_size(self, scale: float, show_seconds: bool) -> QSize:
        """Return logical pixel size for the window given scale and seconds toggle."""

    @abstractmethod
    def update(self, now: datetime, dt: float, show_seconds: bool) -> bool:
        """Advance internal animation state. Returns True if repaint is needed."""

    @abstractmethod
    def needs_animation_timer(self) -> bool:
        """Return True while high-FPS animation ticks are needed."""

    def reset_state(self, now: datetime) -> None:
        """Synchronize internal state immediately without animation (e.g. on style switch)."""

    def backdrop_colors(self) -> tuple[QColor, QColor, QColor]:
        """Return (bg_top, bg_bottom, border_color) for the frameless Windows 11 container."""
        return (
            QColor(20, 22, 27),
            QColor(14, 15, 19),
            QColor(255, 255, 255, 235),
        )

    @abstractmethod
    def paint(
        self,
        painter: QPainter,
        rect: QRectF,
        now: datetime,
        scale: float,
        show_seconds: bool,
        options: dict[str, Any],
    ) -> None:
        """Render the clock face cleanly with anti-aliased QPainter primitives."""
