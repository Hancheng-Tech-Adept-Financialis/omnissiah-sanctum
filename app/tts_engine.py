"""Mechanical-female-voice welcome synthesis with caching.

Pipeline
--------
1. Primary: ``edge-tts`` (zh-CN-XiaoyiNeural, slightly slower and lower) run
   with ``asyncio.run`` inside a dedicated short-lived thread and a ~15s
   timeout.
2. Fallback: Windows SAPI (``System.Speech.Synthesis``, prefers the installed
   "Microsoft Huihui Desktop" zh-CN voice) through PowerShell.  The Chinese
   text is passed through a UTF-8 temp file, never interpolated into a command
   line.
3. Regardless of engine, the raw audio is processed by ffmpeg into a 44.1 kHz
   mono 16-bit PCM WAV with a band-limited, resonant, slightly metallic
   filter chain and written to ``cache/tts/<sha256>.wav`` plus a JSON sidecar.

The cache key covers text + voice + rate + pitch + filter version and is the
same for both engines, so an offline SAPI fallback replaces the cached WAV
under the same name.  ``force=True`` rebuilds it.

All public methods return JSON-serializable dicts and never raise for network,
engine, ffmpeg or cache failures; ``ok`` is False and ``error`` explains why.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping

from .paths import atomic_write_json, project_root, tts_cache_dir

logger = logging.getLogger("sanctum.tts")

DEFAULT_VOICE = "zh-CN-XiaoyiNeural"
DEFAULT_RATE = "-8%"
DEFAULT_PITCH = "-6Hz"
WELCOME_SUFFIX = "贤者，欢迎回到全知圣殿！"
FILTER_VERSION = "mechanicus-v1"

#: ffmpeg ``-af`` chain: band shaping (highpass/lowpass/bandpass), metallic
#: resonant peaks + short multi-tap echo, electronic tremolo and subtle
#: bit-crushing, then limiting and normalisation to 44.1 kHz mono s16.
MECHANICAL_FILTER = (
    "highpass=f=170,"
    "lowpass=f=7000,"
    "bandpass=f=2400:width_type=q:w=0.6,"
    "equalizer=f=1200:t=q:w=1.2:g=3,"
    "equalizer=f=2900:t=q:w=1.5:g=4,"
    "equalizer=f=4700:t=q:w=1.8:g=2,"
    "aecho=0.8:0.65:47|101|173:0.26|0.17|0.09,"
    "tremolo=f=23:d=0.22,"
    "acrusher=bits=11:mode=log:mix=0.12:aa=0.85,"
    "volume=1.8,"
    "alimiter=limit=0.95,"
    "aresample=44100,"
    "aformat=sample_fmts=s16:channel_layouts=mono"
)

EDGE_TIMEOUT_SECONDS = 15.0
SAPI_TIMEOUT_SECONDS = 30.0
FFMPEG_TIMEOUT_SECONDS = 60.0

_RATE_RE = re.compile(r"^([+-]?)(\d{1,3})%$")
_PITCH_RE = re.compile(r"^([+-]?)(\d{1,3})Hz$")

_SAPI_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$textPath = $args[0]
$outPath = $args[1]
$text = [System.IO.File]::ReadAllText($textPath, [System.Text.Encoding]::UTF8)
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $installed = $synth.GetInstalledVoices() | Where-Object { $_.Enabled }
    $target = $installed | Where-Object { $_.VoiceInfo.Name -eq 'Microsoft Huihui Desktop' } | Select-Object -First 1
    if (-not $target) {
        $target = $installed | Where-Object { $_.VoiceInfo.Culture.Name -like 'zh-CN*' } | Select-Object -First 1
    }
    if ($target) { $synth.SelectVoice($target.VoiceInfo.Name) }
    $synth.Rate = -1
    $synth.Volume = 100
    $synth.SetOutputToWaveFile($outPath)
    $synth.Speak($text)
} finally {
    $synth.Dispose()
}
""".strip() + "\n"


# ---------------------------------------------------------------------------
# Pure helper functions (also useful in tests)
# ---------------------------------------------------------------------------
def build_welcome_text(identity: str, domain: str) -> str:
    """Exact greeting text: ``{identity}{domain}贤者，欢迎回到全知圣殿！``"""

    return f"{identity}{domain}{WELCOME_SUFFIX}"


