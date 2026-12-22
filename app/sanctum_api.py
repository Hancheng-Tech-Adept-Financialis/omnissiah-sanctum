"""The synchronous, thread-safe JS API exposed to the pywebview frontend.

``SanctumAPI`` owns the config, drip timer, orchestrator manager and TTS
service.  Every public method is synchronous and returns JSON-serializable
data; pywebview marshals a returned dict to a Promise in JavaScript.
"""

from __future__ import annotations

import copy
import logging
import math
import os
import platform
import threading
from datetime import datetime
from typing import Any, Mapping

from . import paths
from .drip import DripService
from .launchers import OrchestratorManager
from .paths import (
    APP_VERSION,
    CONFIG_OWN_KEYS,
    DOMAIN_MAX_LEN,
    IDENTITY_MAX_LEN,
    MAX_TTS_FIELD_LEN,
    atomic_write_json,
)
from .tts_engine import (
    TTSService,
    build_welcome_text,
    normalize_tts_pitch,
    normalize_tts_rate,
)

logger = logging.getLogger("sanctum.api")

_LOG_LEVELS = {
    "debug": logging.DEBUG,
    "info": logging.INFO,
    "warn": logging.WARNING,
    "warning": logging.WARNING,
    "error": logging.ERROR,
    "critical": logging.CRITICAL,
}


def _coerce_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("1", "true", "yes", "on"):
            return True
        if text in ("0", "false", "no", "off", ""):
            return False
    return bool(value)


def _has_control_chars(text: str) -> bool:
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)


