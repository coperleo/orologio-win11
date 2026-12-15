"""Entry point for Desktop Clock Overlay (Windows 11).

100% offline, zero network ports, single-instance via Win32 Named Mutex,
surgical PID metadata in workspace for safe shutdown without touching any other Python process.
"""

from __future__ import annotations

import atexit
import sys
from pathlib import Path

from win32_utils import (
    WORKSPACE_DIR,
    SingleInstanceGuard,
    bring_to_front_topmost,
    notify_existing_instance_show,
    remove_pid_metadata,
    request_clean_shutdown,
    write_pid_metadata,
)


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]

    # Surgical clean shutdown mode invoked by 2_Spegni_Orologio.bat
    if "--shutdown" in args:
        return request_clean_shutdown(WORKSPACE_DIR)

    # Single-instance guard via dedicated Win32 Named Mutex (no TCP/UDP ports)
    guard = SingleInstanceGuard()
    if not guard.acquire():
        notify_existing_instance_show()
        return 0

    # Import Qt only after single-instance check (keeps duplicate launch instant)
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from clock_window import ClockWindow
    from config import load_config
    from tray import ClockTrayController

    # High-DPI rounding policy for crisp multi-monitor rendering on Windows 11
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName("DesktopClockOverlay")
    app.setQuitOnLastWindowClosed(False)

    cfg = load_config()
    window = ClockWindow(cfg)
    tray = ClockTrayController(window)
    window.set_state_changed_callback(tray.refresh_menu)

    # Persist local PID metadata inside workspace (anti-PID-reuse verification)
    hwnd = int(window.winId())
    write_pid_metadata(hwnd)

    def _cleanup() -> None:
        try:
            window.cleanup_native_resources()
        except Exception:
            pass
        try:
            tray.hide()
        except Exception:
            pass
        remove_pid_metadata()
        guard.release()

    atexit.register(_cleanup)
    app.aboutToQuit.connect(_cleanup)

    window.show()
    window.raise_()
    bring_to_front_topmost(hwnd)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
