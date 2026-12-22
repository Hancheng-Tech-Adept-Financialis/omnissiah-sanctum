"""Project paths, default configuration and crash-safe JSON persistence.

Everything here is deliberately stdlib-only so it can be imported before the
bundled ``.deps`` directory is on ``sys.path``.  All write operations use a
temporary file in the destination directory followed by ``os.replace`` so a
power cut can never leave a half-written config or state file behind.

Corrupt JSON files are never silently discarded: a timestamped backup copy is
made next to the original before defaults are written.
"""

from __future__ import annotations

import copy
import json
import logging
import os
import re
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any, Iterable

logger = logging.getLogger("sanctum.paths")

APP_VERSION = "1.0.0"
APP_TITLE = "全知圣殿：机魂唤醒协议 · Omnissiah Sanctum"
ORCHESTRATOR_IDS = ("dsh", "claude", "gemini", "codex")

# The frontend inputs allow up to 40 characters each; keep the backend limit in sync.
IDENTITY_MAX_LEN = 40
DOMAIN_MAX_LEN = 40
MAX_PATH_LEN = 1024
MAX_TTS_FIELD_LEN = 128

#: Canonical default orchestrator seeds.  ``process_names`` entries are matched
#: case-insensitively against running OS process names.
DEFAULT_ORCHESTRATORS: tuple[dict[str, Any], ...] = (
    {
        "id": "dsh",
        "display": "DeepSeek Harness",
        "kind": "exe",
        "path": r"C:\Users\forse\AppData\Local\Programs\DeepSeek Harness\DeepSeek Harness.exe",
        "app_id": "com.deepseek.dsh",
        "process_names": ["DeepSeek Harness.exe"],
        "install_hint": "",
    },
    {
        "id": "claude",
        "display": "Claude 桌面端",
        "kind": "msix",
        "path": "",
        "app_id": "Claude_pzs8sxrjxfjjc!Claude",
        "process_names": ["claude.exe"],
        "install_hint": r"C:\Program Files\WindowsApps\Claude_19.39161.7.0_x64__pzs8sxrjxfjjc\app\claude.exe",
    },
    {
        "id": "gemini",
        "display": "Gemini 桌面端",
        "kind": "exe",
        "path": r"C:\Users\forse\AppData\Local\Google\Gemini\Gemini.exe",
        "app_id": "com.google.gemini.windows",
        "process_names": ["Gemini.exe"],
        "install_hint": "",
    },
    {
        "id": "codex",
        "display": "Codex 桌面端",
        "kind": "msix",
        "path": "",
        "app_id": "OpenAI.Codex_2p2nqsd0c76g0!App",
        "process_names": ["ChatGPT.exe"],
        "install_hint": "",
    },
)

DEFAULT_CONFIG_TEXT: dict[str, Any] = {
    "identity": "Alpha-01",
    "domain": "逻辑铸造界",
    "skip_bell": False,
    "bgm_enabled": True,
    "bgm_volume": 0.22,
    "tts_voice": "zh-CN-XiaoyiNeural",
    "tts_rate": "-8%",
    "tts_pitch": "-6Hz",
}

#: Keys accepted by ``SanctumAPI.update_config`` (orchestrators are updated
#: separately via ``update_orchestrator``).
CONFIG_OWN_KEYS = tuple(DEFAULT_CONFIG_TEXT.keys())

#: Asset locations relative to the project root. RITE II now uses the real
#: bell-toll MP3 (with a transparent PNG foreground + cues JSON); the old
#: ritual MP4 is kept untouched in assets/video for archival provenance only.
ASSET_FILES: dict[str, str] = {
    "bgm": "assets/audio/bg_chant.mp3",
    "bell": "assets/audio/bell_tolls.mp3",
    "images.omnissiah": "assets/images/omnissiah.png",
    "images.cawl": "assets/images/cawl.png",
    "images.emperor": "assets/images/emperor.png",
}

_PROCESS_NAME_RE = re.compile(r"^[^\x00-\x1f\x7f]+$")


# ---------------------------------------------------------------------------
# Path helpers
# ---------------------------------------------------------------------------
def project_root(root: str | os.PathLike[str] | None = None) -> Path:
    """Return the resolved project root (injectable for tests)."""

    return Path(root).expanduser().resolve() if root is not None else PROJECT_ROOT


