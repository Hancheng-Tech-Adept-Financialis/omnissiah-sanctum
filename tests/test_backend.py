"""Pure-code backend tests (no real app launches, no network, no webview, no tray).

Run from the project root:

    set PYTHONPATH=%CD%\\.deps
    python -m unittest tests.test_backend -v
"""

from __future__ import annotations

import base64
import copy
import http.client
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import uuid
import wave
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
DEPS = ROOT / ".deps"
if DEPS.is_dir() and str(DEPS) not in sys.path:
    sys.path.insert(0, str(DEPS))

from app import paths  # noqa: E402
from app.drip import DripService  # noqa: E402
from app.launchers import OrchestratorManager  # noqa: E402
from app.paths import (  # noqa: E402
    default_config,
    default_orchestrators,
    load_config,
    load_state,
    merge_orchestrators,
    normalize_process_names,
    save_config,
)
from app.sanctum_api import SanctumAPI  # noqa: E402
from app.static_server import SanctumStaticServer  # noqa: E402
from app.tts_engine import (  # noqa: E402
    FILTER_VERSION,
    MECHANICAL_FILTER,
    TTSService,
    build_ffmpeg_command,
    build_welcome_text,
    compute_cache_hash,
    normalize_tts_pitch,
    normalize_tts_rate,
)
from app.winutil import SingleInstance  # noqa: E402


def wait_until(predicate, timeout: float = 2.0, step: float = 0.02) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(step)
    return bool(predicate())


def wav_bytes(frames: int = 2205, rate: int = 44100) -> bytes:
    """A tiny valid 44.1 kHz mono s16 WAV (0.05 s by default)."""

    buf = io.BytesIO()
    with wave.open(buf, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"\x00\x01" * frames)
    return buf.getvalue()


class FakeProc:
    """psutil-like process object backed by a dict."""

    def __init__(self, pid: int, name: str, exe: str | None = None) -> None:
        self.info = {"pid": pid, "name": name, "exe": exe}