def normalize_tts_rate(value: Any) -> str:
    """Validate/normalize an edge-tts rate such as ``-8%`` (sign is added)."""

    if not isinstance(value, str):
        raise ValueError("语速 tts_rate 必须是字符串，例如 -8%")
    text = value.strip()
    match = _RATE_RE.match(text)
    if not match or int(match.group(2)) > 100:
        raise ValueError("语速 tts_rate 格式无效，应类似 -8% 或 +0%（范围 0–100）")
    sign = match.group(1) or "+"
    return f"{sign}{int(match.group(2))}%"


def normalize_tts_pitch(value: Any) -> str:
    """Validate/normalize an edge-tts pitch such as ``-6Hz`` (sign is added)."""

    if not isinstance(value, str):
        raise ValueError("音调 tts_pitch 必须是字符串，例如 -6Hz")
    text = value.strip()
    match = _PITCH_RE.match(text)
    if not match or int(match.group(2)) > 100:
        raise ValueError("音调 tts_pitch 格式无效，应类似 -6Hz 或 +0Hz（范围 0–100）")
    sign = match.group(1) or "+"
    return f"{sign}{int(match.group(2))}Hz"


def compute_cache_hash(
    text: str,
    voice: str = DEFAULT_VOICE,
    rate: str = DEFAULT_RATE,
    pitch: str = DEFAULT_PITCH,
    filter_version: str = FILTER_VERSION,
) -> str:
    """SHA-256 over text + voice + rate + pitch + filter version."""

    payload = {
        "text": text,
        "voice": voice,
        "rate": rate,
        "pitch": pitch,
        "filter": filter_version,
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_ffmpeg_command(ffmpeg_exe: str, raw_path: str | os.PathLike[str], out_path: str | os.PathLike[str]) -> list[str]:
    """Build the ffmpeg command for the mechanical filter + WAV output."""

    return [
        str(ffmpeg_exe),
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-i",
        str(raw_path),
        "-vn",
        "-af",
        MECHANICAL_FILTER,
        "-ar",
        "44100",
        "-ac",
        "1",
        "-c:a",
        "pcm_s16le",
        "-f",
        "wav",
        str(out_path),
    ]


def resolve_ffmpeg(explicit: str | os.PathLike[str] | None = None) -> str | None:
    """Locate ffmpeg: explicit → env → imageio-ffmpeg → previous project → PATH."""

    candidates: list[str] = []
    if explicit:
        candidates.append(str(explicit))
    env_value = os.environ.get("SANCTUM_FFMPEG")
    if env_value:
        candidates.append(env_value)
    try:
        import imageio_ffmpeg  # type: ignore

        candidates.append(imageio_ffmpeg.get_ffmpeg_exe())
    except Exception:
        pass
    try:
        sibling = project_root().parent / "omnissiah-hymn" / ".deps" / "imageio_ffmpeg" / "binaries"
        if sibling.is_dir():
            candidates.extend(str(p) for p in sorted(sibling.glob("ffmpeg*.exe")))
        candidates.append(
            str(sibling / "ffmpeg-win-x86_64-v9.0.2.exe")
        )
    except Exception:
        pass
    which = shutil.which("ffmpeg")
    if which:
        candidates.append(which)
    for candidate in candidates:
        if not candidate:
            continue
        try:
            if os.path.isfile(candidate):
                return candidate
            found = shutil.which(candidate)
            if found:
                return found
        except OSError:
            continue
    return None


def _duration_from_wav_bytes(data: bytes) -> float:
    try:
        with wave.open(io.BytesIO(data), "rb") as handle:
            frames = handle.getnframes()
            framerate = handle.getframerate()
            if frames > 0 and framerate > 0:
                return round(frames / float(framerate), 2)
    except Exception:
        pass
    # Output is always 44.1 kHz mono s16; estimate from payload size.
    payload = max(0, len(data) - 44)
    return round(payload / float(44100 * 2), 2) if payload else 0.0


def _windows_creationflags() -> int:
    if os.name != "nt":
        return 0
    return int(getattr(subprocess, "CREATE_NO_WINDOW", 0))


def _find_powershell() -> str:
    system_root = os.environ.get("SystemRoot") or r"C:\Windows"
    candidate = os.path.join(
        system_root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe"
    )
    if os.path.isfile(candidate):
        return candidate
    return shutil.which("powershell.exe") or shutil.which("powershell") or "powershell.exe"


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------
class TTSService:
    """Synthesize, filter and cache the welcome greeting.

    Injection points for tests (no real network / audio required):

    * ``edge_synth(text, voice, rate, pitch, out_path)`` – write raw audio to
      *out_path* (raises on failure).
    * ``sapi_synth(text, out_path)`` – write raw WAV to *out_path*.
    * ``ffmpeg_runner(cmd, timeout)`` – run/emulate the ffmpeg command.
    """

    def __init__(
        self,
        cache_dir: str | os.PathLike[str] | None = None,
        *,
        root: str | os.PathLike[str] | None = None,
        edge_synth: Callable[..., Any] | None = None,
        sapi_synth: Callable[..., Any] | None = None,
        ffmpeg_path: str | os.PathLike[str] | None = None,
        ffmpeg_runner: Callable[[list[str], float], Any] | None = None,
        edge_timeout: float = EDGE_TIMEOUT_SECONDS,
        sapi_timeout: float = SAPI_TIMEOUT_SECONDS,
        ffmpeg_timeout: float = FFMPEG_TIMEOUT_SECONDS,
        env: Mapping[str, str] | None = None,
    ) -> None:
        if cache_dir is not None:
            self.cache_dir = Path(cache_dir).expanduser().resolve()
        else:
            self.cache_dir = tts_cache_dir(root).resolve()
        self._edge_synth = edge_synth
        self._sapi_synth = sapi_synth
        self._ffmpeg_runner = ffmpeg_runner
        self.edge_timeout = max(0.1, float(edge_timeout))
        self.sapi_timeout = max(0.1, float(sapi_timeout))
        self.ffmpeg_timeout = max(0.1, float(ffmpeg_timeout))
        self._env = os.environ if env is None else env

        self.ffmpeg_path: str | None = str(ffmpeg_path) if ffmpeg_path else resolve_ffmpeg()
        self._ffmpeg_argv0 = self.ffmpeg_path or "ffmpeg"
        self._lock = threading.RLock()
        self._last_result: dict[str, Any] | None = None
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            logger.error("无法创建 TTS 缓存目录 %s：%s", self.cache_dir, exc)

    # ------------------------------------------------------------------
    # Capability helpers
    # ------------------------------------------------------------------
    @property
    def ffmpeg_available(self) -> bool:
        if not self.ffmpeg_path:
            return False
        try:
            return os.path.isfile(self.ffmpeg_path) or bool(shutil.which(self.ffmpeg_path))
        except OSError:
            return False

    @property
    def last_result(self) -> dict[str, Any] | None:
        with self._lock:
            return dict(self._last_result) if self._last_result else None

    # ------------------------------------------------------------------
    # Result builders
    # ------------------------------------------------------------------
    @staticmethod
    def _failure(
        text: str,
        voice: str,
        cache_hash: str,
        error: str,
        *,
        duration: float = 0.0,
    ) -> dict[str, Any]:
        return {
            "ok": False,
            "engine": None,
            "voice": voice,
            "text": text,
            "mime": "audio/wav",
            "audio_b64": None,
            "cache_path": None,
            "hash": cache_hash,
            "duration_estimate": duration,
            "error": error,
            "cache_hit": False,
        }

    @staticmethod
    def _success(
        *,
        engine: str,
        source_engine: str,
        text: str,
        voice: str,
        data: bytes,
        wav_path: Path,
        cache_hash: str,
        cache_hit: bool,
    ) -> dict[str, Any]:
        return {
            "ok": True,
            "engine": engine,
            "source_engine": source_engine,
            "voice": voice,
            "text": text,
            "mime": "audio/wav",
            "audio_b64": base64.b64encode(data).decode("ascii"),
            "cache_path": str(wav_path),
            "hash": cache_hash,
            "duration_estimate": _duration_from_wav_bytes(data),
            "error": None,
            "cache_hit": cache_hit,
        }

    # ------------------------------------------------------------------
    # Cache
    # ------------------------------------------------------------------
    def _try_load_cache(self, wav_path: Path, meta_path: Path, cache_hash: str) -> dict[str, Any] | None:
        try:
            if not wav_path.is_file() or not meta_path.is_file():
                return None
            meta = json.loads(meta_path.read_text(encoding="utf-8-sig"))
            data = wav_path.read_bytes()
        except (OSError, ValueError, UnicodeError) as exc:
            logger.warning("读取 TTS 缓存失败：%s", exc)
            return None
        if not isinstance(meta, dict) or meta.get("hash") != cache_hash:
            return None
        if len(data) <= 44:
            return None
        source_engine = meta.get("engine") if isinstance(meta.get("engine"), str) else "unknown"
        voice = meta.get("voice") if isinstance(meta.get("voice"), str) else ""
        text = meta.get("text") if isinstance(meta.get("text"), str) else ""
        return self._success(
            engine="cache",
            source_engine=source_engine,
            text=text,
            voice=voice,
            data=data,
            wav_path=wav_path,
            cache_hash=cache_hash,
            cache_hit=True,
        )

    # ------------------------------------------------------------------
    # Engines
    # ------------------------------------------------------------------
    async def _edge_async(self, text: str, voice: str, rate: str, pitch: str, out_path: str) -> None:
        import edge_tts  # imported lazily so missing/incompatible install falls back to SAPI

        communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
        await asyncio.wait_for(communicate.save(out_path), timeout=self.edge_timeout)

    def _edge_default(self, text: str, voice: str, rate: str, pitch: str, out_path: str) -> None:
        box: dict[str, BaseException] = {}

        def _runner() -> None:
            try:
                asyncio.run(self._edge_async(text, voice, rate, pitch, out_path))
            except BaseException as exc:  # noqa: BLE001 - propagated to the caller thread
                box["error"] = exc

        thread = threading.Thread(target=_runner, name="SanctumTTSEdge", daemon=True)
        thread.start()
        thread.join(self.edge_timeout + 5.0)
        if thread.is_alive():
            raise TimeoutError(f"edge-tts 合成超时（>{self.edge_timeout:.0f} 秒）")
        if "error" in box:
            raise box["error"]

    def _edge(self, text: str, voice: str, rate: str, pitch: str, out_path: str) -> None:
        if self._edge_synth is not None:
            self._edge_synth(text, voice, rate, pitch, out_path)
            return
        self._edge_default(text, voice, rate, pitch, out_path)

    def _sapi_default(self, text: str, out_path: str) -> None:
        if os.name != "nt":
            raise RuntimeError("Windows SAPI 仅在 Windows 上可用")
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            tmp_dir = Path(tempfile.mkdtemp(prefix=".sapi-", dir=str(self.cache_dir)))
        except OSError as exc:
            raise RuntimeError(f"无法创建 SAPI 临时目录：{exc}") from exc
        try:
            script_path = tmp_dir / "speak.ps1"
            text_path = tmp_dir / "text.txt"
            script_path.write_text(_SAPI_SCRIPT, encoding="ascii")
            text_path.write_text(text, encoding="utf-8")
            cmd = [
                _find_powershell(),
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-WindowStyle",
                "Hidden",
                "-File",
                str(script_path),
                str(text_path),
                str(out_path),
            ]
            kwargs: dict[str, Any] = {
                "stdin": subprocess.DEVNULL,
                "stdout": subprocess.PIPE,
                "stderr": subprocess.PIPE,
            }
            if os.name == "nt":
                kwargs["creationflags"] = _windows_creationflags()
            try:
                proc = subprocess.run(cmd, timeout=self.sapi_timeout, **kwargs)
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError(f"Windows SAPI 合成超时（>{self.sapi_timeout:.0f} 秒）") from exc
            except OSError as exc:
                raise RuntimeError(f"无法启动 PowerShell/System.Speech：{exc}") from exc
            if proc.returncode != 0:
                detail = (proc.stderr or proc.stdout or b"").decode("utf-8", errors="replace").strip()
                raise RuntimeError(f"Windows SAPI 合成失败（退出码 {proc.returncode}）：{detail[-400:]}")
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def _sapi(self, text: str, out_path: str) -> None:
        if self._sapi_synth is not None:
            self._sapi_synth(text, out_path)
            return
        self._sapi_default(text, out_path)

    def _run_ffmpeg_default(self, cmd: list[str], timeout: float) -> None:
        kwargs: dict[str, Any] = {
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
        }
        if os.name == "nt":
            kwargs["creationflags"] = _windows_creationflags()
        try:
            proc = subprocess.run(cmd, timeout=timeout, **kwargs)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"ffmpeg 机械音效处理超时（>{timeout:.0f} 秒）") from exc
        except OSError as exc:
            raise RuntimeError(f"无法启动 ffmpeg：{exc}") from exc
        if proc.returncode != 0:
            detail = (proc.stderr or b"").decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"ffmpeg 机械音效处理失败（退出码 {proc.returncode}）：{detail[-500:]}")

    # ------------------------------------------------------------------
    # Public synthesis
    # ------------------------------------------------------------------
    def synthesize(
        self,
        text: str,
        voice: str | None = None,
        rate: str | None = None,
        pitch: str | None = None,
        force: bool = False,
    ) -> dict[str, Any]:
        """Return a JSON-serializable audio result; never raises for TTS errors."""

        text_str = text if isinstance(text, str) else str(text or "")
        voice_str = (voice or DEFAULT_VOICE).strip() if isinstance(voice, str) else DEFAULT_VOICE
        voice_str = voice_str or DEFAULT_VOICE
        try:
            rate_str = normalize_tts_rate(rate if rate is not None else DEFAULT_RATE)
            pitch_str = normalize_tts_pitch(pitch if pitch is not None else DEFAULT_PITCH)
        except ValueError as exc:
            raw_hash = compute_cache_hash(text_str, voice_str, str(rate), str(pitch))
            result = self._failure(text_str, voice_str, raw_hash, f"TTS 参数无效：{exc}")
            self._last_result = result
            return result

        cache_hash = compute_cache_hash(text_str, voice_str, rate_str, pitch_str)
        if not text_str.strip():
            result = self._failure(text_str, voice_str, cache_hash, "欢迎语音文本为空，无法合成")
            self._last_result = result
            return result

        wav_path = self.cache_dir / f"{cache_hash}.wav"
        meta_path = self.cache_dir / f"{cache_hash}.json"

        with self._lock:
            try:
                self.cache_dir.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                result = self._failure(text_str, voice_str, cache_hash, f"无法创建语音缓存目录：{exc}")
                self._last_result = result
                return result

            if not force:
                cached = self._try_load_cache(wav_path, meta_path, cache_hash)
                if cached is not None:
                    self._last_result = cached
                    return cached

            if self._ffmpeg_runner is None and not self.ffmpeg_available:
                result = self._failure(
                    text_str,
                    voice_str,
                    cache_hash,
                    "未找到 ffmpeg，无法生成机械语音。请确认 imageio-ffmpeg 已安装或设置 SANCTUM_FFMPEG。",
                )
                self._last_result = result
                return result

            tmp_dir: Path | None = None
            try:
                tmp_dir = Path(tempfile.mkdtemp(prefix=f".{cache_hash[:12]}-", dir=str(self.cache_dir)))
                errors: list[str] = []
                raw_path: Path | None = None
                engine_used: str | None = None

                # 1) edge-tts primary
                edge_path = tmp_dir / "raw_edge.mp3"
                try:
                    self._edge(text_str, voice_str, rate_str, pitch_str, str(edge_path))
                    if not edge_path.is_file() or edge_path.stat().st_size <= 0:
                        raise RuntimeError("edge-tts 未生成音频数据")
                    raw_path = edge_path
                    engine_used = "edge-tts"
                except Exception as exc:
                    errors.append(f"edge-tts：{exc}")
                    logger.warning("edge-tts 合成失败，回退 Windows SAPI：%s", exc)

                # 2) Windows SAPI fallback
                if raw_path is None:
                    sapi_path = tmp_dir / "raw_sapi.wav"
                    try:
                        self._sapi(text_str, str(sapi_path))
                        if not sapi_path.is_file() or sapi_path.stat().st_size <= 0:
                            raise RuntimeError("Windows SAPI 未生成音频数据")
                        raw_path = sapi_path
                        engine_used = "sapi"
                    except Exception as exc:
                        errors.append(f"Windows SAPI：{exc}")
                        logger.warning("Windows SAPI 回退失败：%s", exc)

                if raw_path is None or engine_used is None:
                    detail = "；".join(errors) if errors else "未知错误"
                    result = self._failure(
                        text_str,
                        voice_str,
                        cache_hash,
                        "语音合成失败：edge-tts 与 Windows SAPI 均不可用（"
                        + detail
                        + "）。请检查网络连接，或确认系统已安装中文语音 Microsoft Huihui Desktop 后重试。",
                    )
                    self._last_result = result
                    return result

                # 3) mechanical filter via ffmpeg, output as 44.1k mono s16 WAV
                processed_path = tmp_dir / "processed.wav"
                cmd = build_ffmpeg_command(self._ffmpeg_argv0, raw_path, processed_path)
                runner = self._ffmpeg_runner or self._run_ffmpeg_default
                try:
                    runner(cmd, self.ffmpeg_timeout)
                    if not processed_path.is_file():
                        raise RuntimeError("ffmpeg 未生成输出文件")
                    data = processed_path.read_bytes()
                    if len(data) <= 44:
                        raise RuntimeError("ffmpeg 输出为空或格式无效")
                except Exception as exc:
                    result = self._failure(
                        text_str,
                        voice_str,
                        cache_hash,
                        f"机械音效处理失败（ffmpeg）：{exc}",
                    )
                    self._last_result = result
                    return result

                duration = _duration_from_wav_bytes(data)
                created = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
                sidecar = {
                    "hash": cache_hash,
                    "engine": engine_used,
                    "created": created,
                    "created_ts": time.time(),
                    "voice": voice_str,
                    "rate": rate_str,
                    "pitch": pitch_str,
                    "text": text_str,
                    "filter_version": FILTER_VERSION,
                    "mime": "audio/wav",
                    "duration_estimate": duration,
                    "bytes": len(data),
                }
                try:
                    atomic_write_json(meta_path, sidecar)
                except OSError as exc:
                    logger.warning("写入 TTS sidecar 失败：%s", exc)
                try:
                    os.replace(str(processed_path), str(wav_path))
                except OSError as exc:
                    # Fall back to an atomic write from memory if os.replace failed.
                    try:
                        fd, tmp_name = tempfile.mkstemp(prefix=f".{cache_hash[:12]}.", suffix=".wav", dir=str(self.cache_dir))
                        with os.fdopen(fd, "wb") as handle:
                            handle.write(data)
                        os.replace(tmp_name, str(wav_path))
                    except OSError as exc2:
                        result = self._failure(
                            text_str, voice_str, cache_hash, f"无法写入语音缓存文件：{exc2}"
                        )
                        self._last_result = result
                        return result

                result = self._success(
                    engine=engine_used,
                    source_engine=engine_used,
                    text=text_str,
                    voice=voice_str,
                    data=data,
                    wav_path=wav_path,
                    cache_hash=cache_hash,
                    cache_hit=False,
                )
                self._last_result = result
                logger.info("欢迎语音已生成：engine=%s, hash=%s…, %.2fs", engine_used, cache_hash[:12], duration)
                return result
            except Exception as exc:
                logger.exception("语音合成出现未预期错误")
                result = self._failure(text_str, voice_str, cache_hash, f"语音合成失败：{exc}")
                self._last_result = result
                return result
            finally:
                if tmp_dir is not None:
                    shutil.rmtree(tmp_dir, ignore_errors=True)

    def get_welcome_audio(
        self,
        identity: str,
        domain: str,
        *,
        voice: str | None = None,
        rate: str | None = None,
        pitch: str | None = None,
        force: bool = False,
    ) -> dict[str, Any]:
        return self.synthesize(
            build_welcome_text(identity, domain),
            voice or DEFAULT_VOICE,
            rate or DEFAULT_RATE,
            pitch or DEFAULT_PITCH,
            force=bool(force),
        )

    def prefetch_welcome(
        self,
        identity: str,
        domain: str,
        *,
        voice: str | None = None,
        rate: str | None = None,
        pitch: str | None = None,
    ) -> dict[str, Any]:
        """Warm the cache for the current greeting (returns the audio result)."""

        try:
            return self.get_welcome_audio(identity, domain, voice=voice, rate=rate, pitch=pitch)
        except Exception as exc:  # defensive; synthesize should already never raise
            logger.exception("欢迎语音预取失败")
            return self._failure(build_welcome_text(identity, domain), voice or DEFAULT_VOICE, "", f"预取失败：{exc}")

    prefetch = prefetch_welcome