#: The real project root (parent of the ``app`` package).
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent


def data_dir(root: str | os.PathLike[str] | None = None) -> Path:
    return project_root(root) / "data"


def config_path(root: str | os.PathLike[str] | None = None) -> Path:
    return data_dir(root) / "config.json"


def state_path(root: str | os.PathLike[str] | None = None) -> Path:
    return data_dir(root) / "state.json"


def cache_dir(root: str | os.PathLike[str] | None = None) -> Path:
    return project_root(root) / "cache"


def tts_cache_dir(root: str | os.PathLike[str] | None = None) -> Path:
    return cache_dir(root) / "tts"


def logs_dir(root: str | os.PathLike[str] | None = None) -> Path:
    return project_root(root) / "logs"


def asset_path(key: str, root: str | os.PathLike[str] | None = None) -> Path:
    """Resolve an asset key from :data:`ASSET_FILES` against *root*."""

    return project_root(root) / ASSET_FILES[key]


# ---------------------------------------------------------------------------
# Defaults
# ---------------------------------------------------------------------------
def default_orchestrators() -> list[dict[str, Any]]:
    return copy.deepcopy(list(DEFAULT_ORCHESTRATORS))


def default_config() -> dict[str, Any]:
    cfg = copy.deepcopy(DEFAULT_CONFIG_TEXT)
    cfg["orchestrators"] = default_orchestrators()
    return cfg


def default_state() -> dict[str, Any]:
    return {
        "version": 1,
        "total_drops": 0,
        "session_drops": 0,
        "last_drop_ts": None,
        "last_drop_source": None,
        "event_seq": 0,
        "session_started_ts": None,
    }


# ---------------------------------------------------------------------------
# Generic atomic JSON helpers
# ---------------------------------------------------------------------------
def atomic_write_text(path: str | os.PathLike[str], text: str) -> None:
    """Atomically write UTF-8 *text* to *path* (temp file + ``os.replace``)."""

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            try:
                os.fsync(handle.fileno())
            except OSError:
                pass
        os.replace(tmp_name, target)
    except BaseException:
        # Only ever remove our own temporary file, never the destination.
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def atomic_write_json(path: str | os.PathLike[str], data: Any) -> None:
    """Atomically write JSON (UTF-8, ``ensure_ascii=False``, indent=2)."""

    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    atomic_write_text(path, text)


def backup_corrupt_file(path: Path) -> Path | None:
    """Copy an unreadable file aside; returns the backup path (or ``None``)."""

    stamp = time.strftime("%Y%m%d-%H%M%S")
    candidate = path.with_name(f"{path.stem}.corrupt-{stamp}{path.suffix}")
    counter = 1
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}.corrupt-{stamp}-{counter}{path.suffix}")
        counter += 1
    try:
        shutil.copy2(path, candidate)
        logger.warning("已备份损坏的文件 %s -> %s", path, candidate)
        return candidate
    except OSError as exc:  # pragma: no cover - extremely unusual
        logger.error("无法备份损坏的文件 %s：%s", path, exc)
        return None


def _read_json_or_recover(path: Path, label: str) -> tuple[Any, bool]:
    """Read JSON.  Returns ``(data, corrupt)``; corrupt files are backed up."""

    try:
        raw = path.read_text(encoding="utf-8-sig")
        return json.loads(raw), False
    except (OSError, ValueError, UnicodeError) as exc:
        logger.warning("%s 文件无法解析（%s）：%s", label, path, exc)
        backup_corrupt_file(path)
        return None, True


