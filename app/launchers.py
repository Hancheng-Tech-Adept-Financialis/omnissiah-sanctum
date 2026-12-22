"""Detection and non-blocking wake-up of the four orchestrator applications.

Safety notes
------------
* Nothing here ever terminates, restarts or otherwise touches running apps.
* ``SANCTUM_TEST_PROTECT_IDS`` (e.g. ``dsh,claude,gemini``) makes ``wake``
  return ``status="protected"`` for those ids without launching anything.
* The actual OS launch is injectable (``launcher=...``) and process listing is
  injectable (``process_iter=...``) so unit tests never touch real apps.
"""

from __future__ import annotations

import copy
import logging
import os
import re
import subprocess
import threading
import time
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from .paths import (
    MAX_PATH_LEN,
    ORCHESTRATOR_IDS,
    atomic_write_json,
    merge_orchestrators,
    normalize_process_names,
)

try:  # psutil is optional at import time so unit tests can inject a fake lister
    import psutil  # type: ignore
except Exception:  # pragma: no cover - exercised only without psutil installed
    psutil = None  # type: ignore[assignment]

logger = logging.getLogger("sanctum.launchers")

PROTECT_ENV = "SANCTUM_TEST_PROTECT_IDS"
VALID_KINDS = ("exe", "msix")
UPDATABLE_FIELDS = ("kind", "path", "app_id", "process_names")
APP_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}![A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def _casefold(value: Any) -> str:
    return value.strip().casefold() if isinstance(value, str) else ""


def _basename(value: Any) -> str:
    if not isinstance(value, str) or not value:
        return ""
    # Windows paths may appear even when running tests on another OS.
    return value.replace("\\", "/").rsplit("/", 1)[-1].strip()


def _explorer_path() -> str:
    system_root = os.environ.get("SystemRoot") or r"C:\Windows"
    candidate = os.path.join(system_root, "explorer.exe")
    return candidate if os.path.isfile(candidate) else "explorer.exe"


def default_launch(plan: Mapping[str, Any]) -> subprocess.Popen[Any]:
    """Launch a prepared plan without waiting for the target application.

    ``exe`` targets are started directly as detached GUI processes.  ``msix``
    targets go through Explorer's ``shell:AppsFolder\\<AppID>`` activation,
    which is the supported way to activate packaged apps from a desktop app.
    """

    argv = list(plan["argv"])
    kind = plan["kind"]
    kwargs: dict[str, Any] = {"close_fds": True}
    if os.name == "nt":
        if kind == "msix":
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            )
        else:
            flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            )
        kwargs["creationflags"] = flags
        kwargs["stdin"] = subprocess.DEVNULL
        kwargs["stdout"] = subprocess.DEVNULL
        kwargs["stderr"] = subprocess.DEVNULL
    if plan.get("cwd"):
        kwargs["cwd"] = plan["cwd"]
    return subprocess.Popen(argv, **kwargs)


