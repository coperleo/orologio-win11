"""System Tray controller and shared Windows 11 command menu for Desktop Clock Overlay.

Generates its minimalist tray icon locally via QPainter (zero external assets, 100% offline).
"""

from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from config import ClockConfig
from styles.seven_segment import SEVEN_SEG_PALETTES
from win32_utils import HOTKEY_LABEL

DARK_MENU_STYLESHEET = """
QMenu {
    background-color: #1C1E24;
    color: #EEF1F6;
    border: 1px solid rgba(255, 255, 255, 28);
    border-radius: 8px;
    padding: 5px 4px;
    font-family: "Segoe UI Variable", "Segoe UI", sans-serif;
    font-size: 9.5pt;
}
QMenu::item {
    padding: 6px 24px 6px 26px;
    border-radius: 5px;
    margin: 1px 3px;
}
QMenu::item:selected {
    background-color: rgba(255, 255, 255, 24);
}
QMenu::item:disabled {
    color: rgba(238, 241, 246, 95);
}
QMenu::separator {
    height: 1px;
    background: rgba(255, 255, 255, 20);
    margin: 4px 10px;
}
QMenu::indicator {
    width: 14px;
    height: 14px;
    left: 7px;
}
"""

STYLE_LABELS = (
    ("split_flap", "Split-Flap (Stazione)"),
    ("seven_segment", "7-Segmenti (Minimal)"),
    ("matrix", "Matrix (Sobrio)"),
)

SIZE_LABELS = (
    ("small", "Piccolo"),
    ("medium", "Medio"),
    ("large", "Grande"),
)

OPACITY_PRESETS = (
    (1.00, "100% (Solido)"),
    (0.94, "94% (Default)"),
    (0.85, "85%"),
    (0.75, "75%"),
    (0.60, "60%"),
)

POSITION_MODE_LABELS = (
    ("manual", "Manuale (trascinamento)"),
    ("auto", "Automatico (4 angoli — sfugge al cursore)"),
)


def create_tray_icon() -> QIcon:
    """Create a crisp minimalist vector clock icon locally (no external files)."""
    icon = QIcon()
    for size in (16, 24, 32, 48, 64):
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        margin = size * 0.08
        dial = QRectF(margin, margin, size - 2 * margin, size - 2 * margin)

        # Dark slate circular dial with subtle crisp border
        p.setBrush(QColor(22, 25, 32))
        p.setPen(QPen(QColor(235, 240, 248, 230), max(1.3, size * 0.075)))
        p.drawEllipse(dial)

        cx = size / 2.0
        cy = size / 2.0

        # Minimalist clock hands (10:10 aesthetic)
        hand_pen = QPen(QColor(242, 246, 252), max(1.4, size * 0.085))
        hand_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(hand_pen)
        # Hour hand
        p.drawLine(QPointF(cx, cy), QPointF(cx - size * 0.16, cy - size * 0.12))
        # Minute hand
        p.drawLine(QPointF(cx, cy), QPointF(cx + size * 0.21, cy - size * 0.19))

        # Subtle emerald accent center pin
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(96, 232, 174))
        pin_r = max(1.0, size * 0.065)
        p.drawEllipse(QPointF(cx, cy), pin_r, pin_r)

        p.end()
        icon.addPixmap(pm)
    return icon