# ===========================================================================
# A. paths.py
# ===========================================================================
class PathsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="sanctum-test-paths-")
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_default_config_created_with_expected_seed(self) -> None:
        cfg = load_config(self.root)
        self.assertEqual(cfg["identity"], "Alpha-01")
        self.assertEqual(cfg["domain"], "逻辑铸造界")
        self.assertIs(cfg["skip_bell"], False)
        self.assertIs(cfg["bgm_enabled"], True)
        self.assertAlmostEqual(cfg["bgm_volume"], 0.22)
        self.assertEqual(cfg["tts_voice"], "zh-CN-XiaoyiNeural")
        self.assertEqual(cfg["tts_rate"], "-8%")
        self.assertEqual(cfg["tts_pitch"], "-6Hz")
        self.assertEqual([o["id"] for o in cfg["orchestrators"]], ["dsh", "claude", "gemini", "codex"])
        by_id = {o["id"]: o for o in cfg["orchestrators"]}
        self.assertEqual(by_id["dsh"]["kind"], "exe")
        self.assertEqual(by_id["dsh"]["display"], "DeepSeek Harness")
        self.assertEqual(by_id["dsh"]["process_names"], ["DeepSeek Harness.exe"])
        self.assertEqual(by_id["claude"]["kind"], "msix")
        self.assertEqual(by_id["claude"]["app_id"], "Claude_pzs8sxrjxfjjc!Claude")
        self.assertEqual(by_id["claude"]["process_names"], ["claude.exe"])
        self.assertEqual(by_id["gemini"]["path"], r"C:\Users\forse\AppData\Local\Google\Gemini\Gemini.exe")
        self.assertEqual(by_id["codex"]["kind"], "msix")
        self.assertEqual(by_id["codex"]["app_id"], "OpenAI.Codex_2p2nqsd0c76g0!App")
        self.assertEqual(by_id["codex"]["process_names"], ["ChatGPT.exe"])

        config_file = paths.config_path(self.root)
        self.assertTrue(config_file.is_file())
        raw = config_file.read_text(encoding="utf-8")
        self.assertIn("逻辑铸造界", raw)  # ensure_ascii=False
        self.assertNotIn("\\u903b", raw)
        self.assertEqual(json.loads(raw), cfg)
        # default_config returns fresh copies
        first = default_config()
        first["orchestrators"][0]["path"] = "changed"
        self.assertNotEqual(default_orchestrators()[0]["path"], "changed")

    def test_save_config_roundtrip(self) -> None:
        cfg = load_config(self.root)
        cfg["identity"] = "Beta-02"
        cfg["bgm_volume"] = 0.5
        cfg["orchestrators"][0]["path"] = r"C:\Custom\dsh.exe"
        save_config(cfg, self.root)
        again = load_config(self.root)
        self.assertEqual(again["identity"], "Beta-02")
        self.assertEqual(again["bgm_volume"], 0.5)
        self.assertEqual(again["orchestrators"][0]["path"], r"C:\Custom\dsh.exe")
        # no leftover temp files next to config.json
        self.assertEqual(sorted(p.name for p in (self.root / "data").iterdir()), ["config.json"])

    def test_corrupt_config_is_backed_up_and_recovered(self) -> None:
        config_file = paths.config_path(self.root)
        config_file.parent.mkdir(parents=True, exist_ok=True)
        config_file.write_text('{"identity": "Broken", ', encoding="utf-8")
        cfg = load_config(self.root)
        self.assertEqual(cfg, default_config())
        backups = list(config_file.parent.glob("config.corrupt-*.json"))
        self.assertEqual(len(backups), 1)
        self.assertIn('"Broken"', backups[0].read_text(encoding="utf-8"))
        self.assertEqual(json.loads(config_file.read_text(encoding="utf-8")), default_config())

    def test_config_with_missing_or_bad_fields_merges_defaults(self) -> None:
        config_file = paths.config_path(self.root)
        config_file.parent.mkdir(parents=True, exist_ok=True)
        config_file.write_text(
            json.dumps(
                {
                    "identity": "  Gamma-03  ",
                    "domain": "",
                    "bgm_volume": 9,
                    "skip_bell": "yes",
                    "orchestrators": {"codex": {"process_names": "ChatGPT.exe, codex.exe"}},
                }
            ),
            encoding="utf-8",
        )
        cfg = load_config(self.root)
        self.assertEqual(cfg["identity"], "Gamma-03")
        self.assertEqual(cfg["domain"], "逻辑铸造界")
        self.assertEqual(cfg["bgm_volume"], 0.22)
        self.assertIs(cfg["skip_bell"], False)
        codex = next(o for o in cfg["orchestrators"] if o["id"] == "codex")
        self.assertEqual(codex["process_names"], ["ChatGPT.exe", "codex.exe"])
        self.assertEqual(codex["app_id"], "OpenAI.Codex_2p2nqsd0c76g0!App")
        # repaired file is persisted as a list
        raw = json.loads(config_file.read_text(encoding="utf-8"))
        self.assertIsInstance(raw["orchestrators"], list)
        self.assertEqual(len(raw["orchestrators"]), 4)

    def test_state_roundtrip_and_corrupt_backup(self) -> None:
        state_file = paths.state_path(self.root)
        self.assertEqual(load_state(self.root)["total_drops"], 0)
        paths.save_state({"total_drops": 7, "event_seq": 9, "last_drop_ts": 123.5, "last_drop_source": "manual"}, self.root)
        loaded = load_state(self.root)
        self.assertEqual(loaded["total_drops"], 7)
        self.assertEqual(loaded["event_seq"], 9)
        self.assertEqual(loaded["last_drop_ts"], 123.5)
        self.assertEqual(loaded["last_drop_source"], "manual")
        self.assertEqual(loaded["session_drops"], 0)
        state_file.write_text("not json at all", encoding="utf-8")
        recovered = load_state(self.root)
        self.assertEqual(recovered["total_drops"], 0)
        backups = list(state_file.parent.glob("state.corrupt-*.json"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(encoding="utf-8"), "not json at all")
        self.assertEqual(json.loads(state_file.read_text(encoding="utf-8"))["total_drops"], 0)

    def test_process_names_validation_and_merge(self) -> None:
        self.assertEqual(normalize_process_names("ChatGPT.exe, chatgpt.exe; codex.exe"), ["ChatGPT.exe", "codex.exe"])
        self.assertEqual(normalize_process_names(["  Foo.exe ", "", "foo.EXE", "Bar.exe"]), ["Foo.exe", "Bar.exe"])
        for bad in (" ", [], ["ok.exe", 5], ["x" * 200], ["bad\nname"], 123):
            with self.assertRaises(ValueError):
                normalize_process_names(bad)
        merged = merge_orchestrators({"dsh": {"display": "自定义 Harness", "process_names": ["a.exe"]}})
        self.assertEqual(merged[0]["display"], "自定义 Harness")
        self.assertEqual(merged[0]["process_names"], ["a.exe"])
        self.assertEqual(merged[2]["id"], "gemini")  # defaults retained


# ===========================================================================
# B. launchers.py
# ===========================================================================
class OrchestratorManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="sanctum-test-launch-")
        self.root = Path(self._tmp.name)
        self.fake_exe = self.root / "FakeDSH.exe"
        self.fake_exe.write_bytes(b"MZ-fake")
        self.launched: list[dict] = []

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _config(self) -> dict:
        cfg = default_config()
        cfg["orchestrators"][0]["path"] = str(self.fake_exe)
        return cfg

    def _launcher(self, plan):
        self.launched.append(copy.deepcopy(plan))
        return 4321

    def _manager(self, *, procs=None, env=None, launcher=None, **kwargs) -> OrchestratorManager:
        procs = procs if procs is not None else []
        return OrchestratorManager(
            self._config(),
            launcher=self._launcher if launcher is None else launcher,
            process_iter=lambda: list(procs),
            env={} if env is None else env,
            post_launch_wait=kwargs.pop("post_launch_wait", 0.0),
            **kwargs,
        )

    def test_statuses_detection_is_case_insensitive_and_specific(self) -> None:
        procs = [
            FakeProc(101, "deepseek harness.EXE"),
            FakeProc(202, "CLAUDE.EXE"),
            FakeProc(303, "gemini.exe", r"C:\Program Files\Google\Gemini.exe"),
            FakeProc(404, "ChatGPT.exe", r"C:\Program Files\WindowsApps\OpenAI.Codex_x\app\ChatGPT.exe"),
            FakeProc(405, "codex.exe"),
            FakeProc(406, "codex-windows-sandbox-service.exe"),
            FakeProc(407, "chrome.exe"),
        ]
        manager = self._manager(procs=procs)
        statuses = manager.statuses()
        self.assertEqual(set(statuses), {"dsh", "claude", "gemini", "codex"})
        self.assertTrue(statuses["dsh"]["running"])
        self.assertEqual(statuses["dsh"]["pids"], [101])
        self.assertEqual(statuses["claude"]["pids"], [202])
        self.assertEqual(statuses["gemini"]["pids"], [303])
        # Only ChatGPT.exe counts for codex; codex.exe / sandbox helper do not.
        self.assertEqual(statuses["codex"]["pids"], [404])
        for oid, st in statuses.items():
            for key in ("id", "name", "running", "pids", "path", "app_id", "kind", "process_names"):
                self.assertIn(key, st, f"{oid} missing {key}")
            self.assertEqual(st["id"], oid)
            self.assertIsInstance(st["pids"], list)
        self.assertEqual(statuses["claude"]["name"], "Claude 桌面端")
        self.assertTrue(statuses["claude"]["running"])
        self.assertTrue(statuses["codex"]["target_ready"])
        # JSON serializable
        json.dumps(statuses, ensure_ascii=False)
        # Empty process list => nothing running
        manager2 = self._manager(procs=[])
        self.assertFalse(any(st["running"] for st in manager2.statuses().values()))

    def test_extra_process_name_variants_can_be_configured(self) -> None:
        procs = [FakeProc(405, "CODEX.EXE")]
        manager = self._manager(procs=procs)
        self.assertFalse(manager.statuses()["codex"]["running"])
        res = manager.update("codex", {"process_names": "ChatGPT.exe, codex.exe"})
        self.assertTrue(res["ok"])
        self.assertEqual(res["orchestrator"]["process_names"], ["ChatGPT.exe", "codex.exe"])
        self.assertEqual(manager.statuses()["codex"]["pids"], [405])

    def test_constructor_accepts_bare_id_mapping_and_list(self) -> None:
        from_mapping = OrchestratorManager(
            {"dsh": {"display": "自定义 DSH", "process_names": ["MyDSH.exe"]}},
            process_iter=lambda: [FakeProc(77, "mydsh.EXE")],
            post_launch_wait=0.0,
        )
        statuses = from_mapping.statuses()
        self.assertEqual(set(statuses), {"dsh", "claude", "gemini", "codex"})
        self.assertEqual(statuses["dsh"]["name"], "自定义 DSH")
        self.assertEqual(statuses["dsh"]["pids"], [77])
        from_list = OrchestratorManager(
            [{"id": "dsh", "display": "List DSH", "process_names": ["ListDSH.exe"]}],
            process_iter=lambda: [],
            post_launch_wait=0.0,
        )
        self.assertEqual(from_list.statuses()["dsh"]["name"], "List DSH")
        self.assertEqual(len(from_list.orchestrators), 4)

    def test_wake_already_running_does_not_launch(self) -> None:
        manager = self._manager(procs=[FakeProc(101, "DeepSeek Harness.exe")])
        result = manager.wake("dsh")
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "already_running")
        self.assertEqual(result["pids"], [101])
        self.assertEqual(self.launched, [])

    def test_wake_exe_launching_plan(self) -> None:
        manager = self._manager(procs=[])
        result = manager.wake("dsh")
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "launching")
        self.assertEqual(result["pid"], 4321)
        self.assertEqual(result["running"], False)
        self.assertEqual(len(self.launched), 1)
        plan = self.launched[0]
        self.assertEqual(plan["kind"], "exe")
        self.assertEqual(plan["argv"], [str(self.fake_exe)])
        self.assertEqual(plan["cwd"], str(self.root))
        json.dumps(result, ensure_ascii=False)

    def test_wake_msix_launching_plan_uses_explorer_shell_appsfolder(self) -> None:
        manager = self._manager(procs=[])
        result = manager.wake("codex")
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "launching")
        self.assertEqual(len(self.launched), 1)
        plan = self.launched[0]
        self.assertEqual(plan["kind"], "msix")
        self.assertEqual(plan["argv"][1], "shell:AppsFolder\\OpenAI.Codex_2p2nqsd0c76g0!App")
        self.assertTrue(plan["argv"][0].lower().endswith("explorer.exe"))
        self.assertIsNone(plan["cwd"])
        # claude packaged app id too
        self.launched.clear()
        manager.wake("claude")
        self.assertEqual(self.launched[0]["argv"][1], "shell:AppsFolder\\Claude_pzs8sxrjxfjjc!Claude")

    def test_wake_missing_path(self) -> None:
        manager = self._manager(procs=[])
        res = manager.update("dsh", {"path": str(self.root / "does-not-exist.exe")})
        self.assertTrue(res["ok"])
        result = manager.wake("dsh")
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "missing_path")
        self.assertIn("未找到", result["error"])
        self.assertEqual(self.launched, [])

    def test_wake_unknown_id_and_launcher_error(self) -> None:
        manager = self._manager(procs=[])
        unknown = manager.wake("nope")
        self.assertFalse(unknown["ok"])
        self.assertEqual(unknown["status"], "error")

        def boom(plan):
            raise OSError("launch exploded")

        manager2 = self._manager(procs=[], launcher=boom)
        result = manager2.wake("dsh")
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "error")
        self.assertIn("launch exploded", result["error"])

    def test_wake_protection_env_blocks_without_launching(self) -> None:
        env = {"SANCTUM_TEST_PROTECT_IDS": "dsh,claude,gemini"}
        manager = self._manager(procs=[], env=env)
        for oid in ("dsh", "claude", "gemini"):
            result = manager.wake(oid)
            self.assertEqual(result["status"], "protected", oid)
            self.assertFalse(result["ok"])
            self.assertFalse(result.get("protected", False) is False)
        self.assertEqual(self.launched, [])
        # Non-protected id is allowed; env is read fresh on each call.
        allowed = manager.wake("codex")
        self.assertEqual(allowed["status"], "launching")
        self.assertEqual([p["id"] for p in self.launched], ["codex"])
        env["SANCTUM_TEST_PROTECT_IDS"] = "dsh,claude,gemini,codex"
        self.launched.clear()
        self.assertEqual(manager.wake("codex")["status"], "protected")
        self.assertEqual(self.launched, [])

    def test_wake_polls_for_process_after_launch(self) -> None:
        procs: list = []

        def launcher(plan):
            plan_id = plan["id"]
            if plan_id == "dsh":
                procs.append(FakeProc(777, "DeepSeek Harness.exe"))
            else:
                procs.append(FakeProc(888, "chatgpt.exe"))
            return 777

        manager = self._manager(procs=procs, launcher=launcher, post_launch_wait=0.5, post_launch_poll=0.01)
        started = time.monotonic()
        result = manager.wake("dsh")
        elapsed = time.monotonic() - started
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "launching")
        self.assertTrue(result["running"])
        self.assertEqual(result["pids"], [777])
        self.assertLess(elapsed, 0.3)
        # Already running after detection
        self.assertEqual(manager.wake("dsh")["status"], "already_running")

    def test_update_validation_persistence_and_rollback(self) -> None:
        cfg = self._config()
        config_file = paths.config_path(self.root)
        manager = OrchestratorManager(
            cfg, config_path=config_file, process_iter=lambda: [], post_launch_wait=0.0
        )
        # invalid patches
        for patch in (
            {"kind": "bat"},
            {"process_names": []},
            {"process_names": " , ; "},
            {"bogus": 1},
            {"path": 123},
            {"app_id": "not-an-aumid"},
            "not-a-dict",
        ):
            res = manager.update("codex", patch)
            self.assertFalse(res["ok"], repr(patch))
            self.assertIn("error", res)
        self.assertEqual(manager.get("codex")["app_id"], "OpenAI.Codex_2p2nqsd0c76g0!App")
        # valid update: process names + quoted path is cleaned
        new_path = str(self.root / "Other Harness.exe")
        res = manager.update(
            "dsh",
            {"path": f'"{new_path}"', "process_names": "DeepSeek Harness.exe, dsh.exe", "kind": "exe"},
        )
        self.assertTrue(res["ok"], res)
        self.assertTrue(res["persisted"])
        self.assertEqual(res["orchestrator"]["path"], new_path)
        self.assertEqual(res["orchestrator"]["process_names"], ["DeepSeek Harness.exe", "dsh.exe"])
        saved = load_config(self.root)
        saved_dsh = next(o for o in saved["orchestrators"] if o["id"] == "dsh")
        self.assertEqual(saved_dsh["path"], new_path)
        self.assertEqual(saved_dsh["process_names"], ["DeepSeek Harness.exe", "dsh.exe"])
        # switching codex to exe requires a path in the same (or earlier) patch
        self.assertFalse(manager.update("codex", {"kind": "exe"})["ok"])
        ok = manager.update("codex", {"kind": "exe", "path": str(self.fake_exe)})
        self.assertTrue(ok["ok"], ok)
        self.assertEqual(ok["orchestrator"]["kind"], "exe")
        # unknown orchard id
        self.assertFalse(manager.update("missing", {"path": "x"})["ok"])
        # persistence failure rolls back memory
        def failing_save():
            raise OSError("disk full")

        old_path = manager.get("dsh")["path"]
        manager._save = failing_save
        res = manager.update("dsh", {"path": str(self.fake_exe)})
        self.assertFalse(res["ok"])
        self.assertIn("disk full", res["error"])
        self.assertEqual(manager.get("dsh")["path"], old_path)

    def test_wake_with_real_temp_executable_but_fake_launcher_only(self) -> None:
        # Wake never touches process APIs when an injected launcher is used.
        manager = self._manager(procs=[])
        res = manager.wake("dsh")
        self.assertEqual(res["status"], "launching")
        self.assertEqual(self.launched[0]["kind"], "exe")
        self.assertTrue(os.path.isfile(self.launched[0]["path"]))


