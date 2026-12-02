"""Real child SIGKILL + fresh frozen recovery, never hardware acceptance.

mkdtemp fixtures are deliberately retained for private forensic inspection. CI
may discard its workspace; local runs can use an owner-only persistent TMPDIR.
"""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(os.name == "posix", "POSIX owned-child laboratory")
class FaultHarnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.materials = Path(tempfile.mkdtemp(prefix="routerkit-canary-materials-")).resolve()
        cls.repo = cls.materials / "reviewed-source"
        cls.repo.mkdir(mode=0o700)
        for name in ("scripts", "tests/hardware"):
            shutil.copytree(ROOT / name, cls.repo / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        shutil.copyfile(ROOT / ".gitignore", cls.repo / ".gitignore")
        env = dict(os.environ, GIT_AUTHOR_NAME="AlexMyln", GIT_COMMITTER_NAME="AlexMyln",
                   GIT_AUTHOR_EMAIL="163651322+AlexMyln@users.noreply.github.com",
                   GIT_COMMITTER_EMAIL="163651322+AlexMyln@users.noreply.github.com")
        for args in (("init",), ("add", "scripts", "tests/hardware", ".gitignore"), ("commit", "-m", "Synthetic reviewed lab fixture")):
            subprocess.run(["git", *args], cwd=cls.repo, env=env, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        cls.revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=cls.repo).decode().strip()
        cls.script = cls.repo / "tests/hardware/routerkit_canary.py"
        cls.lab = load(cls.script, "canary_under_test")

    def setUp(self):
        self.parent = Path(tempfile.mkdtemp(prefix="case-", dir=self.materials))
        self.root = self.parent / "run"

    def cli(self, mode, *args, ok=True):
        result = subprocess.run([sys.executable, "-I", "-B", str(self.script), mode,
                                 "--lab-root", str(self.root), *args], capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0 if ok else 1, result.stdout + result.stderr)
        self.assertNotIn(str(self.materials).encode(), result.stdout + result.stderr)
        self.assertEqual(result.stderr, b"")
        value = json.loads(result.stdout)
        self.assertFalse(value["hardware_validated"])
        self.assertFalse(value["production_authority"])
        self.assertEqual(value["hardware_acceptance"], "not_tested")
        return value

    def prepare(self, scenario="update-precommit", **kw):
        args = {"revision": self.revision, "scenario": scenario,
                "isolation": "synthetic-process", "scope": self.lab.SCOPE}
        args.update(kw)
        return self.lab.prepare(self.root, **args)

    def read(self, name):
        return json.loads((self.root / name).read_bytes())

    def test_every_real_durable_phase_kill_and_fresh_boot_recovery(self):
        for scenario, phase in self.lab.SCENARIOS.items():
            if phase is None:
                continue
            with self.subTest(phase=phase):
                self.root = self.parent / scenario
                self.cli("prepare", "--revision", self.revision, "--scenario", scenario,
                         "--isolation", "synthetic-process", "--scope", self.lab.SCOPE)
                value = self.cli("run")
                self.assertEqual(value["status"], "INTERRUPTED_RECOVERY_REQUIRED")
                self.assertEqual(self.read("interrupted.json")["phase"], phase)
                journal = self.root / "sandbox/var/lib/routerkit/update/journal.json"
                self.assertEqual(json.loads(journal.read_bytes())["phase"], phase)
                self.assertEqual(self.lab.digest(journal.read_bytes()), self.read("interrupted.json")["journal_sha256"])
                result = self.cli("recover")
                self.assertEqual(result["status"], "SYNTHETIC_PASS")
                complete = self.read("complete.json")["result"]
                self.assertEqual(complete["recovery"]["side"], "after" if phase == "committed" else "before")
                self.assertEqual(complete["recovery"]["starts"], 0)
                self.assertFalse(complete["fresh_process_repeat"]["recovered"])
                self.assertEqual(complete["fresh_process_repeat"]["binary_writes"], 0)
                self.assertFalse(journal.exists())
                self.assertEqual((self.root / "frozen-control.py").read_bytes(), (ROOT / "scripts/routerkit_control.py").read_bytes())
                launch = [self.read(n + "-child.json")["pid"] for n in ("interrupt", "recover", "verify")]
                self.assertEqual(len(set(launch)), 3)
                for pid in launch:
                    with self.assertRaises(ProcessLookupError):
                        os.kill(pid, 0)
                self.assertEqual(self.cli("inspect")["status"], "SYNTHETIC_COMPLETE_RECEIPT_PRESENT")

    def test_update_rollback_full_tuple_floor_and_disabled_autostart(self):
        self.prepare("update-rollback")
        self.assertEqual(self.cli("run")["status"], "SYNTHETIC_PASS")
        self.assertEqual(self.read("complete.json")["result"], {"updated": True, "rolled_back": True, "tuple_verified": True,
                         "sequence_floor_preserved": True, "disabled_autostart_preserved": True})
        self.cli("run", ok=False)  # no second update/rollback replay
        self.cli("recover", ok=False)

    def test_no_replay_after_unknown_run_or_recovery(self):
        self.prepare()
        self.lab.write(self.root / "run-intent.json", {"interrupted-parent": True})
        self.cli("run", ok=False)
        self.assertEqual(self.cli("inspect")["status"], "UNKNOWN_RUN_OUTCOME_NO_REPLAY")
        self.assertFalse((self.root / "sandbox").exists())
        self.root = self.parent / "recovery"
        self.prepare()
        self.cli("run")
        self.lab.write(self.root / "recover-intent.json", {"interrupted-parent": True})
        self.cli("recover", ok=False)
        self.assertEqual(self.cli("inspect")["status"], "UNKNOWN_RECOVERY_OUTCOME_NO_REPLAY")
        self.assertTrue((self.root / "sandbox/var/lib/routerkit/update/journal.json").exists())

    def test_exact_revision_and_instrumented_closure_gate(self):
        with self.assertRaisesRegex(self.lab.LabError, "REVISION_MISMATCH"):
            self.prepare(revision="f" * 40)
        self.assertFalse(self.root.exists())
        self.prepare()
        worker = self.repo / "tests/hardware/routerkit_canary_worker.py"
        original = worker.read_bytes()
        try:
            worker.write_bytes(original + b"\n# unreviewed instrumentation\n")
            self.cli("run", ok=False)
            self.assertFalse((self.root / "run-intent.json").exists())
        finally:
            worker.write_bytes(original)
        value = self.read("plan.json")
        value["source"]["closure_sha256"] = "0" * 64
        (self.root / "plan.json").write_bytes(self.lab.encode(value))
        self.cli("run", ok=False)
        self.assertFalse((self.root / "run-intent.json").exists())

    def test_git_replace_ref_cannot_substitute_exact_reviewed_commit(self):
        replacement_repo = self.parent / "replacement-source"
        shutil.copytree(self.repo, replacement_repo, ignore=shutil.ignore_patterns("__pycache__"))
        env = dict(os.environ, GIT_AUTHOR_NAME="AlexMyln", GIT_COMMITTER_NAME="AlexMyln",
                   GIT_AUTHOR_EMAIL="163651322+AlexMyln@users.noreply.github.com",
                   GIT_COMMITTER_EMAIL="163651322+AlexMyln@users.noreply.github.com")
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=replacement_repo, env=env, stderr=subprocess.DEVNULL)
        worker = replacement_repo / "tests/hardware/routerkit_canary_worker.py"
        worker.write_bytes(worker.read_bytes() + b"\n# unreviewed replacement object\n")
        git("add", "tests/hardware/routerkit_canary_worker.py")
        git("commit", "-m", "Synthetic replacement fixture")
        replacement = git("rev-parse", "HEAD").decode().strip()
        git("replace", self.revision, replacement)
        git("checkout", "--detach", self.revision)
        self.assertFalse(git("status", "--porcelain"))
        self.assertIn(b"unreviewed replacement object", git("show", self.revision + ":tests/hardware/routerkit_canary_worker.py"))
        with patch.object(self.lab, "REPO", replacement_repo):
            with self.assertRaisesRegex(self.lab.LabError, "CLEAN_COMMITTED_CHECKOUT_REQUIRED|SOURCE_DRIFT"):
                self.lab.source_identity(self.revision)

    def test_terminal_receipt_truncation_shape_types_and_plan_binding(self):
        self.prepare("update-rollback")
        self.cli("run")
        path = self.root / "complete.json"
        original = path.read_bytes()
        valid = json.loads(original)
        wrong_plan = dict(valid, plan_sha256="0" * 64)
        wrong_scenario = dict(valid, scenario="update-committed")
        wrong_result = dict(valid, result={"updated": True})
        wrong_type = dict(valid, result=dict(valid["result"], updated=1))
        extra = dict(valid, unknown=True)
        payloads = [b"", original[:len(original)//2], b"invalid-json", b"null", b"{}",
                    *(self.lab.encode(v) for v in (wrong_plan, wrong_scenario, wrong_result, wrong_type, extra))]
        for payload in payloads:
            with self.subTest(payload_length=len(payload)):
                path.write_bytes(payload)
                value = self.cli("inspect", ok=False)
                self.assertEqual(value["status"], "BLOCKED_INSPECT_PRIVATE_RECEIPTS_NO_REPLAY")
                self.assertEqual(value["reason"], "COMPLETE_RECEIPT_INVALID")
        path.write_bytes(original)
        self.assertEqual(self.cli("inspect")["status"], "SYNTHETIC_COMPLETE_RECEIPT_PRESENT")

    def test_hardware_scope_extra_commands_and_root_rebinding_refused(self):
        with self.assertRaisesRegex(self.lab.LabError, "SYNTHETIC_SCOPE_REQUIRED"):
            self.prepare(isolation="router")
        self.prepare()
        value = self.read("plan.json")
        for replacement in ({**value, "command": ["sh"]}, {**value, "target": {"model": "NC-3812"}},
                            {**value, "root_identity": [0, 0]}, {**value, "scope": "native-write"}):
            (self.root / "plan.json").write_bytes(self.lab.encode(replacement))
            self.cli("run", ok=False)
            self.assertFalse((self.root / "run-intent.json").exists())

    def test_private_modes_links_and_existing_root(self):
        self.parent.chmod(0o755)
        with self.assertRaises(self.lab.LabError):
            self.prepare()
        self.parent.chmod(0o700)
        self.prepare()
        with self.assertRaises(self.lab.LabError):
            self.prepare()
        plan = self.root / "plan.json"
        plan.chmod(0o644)
        self.cli("run", ok=False)
        plan.chmod(0o600)
        os.link(plan, self.root / "hardlink")
        self.cli("run", ok=False)
        # This separate case has a linked root, without modifying product data.
        self.root = self.parent / "linked"
        self.root.symlink_to(self.parent / "run", target_is_directory=True)
        self.cli("run", ok=False)

    def test_phase_receipt_and_frozen_drift_refuse_recovery(self):
        self.prepare()
        self.cli("run")
        receipt = self.read("interrupted.json")
        receipt["journal_sha256"] = "0" * 64
        (self.root / "interrupted.json").write_bytes(self.lab.encode(receipt))
        self.cli("recover", ok=False)
        self.assertFalse((self.root / "recover-intent.json").exists())
        self.root = self.parent / "frozen"
        self.prepare()
        self.cli("run")
        frozen = self.root / "frozen-control.py"
        frozen.write_bytes(frozen.read_bytes() + b"\n# drift\n")
        self.cli("recover", ok=False)
        self.assertEqual(self.cli("inspect")["status"], "UNKNOWN_RECOVERY_OUTCOME_NO_REPLAY")

    def test_spoofed_ready_never_signals_unrelated_process(self):
        self.prepare()
        spawned = []
        original_spawn, original_receive = self.lab.subprocess.Popen, self.lab.receive
        def spawn(*args, **kwargs):
            child = original_spawn(*args, **kwargs)
            spawned.append(child)
            return child
        def spoof(channel):
            event = original_receive(channel)
            event["pid"] = os.getpid()  # parent must not use message PID for kill
            return event
        with patch.object(self.lab.subprocess, "Popen", side_effect=spawn), patch.object(self.lab, "receive", side_effect=spoof):
            with self.assertRaisesRegex(self.lab.LabError, "WORKER_IDENTITY_MISMATCH"):
                self.lab.run(self.root)
        worker = [p for p in spawned if p.args[0] == sys.executable][-1]
        self.assertEqual(worker.returncode, -signal.SIGKILL)
        self.assertFalse((self.root / "interrupt-intent.json").exists())
        self.assertFalse((self.root / "interrupted.json").exists())

    def test_phase_attestation_mismatch_preserves_pending_without_claim(self):
        self.prepare()
        original = self.lab.receive
        def changed(channel):
            event = original(channel)
            if event.get("event") == "paused":
                event["journal_sha256"] = "0" * 64
            return event
        with patch.object(self.lab, "receive", side_effect=changed):
            with self.assertRaisesRegex(self.lab.LabError, "PHASE_ATTESTATION_MISMATCH"):
                self.lab.run(self.root)
        self.assertFalse((self.root / "interrupted.json").exists())
        self.assertFalse((self.root / "interrupt-intent.json").exists())
        self.assertTrue((self.root / "sandbox/var/lib/routerkit/update/journal.json").exists())
        self.assertEqual(self.cli("inspect")["status"], "UNKNOWN_RUN_OUTCOME_NO_REPLAY")

    def test_parent_timeout_reaps_only_own_worker_and_preserves_unknown(self):
        self.prepare()
        original = self.lab.receive
        def timeout(channel):
            original(channel)  # worker authenticated, still waiting for go
            raise TimeoutError("synthetic parent timeout")
        with patch.object(self.lab, "receive", side_effect=timeout), self.assertRaises(TimeoutError):
            self.lab.run(self.root)
        self.assertEqual(self.cli("inspect")["status"], "UNKNOWN_RUN_OUTCOME_NO_REPLAY")
        self.assertFalse((self.root / "interrupted.json").exists())

    def test_message_uses_total_deadline_not_per_byte_timeout(self):
        class SlowChannel:
            def settimeout(self, remaining):
                self.remaining = remaining
            def recv(self, count):
                return b"{"
        channel = SlowChannel()
        with patch.object(self.lab.time, "monotonic", side_effect=[0, 1, self.lab.TIMEOUT + 1]):
            with self.assertRaisesRegex(self.lab.LabError, "WORKER_DEADLINE_EXCEEDED"):
                self.lab.receive(channel)
        self.assertLess(channel.remaining, self.lab.TIMEOUT)

    def test_shared_harness_lock_blocks_second_orchestration(self):
        self.prepare()
        with self.lab.locked(self.root):
            self.cli("run", ok=False)
        self.assertFalse((self.root / "run-intent.json").exists())

    def test_lab_tooling_excluded_from_runtime_and_portable_payload(self):
        schema = load(ROOT / "scripts/routerkit_package_schema.py", "lab_package_schema")
        builder = load(ROOT / "desktop/packaging/build.py", "lab_desktop_build")
        for path in ("tests/hardware/routerkit_canary.py", "tests/hardware/routerkit_canary_worker.py"):
            self.assertFalse(schema.allowed_content(path))
            self.assertFalse(builder.allowed(path))
        source = (ROOT / "scripts/routerkit_control.py").read_bytes()
        self.assertNotIn(b"routerkit_canary", source)
        self.assertNotIn(b"FAULT_INJECTION", source)



@unittest.skipUnless(os.name == "posix", "POSIX private evidence laboratory")
class CampaignTests(unittest.TestCase):
    def test_owning_packet_exact_identity_no_hardware_promotion(self):
        lab = load(ROOT / "tests/hardware/routerkit_canary.py", "campaign_under_test")
        sys.path.insert(0, str(ROOT / "scripts"))
        import routerkit_firmware_compatibility as firmware
        ledger = firmware.load()
        identity = {"model": "NC-3812", "channel": "main", "display_version": "5.1.10",
                    "exact_build": "5.01.C.10.0-0", "revision": "e" * 40}
        packet = firmware.packet(ledger, identity)
        private = Path(tempfile.mkdtemp(prefix="routerkit-campaign-materials-")).resolve()
        source = private / "packet.json"
        source.write_bytes(lab.encode(packet))
        source.chmod(0o600)
        for scenario in lab.HARDWARE_SCENARIOS:
            result = lab.campaign(source, scenario, "dedicated-nonproduction-router", 7200)
            self.assertEqual(result["identity"], identity)
            self.assertFalse(result["write_authorized"])
            self.assertFalse(result["hardware_validated"])
            self.assertIsNone(result["instrumented_target_revision"])
            self.assertTrue(all(c["status"] == "not_tested" and c["evidence"] is None for c in result["checks"]))
            self.assertTrue(all(row["hardware"] == "needs_canary" for row in result["operation_gates"]))
        packet["matrix"][0]["hardware"] = "currently_hardware_validated"
        source.write_bytes(lab.encode(packet))
        with self.assertRaisesRegex(lab.LabError, "OWNING_FIRMWARE_PACKET_MISMATCH"):
            lab.campaign(source, "clean-gui", "dedicated-nonproduction-router", 7200)
        for window in (0, 900, 7201):
            with self.assertRaises(lab.LabError):
                lab.campaign(source, "clean-gui", "dedicated-nonproduction-router", window)


if __name__ == "__main__":
    unittest.main()