class SanctumAPI:
    """Backend exposed as ``window.pywebview.api``.

    Parameters
    ----------
    root:
        Project root override (used by tests to isolate data/cache/logs).
    drip_interval:
        Optional automatic drip interval override in seconds.  ``None`` lets
        ``SANCTUM_DRIP_INTERVAL`` / the 600s default apply.
    start_drip / prefetch:
        Set to ``False`` in tests to avoid background timer/network activity.
    tts, drip, manager:
        Optional injected service instances.
    """

    def __init__(
        self,
        root: str | os.PathLike[str] | None = None,
        *,
        drip_interval: float | None = None,
        start_drip: bool = True,
        prefetch: bool = True,
        tts: TTSService | None = None,
        drip: DripService | None = None,
        manager: OrchestratorManager | None = None,
        env: Mapping[str, str] | None = None,
    ) -> None:
        self.root = paths.project_root(root)
        self._env = os.environ if env is None else env
        self._lock = threading.RLock()
        self._prefetch_lock = threading.Lock()
        self._prefetch_done = threading.Event()
        self._prefetch_thread: threading.Thread | None = None
        self._prefetch_summary: dict[str, Any] | None = None
        self._closed = False

        # ------------------------------------------------------------- config
        self.config: dict[str, Any] = paths.load_config(self.root)

        # ----------------------------------------------------------------- tts
        self.tts: TTSService = tts if tts is not None else TTSService(root=self.root)

        # ---------------------------------------------------------- orchestrators
        if manager is not None:
            self.manager: OrchestratorManager = manager
            # Keep the API's config and an injected manager pointing at the same list.
            self.config["orchestrators"] = self.manager.orchestrators
        else:
            self.manager = OrchestratorManager(
                self.config,
                save=self._persist_config_unlocked,
                env=self._env,
            )
        # Ensure the config holds the manager's authoritative normalized entries.
        self.config["orchestrators"] = self.manager.orchestrators

        # ---------------------------------------------------------------- drip
        if drip is not None:
            self.drip: DripService = drip
        else:
            self.drip = DripService(
                paths.state_path(self.root),
                interval=drip_interval,
                env=self._env,
            )
        if start_drip:
            self.drip.start()

        # ------------------------------------------------------------ prefetch
        if prefetch:
            self._start_prefetch()

        logger.info(
            "SanctumAPI 已就绪：root=%s, drip_interval=%ss, prefetch=%s",
            self.root,
            self.drip.interval_seconds,
            bool(prefetch),
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _persist_config_unlocked(self) -> None:
        """Atomically write the full config (callers already hold needed locks)."""

        atomic_write_json(paths.config_path(self.root), self.config)

    def _public_config(self) -> dict[str, Any]:
        with self._lock:
            result: dict[str, Any] = {key: copy.deepcopy(self.config.get(key)) for key in CONFIG_OWN_KEYS}
            entries = [self.manager.public_entry(entry) for entry in self.manager.orchestrators]
            result["orchestrators"] = entries
            return result

    def _welcome_text_for(self, config: Mapping[str, Any] | None = None) -> str:
        cfg = config if config is not None else self._public_config()
        return build_welcome_text(cfg.get("identity", ""), cfg.get("domain", ""))

    def _tts_config_snapshot(self) -> dict[str, Any]:
        with self._lock:
            cfg = self._public_config()
        return {
            "identity": cfg["identity"],
            "domain": cfg["domain"],
            "voice": cfg["tts_voice"],
            "rate": cfg["tts_rate"],
            "pitch": cfg["tts_pitch"],
        }

    def _assets_info(self) -> tuple[dict[str, Any], dict[str, Any]]:
        flags: dict[str, Any] = {}
        urls: dict[str, Any] = {}
        images: dict[str, bool] = {}
        image_urls: dict[str, str | None] = {}
        for key, relative in paths.ASSET_FILES.items():
            exists = (self.root / relative).is_file()
            if key.startswith("images."):
                name = key.split(".", 1)[1]
                images[name] = exists
                image_urls[name] = relative if exists else None
            else:
                flags[key] = exists
                urls[key] = relative if exists else None
        flags["images"] = images
        urls["images"] = image_urls
        return flags, urls

    # ------------------------------------------------------------------
    # Prefetch
    # ------------------------------------------------------------------
    def _start_prefetch(self) -> None:
        snapshot = self._tts_config_snapshot()
        self._prefetch_done.clear()

        def _worker() -> None:
            summary: dict[str, Any]
            try:
                result = self.tts.get_welcome_audio(
                    snapshot["identity"],
                    snapshot["domain"],
                    voice=snapshot["voice"],
                    rate=snapshot["rate"],
                    pitch=snapshot["pitch"],
                )
                summary = {
                    key: result.get(key)
                    for key in ("ok", "engine", "source_engine", "hash", "cache_path", "duration_estimate", "error")
                }
                if result.get("ok"):
                    logger.info("欢迎语音预取完成：engine=%s", result.get("engine"))
                else:
                    logger.warning("欢迎语音预取失败：%s", result.get("error"))
            except Exception as exc:  # never let the daemon thread die noisily
                logger.exception("欢迎语音预取线程异常")
                summary = {"ok": False, "engine": None, "error": f"预取异常：{exc}"}
            with self._prefetch_lock:
                self._prefetch_summary = summary
            self._prefetch_done.set()

        thread = threading.Thread(target=_worker, name="SanctumTTSPrefetch", daemon=True)
        self._prefetch_thread = thread
        thread.start()

    def get_prefetch_status(self) -> dict[str, Any]:
        """Optional diagnostics helper: is the startup voice prefetch done?"""

        with self._prefetch_lock:
            summary = copy.deepcopy(self._prefetch_summary)
        return {
            "ok": True,
            "done": self._prefetch_done.is_set() if self._prefetch_thread is not None else True,
            "running": bool(self._prefetch_thread and self._prefetch_thread.is_alive()),
            "result": summary,
        }

    # ------------------------------------------------------------------
    # JS API: bootstrap / status
    # ------------------------------------------------------------------
    def get_bootstrap(self) -> dict[str, Any]:
        """Return initial config, drip state, statuses, assets and runtime info."""

        try:
            config = self._public_config()
            state = self.drip.snapshot()
            statuses = self.manager.statuses()
            assets, asset_urls = self._assets_info()
            runtime = {
                "version": APP_VERSION,
                "platform": platform.platform(),
                "tts_preferred": "edge-tts",
                "fallback": "Windows SAPI Huihui",
                "ffmpeg": bool(self.tts.ffmpeg_available),
                "python": platform.python_version(),
            }
            return {
                "ok": True,
                "config": config,
                "state": state,
                "statuses": statuses,
                "assets": assets,
                "asset_urls": asset_urls,
                "welcome_text": self._welcome_text_for(config),
                "runtime": runtime,
            }
        except Exception as exc:
            logger.exception("get_bootstrap 失败")
            return {"ok": False, "error": f"初始化界面数据失败：{exc}"}

    def refresh_statuses(self) -> dict[str, Any]:
        """Return ``{orch_id: status}`` for all orchestrators (fresh scan)."""

        return self.manager.statuses()

    def wake_orchestrator(self, orch_id: str) -> dict[str, Any]:
        """Wake an orchestrator; never waits for it to exit."""

        return self.manager.wake(orch_id)

    # ------------------------------------------------------------------
    # JS API: config
    # ------------------------------------------------------------------
    def update_config(self, patch: Any) -> dict[str, Any]:
        """Validate and persist whitelisted own fields of the configuration."""

        with self._lock:
            before = self._public_config()
            if not isinstance(patch, dict):
                return {"ok": False, "error": "配置更新必须是 JSON 对象", "config": before}

            candidate = {key: copy.deepcopy(self.config.get(key)) for key in CONFIG_OWN_KEYS}
            allowed = set(CONFIG_OWN_KEYS)
            try:
                for key, value in patch.items():
                    if key not in allowed:
                        continue  # strict whitelist: silently ignore unknown fields
                    if key == "identity":
                        if not isinstance(value, str):
                            raise ValueError("身份标识 identity 必须是字符串")
                        text = value.strip()
                        if not text:
                            raise ValueError("身份标识 identity 不能为空")
                        if len(text) > IDENTITY_MAX_LEN:
                            raise ValueError(f"身份标识最长 {IDENTITY_MAX_LEN} 个字符")
                        if _has_control_chars(text):
                            raise ValueError("身份标识不能包含换行或控制字符")
                        candidate["identity"] = text
                    elif key == "domain":
                        if not isinstance(value, str):
                            raise ValueError("领域 domain 必须是字符串")
                        text = value.strip()
                        if not text:
                            raise ValueError("领域 domain 不能为空")
                        if len(text) > DOMAIN_MAX_LEN:
                            raise ValueError(f"领域最长 {DOMAIN_MAX_LEN} 个字符")
                        if _has_control_chars(text):
                            raise ValueError("领域不能包含换行或控制字符")
                        candidate["domain"] = text
                    elif key in ("skip_bell", "bgm_enabled"):
                        if not isinstance(value, bool):
                            raise ValueError(f"{key} 必须是布尔值 true/false")
                        candidate[key] = value
                    elif key == "bgm_volume":
                        if isinstance(value, bool) or not isinstance(value, (int, float)):
                            raise ValueError("背景音量 bgm_volume 必须是 0 到 1 之间的数字")
                        try:
                            volume = float(value)
                        except (OverflowError, ValueError) as exc:
                            raise ValueError("背景音量 bgm_volume 必须是 0 到 1 之间的数字") from exc
                        if not math.isfinite(volume) or volume < 0.0 or volume > 1.0:
                            raise ValueError("背景音量 bgm_volume 必须在 0 到 1 之间")
                        candidate["bgm_volume"] = volume
                    elif key == "tts_voice":
                        if not isinstance(value, str):
                            raise ValueError("语音音色 tts_voice 必须是字符串")
                        text = value.strip()
                        if not text:
                            raise ValueError("语音音色 tts_voice 不能为空")
                        if len(text) > MAX_TTS_FIELD_LEN:
                            raise ValueError(f"语音音色最长 {MAX_TTS_FIELD_LEN} 个字符")
                        if _has_control_chars(text):
                            raise ValueError("语音音色不能包含换行或控制字符")
                        candidate["tts_voice"] = text
                    elif key == "tts_rate":
                        candidate["tts_rate"] = normalize_tts_rate(value)
                    elif key == "tts_pitch":
                        candidate["tts_pitch"] = normalize_tts_pitch(value)
            except ValueError as exc:
                return {"ok": False, "error": str(exc), "config": before}

            changed = any(candidate.get(key) != self.config.get(key) for key in CONFIG_OWN_KEYS)
            if not changed:
                return {"ok": True, "config": self._public_config(), "welcome_text": self._welcome_text_for()}

            old = {key: copy.deepcopy(self.config.get(key)) for key in CONFIG_OWN_KEYS}
            for key in CONFIG_OWN_KEYS:
                self.config[key] = candidate[key]
            try:
                self._persist_config_unlocked()
            except Exception as exc:
                for key in CONFIG_OWN_KEYS:
                    self.config[key] = old[key]
                logger.error("保存配置失败：%s", exc)
                return {
                    "ok": False,
                    "error": f"无法保存配置：{exc}",
                    "config": self._public_config(),
                }

            public = self._public_config()
            return {"ok": True, "config": public, "welcome_text": self._welcome_text_for(public)}

    def update_orchestrator(self, orch_id: str, patch: Any) -> dict[str, Any]:
        """Validate/persist an orchestrator patch; returns config + statuses."""

        with self._lock:
            try:
                result = self.manager.update(orch_id, patch)
            except Exception as exc:
                logger.exception("update_orchestrator 失败")
                return {
                    "ok": False,
                    "error": f"更新启动器配置失败：{exc}",
                    "config": self._public_config(),
                    "statuses": self.manager.statuses(),
                }
            response: dict[str, Any] = {
                "ok": bool(result.get("ok")),
                "config": self._public_config(),
                "statuses": result.get("statuses") or self.manager.statuses(),
            }
            if result.get("ok"):
                response["orchestrator"] = result.get("orchestrator")
                response["persisted"] = result.get("persisted", False)
            elif result.get("error"):
                response["error"] = result["error"]
            return response

    # ------------------------------------------------------------------
    # JS API: drip
    # ------------------------------------------------------------------
    def get_drip_state(self) -> dict[str, Any]:
        return self.drip.snapshot()

    def manual_drip(self) -> dict[str, Any]:
        """Manually add one drop (1s cooldown; does not reset auto countdown)."""

        return self.drip.manual_drip()

    # ------------------------------------------------------------------
    # JS API: welcome audio
    # ------------------------------------------------------------------
    def get_welcome_audio(self, force: Any = False) -> dict[str, Any]:
        """Synth/load the welcome greeting (cache hit unless *force* is true)."""

        snapshot = self._tts_config_snapshot()
        return self.tts.get_welcome_audio(
            snapshot["identity"],
            snapshot["domain"],
            voice=snapshot["voice"],
            rate=snapshot["rate"],
            pitch=snapshot["pitch"],
            force=_coerce_bool(force, False),
        )

    def rebuild_welcome_voice(self) -> dict[str, Any]:
        """Force a rebuild of the welcome voice and return the TTS result."""

        return self.get_welcome_audio(force=True)

    def get_welcome_text(self) -> dict[str, Any]:
        """Current greeting text without synthesizing anything."""

        return {"ok": True, "text": self._welcome_text_for()}

    # ------------------------------------------------------------------
    # JS API: diagnostics / credits
    # ------------------------------------------------------------------
    def frontend_log(self, level: Any = "info", message: Any = "") -> dict[str, Any]:
        """Append a frontend diagnostic line to ``logs/sanctum.log``."""

        level_key = str(level or "info").strip().lower()
        if level_key not in _LOG_LEVELS:
            level_key = "info"
        text = message if isinstance(message, str) else str(message)
        text = text.replace("\r\n", " ⏎ ").replace("\n", " ⏎ ").replace("\r", " ⏎ ")
        text = text[:4000]
        line = f"{datetime.now().astimezone().isoformat(timespec='seconds')} [FRONTEND] [{level_key.upper()}] {text}\n"
        path = paths.logs_dir(self.root) / "sanctum.log"
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
            try:
                os.write(fd, line.encode("utf-8", errors="replace"))
            finally:
                os.close(fd)
            return {"ok": True, "level": level_key, "path": str(path)}
        except OSError as exc:
            logger.warning("frontend_log 写入失败：%s", exc)
            return {"ok": False, "error": f"无法写入日志：{exc}"}

    def get_credits(self) -> dict[str, Any]:
        """Return the project credits document if one exists (optional helper)."""

        for name in ("CREDITS.md", "CREDITS.txt", "credits.md", "credits.txt"):
            path = self.root / name
            try:
                if path.is_file():
                    text = path.read_text(encoding="utf-8-sig", errors="replace")
                    return {"ok": True, "available": True, "path": str(path), "text": text[:200_000]}
            except OSError as exc:
                return {"ok": False, "available": False, "error": f"无法读取制作名单：{exc}", "text": ""}
        return {"ok": True, "available": False, "path": None, "text": ""}

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def shutdown(self) -> dict[str, Any]:
        """Stop background services (idempotent).  Never deletes any files."""

        self._closed = True
        try:
            self.drip.stop()
        except Exception as exc:
            logger.warning("停止滴注服务时出错：%s", exc)
        logger.info("SanctumAPI 已关闭")
        return {"ok": True}