# ===========================================================================
# C. drip.py
# ===========================================================================
class DripServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="sanctum-test-drip-")
        self.root = Path(self._tmp.name)
        self.state_file = paths.state_path(self.root)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_snapshot_keys_and_interval_priority(self) -> None:
        svc = DripService(self.state_file, interval=0.25, env={"SANCTUM_DRIP_INTERVAL": "9"})
        self.assertEqual(svc.interval_seconds, 0.25)
        snap = svc.snapshot()
        for key in (
            "total_drops",
            "session_drops",
            "remaining_seconds",
            "interval_seconds",
            "last_drop_ts",
            "last_drop_source",
            "event_seq",
            "cooldown_remaining",
        ):
            self.assertIn(key, snap)
        self.assertEqual(snap["total_drops"], 0)
        self.assertEqual(snap["session_drops"], 0)
        self.assertAlmostEqual(snap["remaining_seconds"], 0.25)
        self.assertIsNone(snap["last_drop_ts"])
        self.assertEqual(snap["event_seq"], 0)
        json.dumps(snap)
        self.assertTrue(self.state_file.is_file())
        self.assertEqual(json.loads(self.state_file.read_text(encoding="utf-8"))["total_drops"], 0)

        env_svc = DripService(self.state_file, env={"SANCTUM_DRIP_INTERVAL": "0.8"})
        self.assertEqual(env_svc.interval_seconds, 0.8)
        default_svc = DripService(self.state_file, env={})
        self.assertEqual(default_svc.interval_seconds, 600.0)
        bad_env = DripService(self.state_file, env={"SANCTUM_DRIP_INTERVAL": "abc"})
        self.assertEqual(bad_env.interval_seconds, 600.0)
        with self.assertRaises(ValueError):
            DripService(self.state_file, interval=-1)
        with self.assertRaises(ValueError):
            DripService(self.state_file, interval=float("nan"))
        svc.stop()
        env_svc.stop()
        default_svc.stop()
        bad_env.stop()

    def test_auto_drips_persist_and_stop(self) -> None:
        svc = DripService(self.state_file, interval=0.25)
        svc.start()
        try:
            snap = svc.snapshot()
            self.assertLessEqual(snap["remaining_seconds"], 0.25)
            self.assertGreater(snap["remaining_seconds"], 0.0)
            # Wait for at least two full automatic intervals, then stop cleanly.
            self.assertTrue(wait_until(lambda: svc.snapshot()["total_drops"] >= 2, 2.0))
        finally:
            svc.stop()
        self.assertFalse(svc.running)
        snap = svc.snapshot()
        after_stop = snap["total_drops"]
        self.assertGreaterEqual(after_stop, 2)
        self.assertEqual(snap["event_seq"], after_stop)
        self.assertEqual(snap["session_drops"], after_stop)
        self.assertEqual(snap["last_drop_source"], "auto")
        self.assertIsNotNone(snap["last_drop_ts"])
        self.assertEqual(snap["remaining_seconds"], 0.0)
        on_disk = json.loads(self.state_file.read_text(encoding="utf-8"))
        self.assertEqual(on_disk["total_drops"], after_stop)
        self.assertEqual(on_disk["session_drops"], after_stop)
        self.assertEqual(on_disk["last_drop_source"], "auto")
        self.assertIsInstance(on_disk["session_started_ts"], float)
        time.sleep(0.35)
        self.assertEqual(svc.snapshot()["total_drops"], after_stop)
        # stop() is idempotent and does not delete state
        svc.stop()
        self.assertTrue(self.state_file.is_file())
        self.assertEqual(json.loads(self.state_file.read_text(encoding="utf-8"))["total_drops"], after_stop)

    def test_manual_drip_cooldown_and_auto_countdown_untouched(self) -> None:
        svc = DripService(self.state_file, interval=5.0)
        svc.start()
        try:
            before = svc.snapshot()
            first = svc.manual_drip()
            self.assertTrue(first["ok"], first)
            self.assertEqual(first["state"]["total_drops"], 1)
            self.assertEqual(first["state"]["session_drops"], 1)
            self.assertEqual(first["state"]["last_drop_source"], "manual")
            self.assertEqual(first["state"]["event_seq"], 1)
            self.assertIsInstance(first["state"]["last_drop_ts"], float)
            on_disk = json.loads(self.state_file.read_text(encoding="utf-8"))
            self.assertEqual(on_disk["total_drops"], 1)
            self.assertEqual(on_disk["last_drop_source"], "manual")
            # auto countdown continues (roughly) where it was — not reset to 5s
            time.sleep(0.08)
            after = svc.snapshot()
            self.assertGreater(after["remaining_seconds"], 3.5)
            self.assertLessEqual(after["remaining_seconds"], before["remaining_seconds"] + 0.05)
            self.assertLess(after["remaining_seconds"], 5.0)

            second = svc.manual_drip()
            self.assertFalse(second["ok"])
            self.assertGreater(second["cooldown_remaining"], 0.0)
            self.assertLessEqual(second["cooldown_remaining"], 1.0)
            self.assertEqual(second["state"]["total_drops"], 1)
            self.assertEqual(svc.snapshot()["total_drops"], 1)

            # after the 1.0s cooldown a second manual drip is accepted
            self.assertTrue(
                wait_until(lambda: svc.snapshot()["cooldown_remaining"] <= 0.0, 1.6, step=0.03)
            )
            third = svc.manual_drip()
            self.assertTrue(third["ok"], third)
            self.assertEqual(third["state"]["total_drops"], 2)
            self.assertEqual(third["state"]["session_drops"], 2)
            self.assertEqual(third["state"]["event_seq"], 2)
            # still not reset to full interval after the cooldown wait
            self.assertLess(svc.snapshot()["remaining_seconds"], 4.5)
            self.assertGreater(svc.snapshot()["remaining_seconds"], 2.5)
        finally:
            svc.stop()
        self.assertEqual(json.loads(self.state_file.read_text(encoding="utf-8"))["total_drops"], 2)

    def test_state_persists_total_but_session_resets_on_reload(self) -> None:
        svc = DripService(self.state_file, interval=10.0)
        first = svc.manual_drip()
        self.assertTrue(first["ok"])
        svc.stop()
        reloaded = DripService(self.state_file, interval=10.0)
        try:
            snap = reloaded.snapshot()
            self.assertEqual(snap["total_drops"], 1)
            self.assertEqual(snap["session_drops"], 0)
            self.assertEqual(snap["event_seq"], 1)
            self.assertEqual(snap["last_drop_source"], "manual")
            self.assertIsNotNone(snap["last_drop_ts"])
            again = reloaded.manual_drip()
            self.assertTrue(again["ok"])
            self.assertEqual(again["state"]["total_drops"], 2)
            self.assertEqual(again["state"]["session_drops"], 1)
            self.assertEqual(again["state"]["event_seq"], 2)
            self.assertTrue(self.state_file.is_file())
            on_disk = json.loads(self.state_file.read_text(encoding="utf-8"))
            self.assertEqual(on_disk["total_drops"], 2)
            self.assertEqual(on_disk["session_drops"], 1)
        finally:
            reloaded.stop()

    def test_concurrent_manual_drips_only_one_succeeds(self) -> None:
        svc = DripService(self.state_file, interval=30.0)
        barrier = threading.Barrier(6)
        results: list[dict] = []
        lock = threading.Lock()

        def worker() -> None:
            barrier.wait(timeout=2.0)
            res = svc.manual_drip()
            with lock:
                results.append(res)

        threads = [threading.Thread(target=worker) for _ in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=3.0)
        self.assertEqual(len(results), 6)
        ok_count = sum(1 for r in results if r["ok"])
        self.assertEqual(ok_count, 1)
        self.assertEqual(svc.snapshot()["total_drops"], 1)
        for r in results:
            if not r["ok"]:
                self.assertGreater(r["cooldown_remaining"], 0.0)
        svc.stop()

    def test_manual_drip_works_when_timer_not_started_and_corrupt_state_recovers(self) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.state_file.write_text("{broken", encoding="utf-8")
        svc = DripService(self.state_file, interval=30.0)
        try:
            snap = svc.snapshot()
            self.assertEqual(snap["total_drops"], 0)
            self.assertEqual(len(list(self.state_file.parent.glob("state.corrupt-*.json"))), 1)
            res = svc.manual_drip()
            self.assertTrue(res["ok"])
            self.assertEqual(svc.snapshot()["total_drops"], 1)
            self.assertEqual(json.loads(self.state_file.read_text(encoding="utf-8"))["total_drops"], 1)
        finally:
            svc.stop()


