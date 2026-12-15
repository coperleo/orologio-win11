"""Style renderers package for Desktop Clock Overlay."""

from .base import ClockStyleRenderer
from .matrix import MatrixClockRenderer
from .seven_segment import SEVEN_SEG_PALETTES, SevenSegmentRenderer
from .split_flap import SplitFlapRenderer

__all__ = [
    "ClockStyleRenderer",
    "SplitFlapRenderer",
    "SevenSegmentRenderer",
    "MatrixClockRenderer",
    "SEVEN_SEG_PALETTES",
    "create_renderers",
]


def create_renderers() -> dict[str, ClockStyleRenderer]:
    return {
        "split_flap": SplitFlapRenderer(),
        "seven_segment": SevenSegmentRenderer(),
        "matrix": MatrixClockRenderer(),
    }