# ---------------------------------------------------------------------------
# Orchestrator / process-name normalization
# ---------------------------------------------------------------------------
def normalize_process_names(value: Any) -> list[str]:
    """Validate/normalize a process-name list.

    Accepts a list/tuple of strings or a comma/semicolon/newline separated
    string.  Names are trimmed, de-duplicated case-insensitively (first casing
    wins) and must be non-empty.  Raises ``ValueError`` (Chinese message) on
    invalid input.
    """

    if isinstance(value, str):
        parts: Iterable[Any] = re.split(r"[,;\r\n]+", value)
    elif isinstance(value, (list, tuple)):
        parts = value
    else:
        raise ValueError("process_names 必须是字符串列表")

    names: list[str] = []
    seen: set[str] = set()
    for raw in parts:
        if not isinstance(raw, str):
            raise ValueError("process_names 的每一项都必须是字符串")
        name = raw.strip()
        if not name:
            continue
        if len(name) > 128:
            raise ValueError("进程名过长（最多 128 个字符）")
        if not _PROCESS_NAME_RE.match(name):
            raise ValueError("进程名不能包含控制字符")
        key = name.casefold()
        if key not in seen:
            seen.add(key)
            names.append(name)
    if not names:
        raise ValueError("至少需要一个进程名")
    if len(names) > 16:
        raise ValueError("进程名最多 16 个")
    return names


def merge_orchestrators(raw: Any) -> list[dict[str, Any]]:
    """Merge persisted orchestrators over defaults, preserving unknown ids."""

    entries: list[tuple[str, dict[str, Any]]] = []
    if isinstance(raw, dict):
        for key, val in raw.items():
            if isinstance(val, dict):
                entry = dict(val)
                entry.setdefault("id", key)
                entries.append((str(entry.get("id", "")), entry))
    elif isinstance(raw, list):
        for val in raw:
            if isinstance(val, dict):
                entries.append((str(val.get("id", "")), dict(val)))

    by_id: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for oid, entry in entries:
        oid = oid.strip()
        if not oid:
            continue
        entry["id"] = oid
        if oid not in by_id:
            order.append(oid)
        by_id[oid] = entry

    result: list[dict[str, Any]] = []
    for default in default_orchestrators():
        oid = default["id"]
        existing = by_id.pop(oid, None)
        if existing:
            for key in ("display", "kind", "path", "app_id", "install_hint"):
                if isinstance(existing.get(key), str):
                    default[key] = existing[key]
            kind = default.get("kind", "").strip().lower()
            if kind in ("exe", "msix"):
                default["kind"] = kind
            try:
                default["process_names"] = normalize_process_names(existing.get("process_names"))
            except ValueError:
                pass
        result.append(default)

    # Preserve any custom orchestrator ids (forward compatibility).
    for oid in order:
        entry = by_id.get(oid)
        if not entry:
            continue
        normalized: dict[str, Any] = {
            "id": oid,
            "display": entry.get("display") if isinstance(entry.get("display"), str) and entry.get("display").strip() else oid,
            "kind": entry.get("kind") if entry.get("kind") in ("exe", "msix") else "exe",
            "path": entry.get("path") if isinstance(entry.get("path"), str) else "",
            "app_id": entry.get("app_id") if isinstance(entry.get("app_id"), str) else "",
            "process_names": [],
            "install_hint": entry.get("install_hint") if isinstance(entry.get("install_hint"), str) else "",
        }
        try:
            normalized["process_names"] = normalize_process_names(entry.get("process_names"))
        except ValueError:
            normalized["process_names"] = [f"{oid}.exe"]
        result.append(normalized)
    return result


# ---------------------------------------------------------------------------
# Config load / save
# ---------------------------------------------------------------------------
def _sanitize_config_fields(raw: dict[str, Any], base: dict[str, Any]) -> dict[str, Any]:
    """Overlay valid own-field values from *raw* onto *base*."""

    out = copy.deepcopy(base)

    def _clean_text(key: str, max_len: int) -> None:
        value = raw.get(key)
        if isinstance(value, str):
            value = value.strip()
            if value and len(value) <= max_len and not any(ord(c) < 32 or ord(c) == 127 for c in value):
                out[key] = value

    _clean_text("identity", IDENTITY_MAX_LEN)
    _clean_text("domain", DOMAIN_MAX_LEN)
    for key in ("skip_bell", "bgm_enabled"):
        if isinstance(raw.get(key), bool):
            out[key] = raw[key]
    volume = raw.get("bgm_volume")
    if isinstance(volume, (int, float)) and not isinstance(volume, bool):
        try:
            fvol = float(volume)
        except (OverflowError, ValueError):
            fvol = -1.0
        if fvol == fvol and 0.0 <= fvol <= 1.0:  # reject NaN and out-of-range
            out["bgm_volume"] = max(0.0, min(1.0, fvol))
    for key in ("tts_voice", "tts_rate", "tts_pitch"):
        value = raw.get(key)
        if isinstance(value, str) and value.strip() and len(value.strip()) <= MAX_TTS_FIELD_LEN:
            if not any(ord(c) < 32 or ord(c) == 127 for c in value):
                out[key] = value.strip()
    return out


