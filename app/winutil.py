"""Small Windows helpers: DPI awareness, single-instance guard, error boxes.

No registry writes, no autostart changes and no file deletions live here.
All functions degrade gracefully on non-Windows platforms or when a Win32 call
is unavailable.
"""

from __future__ import annotations

import ctypes
import logging
import os
import time

logger = logging.getLogger("sanctum.winutil")

SINGLE_INSTANCE_MUTEX = r"Local\OmnissiahSanctum.SingleInstance.v1"
SHOW_WINDOW_EVENT = r"Local\OmnissiahSanctum.ShowWindow.v1"

_ERROR_ALREADY_EXISTS = 183
_EVENT_MODIFY_STATE = 0x0002
_WAIT_OBJECT_0 = 0x00000000
_MB_ICONERROR = 0x00000010


def set_dpi_awareness() -> bool:
    """Best-effort per-monitor DPI awareness for crisp UI on HiDPI displays."""

    if os.name != "nt":
        return False
    try:
        # PROCESS_PER_MONITOR_DPI_AWARE (2) via shcore (Windows 8.1+)
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return True
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
            return True
        except Exception as exc:
            logger.debug("无法设置 DPI 感知：%s", exc)
            return False


class SingleInstance:
    """Named-mutex single instance guard with an event to show the window.

    The first process creates ``Local\\OmnissiahSanctum.SingleInstance.v1`` and
    ``Local\\OmnissiahSanctum.ShowWindow.v1``.  A second process detects the
    existing mutex, signals the event (retrying briefly in case the first
    process is still starting), and should exit.  The first process can watch
    :meth:`wait_for_show` from a background thread.
    """

    def __init__(
        self,
        mutex_name: str = SINGLE_INSTANCE_MUTEX,
        event_name: str = SHOW_WINDOW_EVENT,
    ) -> None:
        self.mutex_name = mutex_name
        self.event_name = event_name
        self.already_running = False
        self.supported = os.name == "nt"
        self.error: str | None = None
        self._k32: object | None = None
        self._mutex: int | None = None
        self._event: int | None = None
        self._closed = False
        if os.name == "nt":
            self._acquire()

    # ------------------------------------------------------------------
    def _load_kernel32(self) -> object:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        k32.CreateMutexW.restype = ctypes.c_void_p
        k32.CreateEventW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_bool, ctypes.c_wchar_p]
        k32.CreateEventW.restype = ctypes.c_void_p
        k32.OpenEventW.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_wchar_p]
        k32.OpenEventW.restype = ctypes.c_void_p
        k32.SetEvent.argtypes = [ctypes.c_void_p]
        k32.SetEvent.restype = ctypes.c_int
        k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        k32.WaitForSingleObject.restype = ctypes.c_uint32
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        k32.CloseHandle.restype = ctypes.c_int
        return k32

    def _acquire(self) -> None:
        try:
            k32 = self._load_kernel32()
            self._k32 = k32
            handle = k32.CreateMutexW(None, False, self.mutex_name)
            last_error = ctypes.get_last_error()
            if not handle:
                raise OSError(f"CreateMutexW 失败（WinError {last_error}）")
            if last_error == _ERROR_ALREADY_EXISTS:
                self.already_running = True
                k32.CloseHandle(handle)
                # The primary instance owns the mutex and the show event.
                logger.info("检测到已运行的全知圣殿实例，通知其显示窗口")
                self.signal_existing()
                return
            self._mutex = handle
            event = k32.CreateEventW(None, False, False, self.event_name)
            if event:
                self._event = event
            else:
                self.error = f"CreateEventW 失败（WinError {ctypes.get_last_error()}）"
                logger.warning(self.error)
        except Exception as exc:
            self.error = str(exc)
            logger.exception("单实例保护初始化失败（将按普通启动继续）")
            self.already_running = False

    def signal_existing(self, attempts: int = 5, delay_seconds: float = 0.05) -> bool:
        """Signal the primary instance's show event (secondary instance only)."""

        if not self.supported or self._k32 is None:
            return False
        k32 = self._k32
        for attempt in range(max(1, attempts)):
            try:
                event = k32.OpenEventW(_EVENT_MODIFY_STATE, False, self.event_name)
                if event:
                    try:
                        return bool(k32.SetEvent(event))
                    finally:
                        k32.CloseHandle(event)
            except Exception as exc:
                logger.warning("发送显示事件失败：%s", exc)
                return False
            if attempt < attempts - 1:
                time.sleep(delay_seconds)
        logger.warning("未找到主实例的显示事件（%s）", self.event_name)
        return False

    def wait_for_show(self, timeout_ms: int = 200) -> bool:
        """Block up to *timeout_ms* waiting for a show request from another instance."""

        if not self.supported or self._k32 is None or self._event is None:
            time.sleep(max(0.0, timeout_ms / 1000.0))
            return False
        try:
            result = self._k32.WaitForSingleObject(self._event, max(0, int(timeout_ms)))
            return result == _WAIT_OBJECT_0
        except Exception as exc:
            logger.debug("等待显示事件失败：%s", exc)
            time.sleep(min(0.2, max(0.0, timeout_ms / 1000.0)))
            return False

    def close(self) -> None:
        """Close owned Win32 handles (idempotent)."""

        if self._closed:
            return
        self._closed = True
        k32 = self._k32
        if k32 is not None:
            for attr in ("_event", "_mutex"):
                handle = getattr(self, attr)
                if handle:
                    try:
                        k32.CloseHandle(handle)
                    except Exception:
                        pass
                    setattr(self, attr, None)

    def __enter__(self) -> "SingleInstance":
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass


def show_error_box(title: str, message: str) -> None:
    """Native error dialog for pythonw startup failures (best effort)."""

    if os.name != "nt":
        return
    try:
        ctypes.windll.user32.MessageBoxW(None, str(message), str(title), _MB_ICONERROR)
    except Exception:
        logger.debug("无法显示错误对话框")
