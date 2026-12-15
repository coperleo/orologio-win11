"""Local configuration manager for Desktop Clock Overlay.

Stores exclusively visual/UI settings in config.json inside the workspace directory.
Zero network access, zero telemetry, zero external paths.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional

WORKSPACE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = WORKSPACE_DIR / "config.json"

VALID_STYLES = ("split_flap", "seven_segment", "matrix")
VALID_SIZES = ("small", "medium", "large")
VALID_SEVEN_SEG_COLORS = ("ice_white", "warm_amber", "emerald")
VALID_POSITION_MODES = ("manual", "auto")
AUTO_CORNERS = ("top_right", "top_left", "bottom_left", "bottom_right")

SIZE_SCALE_MAP = {
    "small": 0.78,
    "medium": 1.00,
    "large": 1.28,
}


@dataclass
class ClockConfig:
    """Visual and placement settings persisted locally in config.json."""

    x: Optional[int] = None
    y: Optional[int] = None
    style: str = "split_flap"
    size_preset: str = "medium"
    opacity: float = 0.94
    show_seconds: bool = True
    seven_seg_color: str = "ice_white"
    position_mode: str = "manual"
    auto_corner: str = "top_right"

    @property
    def scale(self) -> float:
        return SIZE_SCALE_MAP.get(self.size_preset, 1.0)

    def sanitize(self) -> "ClockConfig":
        """Clamp and validate all values safely."""
        if self.x is not None:
            try:
                self.x = int(self.x)
            except (TypeError, ValueError):
                self.x = None
        if self.y is not None:
            try:
                self.y = int(self.y)
            except (TypeError, ValueError):
                self.y = None
        if self.style not in VALID_STYLES:
            self.style = "split_flap"
        if self.size_preset not in VALID_SIZES:
            self.size_preset = "medium"
        try:
            self.opacity = max(0.45, min(1.0, float(self.opacity)))
        except (TypeError, ValueError):
            self.opacity = 0.94
        self.show_seconds = bool(self.show_seconds)
        if self.seven_seg_color not in VALID_SEVEN_SEG_COLORS:
            self.seven_seg_color = "ice_white"
        if self.position_mode not in VALID_POSITION_MODES:
            self.position_mode = "manual"
        if self.auto_corner not in AUTO_CORNERS:
            self.auto_corner = "top_right"
        return self


def load_config(path: Path = CONFIG_PATH) -> ClockConfig:
    """Load config.json safely, falling back to clean defaults on any error."""
    if not path.is_file():
        return ClockConfig()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return ClockConfig()
        cfg = ClockConfig(
            x=raw.get("x"),
            y=raw.get("y"),
            style=raw.get("style", "split_flap"),
            size_preset=raw.get("size_preset", "medium"),
            opacity=raw.get("opacity", 0.94),
            show_seconds=raw.get("show_seconds", True),
            seven_seg_color=raw.get("seven_seg_color", "ice_white"),
            position_mode=raw.get("position_mode", "manual"),
            auto_corner=raw.get("auto_corner", "top_right"),
        )
        return cfg.sanitize()
    except (OSError, ValueError, TypeError):
        return ClockConfig()


def save_config(cfg: ClockConfig, path: Path = CONFIG_PATH) -> None:
    """Atomically write visual settings to config.json inside the workspace."""
    cfg.sanitize()
    tmp_path = path.with_suffix(".json.tmp")
    payload = json.dumps(asdict(cfg), indent=2, ensure_ascii=False)
    try:
        tmp_path.write_text(payload + "\n", encoding="utf-8")
        os.replace(tmp_path, path)
    except OSError:
        # Clean up temporary file if atomic replace failed
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except OSError:
            pass