def load_config(root: str | os.PathLike[str] | None = None) -> dict[str, Any]:
    """Load ``data/config.json``, creating/repairing it when necessary."""

    path = config_path(root)
    defaults = default_config()
    if not path.exists():
        try:
            atomic_write_json(path, defaults)
        except OSError as exc:
            logger.error("无法创建默认配置 %s：%s", path, exc)
        return defaults

    data, corrupt = _read_json_or_recover(path, "config")
    if corrupt or not isinstance(data, dict):
        if not corrupt:
            logger.warning("config 文件格式不是对象，将使用默认配置")
            backup_corrupt_file(path)
        try:
            atomic_write_json(path, defaults)
        except OSError as exc:
            logger.error("无法写入默认配置 %s：%s", path, exc)
        return defaults

    merged = _sanitize_config_fields(data, {k: v for k, v in defaults.items() if k != "orchestrators"})
    merged["orchestrators"] = merge_orchestrators(data.get("orchestrators"))
    if merged != data:
        try:
            atomic_write_json(path, merged)
        except OSError as exc:
            logger.error("无法更新配置文件 %s：%s", path, exc)
    return merged


def save_config(config: dict[str, Any], root: str | os.PathLike[str] | None = None) -> None:
    """Persist the complete config dictionary atomically."""

    atomic_write_json(config_path(root), config)


# ---------------------------------------------------------------------------
# State load / save (DripService is the sole writer during normal operation)
# ---------------------------------------------------------------------------
def load_state(root: str | os.PathLike[str] | None = None) -> dict[str, Any]:
    """Load ``data/state.json`` tolerantly.  Never raises on corrupt data."""

    return load_state_file(state_path(root))


def load_state_file(path: str | os.PathLike[str]) -> dict[str, Any]:
    """Load a state JSON file at an explicit path (tolerates corrupt data)."""

    path = Path(path)
    defaults = default_state()
    if not path.exists():
        return defaults
    data, corrupt = _read_json_or_recover(path, "state")
    if corrupt or not isinstance(data, dict):
        if not corrupt:
            backup_corrupt_file(path)
        try:
            atomic_write_json(path, defaults)
        except OSError as exc:
            logger.error("无法写入默认状态 %s：%s", path, exc)
        return defaults

    merged = copy.deepcopy(defaults)
    total = data.get("total_drops")
    if isinstance(total, int) and not isinstance(total, bool) and total >= 0:
        merged["total_drops"] = total
    session = data.get("session_drops")
    if isinstance(session, int) and not isinstance(session, bool) and session >= 0:
        merged["session_drops"] = session
    seq = data.get("event_seq")
    if isinstance(seq, int) and not isinstance(seq, bool) and seq >= 0:
        merged["event_seq"] = seq
    last_ts = data.get("last_drop_ts")
    if isinstance(last_ts, (int, float)) and not isinstance(last_ts, bool):
        try:
            fts = float(last_ts)
            if fts == fts and fts >= 0:
                merged["last_drop_ts"] = fts
        except (OverflowError, ValueError):
            pass
    if isinstance(data.get("last_drop_source"), str):
        merged["last_drop_source"] = data["last_drop_source"]
    if isinstance(data.get("session_started_ts"), (int, float)) and not isinstance(data.get("session_started_ts"), bool):
        merged["session_started_ts"] = float(data["session_started_ts"])
    version = data.get("version")
    if isinstance(version, int) and not isinstance(version, bool) and version > 0:
        merged["version"] = version
    return merged


def save_state(state: dict[str, Any], root: str | os.PathLike[str] | None = None) -> None:
    atomic_write_json(state_path(root), state)
