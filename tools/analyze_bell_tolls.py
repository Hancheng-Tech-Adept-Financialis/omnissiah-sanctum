"""Extract the three bell-strike onset times from assets/audio/bell_tolls.mp3.

The MP3 is decoded by FFmpeg (through a pipe; no huge temp file) to 48 kHz mono
float PCM. A 5 ms RMS envelope is smoothed by 20 ms. The three strongest
well-separated energy peaks (>=1.8 s apart) locate the three tolls; for each
peak we walk back to the local pre-strike minimum and take the first upward
crossing of 35% of the peak's rise as the onset. This follows the audible
attack rather than the later beating peaks of the bell's partials.

Writes assets/audio/bell_cues.json: {"tolls": [t1, t2, t3]} (seconds).
Run:  python tools/analyze_bell_tolls.py
"""
from __future__ import annotations
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np

PROJECT = Path(__file__).resolve().parents[1]
AUDIO = PROJECT / "assets" / "audio" / "bell_tolls.mp3"
CUES = PROJECT / "assets" / "audio" / "bell_cues.json"


def find_ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass
    # bundled helper used during the original asset preparation
    candidate = PROJECT.parent / "omnissiah-hymn" / ".deps" / "imageio_ffmpeg" / "binaries" / "ffmpeg-win-x86_64-v9.0.2.exe"
    if candidate.exists():
        return str(candidate)
    raise SystemExit("ffmpeg not found; install imageio-ffmpeg or add ffmpeg to PATH")


def decode_mono_48k(ffmpeg: str) -> np.ndarray:
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(AUDIO),
           "-vn", "-ac", "1", "-ar", "48000", "-f", "s16le", "-"]
    raw = subprocess.run(cmd, check=True, stdout=subprocess.PIPE).stdout
    return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0


def main() -> int:
    x = decode_mono_48k(find_ffmpeg())
    sr, hop_ms = 48000, 5
    hop = int(sr * hop_ms / 1000)
    n = len(x) // hop
    if n < 100:
        raise SystemExit("bell audio is too short")
    rms = np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-12)
    smooth_n = 4  # 20 ms
    env = np.convolve(rms, np.ones(smooth_n) / smooth_n, mode="same")
    t = np.arange(n) * hop / sr
    peak_amp = float(np.abs(x).max())
    max_env = float(env.max())

    # Strongest local maxima of the smoothed envelope, at least 1.8 s apart.
    candidates: list[tuple[int, float]] = []
    radius = int(0.2 / (hop / sr))  # +/-200 ms local maximum window
    for i in range(radius, n - radius):
        if env[i] >= env[i - radius:i + radius + 1].max() - 1e-12 and env[i] >= 0.25 * max_env:
            candidates.append((i, float(env[i])))
    selected: list[tuple[int, float]] = []
    for i, val in sorted(candidates, key=lambda p: -p[1]):
        if all(abs(t[i] - t[j]) >= 1.8 for j, _ in selected):
            selected.append((i, val))
        if len(selected) >= 3:
            break
    if len(selected) != 3:
        raise SystemExit(f"expected 3 separable toll peaks, found {len(selected)}: {selected}")

    onsets: list[float] = []
    detail: list[dict] = []
    for i, peak_val in sorted(selected):
        back = int(round(0.35 / (hop / sr)))  # inspect at most 350 ms before peak
        j0 = max(0, i - back)
        window = env[j0:i + 1]
        local_min = float(window.min())
        j_min = j0 + int(window.argmin())
        threshold = local_min + 0.35 * (peak_val - local_min)
        crossing = j_min + int(np.argmax(env[j_min:i + 1] >= threshold))
        onset = round(float(t[crossing]), 3)
        onsets.append(onset)
        detail.append({"onset_s": onset, "peak_s": round(float(t[i]), 3),
                       "peak_rms_dbfs": round(float(20 * np.log10(peak_val + 1e-9)), 1),
                       "pre_local_min_dbfs": round(float(20 * np.log10(local_min + 1e-9)), 1)})

    if len(onsets) != 3 or any(b - a < 1.5 for a, b in zip(onsets, onsets[1:])):
        raise SystemExit(f"unexpected onset structure: {detail}")

    payload = {"tolls": onsets}
    CUES.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "audio": str(AUDIO.relative_to(PROJECT)),
        "duration_s": round(len(x) / sr, 3),
        "peak_amplitude": round(peak_amp, 4),
        "tolls_s": onsets,
        "detail": detail,
        "cues": str(CUES.relative_to(PROJECT)),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
