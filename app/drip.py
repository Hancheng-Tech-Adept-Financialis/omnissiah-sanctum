"""Authoritative auto/manual "sacred oil drip" timer service.

One daemon thread owns the countdown.  Automatic drips fire once per full
interval (measured with ``time.monotonic``); manual drips have their own
1-second cooldown and deliberately do **not** reset the automatic countdown.
Every accepted drip is persisted atomically to ``state.json`` before the call
returns/reports success.

``total_drops`` and ``event_seq`` survive restarts.  ``session_drops`` is reset
to 0 for every new process; the on-disk value always mirrors the live session
of the process that wrote it.
"""

from __future__ import annotations

import logging
import math
import os
import threading
import time
from pathlib import Path
from typing import Any, Mapping

from .paths import atomic_write_json, load_state_file

logger = logging.getLogger("sanctum.drip")

DEFAULT_INTERVAL_SECONDS = 600.0
MANUAL_COOLDOWN_SECONDS = 1.0
ENV_INTERVAL = "SANCTUM_DRIP_INTERVAL"
_WAIT_SLICE_SECONDS = 0.1  # tick granularity (<= 0.1s as required)


class DripService:
    """Thread-safe drip timer with atomic persistence.

    Parameters
    ----------
    state_path:
        Path to the ``state.json`` file (usually ``<root>/data/state.json``).
    interval:
        Automatic drip interval in seconds.  ``None`` means: read
        ``SANCTUM_DRIP_INTERVAL`` from *env* if valid, else 600 seconds.
        An explicit value always wins over the environment.
    manual_cooldown:
        Minimum seconds between two accepted manual drips (default 1.0).
    env:
        Optional mapping used instead of ``os.environ`` (test injection).
    """

    def __init__(
        self,
        state_path: str | os.PathLike[str],
        interval: float | None = None,
        *,
        manual_cooldown: float = MANUAL_COOLDOWN_SECONDS,
        env: Mapping[str, str] | None = None,
        autosave_initial: bool = True,
    ) -> None:
        self._state_path = Path(state_path)
        self._env = os.environ if env is None else env
        self._interval = self._resolve_interval(interval)
        try:
            cooldown = float(manual_cooldown)
        except (TypeError, ValueError) as exc:
            raise ValueError("manual_cooldown 必须是非负数字") from exc
        if not math.isfinite(cooldown) or cooldown < 0:
            raise ValueError("manual_cooldown 必须是非负数字")
        self._manual_cooldown = cooldown

        self._cond = threading.Condition(threading.RLock())
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._running = False
        self._started_once = False
        self._auto_deadline: float | None = None
        self._last_manual_mono: float | None = None

        existing = load_state_file(self._state_path)
        self._total_drops = int(existing.get("total_drops", 0))
        self._event_seq = int(existing.get("event_seq", 0))
        self._last_drop_ts = existing.get("last_drop_ts")
        self._last_drop_source = existing.get("last_drop_source")
        # Session counters always start fresh for a new DripService instance.
        self._session_drops = 0
        self._session_started_ts = time.time()

        if autosave_initial:
            try:
                with self._cond:
                    self._write_state_locked()
            except OSError as exc:
                logger.error("无法初始化状态文件 %s：%s", self._state_path, exc)

    # ------------------------------------------------------------------
    # Configuration helpers
    # ------------------------------------------------------------------
    def _resolve_interval(self, interval: float | None) -> float:
        if interval is not None:
            value = self._validate_interval(interval, "interval")
            return value
        raw = self._env.get(ENV_INTERVAL)
        if raw not in (None, ""):
            try:
                return self._validate_interval(float(raw), ENV_INTERVAL)
            except (TypeError, ValueError):
                logger.warning("%s=%r 无效，回退到默认间隔 %.0fs", ENV_INTERVAL, raw, DEFAULT_INTERVAL_SECONDS)
        return DEFAULT_INTERVAL_SECONDS

    @staticmethod
    def _validate_interval(value: Any, label: str) -> float:
        try:
            fval = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} 必须是正数") from exc
        if not math.isfinite(fval) or fval <= 0:
            raise ValueError(f"{label} 必须是正数")
        return fval

    @property
    def interval_seconds(self) -> float:
        return self._interval

    @property
    def running(self) -> bool:
        with self._cond:
            return self._running

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def start(self) -> "DripService":
        """Start the daemon timer.  Each start begins a fresh full interval."""

        with self._cond:
            if self._thread is not None and self._thread.is_alive() and self._running:
                return self
            self._stop_event.clear()
            self._running = True
            self._started_once = True
            self._auto_deadline = time.monotonic() + self._interval
            thread = threading.Thread(target=self._run, name="SanctumDripService", daemon=True)
            self._thread = thread
            thread.start()
        logger.info("滴注服务已启动：interval=%ss", self._interval)
        return self

    def stop(self, timeout: float = 2.0) -> None:
        """Stop the timer thread.  State is untouched (no deletion/reset)."""

        with self._cond:
            thread = self._thread
            self._stop_event.set()
            self._running = False
            self._auto_deadline = None
            self._cond.notify_all()
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout)
            if thread.is_alive():
                logger.warning("滴注线程在 %.1fs 内未停止（daemon，进程退出时回收）", timeout)
        with self._cond:
            if self._thread is thread and (thread is None or not thread.is_alive()):
                self._thread = None
        if thread is not None:
            logger.info("滴注服务已停止")

    def __enter__(self) -> "DripService":
        return self.start()

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.stop()

    # ------------------------------------------------------------------
    # Timer thread
    # ------------------------------------------------------------------
    def _run(self) -> None:
        while True:
            with self._cond:
                if self._stop_event.is_set():
                    break
                now = time.monotonic()
                deadline = self._auto_deadline
                if deadline is None:
                    # Not expected while running; wait briefly for stop/start.
                    self._cond.wait(_WAIT_SLICE_SECONDS)
                    continue
                if now >= deadline:
                    try:
                        self._record_drip_locked("auto")
                    except Exception as exc:  # persistence problems must not kill the timer
                        logger.error("自动滴注保存失败：%s", exc)
                    # Schedule the next automatic drip.  If the machine slept and
                    # several intervals were missed, only one drip fires now and
                    # the cadence remains aligned to the original grid.
                    after = time.monotonic()
                    nxt = deadline + self._interval
                    if nxt <= after:
                        missed = int((after - deadline) // self._interval) + 1
                        nxt = deadline + missed * self._interval
                    self._auto_deadline = nxt
                    self._cond.notify_all()
                    continue
                wait_for = min(max(deadline - now, 0.0), _WAIT_SLICE_SECONDS)
                self._cond.wait(wait_for)

    # ------------------------------------------------------------------
    # State access (callers must hold self._cond)
    # ------------------------------------------------------------------
    def _state_dict_locked(self) -> dict[str, Any]:
        return {
            "version": 1,
            "total_drops": self._total_drops,
            "session_drops": self._session_drops,
            "last_drop_ts": self._last_drop_ts,
            "last_drop_source": self._last_drop_source,
            "event_seq": self._event_seq,
            "session_started_ts": self._session_started_ts,
        }

    def _write_state_locked(self) -> None:
        atomic_write_json(self._state_path, self._state_dict_locked())

    def _record_drip_locked(self, source: str) -> None:
        """Increment counters, persist, then commit (rollback on write error)."""

        previous = (
            self._total_drops,
            self._session_drops,
            self._last_drop_ts,
            self._last_drop_source,
            self._event_seq,
        )
        self._total_drops += 1
        self._session_drops += 1
        self._last_drop_ts = time.time()
        self._last_drop_source = source
        self._event_seq += 1
        try:
            self._write_state_locked()
        except BaseException:
            (
                self._total_drops,
                self._session_drops,
                self._last_drop_ts,
                self._last_drop_source,
                self._event_seq,
            ) = previous
            raise

    def _cooldown_remaining_locked(self, now: float) -> float:
        if self._last_manual_mono is None or self._manual_cooldown <= 0:
            return 0.0
        remaining = self._manual_cooldown - (now - self._last_manual_mono)
        return max(0.0, remaining)

    def _snapshot_locked(self) -> dict[str, Any]:
        now = time.monotonic()
        if self._running and self._auto_deadline is not None:
            remaining = max(0.0, self._auto_deadline - now)
        elif not self._started_once:
            remaining = self._interval
        else:
            remaining = 0.0
        return {
            "total_drops": self._total_drops,
            "session_drops": self._session_drops,
            "remaining_seconds": round(max(0.0, float(remaining)), 3),
            "interval_seconds": float(self._interval),
            "last_drop_ts": self._last_drop_ts,
            "last_drop_source": self._last_drop_source,
            "event_seq": self._event_seq,
            "cooldown_remaining": round(self._cooldown_remaining_locked(now), 3),
            "session_started_ts": self._session_started_ts,
            "running": self._running,
        }

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def snapshot(self) -> dict[str, Any]:
        """Return a JSON-serializable snapshot (remaining_seconds >= 0)."""

        with self._cond:
            return self._snapshot_locked()

    def manual_drip(self) -> dict[str, Any]:
        """Perform a manual drip if the 1-second cooldown has elapsed.

        The automatic countdown is intentionally left untouched.
        """

        with self._cond:
            now = time.monotonic()
            remaining = self._cooldown_remaining_locked(now)
            if remaining > 0.0:
                return {
                    "ok": False,
                    "cooldown_remaining": round(remaining, 3),
                    "error": f"圣油尚温，请稍候 {remaining:.1f} 秒再滴注",
                    "state": self._snapshot_locked(),
                }
            try:
                self._record_drip_locked("manual")
            except Exception as exc:
                logger.error("手动滴注保存失败：%s", exc)
                return {
                    "ok": False,
                    "cooldown_remaining": round(remaining, 3),
                    "error": f"无法保存滴注状态：{exc}",
                    "state": self._snapshot_locked(),
                }
            self._last_manual_mono = now
            self._cond.notify_all()
            return {
                "ok": True,
                "cooldown_remaining": 0.0,
                "state": self._snapshot_locked(),
            }

    def wait_for_change(self, after_event_seq: int, timeout: float = 30.0) -> dict[str, Any]:
        """Block until ``event_seq`` advances past *after_event_seq* or timeout.

        Optional helper for push-style integrations; always returns a snapshot.
        """

        deadline = time.monotonic() + max(0.0, float(timeout))
        with self._cond:
            while self._event_seq <= after_event_seq:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self._cond.wait(min(remaining, _WAIT_SLICE_SECONDS))
            return self._snapshot_locked()
