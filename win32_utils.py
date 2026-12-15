"""Native Windows 11 Win32 API utilities using ctypes (standard library only).

Provides:
- Single-instance Named Mutex (zero TCP/UDP sockets, zero network ports).
- Custom registered Window Messages for bring-to-front and clean surgical shutdown.
- Always-on-Top reinforcement via SetWindowPos(HWND_TOPMOST).
- Non-invasive global hotkey via RegisterHotKey (listens ONLY to one combo).
- Anti-PID-reuse metadata verification (PID + process creation FILETIME + exe path).
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

WORKSPACE_DIR = Path(__file__).resolve().parent
PID_FILE = WORKSPACE_DIR / "clock.pid"

# Unique identifiers scoped strictly to this clock application
MUTEX_NAME = "Local\\DesktopClockOverlay_Win11_Mutex_7d4a9e1c"
WINDOW_TITLE = "DesktopClockOverlay_Win11_MainWindow_7d4a9e1c"
MSG_SHOW_NAME = "DesktopClockOverlay_Win11_ShowAndRaise_7d4a9e1c"
MSG_QUIT_NAME = "DesktopClockOverlay_Win11_CleanShutdown_7d4a9e1c"

# Global hotkey: Ctrl + Alt + Shift + O (non-invasive RegisterHotKey)
HOTKEY_ID = 0x434C
HOTKEY_LABEL = "Ctrl+Alt+Shift+O"
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
VK_O = 0x4F
WM_HOTKEY = 0x0312

# Win32 constants
ERROR_ALREADY_EXISTS = 183
HWND_TOPMOST = -1
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
SW_RESTORE = 9
SW_SHOWNOACTIVATE = 4
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
STILL_ACTIVE = 259

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)

# Function prototypes for 64-bit safety
kernel32.CreateMutexW.argtypes = [wt.LPVOID, wt.BOOL, wt.LPCWSTR]
kernel32.CreateMutexW.restype = wt.HANDLE

kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.CloseHandle.restype = wt.BOOL

kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE

kernel32.GetCurrentProcess.argtypes = []
kernel32.GetCurrentProcess.restype = wt.HANDLE

kernel32.GetProcessTimes.argtypes = [
    wt.HANDLE,
    ctypes.POINTER(wt.FILETIME),
    ctypes.POINTER(wt.FILETIME),
    ctypes.POINTER(wt.FILETIME),
    ctypes.POINTER(wt.FILETIME),
]
kernel32.GetProcessTimes.restype = wt.BOOL

kernel32.QueryFullProcessImageNameW.argtypes = [
    wt.HANDLE,
    wt.DWORD,
    wt.LPWSTR,
    ctypes.POINTER(wt.DWORD),
]
kernel32.QueryFullProcessImageNameW.restype = wt.BOOL

kernel32.GetExitCodeProcess.argtypes = [wt.HANDLE, ctypes.POINTER(wt.DWORD)]
kernel32.GetExitCodeProcess.restype = wt.BOOL

user32.RegisterWindowMessageW.argtypes = [wt.LPCWSTR]
user32.RegisterWindowMessageW.restype = wt.UINT

user32.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
user32.FindWindowW.restype = wt.HWND

user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.PostMessageW.restype = wt.BOOL

user32.SetWindowPos.argtypes = [
    wt.HWND,
    wt.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wt.UINT,
]
user32.SetWindowPos.restype = wt.BOOL

user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.ShowWindow.restype = wt.BOOL

user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD

user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int

user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
user32.RegisterHotKey.restype = wt.BOOL

user32.UnregisterHotKey.argtypes = [wt.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wt.BOOL


def get_registered_messages() -> tuple[int, int]:
    """Return (msg_show, msg_quit) Windows message IDs."""
    msg_show = int(user32.RegisterWindowMessageW(MSG_SHOW_NAME))
    msg_quit = int(user32.RegisterWindowMessageW(MSG_QUIT_NAME))
    return msg_show, msg_quit


class SingleInstanceGuard:
    """Win32 Named Mutex single-instance guard (zero network ports)."""

    def __init__(self, name: str = MUTEX_NAME) -> None:
        self._name = name
        self._handle: Optional[int] = None
        self.already_running: bool = False

    def acquire(self) -> bool:
        """Try to acquire the app-specific mutex. Returns True if we are the sole instance."""
        ctypes.set_last_error(0)
        handle = kernel32.CreateMutexW(None, False, self._name)
        err = ctypes.get_last_error()
        if not handle:
            return False
        self._handle = int(handle)
        if err == ERROR_ALREADY_EXISTS:
            self.already_running = True
            return False
        self.already_running = False
        return True

    def release(self) -> None:
        if self._handle:
            kernel32.CloseHandle(self._handle)
            self._handle = None


def _filetime_to_int(ft: wt.FILETIME) -> int:
    return (int(ft.dwHighDateTime) << 32) | int(ft.dwLowDateTime)


def get_process_creation_time(pid: Optional[int] = None) -> Optional[int]:
    """Return immutable 64-bit Win32 FILETIME creation timestamp for a process."""
    if pid is None:
        handle = kernel32.GetCurrentProcess()
        close_after = False
    else:
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not handle:
            return None
        close_after = True

    try:
        creation = wt.FILETIME()
        exit_t = wt.FILETIME()
        kernel_t = wt.FILETIME()
        user_t = wt.FILETIME()
        ok = kernel32.GetProcessTimes(
            handle,
            ctypes.byref(creation),
            ctypes.byref(exit_t),
            ctypes.byref(kernel_t),
            ctypes.byref(user_t),
        )
        if not ok:
            return None
        return _filetime_to_int(creation)
    finally:
        if close_after and handle:
            kernel32.CloseHandle(handle)


def get_process_image_path(pid: int) -> Optional[str]:
    """Return full executable path for a running PID, or None if inaccessible/dead."""
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        return None
    try:
        buf_len = wt.DWORD(1024)
        buf = ctypes.create_unicode_buffer(buf_len.value)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(buf_len)):
            return buf.value
        return None
    finally:
        kernel32.CloseHandle(handle)


def is_pid_running(pid: int) -> bool:
    """Check if a specific PID is still active."""
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        return False
    try:
        code = wt.DWORD(0)
        if kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return code.value == STILL_ACTIVE
        return False
    finally:
        kernel32.CloseHandle(handle)


def write_pid_metadata(hwnd: int, pid_file: Path = PID_FILE) -> None:
    """Write local PID metadata inside the workspace for anti-PID-reuse verification."""
    pid = os.getpid()
    ppid = os.getppid()
    creation_time = get_process_creation_time(None)
    parent_creation_time = get_process_creation_time(ppid)
    image_path = get_process_image_path(pid)
    parent_image_path = get_process_image_path(ppid)
    data = {
        "app": "DesktopClockOverlay",
        "pid": pid,
        "parent_pid": ppid,
        "hwnd": int(hwnd),
        "window_title": WINDOW_TITLE,
        "venv_executable": str(Path(sys.executable).resolve()),
        "image_path": str(Path(image_path).resolve()) if image_path else "",
        "parent_image_path": str(Path(parent_image_path).resolve()) if parent_image_path else "",
        "script": str((WORKSPACE_DIR / "main.py").resolve()),
        "workspace": str(WORKSPACE_DIR.resolve()),
        "creation_time_filetime": creation_time,
        "parent_creation_time_filetime": parent_creation_time,
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    tmp = pid_file.with_suffix(".pid.tmp")
    try:
        tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, pid_file)
    except OSError:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def remove_pid_metadata(pid_file: Path = PID_FILE) -> None:
    """Remove clock.pid only if it belongs to this process (or is unreadable)."""
    if not pid_file.exists():
        return
    try:
        raw = json.loads(pid_file.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and raw.get("pid") not in (None, os.getpid()):
            return
    except (OSError, ValueError):
        pass
    try:
        pid_file.unlink(missing_ok=True)
    except OSError:
        pass


def notify_existing_instance_show() -> bool:
    """Ask an already-running clock instance to show itself and raise to topmost."""
    msg_show, _ = get_registered_messages()
    hwnd = user32.FindWindowW(None, WINDOW_TITLE)
    if hwnd:
        return bool(user32.PostMessageW(hwnd, msg_show, 0, 0))
    return False


def enforce_topmost(hwnd: int, show: bool = False) -> None:
    """Reinforce HWND_TOPMOST without stealing focus from user applications."""
    if not hwnd:
        return
    flags = SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
    if show:
        flags |= SWP_SHOWWINDOW
    user32.SetWindowPos(
        wt.HWND(int(hwnd)),
        wt.HWND(HWND_TOPMOST),
        0,
        0,
        0,
        0,
        flags,
    )


def bring_to_front_topmost(hwnd: int) -> None:
    """Show the clock window and place it reliably above all other Windows 11 windows."""
    if not hwnd:
        return
    user32.ShowWindow(wt.HWND(int(hwnd)), SW_SHOWNOACTIVATE)
    enforce_topmost(hwnd, show=True)


def register_toggle_hotkey(hwnd: int) -> bool:
    """Register Ctrl+Alt+Shift+O via Win32 RegisterHotKey (no keyboard hooks)."""
    if not hwnd:
        return False
    mods = MOD_CONTROL | MOD_ALT | MOD_SHIFT | MOD_NOREPEAT
    return bool(user32.RegisterHotKey(wt.HWND(int(hwnd)), HOTKEY_ID, mods, VK_O))


def unregister_toggle_hotkey(hwnd: int) -> None:
    if hwnd:
        user32.UnregisterHotKey(wt.HWND(int(hwnd)), HOTKEY_ID)


def _is_path_inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def verify_pid_metadata(meta: dict, workspace_dir: Path = WORKSPACE_DIR) -> tuple[bool, str]:
    """Multi-layer verification that a PID in clock.pid truly belongs to THIS clock instance.

    Prevents PID-reuse hazards and guarantees no other Python server is ever touched.
    """
    try:
        pid = int(meta["pid"])
    except (KeyError, TypeError, ValueError):
        return False, "PID non valido nei metadati."

    if pid <= 0 or pid == os.getpid():
        return False, "PID non valido."

    if not is_pid_running(pid):
        return False, f"Il processo PID {pid} non e' piu' in esecuzione."

    # 1. Verify immutable Win32 process creation FILETIME (strict anti PID-reuse)
    expected_ct = meta.get("creation_time_filetime")
    actual_ct = get_process_creation_time(pid)
    if expected_ct is None or actual_ct is None:
        return False, "Impossibile verificare il timestamp di creazione del PID. Nessuna azione eseguita."
    if int(expected_ct) != int(actual_ct):
        return (
            False,
            "Timestamp di creazione non corrispondente (PID riutilizzato da Windows). Nessuna azione eseguita.",
        )

    # 2. Verify actual OS process image path matches recorded image_path
    actual_img = get_process_image_path(pid)
    expected_img = meta.get("image_path")
    if not actual_img or not expected_img:
        return False, "Impossibile verificare l'eseguibile del PID. Nessuna azione eseguita."
    if Path(actual_img).resolve() != Path(expected_img).resolve():
        return False, "Percorso eseguibile diverso da quello registrato. Nessuna azione eseguita."

    # 3. Verify workspace .venv ownership (either direct .venv exe or .venv parent launcher stub)
    venv_scripts = (workspace_dir / ".venv" / "Scripts").resolve()
    venv_verified = _is_path_inside(Path(actual_img), venv_scripts)
    if not venv_verified:
        ppid = meta.get("parent_pid")
        expected_parent_ct = meta.get("parent_creation_time_filetime")
        if isinstance(ppid, int) and ppid > 0 and is_pid_running(ppid):
            actual_parent_img = get_process_image_path(ppid)
            actual_parent_ct = get_process_creation_time(ppid)
            if (
                actual_parent_img
                and _is_path_inside(Path(actual_parent_img), venv_scripts)
                and expected_parent_ct is not None
                and actual_parent_ct is not None
                and int(expected_parent_ct) == int(actual_parent_ct)
            ):
                venv_verified = True

    # 4. Verify recorded workspace script matches THIS workspace
    expected_script = (workspace_dir / "main.py").resolve()
    recorded_script = meta.get("script")
    if not recorded_script or Path(recorded_script).resolve() != expected_script:
        return False, "Il file clock.pid non appartiene a questa cartella workspace."

    # 5. Also verify dedicated window ownership if HWND is alive
    recorded_hwnd = int(meta.get("hwnd") or 0)
    hwnd_verified = False
    if recorded_hwnd:
        owner_pid = wt.DWORD(0)
        user32.GetWindowThreadProcessId(wt.HWND(recorded_hwnd), ctypes.byref(owner_pid))
        title_buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(wt.HWND(recorded_hwnd), title_buf, 256)
        if owner_pid.value == pid and title_buf.value == WINDOW_TITLE:
            hwnd_verified = True

    if not (venv_verified or hwnd_verified):
        return (
            False,
            "Verifica incrociata (.venv / finestra dedicata) non superata. Nessuna azione eseguita.",
        )

    return True, "Processo orologio verificato con successo."


def request_clean_shutdown(workspace_dir: Path = WORKSPACE_DIR, timeout_sec: float = 4.0) -> int:
    """Surgically and cleanly shut down ONLY this workspace's running clock instance.

    Returns:
      0 -> Cleanly shut down (or already stopped).
      2 -> Process verified, clean signal sent, still running after timeout (caller may check).
      3 -> Verification mismatch (refused to touch unrelated process).
    """
    pid_file = workspace_dir / "clock.pid"
    if not pid_file.is_file():
        print("[INFO] File clock.pid non trovato: l'orologio non risulta in esecuzione.")
        return 0

    try:
        meta = json.loads(pid_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"[AVVISO] Impossibile leggere clock.pid ({exc}). Nessun processo toccato.")
        return 3

    pid = meta.get("pid")
    ok, reason = verify_pid_metadata(meta, workspace_dir)
    if not ok:
        print(f"[SICUREZZA] {reason}")
        # If the recorded PID is simply not running anymore, clean up stale pid file
        if isinstance(pid, int) and not is_pid_running(pid):
            try:
                pid_file.unlink(missing_ok=True)
                print("[INFO] Rimosso file clock.pid obsoleto.")
            except OSError:
                pass
            return 0
        return 3

    # Locate the exact clock window and verify its owning PID & title before posting MSG_QUIT
    _, msg_quit = get_registered_messages()
    target_hwnd = 0

    recorded_hwnd = int(meta.get("hwnd") or 0)
    if recorded_hwnd:
        owner_pid = wt.DWORD(0)
        user32.GetWindowThreadProcessId(wt.HWND(recorded_hwnd), ctypes.byref(owner_pid))
        title_buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(wt.HWND(recorded_hwnd), title_buf, 256)
        if owner_pid.value == int(pid) and title_buf.value == WINDOW_TITLE:
            target_hwnd = recorded_hwnd

    if not target_hwnd:
        found = user32.FindWindowW(None, WINDOW_TITLE)
        if found:
            owner_pid = wt.DWORD(0)
            user32.GetWindowThreadProcessId(wt.HWND(found), ctypes.byref(owner_pid))
            if owner_pid.value == int(pid):
                target_hwnd = int(found)

    if not target_hwnd:
        print("[AVVISO] Finestra dell'orologio non trovata per il PID verificato.")
        return 2

    print(f"[INFO] Invio segnale di chiusura pulita all'orologio (PID {pid})...")
    user32.PostMessageW(wt.HWND(target_hwnd), msg_quit, 0, 0)

    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        if not is_pid_running(int(pid)):
            try:
                pid_file.unlink(missing_ok=True)
            except OSError:
                pass
            print("[OK] Orologio chiuso in modo pulito.")
            return 0
        time.sleep(0.1)

    print(f"[AVVISO] L'orologio (PID {pid}) non ha completato la chiusura entro {timeout_sec:.1f}s.")
    return 2