class OrchestratorManager:
    """Owns orchestrator configuration entries and their live statuses.

    Parameters
    ----------
    config:
        The full config dict (kept by reference and mutated in place) or a
        list of orchestrator entries.  The manager exposes its authoritative
        list as ``manager.orchestrators``.
    config_path:
        Optional path used to persist the config on ``update`` when no
        ``save`` callback is supplied.
    save:
        Optional zero-argument persistence callback.  The API passes one that
        writes the whole config.json atomically.
    launcher:
        Callable receiving a launch plan; defaults to :func:`default_launch`.
    process_iter:
        Callable returning process objects/dicts (psutil-like).  Defaults to
        ``psutil.process_iter(["pid", "name", "exe"])``.
    env:
        Environment mapping for ``SANCTUM_TEST_PROTECT_IDS`` (defaults to
        ``os.environ`` and is read fresh on every wake call).
    post_launch_wait / post_launch_poll:
        After a launch request, poll up to ``post_launch_wait`` seconds for the
        configured process name to appear so the returned result can already
        report ``running=True`` when detection succeeds quickly.
    """

    def __init__(
        self,
        config: Any = None,
        config_path: str | os.PathLike[str] | None = None,
        *,
        orchestrators: Any = None,
        launcher: Callable[[dict[str, Any]], Any] | None = None,
        process_iter: Callable[[], Iterable[Any]] | None = None,
        save: Callable[[], Any] | None = None,
        env: Mapping[str, str] | None = None,
        sleep_fn: Callable[[float], Any] = time.sleep,
        post_launch_wait: float = 0.6,
        post_launch_poll: float = 0.1,
    ) -> None:
        if orchestrators is not None:
            holder: dict[str, Any] = {"orchestrators": orchestrators}
        elif isinstance(config, dict):
            if (
                "orchestrators" not in config
                and config
                and any(key in ORCHESTRATOR_IDS for key in config)
                and all(isinstance(value, dict) for value in config.values())
            ):
                # Bare {orch_id: entry} mapping.
                holder = {"orchestrators": config}
            else:
                holder = config
        elif isinstance(config, (list, tuple)):
            holder = {"orchestrators": list(config)}
        elif config is None:
            holder = {"orchestrators": None}
        else:
            raise TypeError("config 必须是配置 dict 或 orchestrators 列表")
        self._config: dict[str, Any] = holder
        self.orchestrators: list[dict[str, Any]] = merge_orchestrators(holder.get("orchestrators"))
        holder["orchestrators"] = self.orchestrators

        self._config_path = Path(config_path) if config_path is not None else None
        self._save = save
        self._launcher = launcher
        self._process_iter = process_iter
        self._env = env
        self._sleep_fn = sleep_fn
        self._post_launch_wait = max(0.0, float(post_launch_wait))
        self._post_launch_poll = max(0.01, float(post_launch_poll))
        self._lock = threading.RLock()
        self._wake_guard = threading.Lock()
        self._warned_no_psutil = False

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _get_entry(self, orch_id: Any) -> dict[str, Any] | None:
        if not isinstance(orch_id, str):
            return None
        key = orch_id.strip()
        with self._lock:
            for entry in self.orchestrators:
                if entry.get("id") == key:
                    return entry
        return None

    @staticmethod
    def public_entry(entry: Mapping[str, Any]) -> dict[str, Any]:
        """Return a JSON-safe copy of an orchestrator entries' public fields."""

        return {
            "id": entry.get("id", ""),
            "display": entry.get("display", ""),
            "kind": entry.get("kind", "exe"),
            "path": entry.get("path", ""),
            "app_id": entry.get("app_id", ""),
            "process_names": list(entry.get("process_names") or []),
            "install_hint": entry.get("install_hint", ""),
        }

    def get(self, orch_id: str) -> dict[str, Any] | None:
        entry = self._get_entry(orch_id)
        return self.public_entry(entry) if entry else None

    def _protected_ids(self) -> set[str]:
        env = os.environ if self._env is None else self._env
        raw = env.get(PROTECT_ENV, "")
        if not isinstance(raw, str):
            return set()
        return {part.strip().casefold() for part in re.split(r"[,;\s]+", raw) if part.strip()}

    def _is_protected(self, orch_id: str) -> bool:
        return orch_id.strip().casefold() in self._protected_ids()

    def _default_process_iter(self) -> Iterable[Any]:
        if psutil is None:
            if not self._warned_no_psutil:
                logger.warning("psutil 不可用，无法扫描进程状态")
                self._warned_no_psutil = True
            return []
        return psutil.process_iter(["pid", "name", "exe"])

    @staticmethod
    def _extract_process(proc: Any) -> tuple[int, str, str] | None:
        pid: Any = None
        name: Any = None
        exe: Any = None
        try:
            info = getattr(proc, "info", None)
            if isinstance(info, Mapping):
                pid = info.get("pid")
                name = info.get("name")
                exe = info.get("exe")
            elif isinstance(proc, Mapping):
                pid = proc.get("pid")
                name = proc.get("name")
                exe = proc.get("exe")
            if pid is None:
                pid = getattr(proc, "pid", None)
            if name is None:
                name_fn = getattr(proc, "name", None)
                name = name_fn() if callable(name_fn) else name_fn
            if exe is None:
                exe_fn = getattr(proc, "exe", None)
                try:
                    exe = exe_fn() if callable(exe_fn) else exe_fn
                except Exception:
                    exe = None
        except Exception:
            return None
        if isinstance(pid, bool) or not isinstance(pid, int):
            try:
                pid = int(pid)
            except (TypeError, ValueError):
                return None
        name_str = _basename(name) if isinstance(name, str) else ""
        exe_str = exe if isinstance(exe, str) else ""
        if not name_str and exe_str:
            name_str = _basename(exe_str)
        return pid, name_str, exe_str

    def _scan_processes(self) -> list[tuple[int, str, str]]:
        iterator = self._process_iter or self._default_process_iter
        records: list[tuple[int, str, str]] = []
        try:
            iterable = iterator()
            for proc in iterable:
                extracted = self._extract_process(proc)
                if extracted is not None:
                    records.append(extracted)
        except Exception as exc:
            logger.warning("扫描进程失败：%s", exc)
        return records

    @staticmethod
    def _matching_pids(entry: Mapping[str, Any], records: Iterable[tuple[int, str, str]]) -> list[int]:
        wanted = {_casefold(n) for n in (entry.get("process_names") or []) if isinstance(n, str) and n.strip()}
        if not wanted:
            return []
        pids: set[int] = set()
        for pid, name, exe in records:
            candidates = {_casefold(name)}
            exe_base = _basename(exe)
            if exe_base:
                candidates.add(_casefold(exe_base))
            if candidates & wanted:
                pids.add(pid)
        return sorted(pids)

    def _status_from_records(
        self, entry: Mapping[str, Any], records: Iterable[tuple[int, str, str]]
    ) -> dict[str, Any]:
        pids = self._matching_pids(entry, records)
        kind = entry.get("kind", "exe")
        if kind == "exe":
            path = self._expanded_path(entry.get("path", ""))
            ready = bool(path) and os.path.isfile(path)
        else:
            ready = bool(APP_ID_RE.match(str(entry.get("app_id", "")).strip()))
        return {
            "id": entry.get("id", ""),
            "name": entry.get("display", ""),
            "running": bool(pids),
            "pids": pids,
            "path": entry.get("path", ""),
            "app_id": entry.get("app_id", ""),
            "kind": kind,
            "process_names": list(entry.get("process_names") or []),
            "install_hint": entry.get("install_hint", ""),
            "target_ready": ready,
        }

    @staticmethod
    def _expanded_path(raw: Any) -> str:
        if not isinstance(raw, str):
            return ""
        return os.path.expandvars(os.path.expanduser(raw.strip()))

    # ------------------------------------------------------------------
    # Status API
    # ------------------------------------------------------------------
    def statuses(self) -> dict[str, dict[str, Any]]:
        """Return ``{orch_id: status}``; process names match case-insensitively."""

        records = self._scan_processes()
        with self._lock:
            entries = list(self.orchestrators)
        return {entry["id"]: self._status_from_records(entry, records) for entry in entries}

    def refresh(self) -> dict[str, dict[str, Any]]:
        return self.statuses()

    # ------------------------------------------------------------------
    # Launch planning / execution
    # ------------------------------------------------------------------
    def _build_plan(self, entry: Mapping[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        """Return ``(plan, None)`` or ``(None, error_result)``."""

        orch_id = entry.get("id", "")
        display = entry.get("display", orch_id)
        kind = str(entry.get("kind", "")).strip().lower()
        if kind not in VALID_KINDS:
            message = f"{display} 的启动类型无效（{kind or '空'}），请设为 exe 或 msix"
            return None, {
                "ok": False,
                "id": orch_id,
                "name": display,
                "status": "error",
                "error": message,
                "message": message,
                "pids": [],
            }
        if kind == "exe":
            path = self._expanded_path(entry.get("path", ""))
            if not path:
                message = f"尚未配置 {display} 的可执行文件路径，请在设置中填写正确路径"
                return None, {
                    "ok": False,
                    "id": orch_id,
                    "name": display,
                    "status": "missing_path",
                    "error": message,
                    "message": message,
                    "pids": [],
                    "path": entry.get("path", ""),
                }
            if not os.path.isfile(path):
                message = f"未找到可执行文件：{path}。请确认 {display} 已安装，或在设置中更新路径"
                return None, {
                    "ok": False,
                    "id": orch_id,
                    "name": display,
                    "status": "missing_path",
                    "error": message,
                    "message": message,
                    "pids": [],
                    "path": path,
                }
            cwd = os.path.dirname(path) or None
            return {
                "id": orch_id,
                "kind": "exe",
                "path": path,
                "app_id": entry.get("app_id", ""),
                "cwd": cwd,
                "argv": [path],
            }, None

        # MSIX / packaged app activation
        app_id = str(entry.get("app_id", "")).strip()
        if not app_id:
            message = f"尚未配置 {display} 的 MSIX AppID（形如 PackageFamilyName!AppId）"
            return None, {
                "ok": False,
                "id": orch_id,
                "name": display,
                "status": "error",
                "error": message,
                "message": message,
                "pids": [],
            }
        if not APP_ID_RE.match(app_id):
            message = f"{display} 的 MSIX AppID 格式无效：{app_id}"
            return None, {
                "ok": False,
                "id": orch_id,
                "name": display,
                "status": "error",
                "error": message,
                "message": message,
                "pids": [],
            }
        return {
            "id": orch_id,
            "kind": "msix",
            "path": entry.get("path", ""),
            "app_id": app_id,
            "cwd": None,
            "argv": [_explorer_path(), f"shell:AppsFolder\\{app_id}"],
        }, None

    def _execute_launch(self, plan: dict[str, Any]) -> Any:
        executor = self._launcher or default_launch
        return executor(plan)

    def wake(self, orch_id: str) -> dict[str, Any]:
        """Wake the given orchestrator (non-blocking with respect to its life).

        Returns a JSON-serializable dict whose ``status`` is one of
        ``already_running``, ``launching``, ``missing_path``, ``protected`` or
        ``error``.  Never raises to the caller.
        """

        try:
            entry = self._get_entry(orch_id)
            if entry is None:
                message = f"未知的机魂通道：{orch_id}"
                return {
                    "ok": False,
                    "id": orch_id if isinstance(orch_id, str) else str(orch_id),
                    "status": "error",
                    "error": message,
                    "message": message,
                    "pids": [],
                }
            key = entry["id"]
            display = entry.get("display", key)

            # Security/QA hook: must be checked before *any* launch attempt and
            # is read fresh from the environment on every call.
            if self._is_protected(key):
                logger.info("保护模式：拒绝唤醒 %s（%s）", key, PROTECT_ENV)
                message = f"测试保护已启用（{PROTECT_ENV}）：未启动 {display}"
                return {
                    "ok": False,
                    "id": key,
                    "name": display,
                    "status": "protected",
                    "protected": True,
                    "running": False,
                    "pids": [],
                    "error": message,
                    "message": message,
                }

            launched: Any = None
            with self._wake_guard:
                # Take a private copy so a concurrent update cannot change the
                # target between validation and launch.
                with self._lock:
                    current = self._get_entry(key)
                    target = copy.deepcopy(current) if current else copy.deepcopy(entry)
                running_pids = self._matching_pids(target, self._scan_processes())
                if running_pids:
                    return {
                        "ok": True,
                        "id": key,
                        "name": display,
                        "status": "already_running",
                        "running": True,
                        "pids": running_pids,
                        "message": f"{display} 已在运行，无需重复唤醒",
                    }
                plan, error_result = self._build_plan(target)
                if error_result is not None:
                    return error_result
                assert plan is not None
                try:
                    launched = self._execute_launch(plan)
                except Exception as exc:
                    logger.exception("唤醒 %s 失败", key)
                    message = f"唤醒 {display} 失败：{exc}"
                    return {
                        "ok": False,
                        "id": key,
                        "name": display,
                        "status": "error",
                        "running": False,
                        "pids": [],
                        "error": message,
                        "message": message,
                    }

            launched_pid: int | None = None
            if isinstance(launched, bool):
                launched_pid = None
            elif isinstance(launched, int):
                launched_pid = launched
            elif isinstance(launched, Mapping):
                value = launched.get("pid")
                launched_pid = value if isinstance(value, int) and not isinstance(value, bool) else None
            else:
                value = getattr(launched, "pid", None)
                launched_pid = value if isinstance(value, int) and not isinstance(value, bool) else None

            # Give the OS a brief moment to surface the target process so the
            # frontend can show "running" immediately after a successful wake.
            pids = self._wait_for_running(target)
            logger.info("已请求唤醒 %s（launch pid=%s, detected pids=%s）", key, launched_pid, pids)
            return {
                "ok": True,
                "id": key,
                "name": display,
                "status": "launching",
                "running": bool(pids),
                "pids": pids,
                "pid": launched_pid,
                "message": f"正在唤醒 {display}…" if not pids else f"{display} 已苏醒",
            }
        except Exception as exc:  # defensive: API methods must never raise
            logger.exception("wake(%r) 出现未预期错误", orch_id)
            message = f"唤醒失败：{exc}"
            return {
                "ok": False,
                "id": orch_id if isinstance(orch_id, str) else str(orch_id),
                "status": "error",
                "error": message,
                "message": message,
                "pids": [],
            }

    def _wait_for_running(self, entry: Mapping[str, Any]) -> list[int]:
        if self._post_launch_wait <= 0:
            return self._matching_pids(entry, self._scan_processes())
        deadline = time.monotonic() + self._post_launch_wait
        pids: list[int] = []
        for _ in range(200):
            pids = self._matching_pids(entry, self._scan_processes())
            if pids:
                return pids
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                self._sleep_fn(min(self._post_launch_poll, remaining))
            except Exception:
                break
        return pids

    # ------------------------------------------------------------------
    # Configuration updates
    # ------------------------------------------------------------------
    def _persist_locked(self) -> bool:
        if self._save is not None:
            self._save()
            return True
        if self._config_path is not None:
            atomic_write_json(self._config_path, self._config)
            return True
        return False

    def update(self, orch_id: str, patch: Any) -> dict[str, Any]:
        """Validate and persist changes to one orchestrator entry."""

        if not isinstance(patch, dict):
            return {"ok": False, "error": "启动器配置补丁必须是对象"}
        unknown = [key for key in patch.keys() if key not in UPDATABLE_FIELDS]
        if unknown:
            return {
                "ok": False,
                "error": "不支持的字段：" + "、".join(str(k) for k in unknown)
                + "（可修改 kind、path、app_id、process_names）",
            }
        if not isinstance(orch_id, str):
            return {"ok": False, "error": "未知的机魂通道"}

        with self._lock:
            entry = self._get_entry(orch_id)
            if entry is None:
                return {"ok": False, "error": f"未知的机魂通道：{orch_id}"}
            candidate = copy.deepcopy(entry)
            old = copy.deepcopy(entry)

            if "kind" in patch:
                value = patch["kind"]
                if not isinstance(value, str) or value.strip().lower() not in VALID_KINDS:
                    return {"ok": False, "error": "kind 只能是 exe 或 msix"}
                candidate["kind"] = value.strip().lower()

            if "path" in patch:
                value = patch["path"]
                if not isinstance(value, str):
                    return {"ok": False, "error": "path 必须是字符串"}
                text = value.strip()
                if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
                    text = text[1:-1].strip()
                if len(text) > MAX_PATH_LEN:
                    return {"ok": False, "error": f"path 过长（最多 {MAX_PATH_LEN} 个字符）"}
                if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
                    return {"ok": False, "error": "path 不能包含换行或控制字符"}
                candidate["path"] = text

            if "app_id" in patch:
                value = patch["app_id"]
                if not isinstance(value, str):
                    return {"ok": False, "error": "app_id 必须是字符串"}
                text = value.strip()
                if len(text) > 256:
                    return {"ok": False, "error": "app_id 过长（最多 256 个字符）"}
                if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
                    return {"ok": False, "error": "app_id 不能包含换行或控制字符"}
                candidate["app_id"] = text

            if "process_names" in patch:
                try:
                    candidate["process_names"] = normalize_process_names(patch["process_names"])
                except ValueError as exc:
                    return {"ok": False, "error": str(exc)}

            kind = candidate.get("kind")
            if kind == "exe":
                if not candidate.get("path"):
                    return {"ok": False, "error": "exe 类型必须填写可执行文件路径 path"}
            elif kind == "msix":
                app_id = str(candidate.get("app_id", "")).strip()
                if not app_id:
                    return {"ok": False, "error": "msix 类型必须填写 AppID（PackageFamilyName!AppId）"}
                if not APP_ID_RE.match(app_id):
                    return {"ok": False, "error": "MSIX AppID 格式无效，应类似 PackageFamilyName!AppId"}
            else:
                return {"ok": False, "error": "kind 只能是 exe 或 msix"}

            # Also make sure process_names in the existing entry are sane.
            try:
                candidate["process_names"] = normalize_process_names(candidate.get("process_names"))
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}

            candidate["id"] = old["id"]
            candidate["display"] = old.get("display", old["id"])
            candidate["install_hint"] = old.get("install_hint", "")
            entry.clear()
            entry.update(candidate)
            try:
                persisted = self._persist_locked()
            except Exception as exc:
                entry.clear()
                entry.update(old)
                logger.error("保存启动器配置失败：%s", exc)
                return {"ok": False, "error": f"无法保存配置：{exc}"}
            result = self.public_entry(entry)

        return {
            "ok": True,
            "orchestrator": result,
            "statuses": self.statuses(),
            "persisted": persisted,
        }