def build_clock_menu(
    cfg: ClockConfig,
    is_visible: bool,
    on_toggle_visibility: Callable[[], None],
    on_select_style: Callable[[str], None],
    on_select_seven_seg_color: Callable[[str], None],
    on_select_size: Callable[[str], None],
    on_select_opacity: Callable[[float], None],
    on_toggle_seconds: Callable[[bool], None],
    on_select_position_mode: Callable[[str], None],
    on_reset_monitor: Callable[[], None],
    on_quit: Callable[[], None],
    parent=None,
) -> QMenu:
    """Build the unified command menu used by both System Tray and window right-click."""
    menu = QMenu(parent)
    menu.setStyleSheet(DARK_MENU_STYLESHEET)

    # 1. Show / Hide
    toggle_label = (
        f"Nascondi orologio\t({HOTKEY_LABEL})"
        if is_visible
        else f"Mostra orologio\t({HOTKEY_LABEL})"
    )
    act_toggle = QAction(toggle_label, menu)
    act_toggle.triggered.connect(on_toggle_visibility)
    menu.addAction(act_toggle)

    menu.addSeparator()

    # 2. Style selector
    style_menu = menu.addMenu("Stile grafico")
    style_menu.setStyleSheet(DARK_MENU_STYLESHEET)
    style_group = QActionGroup(style_menu)
    style_group.setExclusive(True)
    for key, label in STYLE_LABELS:
        act = QAction(label, style_menu, checkable=True)
        act.setChecked(cfg.style == key)
        act.triggered.connect(lambda _checked=False, k=key: on_select_style(k))
        style_group.addAction(act)
        style_menu.addAction(act)

    # 3. 7-Segment color palette (sober accents)
    color_menu = menu.addMenu("Tinta 7-Segmenti")
    color_menu.setStyleSheet(DARK_MENU_STYLESHEET)
    color_group = QActionGroup(color_menu)
    color_group.setExclusive(True)
    for key, meta in SEVEN_SEG_PALETTES.items():
        act = QAction(meta["label"], color_menu, checkable=True)
        act.setChecked(cfg.seven_seg_color == key)
        act.triggered.connect(lambda _checked=False, k=key: on_select_seven_seg_color(k))
        color_group.addAction(act)
        color_menu.addAction(act)

    # 4. Size selector
    size_menu = menu.addMenu("Dimensione")
    size_menu.setStyleSheet(DARK_MENU_STYLESHEET)
    size_group = QActionGroup(size_menu)
    size_group.setExclusive(True)
    for key, label in SIZE_LABELS:
        act = QAction(label, size_menu, checkable=True)
        act.setChecked(cfg.size_preset == key)
        act.triggered.connect(lambda _checked=False, k=key: on_select_size(k))
        size_group.addAction(act)
        size_menu.addAction(act)

    # 5. Opacity selector
    opacity_menu = menu.addMenu("Opacità")
    opacity_menu.setStyleSheet(DARK_MENU_STYLESHEET)
    opacity_group = QActionGroup(opacity_menu)
    opacity_group.setExclusive(True)
    for val, label in OPACITY_PRESETS:
        act = QAction(label, opacity_menu, checkable=True)
        act.setChecked(abs(cfg.opacity - val) < 0.03)
        act.triggered.connect(lambda _checked=False, v=val: on_select_opacity(v))
        opacity_group.addAction(act)
        opacity_menu.addAction(act)

    # 6. Show seconds toggle
    act_seconds = QAction("Mostra secondi", menu, checkable=True)
    act_seconds.setChecked(cfg.show_seconds)
    act_seconds.triggered.connect(lambda checked: on_toggle_seconds(bool(checked)))
    menu.addAction(act_seconds)

    menu.addSeparator()

    # 7. Positioning mode (Manual drag vs Automatic 4-corner dodge)
    pos_menu = menu.addMenu("Posizionamento")
    pos_menu.setStyleSheet(DARK_MENU_STYLESHEET)
    pos_group = QActionGroup(pos_menu)
    pos_group.setExclusive(True)
    for key, label in POSITION_MODE_LABELS:
        act = QAction(label, pos_menu, checkable=True)
        act.setChecked(cfg.position_mode == key)
        act.triggered.connect(lambda _checked=False, k=key: on_select_position_mode(k))
        pos_group.addAction(act)
        pos_menu.addAction(act)

    # 8. Reset to primary monitor
    act_primary = QAction("Riporta sul monitor principale", menu)
    act_primary.triggered.connect(on_reset_monitor)
    menu.addAction(act_primary)

    menu.addSeparator()

    # 8. Quit
    act_quit = QAction("Esci / Spegni orologio", menu)
    act_quit.triggered.connect(on_quit)
    menu.addAction(act_quit)

    return menu


class ClockTrayController:
    """Manages the Windows 11 System Tray icon and dynamic command menu."""

    def __init__(self, window) -> None:
        self._window = window
        self._tray = QSystemTrayIcon(create_tray_icon(), window)
        self._tray.setToolTip(
            f"Orologio Desktop — Click sinistro: Mostra/Nascondi ({HOTKEY_LABEL})"
        )
        self._menu: Optional[QMenu] = None
        self._tray.activated.connect(self._on_activated)
        self.refresh_menu()
        self._tray.show()

    def refresh_menu(self) -> None:
        old_menu = self._menu
        self._menu = self._window.create_command_menu(parent=None)
        self._tray.setContextMenu(self._menu)
        if old_menu is not None:
            old_menu.deleteLater()

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._window.toggle_visibility()

    def hide(self) -> None:
        self._tray.hide()
