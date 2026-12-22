#!/usr/bin/env python3
"""全知圣殿：机魂唤醒协议 · Omnissiah Sanctum Launcher — application entry point.

Run with ``pythonw.exe run_sanctum.py`` (recommended, no console window) or
``python.exe run_sanctum.py`` for debugging.  The clean runtime dependencies in
``%LOCALAPPDATA%\\OmnissiahSanctum\\pydeps`` are placed at ``sys.path[0]`` (the
project's ``.deps`` follows at index 1) before any third-party module is
imported.  pythonnet is pinned/working in that AppData runtime; the project
``.deps`` copy may be mixed and is only a secondary fallback.

The pywebview/pystray imports are deliberately delayed until :func:`main` so
``--self-test`` and backend unit tests never need to initialise WebView2 or a
tray message loop.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Path bootstrap: must happen before importing any third-party module.
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent
DEPS_DIR = PROJECT_ROOT / ".deps"


def _runtime_deps_dir() -> Path:
    """Clean runtime deps location (pywebview 6.2.1 + pythonnet 3.0.5 + netfx)."""

    override = os.environ.get("SANCTUM_PYDEPS")
    if override:
        return Path(override).expanduser()
    local_app_data = os.environ.get("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return base / "OmnissiahSanctum" / "pydeps"


RUNTIME_DEPS_DIR = _runtime_deps_dir()


def bootstrap_dependencies() -> None:
    """Place AppData pydeps at sys.path[0] and the project .deps at sys.path[1]."""

    for candidate in (DEPS_DIR, RUNTIME_DEPS_DIR):  # insert in reverse so pydeps ends up first
        text = str(candidate)
        while text in sys.path:
            sys.path.remove(text)
        sys.path.insert(0, text)


bootstrap_dependencies()

# pythonnet/.NET Framework environment: must be set before webview/clr is imported.
os.environ["COMPLUS_LoadFromRemoteSources"] = "1"
os.environ.setdefault("PYTHONNET_RUNTIME", "netfx")

APP_TITLE = "全知圣殿：机魂唤醒协议 · Omnissiah Sanctum"
AUTOPLAY_FLAG = "--autoplay-policy=no-user-gesture-required"


def configure_webview2_arguments() -> None:
    """Append the autoplay flag to WebView2 args while preserving existing ones."""

    existing = os.environ.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "").strip()
    if AUTOPLAY_FLAG in existing.split():
        return
    os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (existing + " " + AUTOPLAY_FLAG).strip()


configure_webview2_arguments()

# Standard library only from here until main()/self-test.
import json  # noqa: E402
import logging  # noqa: E402
import logging.handlers  # noqa: E402
import queue  # noqa: E402
import tempfile  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
from typing import Any  # noqa: E402

logger = logging.getLogger("sanctum.entry")


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
def _setup_logging(log_dir: Path, *, console: bool = False) -> Path:
    """Configure rotating UTF-8 logging to ``<log_dir>/sanctum.log``."""

    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = (log_dir / "sanctum.log").resolve()
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    )
    already = False
    for handler in list(root.handlers):
        if isinstance(handler, logging.handlers.RotatingFileHandler):
            try:
                if Path(handler.baseFilename).resolve() == log_path:
                    already = True
                    handler.setFormatter(formatter)
            except Exception:
                pass
    if not already:
        file_handler = logging.handlers.RotatingFileHandler(
            str(log_path), maxBytes=2_000_000, backupCount=3, encoding="utf-8", delay=False
        )
        file_handler.setLevel(logging.INFO)
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)
    if console and sys.stderr is not None:
        has_stream = any(
            isinstance(h, logging.StreamHandler)
            and not isinstance(h, logging.FileHandler)
            for h in root.handlers
        )
        if not has_stream:
            stream_handler = logging.StreamHandler()
            stream_handler.setLevel(logging.INFO)
            stream_handler.setFormatter(formatter)
            root.addHandler(stream_handler)
    logging.captureWarnings(True)
    return log_path


def _install_exception_hooks() -> None:
    previous_hook = sys.excepthook

    def _sys_hook(exc_type: Any, exc: BaseException, tb: Any) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            previous_hook(exc_type, exc, tb)
            return
        logger.critical("未捕获异常：\n%s", "".join(traceback.format_exception(exc_type, exc, tb)))
        previous_hook(exc_type, exc, tb)

    sys.excepthook = _sys_hook

    def _thread_hook(args: Any) -> None:
        if args.exc_type is SystemExit:
            return
        logger.critical(
            "线程 %s 未捕获异常：\n%s",
            getattr(args.thread, "name", "?"),
            "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)),
        )

    threading.excepthook = _thread_hook


# ---------------------------------------------------------------------------
# Self-test (headless, no webview, no network, no real data writes)
# ---------------------------------------------------------------------------
def run_self_test() -> int:
    """Exercise config, drip, manager and TTS command building in a temp root."""

    from app.paths import default_config, load_config
    from app.sanctum_api import SanctumAPI
    from app.tts_engine import MECHANICAL_FILTER, build_welcome_text

    with tempfile.TemporaryDirectory(prefix="sanctum-selftest-") as tmp:
        temp_root = Path(tmp)
        _setup_logging(temp_root / "logs")
        logger.info("开始自检（self-test）")
        api = SanctumAPI(root=temp_root, start_drip=False, prefetch=False)
        try:
            boot = api.get_bootstrap()
            manual = api.manual_drip()
            cooldown = api.manual_drip()
            log_result = api.frontend_log("info", "self-test diagnostic line")
            cfg = api.update_config({"identity": "Alpha-01", "bgm_volume": 0.22})
            checks = {
                "bootstrap": bool(boot.get("ok")),
                "drip_manual": bool(manual.get("ok")),
                "drip_cooldown": (not cooldown.get("ok")) and cooldown.get("cooldown_remaining", 0) > 0,
                "frontend_log": bool(log_result.get("ok")),
                "config_update": bool(cfg.get("ok")),
                "config_defaults": default_config()["identity"] == "Alpha-01"
                and Path(tmp, "data", "config.json").is_file()
                and load_config(temp_root)["domain"] == "逻辑铸造界",
                "welcome_text": build_welcome_text("Alpha-01", "逻辑铸造界")
                == "Alpha-01逻辑铸造界贤者，欢迎回到全知圣殿！",
                "mechanical_filter": all(
                    token in MECHANICAL_FILTER
                    for token in ("highpass", "lowpass", "bandpass", "equalizer", "aecho", "tremolo", "acrusher")
                ),
            }
            summary = {
                "ok": all(checks.values()),
                "checks": checks,
                "python": boot.get("runtime", {}).get("python"),
                "ffmpeg_available": boot.get("runtime", {}).get("ffmpeg"),
                "drip_interval_seconds": boot.get("state", {}).get("interval_seconds"),
                "orchestrators": list(boot.get("statuses", {}).keys()),
                "assets_booleans": boot.get("assets"),
                "note": "temp root; no apps launched; no project data/cache/logs touched",
            }
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            exit_code = 0 if summary["ok"] else 1
        finally:
            api.shutdown()
            # Close the temp-dir log handler before TemporaryDirectory cleanup
            # (Windows cannot delete a file that is still open).
            root_logger = logging.getLogger()
            for handler in list(root_logger.handlers):
                if isinstance(handler, logging.FileHandler):
                    try:
                        inside = Path(handler.baseFilename).resolve().is_relative_to(temp_root.resolve())
                    except Exception:
                        inside = False
                    if inside:
                        root_logger.removeHandler(handler)
                        try:
                            handler.close()
                        except Exception:
                            pass
        return exit_code


# ---------------------------------------------------------------------------
# Tray icon
# ---------------------------------------------------------------------------
def _make_cog_image() -> Any:
    """Draw a small gold/red cog icon at runtime with Pillow (no asset needed)."""

    import math

    from PIL import Image, ImageDraw

    scale = 4  # supersample then downscale for smooth edges
    size = 64
    canvas = size * scale
    image = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    center = canvas / 2.0
    teeth = 10
    outer = canvas * 0.46
    root = canvas * 0.365
    gold = (201, 164, 92, 255)
    gold_dark = (126, 92, 46, 255)
    deep_red = (92, 20, 24, 255)
    bright_red = (156, 42, 42, 255)
    near_black = (22, 13, 13, 255)
    step = 2.0 * math.pi / teeth
    points: list[tuple[float, float]] = []
    for i in range(teeth):
        base = i * step - math.pi / 2.0
        for frac, radius in ((0.00, root), (0.10, outer), (0.40, outer), (0.50, root)):
            angle = base + frac * step
            points.append((center + radius * math.cos(angle), center + radius * math.sin(angle)))
        # small arc along the root circle between teeth
        angle = base + 0.68 * step
        points.append((center + root * math.cos(angle), center + root * math.sin(angle)))
    draw.polygon(points, fill=gold, outline=gold_dark)
    draw.ellipse(
        (center - root, center - root, center + root, center + root), fill=gold, outline=gold_dark, width=scale
    )
    r1 = canvas * 0.265
    draw.ellipse((center - r1, center - r1, center + r1, center + r1), fill=near_black)
    r2 = canvas * 0.215
    draw.ellipse((center - r2, center - r2, center + r2, center + r2), fill=deep_red)
    r3 = canvas * 0.165
    draw.ellipse((center - r3, center - r3, center + r3, center + r3), fill=bright_red)
    r4 = canvas * 0.09
    draw.ellipse((center - r4, center - r4, center + r4, center + r4), fill=gold, outline=gold_dark, width=scale)
    r5 = canvas * 0.038
    draw.ellipse((center - r5, center - r5, center + r5, center + r5), fill=near_black)
    return image.resize((size, size), Image.Resampling.LANCZOS)


class _UiBridge:
    """Thread-safe bridge between tray/single-instance threads and the window."""

    def __init__(self, api: Any, window: Any) -> None:
        self.api = api
        self.window = window
        self.queue: "queue.Queue[tuple[str, Any]]" = queue.Queue()
        self.stop_event = threading.Event()
        self.closing_allowed = threading.Event()
        self.tray_state: dict[str, Any] = {"icon": None, "available": False}
        self.threads: list[threading.Thread] = []
        logger.debug("UI bridge ready")

    # -- window events -------------------------------------------------
    def on_closing(self) -> bool:
        """Hide to tray on close; only a tray '退出' or no-tray fallback exits."""

        if self.closing_allowed.is_set():
            return True  # allow the real close
        if not self.tray_state.get("available"):
            # No tray icon to restore from: do not trap the user with a hidden window.
            self.closing_allowed.set()
            return True
        try:
            self.window.hide()
            logger.info("窗口关闭请求 -> 已隐藏至系统托盘")
            return False  # cancel the close
        except Exception:
            logger.exception("隐藏窗口失败，允许正常关闭")
            self.closing_allowed.set()
            return True

    # -- command sources (tray thread, watcher thread) -----------------
    def request_show(self, *_args: Any) -> None:
        self.queue.put(("show", None))

    def request_exit(self, *_args: Any) -> None:
        self.queue.put(("exit", None))

    def tray_manual_drip(self, icon: Any = None, _item: Any = None) -> None:
        """Tray menu action: add one manual drop and show a balloon notification."""

        try:
            result = self.api.manual_drip()
            state = result.get("state", {}) if isinstance(result, dict) else {}
            if result.get("ok"):
                message = (
                    f"圣油已滴注：+1 滴（本次运行 {state.get('session_drops', '?')} 滴，"
                    f"累计 {state.get('total_drops', '?')} 滴）"
                )
            else:
                message = str(
                    result.get("error")
                    or f"圣油尚温，请稍候 {float(result.get('cooldown_remaining', 0)):.1f} 秒"
                )
            logger.info("托盘手动滴注：%s", "成功" if result.get("ok") else message)
            if icon is not None:
                try:
                    icon.notify(message, "全知圣殿")
                except Exception:
                    logger.debug("托盘气泡通知不可用", exc_info=True)
        except Exception:
            logger.exception("托盘手动滴注失败")

    # -- UI command pump ----------------------------------------------
    def pump(self) -> None:
        logger.debug("UI 命令泵已启动")
        while not self.stop_event.is_set():
            try:
                command, _payload = self.queue.get(timeout=0.1)
            except queue.Empty:
                continue
            except Exception:
                logger.exception("UI 命令队列异常")
                continue
            if command == "show":
                self._show_window()
            elif command == "exit":
                self._exit()
                break

    def _show_window(self) -> None:
        self.closing_allowed.clear()
        try:
            self.window.show()
            logger.info("已响应显示请求：window.show()")
        except Exception:
            logger.exception("显示窗口失败")
        try:
            self.window.restore()
        except Exception:
            logger.debug("恢复窗口状态失败（可能已处于正常状态）", exc_info=True)

    def _exit(self) -> None:
        logger.info("收到退出请求：正在关闭窗口与后台服务")
        self.closing_allowed.set()
        try:
            self.window.destroy()
        except Exception:
            logger.exception("销毁窗口失败")
        try:
            self.api.shutdown()
        except Exception:
            logger.exception("关闭 API 失败")
        self.stop_event.set()


def _start_tray(bridge: _UiBridge) -> None:
    """Create the pystray icon in a daemon thread; failures just disable tray mode."""

    import pystray

    image = _make_cog_image()

    def _show(icon: Any, item: Any) -> None:
        bridge.request_show()

    def _manual(icon: Any, item: Any) -> None:
        bridge.tray_manual_drip(icon, item)

    def _exit(icon: Any, item: Any) -> None:
        bridge.request_exit()

    menu = pystray.Menu(
        pystray.MenuItem("显示全知圣殿", _show, default=True),
        pystray.MenuItem("手动滴注圣油 (+1 滴)", _manual),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("退出", _exit),
    )
    icon = pystray.Icon("OmnissiahSanctum", image, APP_TITLE, menu)
    bridge.tray_state["icon"] = icon

    def _setup(icon_obj: Any) -> None:
        try:
            icon_obj.visible = True
        except Exception:
            logger.exception("设置托盘图标可见失败")
        bridge.tray_state["available"] = True
        logger.info("系统托盘图标已就绪")

    def _run() -> None:
        try:
            icon.run(setup=_setup)
        except Exception:
            logger.exception("系统托盘线程异常退出，窗口关闭将改为直接退出")
            bridge.tray_state["available"] = False

    thread = threading.Thread(target=_run, name="SanctumTray", daemon=True)
    bridge.threads.append(thread)
    thread.start()


def _start_single_instance_watcher(bridge: _UiBridge, instance: Any) -> None:
    def _watch() -> None:
        while not bridge.stop_event.is_set():
            try:
                if instance.wait_for_show(200):
                    logger.info("收到第二实例的显示请求")
                    bridge.request_show()
            except Exception:
                logger.exception("单实例显示事件监听异常")
                time.sleep(0.25)

    thread = threading.Thread(target=_watch, name="SanctumShowWatcher", daemon=True)
    bridge.threads.append(thread)
    thread.start()


# ---------------------------------------------------------------------------
# GUI entry
# ---------------------------------------------------------------------------
def _run_gui() -> int:
    # Imported here so module import stays lightweight and headless-safe.
    from app.sanctum_api import SanctumAPI
    from app.winutil import SingleInstance, set_dpi_awareness, show_error_box

    log_path = _setup_logging(PROJECT_ROOT / "logs", console=True)
    logger.info("========== Omnissiah Sanctum 启动 ==========")
    logger.info("Python %s | log=%s", sys.version.split()[0], log_path)

    instance = SingleInstance()
    if instance.already_running:
        logger.info("已有实例正在运行，已请求其显示窗口，本进程退出")
        instance.close()
        return 0
    if instance.error:
        logger.warning("单实例保护不可用：%s", instance.error)

    api: Any = None
    window: Any = None
    bridge: _UiBridge | None = None
    static_server: Any = None
    exit_code = 1
    try:
        set_dpi_awareness()
        import webview  # delayed heavy import (initialises pythonnet/.NET on Windows)

        index_path = (PROJECT_ROOT / "web" / "index.html").resolve()
        if not index_path.is_file():
            raise FileNotFoundError(f"未找到界面文件：{index_path}")

        # pywebview 6 serves local file URLs with web/ as the web root, which
        # breaks the frontend's shared "../assets/..." paths.  Serve the project
        # root ourselves (web/ + assets/ only) over loopback instead.
        from app.static_server import SanctumStaticServer

        static_server = SanctumStaticServer(PROJECT_ROOT)
        static_server.start()
        page_url = static_server.page_url("web/index.html")

        api = SanctumAPI(root=PROJECT_ROOT, prefetch=True)

        window = webview.create_window(
            APP_TITLE,
            url=page_url,
            js_api=api,
            width=1440,
            height=900,
            min_size=(1100, 720),
            background_color="#0B0A0A",
            text_select=True,
            confirm_close=False,
        )
        if window is None:
            raise RuntimeError("pywebview 未能创建窗口")

        bridge = _UiBridge(api, window)

        # Closing the window hides it to the tray instead of exiting.
        try:
            window.events.closing += bridge.on_closing
        except Exception:
            logger.exception("注册窗口关闭事件失败")

        def _after_start(win: Any) -> None:
            logger.info("GUI 循环已启动，准备托盘与单实例监听")
            try:
                _start_tray(bridge)  # type: ignore[arg-type]
            except Exception:
                logger.exception("系统托盘初始化失败：关闭窗口将直接退出")
                bridge.tray_state["available"] = False  # type: ignore[union-attr]
            _start_single_instance_watcher(bridge, instance)  # type: ignore[arg-type]
            pump_thread = threading.Thread(target=bridge.pump, name="SanctumUiPump", daemon=True)  # type: ignore[union-attr]
            bridge.threads.append(pump_thread)  # type: ignore[union-attr]
            pump_thread.start()

        storage_path = PROJECT_ROOT / "data" / "webview"
        try:
            storage_path.mkdir(parents=True, exist_ok=True)
        except OSError:
            logger.warning("无法预先创建 WebView2 存储目录：%s", storage_path, exc_info=True)

        logger.info("启动 pywebview：gui=edgechromium, url=%s", page_url)
        webview.start(
            func=_after_start,
            args=(window,),
            gui="edgechromium",
            debug=False,
            private_mode=False,
            storage_path=str(storage_path),
        )
        exit_code = 0
    except KeyboardInterrupt:
        logger.info("收到 KeyboardInterrupt，退出")
        exit_code = 0
    except Exception as exc:
        logger.critical("启动或运行失败：%s", exc, exc_info=True)
        message = (
            "全知圣殿启动失败：\n\n"
            f"{type(exc).__name__}: {exc}\n\n"
            f"详细日志：{log_path}\n"
            "常见原因：WebView2 Runtime 缺失，或 .deps 中的 pywebview/pythonnet 运行时不可用。"
        )
        if sys.stderr is None and "--no-error-dialog" not in sys.argv:
            try:
                show_error_box(APP_TITLE, message)
            except Exception:
                pass
        else:
            try:
                print(message, file=sys.stderr)
            except Exception:
                pass
        exit_code = 1
    finally:
        if bridge is not None:
            bridge.stop_event.set()
        if api is not None:
            try:
                api.shutdown()
            except Exception:
                logger.exception("退出时关闭 API 失败")
        if bridge is not None:
            icon = bridge.tray_state.get("icon")
            if icon is not None:
                try:
                    icon.stop()
                except Exception:
                    logger.debug("停止托盘图标失败", exc_info=True)
            for thread in bridge.threads:
                try:
                    if thread.is_alive() and thread is not threading.current_thread():
                        thread.join(timeout=1.0)
                except Exception:
                    pass
        if static_server is not None:
            try:
                static_server.stop()
            except Exception:
                logger.debug("停止本地静态资源服务失败", exc_info=True)
        try:
            instance.close()
        except Exception:
            pass
        logger.info("========== Omnissiah Sanctum 已退出 (code=%s) ==========", exit_code)
        logging.shutdown()
    return exit_code


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--self-test" in args:
        try:
            return run_self_test()
        except Exception:
            traceback.print_exc()
            return 1
    return _run_gui()


if __name__ == "__main__":
    sys.exit(main())