# ===========================================================================
# D. tts_engine.py (all engines / ffmpeg injected — no network, no real audio)
# ===========================================================================
class TTSServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="sanctum-test-tts-")
        self.root = Path(self._tmp.name)
        self.cache = self.root / "cache" / "tts"
        self.edge_calls: list[dict] = []
        self.sapi_calls: list[str] = []
        self.ffmpeg_calls: list[dict] = []
        self.edge_error: Exception | None = None
        self.sapi_error: Exception | None = None
        self.ffmpeg_error: Exception | None = None
        self.edge_output = b"ID3-fake-edge-mp3-payload"
        self.sapi_output = wav_bytes()
        self.ffmpeg_output = wav_bytes()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _edge(self, text, voice, rate, pitch, out_path):
        self.edge_calls.append({"text": text, "voice": voice, "rate": rate, "pitch": pitch, "out": out_path})
        if self.edge_error:
            raise self.edge_error
        Path(out_path).write_bytes(self.edge_output)

    def _sapi(self, text, out_path):
        self.sapi_calls.append(text)
        if self.sapi_error:
            raise self.sapi_error
        Path(out_path).write_bytes(self.sapi_output)

    def _ffmpeg(self, cmd, timeout):
        record = {
            "cmd": list(cmd),
            "timeout": timeout,
            "raw_exists": Path(cmd[cmd.index("-i") + 1]).is_file(),
            "raw_bytes": Path(cmd[cmd.index("-i") + 1]).read_bytes(),
        }
        self.ffmpeg_calls.append(record)
        if self.ffmpeg_error:
            raise self.ffmpeg_error
        Path(cmd[-1]).write_bytes(self.ffmpeg_output)

    def _service(self, **kwargs) -> TTSService:
        return TTSService(
            cache_dir=self.cache,
            edge_synth=kwargs.pop("edge_synth", self._edge),
            sapi_synth=kwargs.pop("sapi_synth", self._sapi),
            ffmpeg_runner=kwargs.pop("ffmpeg_runner", self._ffmpeg),
            ffmpeg_path="ffmpeg-test",
            **kwargs,
        )

    def test_welcome_text_exact(self) -> None:
        self.assertEqual(
            build_welcome_text("Alpha-01", "逻辑铸造界"),
            "Alpha-01逻辑铸造界贤者，欢迎回到全知圣殿！",
        )
        self.assertEqual(build_welcome_text("X", "Y"), "XY贤者，欢迎回到全知圣殿！")

    def test_cache_hash_changes_with_text_voice_rate_pitch_filter(self) -> None:
        base = compute_cache_hash("hello", "zh-CN-XiaoyiNeural", "-8%", "-6Hz")
        self.assertEqual(len(base), 64)
        self.assertEqual(base, compute_cache_hash("hello", "zh-CN-XiaoyiNeural", "-8%", "-6Hz"))
        self.assertNotEqual(base, compute_cache_hash("hello!", "zh-CN-XiaoyiNeural", "-8%", "-6Hz"))
        self.assertNotEqual(base, compute_cache_hash("hello", "zh-CN-XiaoxiaoNeural", "-8%", "-6Hz"))
        self.assertNotEqual(base, compute_cache_hash("hello", "zh-CN-XiaoyiNeural", "-4%", "-6Hz"))
        self.assertNotEqual(base, compute_cache_hash("hello", "zh-CN-XiaoyiNeural", "-8%", "-2Hz"))
        self.assertNotEqual(
            base, compute_cache_hash("hello", "zh-CN-XiaoyiNeural", "-8%", "-6Hz", filter_version="other")
        )
        self.assertNotEqual(FILTER_VERSION, "other")
        # identity / domain flow into the hash via the greeting text
        self.assertNotEqual(
            compute_cache_hash(build_welcome_text("Alpha-01", "逻辑铸造界")),
            compute_cache_hash(build_welcome_text("Beta-02", "逻辑铸造界")),
        )

    def test_ffmpeg_command_contains_mechanical_filters_and_wav_format(self) -> None:
        cmd = build_ffmpeg_command("ffmpeg.exe", r"C:\tmp\raw.mp3", r"C:\tmp\out.wav")
        joined = " ".join(cmd)
        for token in ("highpass", "lowpass", "bandpass", "equalizer", "aecho", "tremolo", "acrusher", "alimiter"):
            self.assertIn(token, MECHANICAL_FILTER)
            self.assertIn(token, joined)
        self.assertEqual(cmd[cmd.index("-af") + 1], MECHANICAL_FILTER)
        self.assertEqual(cmd[cmd.index("-ar") + 1], "44100")
        self.assertEqual(cmd[cmd.index("-ac") + 1], "1")
        self.assertEqual(cmd[cmd.index("-c:a") + 1], "pcm_s16le")
        self.assertEqual(cmd[-1], r"C:\tmp\out.wav")
        # signs normalized for edge-tts
        self.assertEqual(normalize_tts_rate("0%"), "+0%")
        self.assertEqual(normalize_tts_rate("-8%"), "-8%")
        self.assertEqual(normalize_tts_pitch("6Hz"), "+6Hz")
        self.assertEqual(normalize_tts_pitch("-6Hz"), "-6Hz")
        for bad in ("fast", 8, "-6Hz", "-200%"):
            with self.assertRaises(ValueError):
                normalize_tts_rate(bad)
        for bad in ("low", -6, "-6%", "-200Hz"):
            with self.assertRaises(ValueError):
                normalize_tts_pitch(bad)

    def test_primary_edge_success_cache_and_force_rebuild(self) -> None:
        svc = self._service()
        text = "Alpha-01逻辑铸造界贤者，欢迎回到全知圣殿！"
        first = svc.synthesize(text, "zh-CN-XiaoyiNeural", "-8%", "-6Hz")
        self.assertTrue(first["ok"], first)
        self.assertEqual(first["engine"], "edge-tts")
        self.assertEqual(first["mime"], "audio/wav")
        self.assertEqual(first["voice"], "zh-CN-XiaoyiNeural")
        self.assertEqual(first["text"], text)
        self.assertEqual(base64.b64decode(first["audio_b64"]), self.ffmpeg_output)
        expected_hash = compute_cache_hash(text, "zh-CN-XiaoyiNeural", "-8%", "-6Hz")
        self.assertEqual(first["hash"], expected_hash)
        self.assertEqual(Path(first["cache_path"]).name, expected_hash + ".wav")
        self.assertTrue(Path(first["cache_path"]).is_file())
        self.assertAlmostEqual(first["duration_estimate"], 0.05, places=2)
        self.assertIsNone(first["error"])
        self.assertEqual(len(self.edge_calls), 1)
        self.assertEqual(len(self.sapi_calls), 0)
        self.assertEqual(self.edge_calls[0]["rate"], "-8%")
        self.assertEqual(self.edge_calls[0]["pitch"], "-6Hz")
        self.assertEqual(self.edge_calls[0]["text"], text)
        # ffmpeg got the raw edge bytes and wrote a real file in a temp subdir
        self.assertEqual(len(self.ffmpeg_calls), 1)
        self.assertTrue(self.ffmpeg_calls[0]["raw_exists"])
        self.assertEqual(self.ffmpeg_calls[0]["raw_bytes"], self.edge_output)
        # sidecar JSON contains engine + created
        sidecar = json.loads((self.cache / f"{expected_hash}.json").read_text(encoding="utf-8"))
        self.assertEqual(sidecar["engine"], "edge-tts")
        self.assertIn("created", sidecar)
        self.assertEqual(sidecar["hash"], expected_hash)
        self.assertEqual(sidecar["filter_version"], FILTER_VERSION)
        # no temp artifacts remain
        self.assertEqual(
            sorted(p.name for p in self.cache.iterdir()),
            sorted([f"{expected_hash}.wav", f"{expected_hash}.json"]),
        )

        # cache hit: no engine or ffmpeg invocation
        second = svc.synthesize(text, "zh-CN-XiaoyiNeural", "-8%", "-6Hz")
        self.assertTrue(second["ok"])
        self.assertEqual(second["engine"], "cache")
        self.assertEqual(second.get("source_engine"), "edge-tts")
        self.assertTrue(second.get("cache_hit"))
        self.assertEqual(second["audio_b64"], first["audio_b64"])
        self.assertEqual(second["hash"], expected_hash)
        self.assertEqual(len(self.edge_calls), 1)
        self.assertEqual(len(self.ffmpeg_calls), 1)

        # force=True rebuilds and replaces cache atomically
        self.ffmpeg_output = wav_bytes(frames=4410)
        rebuilt = svc.synthesize(text, "zh-CN-XiaoyiNeural", "-8%", "-6Hz", force=True)
        self.assertTrue(rebuilt["ok"])
        self.assertEqual(rebuilt["engine"], "edge-tts")
        self.assertEqual(len(self.edge_calls), 2)
        self.assertEqual(base64.b64decode(rebuilt["audio_b64"]), self.ffmpeg_output)
        self.assertAlmostEqual(rebuilt["duration_estimate"], 0.10, places=2)
        # changed voice creates a different cache entry/file
        changed = svc.synthesize(text, "zh-CN-XiaoxiaoNeural", "-8%", "-6Hz")
        self.assertTrue(changed["ok"])
        self.assertNotEqual(changed["hash"], expected_hash)
        self.assertNotEqual(changed["cache_path"], first["cache_path"])
        self.assertTrue(Path(changed["cache_path"]).is_file())

    def test_fallback_to_sapi_on_edge_failure_same_cache_key(self) -> None:
        self.edge_error = RuntimeError("offline / network blocked")
        svc = self._service()
        text = "Alpha-01逻辑铸造界贤者，欢迎回到全知圣殿！"
        res = svc.synthesize(text, "zh-CN-XiaoyiNeural", "-8%", "-6Hz")
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["engine"], "sapi")
        self.assertEqual(compute_cache_hash(text), res["hash"])
        self.assertEqual(len(self.edge_calls), 1)
        self.assertEqual(self.sapi_calls, [text])
        self.assertEqual(len(self.ffmpeg_calls), 1)
        self.assertEqual(self.ffmpeg_calls[0]["raw_bytes"], self.sapi_output)
        # same filename as edge would use (hash over text/voice/rate/pitch/filter only)
        self.assertEqual(Path(res["cache_path"]).name, compute_cache_hash(text) + ".wav")
        sidecar = json.loads((self.cache / f"{res['hash']}.json").read_text(encoding="utf-8"))
        self.assertEqual(sidecar["engine"], "sapi")
        self.assertTrue(Path(res["cache_path"]).is_file())
        # now served from cache, still reporting original engine
        again = svc.synthesize(text, "zh-CN-XiaoyiNeural", "-8%", "-6Hz")
        self.assertEqual(again["engine"], "cache")
        self.assertEqual(again.get("source_engine"), "sapi")
        self.assertEqual(len(self.sapi_calls), 1)

        # force rebuild with edge failing again overwrites the SAME files
        self.ffmpeg_output = wav_bytes(frames=4410)
        forced = svc.synthesize(text, "zh-CN-XiaoyiNeural", "-8%", "-6Hz", force=True)
        self.assertTrue(forced["ok"])
        self.assertEqual(forced["engine"], "sapi")
        self.assertEqual(forced["cache_path"], res["cache_path"])
        self.assertEqual(len(self.sapi_calls), 2)
        self.assertEqual(Path(res["cache_path"]).read_bytes(), self.ffmpeg_output)

    def test_both_engines_failing_returns_ok_false_without_raising(self) -> None:
        self.edge_error = RuntimeError("edge offline")
        self.sapi_error = RuntimeError("no Huihui voice")
        svc = self._service()
        res = svc.synthesize("测试文本")
        self.assertFalse(res["ok"])
        self.assertIsNone(res["engine"])
        self.assertIsNone(res["audio_b64"])
        self.assertIsNone(res["cache_path"])
        self.assertEqual(res["mime"], "audio/wav")
        self.assertEqual(res["duration_estimate"], 0.0)
        self.assertIn("edge-tts", res["error"])
        self.assertIn("SAPI", res["error"])
        self.assertEqual(len(self.ffmpeg_calls), 0)
        # nothing was cached, no temp dirs left behind
        self.assertEqual(list(self.cache.iterdir()), [])
        # prefetch never raises
        pref = svc.prefetch_welcome("Alpha-01", "逻辑铸造界")
        self.assertFalse(pref["ok"])
        self.assertEqual(pref["text"], "Alpha-01逻辑铸造界贤者，欢迎回到全知圣殿！")

    def test_ffmpeg_failure_is_reported_and_not_cached(self) -> None:
        self.ffmpeg_error = RuntimeError("filter graph exploded")
        svc = self._service()
        res = svc.synthesize("测试")
        self.assertFalse(res["ok"])
        self.assertIn("ffmpeg", res["error"])
        self.assertIn("filter graph exploded", res["error"])
        self.assertEqual(list(self.cache.iterdir()), [])
        # no partial engine choice leaks into cache: subsequent call retries edge
        self.ffmpeg_error = None
        retried = svc.synthesize("测试")
        self.assertTrue(retried["ok"])
        self.assertEqual(len(self.edge_calls), 2)

    def test_empty_text_and_bad_parameters_are_rejected_cleanly(self) -> None:
        svc = self._service()
        self.assertFalse(svc.synthesize("   ")["ok"])
        res = svc.synthesize("hello", rate="warp speed")
        self.assertFalse(res["ok"])
        self.assertIn("tts_rate", res["error"])
        self.assertEqual(len(self.edge_calls), 0)
        self.assertEqual(len(self.ffmpeg_calls), 0)

    def test_get_welcome_audio_uses_identity_domain_text(self) -> None:
        svc = self._service()
        res = svc.get_welcome_audio("Omega-77", "数据圣所", voice="zh-CN-XiaoyiNeural", rate="-8%", pitch="-6Hz")
        self.assertTrue(res["ok"])
        self.assertEqual(res["text"], "Omega-77数据圣所贤者，欢迎回到全知圣殿！")
        self.assertEqual(self.edge_calls[0]["text"], res["text"])
        self.assertEqual(self.ffmpeg_calls[0]["raw_bytes"], self.edge_output)


