"""Frameless Always-on-Top Windows 11 Desktop Clock Window.

Features:
- Clean frameless rounded window with adjustable opacity and zero resting clutter.
- Smooth multi-monitor dragging supporting negative coordinates and mixed DPI.
- Win32 HWND_TOPMOST reinforcement (without stealing focus) + RegisterHotKey toggle.
- Discreet on-hover controls (cycle style + hide) and full right-click command menu.
- Handles custom Win32 messages for single-instance bring-to-front and clean shutdown.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import time
from datetime import datetime
from typing import Callable, Optional

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QCursor,
    QGuiApplication,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from config import AUTO_CORNERS, VALID_POSITION_MODES, VALID_STYLES, ClockConfig, save_config
from styles import create_renderers
from tray import build_clock_menu
from win32_utils import (
    HOTKEY_ID,
    WINDOW_TITLE,
    WM_HOTKEY,
    bring_to_front_topmost,
    enforce_topmost,
    get_registered_messages,
    register_toggle_hotkey,
    unregister_toggle_hotkey,
)


class _Win32MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wt.HWND),
        ("message", wt.UINT),
        ("wParam", wt.WPARAM),
        ("lParam", wt.LPARAM),
        ("time", wt.DWORD),
        ("pt", wt.POINT),
    ]


class ClockWindow(QWidget):
    """Frameless, always-on-top, multi-monitor overlay clock widget."""

    def __init__(self, cfg: ClockConfig) -> None:
        super().__init__(None)
        self.cfg = cfg
        self._renderers = create_renderers()
        self._on_state_changed: Optional[Callable[[], None]] = None

        # Native Win32 IPC messages
        self._msg_show, self._msg_quit = get_registered_messages()
        self._hotkey_registered = False

        # Drag state
        self._dragging = False
        self._drag_offset = QPoint()
        self._moved_during_drag = False

        # Hover state & discreet floating controls (hidden completely at rest)
        self._hovered = False
        self._hover_alpha = 0.0
        self._hovered_btn: Optional[str] = None  # "style" | "hide" | None
        self._last_auto_jump: float = 0.0

        # Window flags: Frameless, Always-on-Top, Tool (off taskbar)
        self.setWindowTitle(WINDOW_TITLE)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setMouseTracking(True)

        # Initialize active renderer & size
        now = datetime.now()
        for r in self._renderers.values():
            r.reset_state(now)
        self._apply_window_size(keep_center=False)
        self._restore_or_default_position()

        # Frame & clock tick timers
        self._last_tick = time.monotonic()
        self._tick_timer = QTimer(self)
        self._tick_timer.timeout.connect(self._on_tick)
        self._sync_timer_interval()
        self._tick_timer.start()

        # Gentle Always-on-Top reinforcement watchdog (runs only while visible)
        self._topmost_timer = QTimer(self)
        self._topmost_timer.setInterval(2000)
        self._topmost_timer.timeout.connect(self._reinforce_topmost_if_visible)
        self._topmost_timer.start()

        # Ensure native HWND is created so hotkey and FindWindowW work immediately
        hwnd = int(self.winId())
        self._hotkey_registered = register_toggle_hotkey(hwnd)

    def set_state_changed_callback(self, callback: Callable[[], None]) -> None:
        self._on_state_changed = callback

    def _notify_state_changed(self) -> None:
        if self._on_state_changed is not None:
            self._on_state_changed()

    @property
    def active_renderer(self):
        return self._renderers[self.cfg.style]

    # ------------------------------------------------------------------
    # Geometry, Multi-Monitor Placement & DPI Handling
    # ------------------------------------------------------------------

    def _apply_window_size(self, keep_center: bool = True) -> None:
        old_screen = self._current_screen() if keep_center else None
        old_center = self.frameGeometry().center() if keep_center else None
        target = self.active_renderer.preferred_size(self.cfg.scale, self.cfg.show_seconds)
        self.setFixedSize(target)
        if keep_center:
            if self.cfg.position_mode == "auto":
                self._snap_to_corner(self.cfg.auto_corner, screen=old_screen, persist=False)
            elif old_center is not None:
                new_x = int(old_center.x() - target.width() / 2)
                new_y = int(old_center.y() - target.height() / 2)
                self.move(new_x, new_y)
                self._ensure_on_any_screen()

    def _current_screen(self):
        """Return the active monitor currently containing the clock."""
        rect = self.frameGeometry()
        screen = QGuiApplication.screenAt(rect.center())
        if screen is not None:
            return screen
        best_screen = None
        best_area = 0
        for s in QGuiApplication.screens():
            inter = rect.intersected(s.availableGeometry())
            area = max(0, inter.width()) * max(0, inter.height())
            if area > best_area:
                best_area = area
                best_screen = s
        return best_screen or QGuiApplication.primaryScreen()

    def _corner_position(self, screen, corner: str, margin: int = 20) -> QPoint:
        """Compute exact corner coordinates inside a screen's availableGeometry (taskbar-safe)."""
        if screen is None:
            return QPoint(60, 60)
        avail = screen.availableGeometry()
        w = self.width()
        h = self.height()
        if corner == "top_left":
            return QPoint(avail.left() + margin, avail.top() + margin)
        if corner == "bottom_left":
            return QPoint(avail.left() + margin, avail.bottom() - h + 1 - margin)
        if corner == "bottom_right":
            return QPoint(avail.right() - w + 1 - margin, avail.bottom() - h + 1 - margin)
        # Default: top_right
        return QPoint(avail.right() - w + 1 - margin, avail.top() + margin)

    def _snap_to_corner(self, corner: str, screen=None, persist: bool = True) -> None:
        target_screen = screen if screen is not None else self._current_screen()
        pos = self._corner_position(target_screen, corner)
        self._hovered = False
        self._hover_alpha = 0.0
        self._hovered_btn = None
        self._dragging = False
        self.unsetCursor()
        self.move(pos)
        self.cfg.auto_corner = corner
        self.cfg.x = pos.x()
        self.cfg.y = pos.y()
        if persist:
            save_config(self.cfg)
        enforce_topmost(int(self.winId()), show=False)
        self.update()

    def _advance_auto_corner(self) -> None:
        """Cycle counter-clockwise across the 4 corners of the current monitor."""
        now_mono = time.monotonic()
        if now_mono - self._last_auto_jump < 0.25:
            return
        self._last_auto_jump = now_mono
        try:
            idx = AUTO_CORNERS.index(self.cfg.auto_corner)
        except ValueError:
            idx = 0
        next_corner = AUTO_CORNERS[(idx + 1) % len(AUTO_CORNERS)]
        self._snap_to_corner(next_corner, screen=self._current_screen(), persist=True)

    def _is_rect_on_any_screen(self, rect: QRect) -> bool:
        """Check whether at least a usable portion of rect falls on any active monitor."""
        for screen in QGuiApplication.screens():
            avail = screen.availableGeometry()
            inter = rect.intersected(avail)
            if inter.width() >= 48 and inter.height() >= 28:
                return True
        return False

    def _default_primary_position(self) -> QPoint:
        return self._corner_position(QGuiApplication.primaryScreen(), "top_right", margin=20)

    def _restore_or_default_position(self) -> None:
        restored = False
        if self.cfg.x is not None and self.cfg.y is not None:
            candidate = QRect(self.cfg.x, self.cfg.y, self.width(), self.height())
            if self._is_rect_on_any_screen(candidate):
                self.move(self.cfg.x, self.cfg.y)
                restored = True

        if not restored:
            pos = self._default_primary_position()
            self.move(pos)
            self.cfg.x = pos.x()
            self.cfg.y = pos.y()

        if self.cfg.position_mode == "auto":
            target_screen = self._current_screen()
            pos = self._corner_position(target_screen, self.cfg.auto_corner)
            self.move(pos)
            self.cfg.x = pos.x()
            self.cfg.y = pos.y()

    def _ensure_on_any_screen(self) -> None:
        if not self._is_rect_on_any_screen(self.frameGeometry()):
            pos = self._default_primary_position()
            self.move(pos)
            self.cfg.x = pos.x()
            self.cfg.y = pos.y()
            if self.cfg.position_mode == "auto":
                self.cfg.auto_corner = "top_right"

    def reset_to_primary_monitor(self) -> None:
        primary = QGuiApplication.primaryScreen()
        if self.cfg.position_mode == "auto":
            self._snap_to_corner("top_right", screen=primary, persist=True)
        else:
            pos = self._default_primary_position()
            self.move(pos)
            self.cfg.x = pos.x()
            self.cfg.y = pos.y()
            save_config(self.cfg)
        self.show_and_raise()

    # ------------------------------------------------------------------
    # Visibility & Always-on-Top
    # ------------------------------------------------------------------

    def show_and_raise(self) -> None:
        """Show the clock and guarantee it sits above all other Windows 11 windows."""
        self._ensure_on_any_screen()
        now = datetime.now()
        self.active_renderer.reset_state(now)
        self._last_tick = time.monotonic()

        self.show()
        self.raise_()
        bring_to_front_topmost(int(self.winId()))

        self._sync_timer_interval()
        if not self._tick_timer.isActive():
            self._tick_timer.start()
        if not self._topmost_timer.isActive():
            self._topmost_timer.start()

        self.update()
        self._notify_state_changed()

    def hide_to_tray(self) -> None:
        """Hide clock cleanly to System Tray and pause timers (0% idle CPU)."""
        self._hovered = False
        self._hover_alpha = 0.0
        self._hovered_btn = None
        self.hide()
        self._tick_timer.stop()
        self._topmost_timer.stop()
        self._notify_state_changed()

    def toggle_visibility(self) -> None:
        if self.isVisible():
            self.hide_to_tray()
        else:
            self.show_and_raise()

    def _reinforce_topmost_if_visible(self) -> None:
        if self.isVisible():
            enforce_topmost(int(self.winId()), show=False)

    # ------------------------------------------------------------------
    # Settings Actions (from Tray, Context Menu, or Hover Controls)
    # ------------------------------------------------------------------

    def set_style(self, style_name: str) -> None:
        if style_name not in self._renderers or style_name == self.cfg.style:
            return
        self.cfg.style = style_name
        self.active_renderer.reset_state(datetime.now())
        self._apply_window_size(keep_center=True)
        self._sync_timer_interval()
        save_config(self.cfg)
        self.update()
        self._notify_state_changed()

    def cycle_style(self) -> None:
        idx = VALID_STYLES.index(self.cfg.style)
        next_style = VALID_STYLES[(idx + 1) % len(VALID_STYLES)]
        self.set_style(next_style)

    def set_seven_seg_color(self, color_key: str) -> None:
        self.cfg.seven_seg_color = color_key
        save_config(self.cfg)
        self.update()
        self._notify_state_changed()

    def set_size_preset(self, size_preset: str) -> None:
        if size_preset == self.cfg.size_preset:
            return
        self.cfg.size_preset = size_preset
        self._apply_window_size(keep_center=True)
        save_config(self.cfg)
        self.update()
        self._notify_state_changed()

    def set_opacity_value(self, opacity: float) -> None:
        self.cfg.opacity = max(0.45, min(1.0, float(opacity)))
        save_config(self.cfg)
        self.update()
        self._notify_state_changed()

    def set_show_seconds(self, show_seconds: bool) -> None:
        if bool(show_seconds) == self.cfg.show_seconds:
            return
        self.cfg.show_seconds = bool(show_seconds)
        self.active_renderer.reset_state(datetime.now())
        self._apply_window_size(keep_center=True)
        self._sync_timer_interval()
        save_config(self.cfg)
        self.update()
        self._notify_state_changed()

    def set_position_mode(self, mode: str) -> None:
        if mode not in VALID_POSITION_MODES:
            return
        self.cfg.position_mode = mode
        if mode == "auto":
            # Snap immediately to top-right corner of the monitor where the clock currently sits
            self._snap_to_corner("top_right", screen=self._current_screen(), persist=True)
        else:
            save_config(self.cfg)
        self._notify_state_changed()

    def create_command_menu(self, parent=None) -> QMenu:
        return build_clock_menu(
            cfg=self.cfg,
            is_visible=self.isVisible(),
            on_toggle_visibility=self.toggle_visibility,
            on_select_style=self.set_style,
            on_select_seven_seg_color=self.set_seven_seg_color,
            on_select_size=self.set_size_preset,
            on_select_opacity=self.set_opacity_value,
            on_toggle_seconds=self.set_show_seconds,
            on_select_position_mode=self.set_position_mode,
            on_reset_monitor=self.reset_to_primary_monitor,
            on_quit=self.request_quit,
            parent=parent,
        )

    def request_quit(self) -> None:
        """Persist position/settings cleanly and terminate the Qt event loop."""
        self.cfg.x = self.pos().x()
        self.cfg.y = self.pos().y()
        save_config(self.cfg)
        self.cleanup_native_resources()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def cleanup_native_resources(self) -> None:
        if self._hotkey_registered:
            try:
                unregister_toggle_hotkey(int(self.winId()))
            except Exception:
                pass
            self._hotkey_registered = False

    # ------------------------------------------------------------------
    # Animation & Clock Tick Management
    # ------------------------------------------------------------------

    def _sync_timer_interval(self) -> None:
        target_hover = 1.0 if self._hovered else 0.0
        hover_animating = abs(self._hover_alpha - target_hover) > 0.01

        if hover_animating:
            interval = 25
        elif self.active_renderer.needs_animation_timer():
            # Lightweight animation pacing: ~30 FPS for split-flap flip, ~15 FPS for calm Matrix rain
            interval = 33 if self.cfg.style == "split_flap" else 66
        else:
            interval = 200

        if self._tick_timer.interval() != interval:
            self._tick_timer.setInterval(interval)

    def _on_tick(self) -> None:
        if not self.isVisible():
            return

        now_mono = time.monotonic()
        dt = max(0.0, min(0.25, now_mono - self._last_tick))
        self._last_tick = now_mono

        needs_repaint = self.active_renderer.update(
            datetime.now(), dt, self.cfg.show_seconds
        )

        # Smooth hover pill fade (140 ms)
        target_hover = 1.0 if self._hovered else 0.0
        if abs(self._hover_alpha - target_hover) > 0.005:
            step = dt / 0.14
            if target_hover > self._hover_alpha:
                self._hover_alpha = min(1.0, self._hover_alpha + step)
            else:
                self._hover_alpha = max(0.0, self._hover_alpha - step)
            needs_repaint = True

        self._sync_timer_interval()
        if needs_repaint:
            self.update()

    # ------------------------------------------------------------------
    # Discreet On-Hover Controls Geometry
    # ------------------------------------------------------------------

    def _hover_button_rects(self) -> tuple[QRectF, QRectF]:
        """Return (style_btn_rect, hide_btn_rect) in top-right corner."""
        btn_size = 18.0
        gap = 5.0
        margin_top = 6.0
        margin_right = 7.0
        hide_rect = QRectF(
            self.width() - margin_right - btn_size,
            margin_top,
            btn_size,
            btn_size,
        )
        style_rect = QRectF(
            hide_rect.left() - gap - btn_size,
            margin_top,
            btn_size,
            btn_size,
        )
        return style_rect, hide_rect

    def _hit_test_hover_button(self, pos: QPointF) -> Optional[str]:
        if self._hover_alpha < 0.25:
            return None
        style_rect, hide_rect = self._hover_button_rects()
        if hide_rect.contains(pos):
            return "hide"
        if style_rect.contains(pos):
            return "style"
        return None

    # ------------------------------------------------------------------
    # Painting
    # ------------------------------------------------------------------

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        # Apply user-configured window opacity cleanly
        painter.setOpacity(self.cfg.opacity)

        border_w = 1.5
        inset = 1.25
        outer = QRectF(inset, inset, self.width() - inset * 2.0, self.height() - inset * 2.0)
        radius = 14.0 * min(1.15, max(0.85, self.cfg.scale))

        bg_top, bg_bottom, border_col = self.active_renderer.backdrop_colors()
        bg_path = QPainterPath()
        bg_path.addRoundedRect(outer, radius, radius)

        grad = QLinearGradient(outer.topLeft(), outer.bottomLeft())
        grad.setColorAt(0.0, bg_top)
        grad.setColorAt(1.0, bg_bottom)
        painter.fillPath(bg_path, grad)

        # Render active clock style inside the rounded container
        painter.save()
        painter.setClipPath(bg_path)
        self.active_renderer.paint(
            painter=painter,
            rect=outer,
            now=datetime.now(),
            scale=self.cfg.scale,
            show_seconds=self.cfg.show_seconds,
            options={"seven_seg_color": self.cfg.seven_seg_color},
        )
        painter.restore()

        # Crisp white rounded border for clear separation on dark backgrounds
        # while keeping the dark body prominent on light/white pages
        border_pen = QPen(
            border_col,
            border_w,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(border_pen)
        painter.drawPath(bg_path)

        # Discreet on-hover controls (completely invisible when not hovering)
        if self._hover_alpha > 0.01:
            self._paint_hover_controls(painter)

        painter.end()

    def _paint_hover_controls(self, painter: QPainter) -> None:
        style_rect, hide_rect = self._hover_button_rects()
        alpha_factor = self._hover_alpha

        painter.save()
        painter.setOpacity(self.cfg.opacity * alpha_factor)

        for key, rect in (("style", style_rect), ("hide", hide_rect)):
            is_hot = self._hovered_btn == key
            bg = QColor(255, 255, 255, 42 if is_hot else 20)
            fg = QColor(245, 248, 255, 235 if is_hot else 175)

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(bg)
            painter.drawRoundedRect(rect, 5.0, 5.0)

            cx, cy = rect.center().x(), rect.center().y()
            pen = QPen(fg, 1.4)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)

            if key == "hide":
                # Minimal horizontal dash
                painter.drawLine(QPointF(cx - 4.0, cy), QPointF(cx + 4.0, cy))
            else:
                # Minimal overlapping layered card glyph (switch style)
                painter.drawRoundedRect(QRectF(cx - 4.2, cy - 3.6, 5.8, 5.2), 1.0, 1.0)
                painter.drawLine(QPointF(cx - 1.5, cy + 3.6), QPointF(cx + 4.2, cy + 3.6))
                painter.drawLine(QPointF(cx + 4.2, cy - 1.0), QPointF(cx + 4.2, cy + 3.6))

        painter.restore()

    # ------------------------------------------------------------------
    # Mouse & Context Menu Interaction
    # ------------------------------------------------------------------

    def enterEvent(self, event) -> None:
        if self.cfg.position_mode == "auto":
            self._advance_auto_corner()
            event.accept()
            return
        self._hovered = True
        self._sync_timer_interval()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self._hovered_btn = None
        self.unsetCursor()
        self._sync_timer_interval()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if self.cfg.position_mode == "auto":
                self._advance_auto_corner()
                event.accept()
                return

            btn = self._hit_test_hover_button(event.position())
            if btn == "hide":
                self.hide_to_tray()
                event.accept()
                return
            if btn == "style":
                self.cycle_style()
                event.accept()
                return

            self._dragging = True
            self._moved_during_drag = False
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return

        if event.button() == Qt.MouseButton.RightButton:
            menu = self.create_command_menu(parent=self)
            menu.exec(QCursor.pos())
            menu.deleteLater()
            event.accept()
            return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging and (event.buttons() & Qt.MouseButton.LeftButton):
            target = event.globalPosition().toPoint() - self._drag_offset
            if target != self.pos():
                self.move(target)
                self._moved_during_drag = True
            event.accept()
            return

        btn = self._hit_test_hover_button(event.position())
        if btn != self._hovered_btn:
            self._hovered_btn = btn
            if btn == "hide":
                self.setToolTip("Nascondi nella System Tray")
                self.setCursor(Qt.CursorShape.PointingHandCursor)
            elif btn == "style":
                self.setToolTip("Cambia stile orologio")
                self.setCursor(Qt.CursorShape.PointingHandCursor)
            else:
                self.setToolTip("")
                self.unsetCursor()
            self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            self.unsetCursor()
            if self._moved_during_drag:
                self.cfg.x = self.pos().x()
                self.cfg.y = self.pos().y()
                save_config(self.cfg)
            # Reinforce topmost after moving across monitors / DPI boundaries
            enforce_topmost(int(self.winId()), show=False)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    # ------------------------------------------------------------------
    # Native Win32 Event Handler (Hotkey + Single-Instance + Clean Quit)
    # ------------------------------------------------------------------

    def nativeEvent(self, eventType, message):
        if eventType == b"windows_generic_MSG":
            try:
                msg = ctypes.cast(int(message), ctypes.POINTER(_Win32MSG)).contents
                if msg.message == WM_HOTKEY and int(msg.wParam) == HOTKEY_ID:
                    self.toggle_visibility()
                    return True, 0
                if msg.message == self._msg_show:
                    self.show_and_raise()
                    return True, 0
                if msg.message == self._msg_quit:
                    self.request_quit()
                    return True, 0
            except Exception:
                pass
        return super().nativeEvent(eventType, message)