# ===========================================================================
# E. sanctum_api.py (fake TTS, no prefetch unless explicit)
# ===========================================================================
class FakeTTSService:
    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.called = threading.Event()

    @property
    def ffmpeg_available(self) -> bool:
        return True

    def get_welcome_audio(self, identity, domain, *, voice=None, rate=None, pitch=None, force=False):
        call = {
            "identity": identity,
            "domain": domain,
            "voice": voice,
            "rate": rate,
            "pitch": pitch,
            "force": force,
        }
        self.calls.append(call)
        self.called.set()
        return {
            "ok": True,
            "engine": "edge-tts",
            "voice": voice,
            "text": build_welcome_text(identity, domain),
            "mime": "audio/wav",
            "audio_b64": "",
            "cache_path": "cache/tts/fake.wav",
            "hash": "fakehash",
            "duration_estimate": 0.1,
            "error": None,
        }


class SanctumAPITests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="sanctum-test-api-")
        self.root = Path(self._tmp.name)
        self.tts = FakeTTSService()
        self._apis: list[SanctumAPI] = []
        self._env_patch = mock.patch.dict(os.environ, {"SANCTUM_TEST_PROTECT_IDS": "dsh,claude,gemini"})
        self._env_patch.start()

    def tearDown(self) -> None:
        for api in self._apis:
            try:
                api.shutdown()
            except Exception:
                pass
        self._env_patch.stop()
        self._tmp.cleanup()

    def _api(self, **kwargs) -> SanctumAPI:
        kwargs.setdefault("start_drip", False)
        kwargs.setdefault("prefetch", False)
        kwargs.setdefault("tts", self.tts)
        api = SanctumAPI(self.root, **kwargs)
        self._apis.append(api)
        return api

    def _touch_assets(self) -> None:
        for relative in paths.ASSET_FILES.values():
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"asset")

    def test_bootstrap_shape_defaults_assets_and_runtime(self) -> None:
        # without assets everything is False
        api = self._api()
        empty = api.get_bootstrap()
        self.assertTrue(empty["ok"])
        self.assertEqual(
            empty["assets"],
            {"bgm": False, "bell": False, "images": {"omnissiah": False, "cawl": False, "emperor": False}},
        )
        self.assertTrue(all(v is None for v in empty["asset_urls"]["images"].values()))

        self._touch_assets()
        boot = api.get_bootstrap()
        self.assertTrue(boot["ok"])
        self.assertEqual(set(boot["config"]), set(paths.CONFIG_OWN_KEYS) | {"orchestrators"})
        self.assertEqual(boot["config"]["identity"], "Alpha-01")
        self.assertEqual(boot["config"]["domain"], "逻辑铸造界")
        self.assertIsInstance(boot["config"]["orchestrators"], list)
        self.assertEqual([o["id"] for o in boot["config"]["orchestrators"]], ["dsh", "claude", "gemini", "codex"])
        for entry in boot["config"]["orchestrators"]:
            for key in ("id", "display", "kind", "path", "app_id", "process_names"):
                self.assertIn(key, entry)
        self.assertEqual(
            boot["assets"],
            {"bgm": True, "bell": True, "images": {"omnissiah": True, "cawl": True, "emperor": True}},
        )
        self.assertEqual(boot["asset_urls"]["bell"], "assets/audio/bell_tolls.mp3")
        self.assertEqual(boot["welcome_text"], "Alpha-01逻辑铸造界贤者，欢迎回到全知圣殿！")
        state = boot["state"]
        for key in (
            "total_drops",
            "session_drops",
            "remaining_seconds",
            "interval_seconds",
            "last_drop_ts",
            "last_drop_source",
            "event_seq",
            "cooldown_remaining",
        ):
            self.assertIn(key, state)
        self.assertEqual(state["total_drops"], 0)
        self.assertEqual(state["interval_seconds"], 600.0)
        self.assertGreaterEqual(state["remaining_seconds"], 0.0)
        self.assertEqual(set(boot["statuses"]), {"dsh", "claude", "gemini", "codex"})
        for st in boot["statuses"].values():
            for key in ("id", "name", "running", "pids", "path", "app_id", "kind", "process_names"):
                self.assertIn(key, st)
        runtime = boot["runtime"]
        self.assertEqual(runtime["tts_preferred"], "edge-tts")
        self.assertEqual(runtime["fallback"], "Windows SAPI Huihui")
        self.assertIsInstance(runtime["ffmpeg"], bool)
        self.assertIsInstance(runtime["python"], str)
        self.assertIsInstance(runtime["version"], str)
        self.assertIsInstance(runtime["platform"], str)
        json.dumps(boot, ensure_ascii=False)
        # files exist in isolated root; no prefetch happened
        self.assertTrue((self.root / "data" / "config.json").is_file())
        self.assertTrue((self.root / "data" / "state.json").is_file())
        self.assertEqual(self.tts.calls, [])

    def test_update_config_validation_whitelist_persistence_and_no_auto_tts(self) -> None:
        api = self._api()
        before = api.get_bootstrap()["config"]
        invalid_patches = [
            {"identity": ""},
            {"identity": "   "},
            {"identity": "x" * 41},
            {"identity": 5},
            {"identity": "bad\nname"},
            {"domain": ""},
            {"domain": "x" * 41},
            {"skip_bell": "yes"},
            {"bgm_enabled": 1},
            {"bgm_volume": 1.5},
            {"bgm_volume": -0.1},
            {"bgm_volume": float("nan")},
            {"bgm_volume": True},
            {"bgm_volume": "0.5"},
            {"tts_voice": ""},
            {"tts_voice": 3},
            {"tts_rate": "fast"},
            {"tts_pitch": "-6%"},
            {"identity": "Good-Name", "domain": ""},  # no partial apply
        ]
        for patch in invalid_patches:
            res = api.update_config(patch)
            self.assertFalse(res["ok"], repr(patch))
            self.assertIn("error", res)
        self.assertEqual(api.get_bootstrap()["config"], before)
        self.assertFalse(api.update_config("not a dict")["ok"])
        self.assertEqual(json.loads((self.root / "data" / "config.json").read_text(encoding="utf-8")), before)

        res = api.update_config(
            {
                "identity": "  Omega-77  ",
                "domain": "  数据圣所  ",
                "skip_bell": True,
                "bgm_enabled": False,
                "bgm_volume": 0.5,
                "tts_voice": " zh-CN-XiaoyiNeural ",
                "tts_rate": "0%",
                "tts_pitch": "6Hz",
                "unknown_field": "ignored",
                "orchestrators": [{"id": "hacked"}],
            }
        )
        self.assertTrue(res["ok"], res)
        cfg = res["config"]
        self.assertEqual(cfg["identity"], "Omega-77")
        self.assertEqual(cfg["domain"], "数据圣所")
        self.assertIs(cfg["skip_bell"], True)
        self.assertIs(cfg["bgm_enabled"], False)
        self.assertEqual(cfg["bgm_volume"], 0.5)
        self.assertEqual(cfg["tts_voice"], "zh-CN-XiaoyiNeural")
        self.assertEqual(cfg["tts_rate"], "+0%")
        self.assertEqual(cfg["tts_pitch"], "+6Hz")
        self.assertEqual(cfg["orchestrators"], before["orchestrators"])  # whitelist can't touch these
        self.assertEqual(res["welcome_text"], "Omega-77数据圣所贤者，欢迎回到全知圣殿！")
        on_disk = json.loads((self.root / "data" / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(on_disk["identity"], "Omega-77")
        self.assertEqual(on_disk["tts_rate"], "+0%")
        self.assertEqual(on_disk["bgm_volume"], 0.5)
        # identity/domain changes never trigger synthesis by themselves
        self.assertEqual(self.tts.calls, [])
        # boundary values are accepted
        ok_vol = api.update_config({"bgm_volume": 0, "identity": "x" * 40, "domain": "域" * 40})
        self.assertTrue(ok_vol["ok"])
        self.assertEqual(ok_vol["config"]["bgm_volume"], 0.0)
        ok_vol = api.update_config({"bgm_volume": 1})
        self.assertTrue(ok_vol["ok"])
        self.assertEqual(ok_vol["config"]["bgm_volume"], 1.0)

    def test_welcome_audio_delegation_force_and_text(self) -> None:
        api = self._api()
        api.update_config({"identity": "Nova-9", "domain": "星火工坊", "tts_rate": "-12%", "tts_pitch": "-2Hz"})
        first = api.get_welcome_audio()
        self.assertTrue(first["ok"])
        self.assertEqual(first["text"], "Nova-9星火工坊贤者，欢迎回到全知圣殿！")
        self.assertEqual(self.tts.calls[-1]["identity"], "Nova-9")
        self.assertEqual(self.tts.calls[-1]["domain"], "星火工坊")
        self.assertEqual(self.tts.calls[-1]["rate"], "-12%")
        self.assertEqual(self.tts.calls[-1]["pitch"], "-2Hz")
        self.assertFalse(self.tts.calls[-1]["force"])
        api.get_welcome_audio("false")
        self.assertFalse(self.tts.calls[-1]["force"])
        api.get_welcome_audio(True)
        self.assertTrue(self.tts.calls[-1]["force"])
        api.get_welcome_audio("true")
        self.assertTrue(self.tts.calls[-1]["force"])
        api.rebuild_welcome_voice()
        self.assertTrue(self.tts.calls[-1]["force"])
        self.assertEqual(len(self.tts.calls), 5)
        self.assertEqual(api.get_welcome_text()["text"], "Nova-9星火工坊贤者，欢迎回到全知圣殿！")
        # update_config after a welcome call still doesn't synthesize by itself
        api.update_config({"identity": "Another"})
        self.assertEqual(len(self.tts.calls), 5)

    def test_prefetch_runs_in_background_with_current_config(self) -> None:
        tts = FakeTTSService()
        api = SanctumAPI(
            self.root, start_drip=False, prefetch=True, tts=tts, env={"SANCTUM_TEST_PROTECT_IDS": "dsh"}
        )
        self._apis.append(api)
        self.assertTrue(tts.called.wait(2.0), "prefetch did not call TTS")
        self.assertTrue(wait_until(lambda: api.get_prefetch_status()["done"], 2.0))
        self.assertEqual(len(tts.calls), 1)
        self.assertEqual(tts.calls[0]["identity"], "Alpha-01")
        self.assertEqual(tts.calls[0]["domain"], "逻辑铸造界")
        self.assertFalse(tts.calls[0]["force"])
        status = api.get_prefetch_status()
        self.assertTrue(status["ok"])
        self.assertTrue(status["done"])

    def test_update_orchestrator_persists_and_validates(self) -> None:
        api = self._api()
        res = api.update_orchestrator("codex", {"process_names": "ChatGPT.exe, codex.exe"})
        self.assertTrue(res["ok"], res)
        self.assertIn("orchestrator", res)
        self.assertIn("statuses", res)
        self.assertIn("config", res)
        codex = next(o for o in res["config"]["orchestrators"] if o["id"] == "codex")
        self.assertEqual(codex["process_names"], ["ChatGPT.exe", "codex.exe"])
        self.assertEqual(res["orchestrator"]["process_names"], ["ChatGPT.exe", "codex.exe"])
        on_disk = json.loads((self.root / "data" / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(next(o for o in on_disk["orchestrators"] if o["id"] == "codex")["process_names"], ["ChatGPT.exe", "codex.exe"])
        self.assertEqual(api.config["orchestrators"][3]["process_names"], ["ChatGPT.exe", "codex.exe"])
        self.assertTrue(res["persisted"])
        # statuses are fresh after update (field shape)
        self.assertIn("codex", res["statuses"])
        self.assertIn("process_names", res["statuses"]["codex"])

        bad = api.update_orchestrator("codex", {"kind": "exe"})
        self.assertFalse(bad["ok"])
        self.assertIn("error", bad)
        self.assertIn("config", bad)
        self.assertEqual(api.get_bootstrap()["config"]["orchestrators"][3]["kind"], "msix")
        self.assertFalse(api.update_orchestrator("dsh", {"kind": "bat"})["ok"])
        self.assertFalse(api.update_orchestrator("codex", {"process_names": []})["ok"])
        self.assertFalse(api.update_orchestrator("nope", {"path": "x"})["ok"])
        self.assertEqual(api.refresh_statuses()["codex"]["process_names"], ["ChatGPT.exe", "codex.exe"])

    def test_wake_protected_never_launches(self) -> None:
        api = self._api()

        def forbidden(plan):
            raise AssertionError(f"launcher must not be called: {plan}")

        api.manager._launcher = forbidden
        api.manager._post_launch_wait = 0.0
        for oid in ("dsh", "claude", "gemini"):
            res = api.wake_orchestrator(oid)
            self.assertEqual(res["status"], "protected", oid)
            self.assertFalse(res["ok"])
            self.assertFalse(res["running"])
        # uppercase/whitespace in env still protects
        with mock.patch.dict(os.environ, {"SANCTUM_TEST_PROTECT_IDS": " DSH , Claude "}):
            self.assertEqual(api.wake_orchestrator("dsh")["status"], "protected")
            self.assertEqual(api.wake_orchestrator("claude")["status"], "protected")
        # unknown id is an error, not a launch
        self.assertEqual(api.wake_orchestrator("unknown")["status"], "error")
        self.assertFalse(api.wake_orchestrator("dsh").get("protected") is None)

    def test_drip_delegation_and_shutdown(self) -> None:
        api = self._api(drip_interval=0.2, start_drip=True)
        self.assertTrue(wait_until(lambda: api.get_drip_state()["total_drops"] >= 1, 1.5))
        first = api.manual_drip()
        self.assertTrue(first["ok"], first)
        self.assertIn("state", first)
        state = api.get_drip_state()
        self.assertGreaterEqual(state["session_drops"], first["state"]["session_drops"])
        self.assertEqual(first["state"]["last_drop_source"], "manual")
        blocked = api.manual_drip()
        self.assertFalse(blocked["ok"])
        self.assertGreater(blocked["cooldown_remaining"], 0.0)
        self.assertTrue(api.shutdown()["ok"])
        self.assertTrue(api.shutdown()["ok"])
        self.assertFalse(api.get_drip_state()["running"])
        total = api.get_drip_state()["total_drops"]
        time.sleep(0.3)
        self.assertEqual(api.get_drip_state()["total_drops"], total)
        self.assertTrue((self.root / "data" / "state.json").is_file())

    def test_total_drops_survive_api_restart_session_resets(self) -> None:
        api1 = self._api()
        res = api1.manual_drip()
        self.assertTrue(res["ok"])
        self.assertEqual(api1.get_bootstrap()["state"]["total_drops"], 1)
        api1.shutdown()
        api2 = self._api()
        boot = api2.get_bootstrap()
        self.assertEqual(boot["state"]["total_drops"], 1)
        self.assertEqual(boot["state"]["session_drops"], 0)
        self.assertEqual(boot["config"]["identity"], "Alpha-01")
        self.assertEqual(api2.get_drip_state()["total_drops"], 1)

    def test_frontend_log_credits_and_refresh_statuses(self) -> None:
        api = self._api()
        res = api.frontend_log("warn", "界面警告\n第二行")
        self.assertTrue(res["ok"])
        log_path = self.root / "logs" / "sanctum.log"
        self.assertTrue(log_path.is_file())
        text = log_path.read_text(encoding="utf-8")
        self.assertIn("[FRONTEND] [WARN]", text)
        self.assertIn("界面警告", text)
        self.assertIn("第二行", text)
        self.assertEqual(api.frontend_log("unknown-level", "x")["level"], "info")
        self.assertIn("[FRONTEND] [INFO]", log_path.read_text(encoding="utf-8"))

        missing = api.get_credits()
        self.assertTrue(missing["ok"])
        self.assertFalse(missing["available"])
        (self.root / "CREDITS.md").write_text("Credits: Omnissiah\n", encoding="utf-8")
        credits = api.get_credits()
        self.assertTrue(credits["ok"])
        self.assertTrue(credits["available"])
        self.assertIn("Omnissiah", credits["text"])

        statuses = api.refresh_statuses()
        self.assertEqual(set(statuses), {"dsh", "claude", "gemini", "codex"})
        self.assertTrue(all(isinstance(st["running"], bool) for st in statuses.values()))


# ===========================================================================
# F/G. winutil + run_sanctum (headless parts only)
# ===========================================================================
class StaticServerTests(unittest.TestCase):
    """Loopback static server: serves web/ + assets/, blocks everything else."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="sanctum-test-static-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        (self.root / "web" / "js").mkdir(parents=True)
        (self.root / "assets" / "audio").mkdir(parents=True)
        (self.root / "data").mkdir(parents=True)
        (self.root / "web" / "index.html").write_text(
            '<!doctype html><html><head><script defer src="js/app.js"></script></head>'
            '<body>全知圣殿<img src="../assets/a.png"></body></html>',
            encoding="utf-8",
        )
        (self.root / "web" / "js" / "app.js").write_text("console.log('圣殿');\n", encoding="utf-8")
        (self.root / "assets" / "audio" / "bg_chant.mp3").write_bytes(b"0123456789ABCDEF")
        (self.root / "assets" / "a.png").write_bytes(b"PNGDATA")
        (self.root / "data" / "config.json").write_text('{"secret": true}', encoding="utf-8")
        (self.root / "secret.txt").write_text("do not serve", encoding="utf-8")
        self.server = SanctumStaticServer(self.root)
        self.server.start()
        self.addCleanup(self.server.stop)

    def _get(self, path: str, headers: dict[str, str] | None = None, method: str = "GET"):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=3)
        try:
            conn.request(method, path, headers=headers or {})
            response = conn.getresponse()
            body = response.read()
            return response.status, {k.lower(): v for k, v in response.getheaders()}, body
        finally:
            conn.close()

    def test_url_is_loopback_only_with_expected_page_url(self) -> None:
        self.assertTrue(self.server.running)
        self.assertTrue(self.server.base_url.startswith("http://127.0.0.1:"))
        self.assertNotEqual(self.server.port, 0)
        self.assertEqual(self.server.page_url("web/index.html"), self.server.base_url + "web/index.html")

    def test_serves_index_js_and_relative_assets(self) -> None:
        status, headers, body = self._get("/web/index.html")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers["content-type"])
        self.assertIn("全知圣殿", body.decode("utf-8"))
        self.assertIn("../assets/a.png", body.decode("utf-8"))  # relative path preserved for browser
        status, headers, body = self._get("/assets/a.png")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"PNGDATA")
        self.assertEqual(headers["content-type"], "image/png")
        status, headers, body = self._get("/web/js/app.js")
        self.assertEqual(status, 200)
        self.assertTrue(headers["content-type"].startswith("text/javascript"), headers.get("content-type"))
        self.assertIn("圣殿", body.decode("utf-8"))
        status, headers, body = self._get("/assets/audio/bg_chant.mp3")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"0123456789ABCDEF")
        self.assertEqual(headers["accept-ranges"], "bytes")
        self.assertEqual(headers["content-length"], "16")

    def test_range_requests_and_unsatisfiable_range(self) -> None:
        status, headers, body = self._get("/assets/audio/bg_chant.mp3", {"Range": "bytes=2-5"})
        self.assertEqual(status, 206)
        self.assertEqual(body, b"2345")
        self.assertEqual(headers["content-range"], "bytes 2-5/16")
        self.assertEqual(headers["content-length"], "4")
        status, headers, body = self._get("/assets/audio/bg_chant.mp3", {"Range": "bytes=-4"})
        self.assertEqual(status, 206)
        self.assertEqual(body, b"CDEF")
        self.assertEqual(headers["content-range"], "bytes 12-15/16")
        status, headers, body = self._get("/assets/audio/bg_chant.mp3", {"Range": "bytes=10-"})
        self.assertEqual(status, 206)
        self.assertEqual(body, b"ABCDEF")
        status, headers, body = self._get("/assets/audio/bg_chant.mp3", {"Range": "bytes=99-120"})
        self.assertEqual(status, 416)
        self.assertEqual(headers["content-range"], "bytes */16")
        self.assertEqual(body, b"")
        # multi-range falls back to the full representation
        status, headers, body = self._get("/assets/audio/bg_chant.mp3", {"Range": "bytes=0-1,4-5"})
        self.assertEqual(status, 200)
        self.assertEqual(body, b"0123456789ABCDEF")

    def test_head_request(self) -> None:
        status, headers, body = self._get("/web/index.html", method="HEAD")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"")
        self.assertGreater(int(headers["content-length"]), 10)

    def test_refuses_files_outside_web_and_assets_and_directory_listing(self) -> None:
        for path in (
            "/data/config.json",
            "/secret.txt",
            "/web/../data/config.json",
            "/web/%2e%2e/data/config.json",
            "/assets/../data/config.json",
            "/web/",
            "/assets/",
            "/",
            "/web/does-not-exist.js",
            "/assets/audio/../../secret.txt",
        ):
            status, _headers, body = self._get(path)
            self.assertEqual(status, 404, path)
            self.assertNotIn(b"secret", body.lower(), path)
            self.assertNotIn(b"do not serve", body, path)

    def test_stop_is_idempotent(self) -> None:
        self.server.stop()
        self.assertFalse(self.server.running)
        self.server.stop()
        self.assertFalse(self.server.running)


class EntryAndWinutilTests(unittest.TestCase):
    def test_webview2_autoplay_flag_preserved_and_not_duplicated(self) -> None:
        import run_sanctum

        key = "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"
        old = os.environ.get(key)
        try:
            os.environ[key] = "--disable-features=Foo --bar=1"
            run_sanctum.configure_webview2_arguments()
            value = os.environ[key]
            self.assertIn("--disable-features=Foo --bar=1", value)
            self.assertIn("--autoplay-policy=no-user-gesture-required", value)
            self.assertEqual(value.count("--autoplay-policy=no-user-gesture-required"), 1)
            run_sanctum.configure_webview2_arguments()
            self.assertEqual(os.environ[key].count("--autoplay-policy=no-user-gesture-required"), 1)
            os.environ[key] = "--autoplay-policy=no-user-gesture-required"
            run_sanctum.configure_webview2_arguments()
            self.assertEqual(os.environ[key], "--autoplay-policy=no-user-gesture-required")
            os.environ.pop(key, None)
            run_sanctum.configure_webview2_arguments()
            self.assertEqual(os.environ[key], "--autoplay-policy=no-user-gesture-required")
        finally:
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old
        # run_sanctum puts AppData pydeps first and the project .deps second
        self.assertEqual(Path(sys.path[0]).resolve(), run_sanctum.RUNTIME_DEPS_DIR.resolve())
        self.assertEqual(Path(sys.path[1]).resolve(), DEPS.resolve())
        self.assertEqual(os.environ.get("COMPLUS_LoadFromRemoteSources"), "1")
        self.assertIn(os.environ.get("PYTHONNET_RUNTIME"), ("netfx", "coreclr"))
        # importing the entry module must not import pywebview
        self.assertNotIn("webview", sys.modules)
        self.assertTrue(hasattr(run_sanctum, "main"))
        self.assertTrue(hasattr(run_sanctum, "run_self_test"))
        self.assertEqual(run_sanctum.RUNTIME_DEPS_DIR.name, "pydeps")
        self.assertEqual(run_sanctum.RUNTIME_DEPS_DIR.parent.name, "OmnissiahSanctum")

    def test_tray_cog_icon_drawn_at_runtime_without_launching_tray(self) -> None:
        import run_sanctum

        image = run_sanctum._make_cog_image()
        self.assertEqual(image.size, (64, 64))
        self.assertEqual(image.mode, "RGBA")
        alpha = image.getchannel("A")
        self.assertGreater(max(alpha.getdata()), 0)
        center = image.getpixel((32, 32))
        self.assertGreater(center[3], 0)  # opaque red/gold hub; not transparent

    @unittest.skipUnless(os.name == "nt", "Windows-specific named mutex/event behaviour")
    def test_single_instance_signal_roundtrip(self) -> None:
        tag = uuid.uuid4().hex
        mutex_name = rf"Local\OmnissiahSanctum.Test.{tag}.Mutex"
        event_name = rf"Local\OmnissiahSanctum.Test.{tag}.Event"
        first = SingleInstance(mutex_name, event_name)
        second = None
        try:
            self.assertTrue(first.supported)
            self.assertIsNone(first.error)
            self.assertFalse(first.already_running)
            second = SingleInstance(mutex_name, event_name)
            self.assertIsNone(second.error)
            self.assertTrue(second.already_running)
            self.assertTrue(first.wait_for_show(1000))
            self.assertFalse(first.wait_for_show(30))
        finally:
            if second is not None:
                second.close()
            first.close()
        # after closing, a fresh guard becomes primary again
        third = SingleInstance(mutex_name, event_name)
        try:
            self.assertFalse(third.already_running)
        finally:
            third.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
