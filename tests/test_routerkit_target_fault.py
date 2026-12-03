"""Target adapter protocol fixtures; never authorize workstation /opt or hardware.

Only fixtures replace the device/service boundary. The installed product and
fixed target entrypoint have no synthetic flag, transport, or root override.
"""
import copy
import contextlib
import io
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests/hardware"))
import routerkit_target_fault as t
import routerkit_target_worker as w
import routerkit_canary_worker as synthetic


def fixture_worker(fd):
    """Separate test fixture, not reachable from either target CLI entrypoint."""
    channel = socket.socket(fileno=fd)
    request = t.receive(channel)
    directory, plan, action = Path(request["directory"]), request["plan"], request["action"]
    sys.path.insert(0, str(ROOT / "scripts"))
    import routerkit_control as c
    import routerkit_update as u
    sandbox = directory / "sandbox"
    t.ROOT = sandbox
    t.guard = lambda control, bound: t.require(bound == plan, "FIXTURE_BINDING_CHANGED")
    runtime = synthetic.SyntheticRuntime(sandbox)
    c.stop, c.raw_init, c.verify, c.run = runtime.stop, lambda *a: runtime.start(sandbox, c.active(sandbox)[1]), runtime.verify, lambda *a: None
    t.private.send(channel, {"event": "ready", "pid": os.getpid(), "epoch": [os.getpid(), "fixture", 0, 0],
        "nonce": plan["nonce"], "plan_sha256": request["reviewed_hash"]})
    t.require(t.receive(channel) == {"event": "go"}, "HANDSHAKE")
    with c.locked(sandbox):
        if action == "update":
            before = u.snapshot(sandbox)
            after = dict(before)
            after["sbin/xray"] = (b"synthetic candidate binary", 0o755)
            active, generation = c.active(sandbox)
            after[c.ACTIVE] = (c.encode(dict(active, sequence=2, binary_sha256=c.digest(after["sbin/xray"][0]))), 0o600)
            after["lib/routerkit/subscription/worker.py"] = (b"# synthetic candidate worker\n", 0o600)
            t.install_observer(c, plan, channel)
            u.execute(sandbox, before, after, generation, runtime)
            raise RuntimeError("fixture phase not observed")
        outcome = w.recover(c, plan, repeated=action == "verify")
        synthetic.verify_tuple(directory, c, outcome["side"])
        t.private.send(channel, {"event": "complete", "result": outcome})
    channel.close()


def inspect_fixture(directory, reviewed_hash):
    directory = Path(directory)
    plan = t.decode(t.private.read(directory / "fixture-plan.json"))
    sys.path.insert(0, str(ROOT / "scripts"))
    import routerkit_control as c
    with patch.object(t, "ROOT", directory / "sandbox"), patch.object(t, "guard"), \
         patch.object(t, "frozen_control", return_value=c), patch.object(t, "load_plan", return_value=plan):
        print(t.encode(t.inspect(directory, reviewed_hash)).decode(), end="")


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="target-plan-")).resolve()
        self.directory.chmod(0o700)
        self.source = {"revision": "a" * 40, "closure_sha256": "b" * 64, "files": {},
            "adapter": "source-only-target-package-v1", "frozen_abi": 1,
            "python_version": "fixture", "host_platform": "fixture", "adapter_sha256": "c" * 64}
        m = self.directory.stat()
        self.plan = {"schema": t.SCHEMA, "source": self.source, "scope": t.SCOPE,
            "isolation": "dedicated-nonproduction-router-expendable-usb", "phase": "mutating",
            "window": {"start": int(time.time()) - 10, "end": int(time.time()) + 3600},
            "nonce": "d" * 64, "root_identity": [m.st_dev, m.st_ino],
            "inputs": {n: t.digest(b"fixture") for n in t.INPUTS},
            "target": {"storage": {"device": "/dev/sdz1", "major": 1, "minor": 2, "filesystem_id": "e" * 32},
                       "boot_epoch": "f" * 64, "active_sha256": "a" * 64, "tuple_sha256": "b" * 64}}
        evidence = b'{"kind":"fixture-review-only"}\n'
        self.plan["recovery"] = {"target_sha256": t.digest(t.encode(self.plan["target"])),
            "evidence_sha256": t.digest(evidence), "independent_management_verified": True, "restore_path_verified": True}
        (self.directory / "recovery-evidence.json").write_bytes(evidence)
        for name in t.INPUTS:
            (self.directory / name).write_bytes(b"fixture")
        for path in self.directory.iterdir():
            path.chmod(0o600)
        self.save()

    def save(self):
        path = self.directory / "plan.json"
        path.write_bytes(t.encode(self.plan))
        path.chmod(0o600)
        self.hash = t.digest(path.read_bytes())

    def load(self, **kwargs):
        with patch.object(t, "target_platform"), patch.object(t, "source_identity", return_value=self.source):
            return t.load_plan(self.directory, self.hash, **kwargs)

    def test_valid_plan_and_private_input_identity(self):
        self.assertEqual(self.load(mutation=True), self.plan)
        self.assertEqual(t.validate_plan(self.plan, int(time.time())), self.plan)
        self.assertFalse(t.result("SOURCE_TEST")["hardware_validated"])

    def test_scope_phase_nonce_target_window_and_recovery_fail_closed(self):
        edits = [("scope", "all-processes"), ("isolation", "production"), ("phase", "prepared"), ("nonce", "bad"),
                 ("target", dict(self.plan["target"], active_sha256="bad")),
                 ("window", {"start": 0, "end": 7201}),
                 ("recovery", dict(self.plan["recovery"], independent_management_verified=1))]
        for name, value in edits:
            p = copy.deepcopy(self.plan)
            p[name] = value
            with self.subTest(name=name), self.assertRaises(t.private.LabError):
                t.validate_plan(p, int(time.time()))
        p = dict(self.plan, command=["sh"])
        with self.assertRaises(t.private.LabError):
            t.validate_plan(p, int(time.time()))
        self.plan["window"] = {"start": 0, "end": 3600}
        self.save()
        with self.assertRaisesRegex(t.private.LabError, "WINDOW_CLOSED"):
            self.load()
        self.load(inspection=True)  # read-only forensic access after expiry

    def test_review_hash_source_root_and_artifact_drift(self):
        with patch.object(t, "target_platform"), self.assertRaisesRegex(t.private.LabError, "REVIEWED_PLAN_HASH"):
            t.load_plan(self.directory, "0" * 64)
        self.plan["source"]["frozen_abi"] = True
        self.save()
        with patch.object(t, "target_platform"), patch.object(t, "source_identity", return_value=dict(self.source, frozen_abi=1)):
            with self.assertRaisesRegex(t.private.LabError, "SOURCE_DRIFT"):
                t.load_plan(self.directory, self.hash)
        self.plan["source"]["frozen_abi"] = 1
        self.plan["root_identity"] = [0, 0]
        self.save()
        with self.assertRaisesRegex(t.private.LabError, "RUN_ROOT_CHANGED"):
            self.load()
        m = self.directory.stat()
        self.plan["root_identity"] = [m.st_dev, m.st_ino]
        self.save()
        (self.directory / "package.tar").write_bytes(b"changed")
        with self.assertRaisesRegex(t.private.LabError, "INPUT_DRIFT"):
            self.load(mutation=True)

    def test_input_symlinks_hardlinks_modes_bound_and_recovery_evidence(self):
        path = self.directory / "package.tar"
        path.chmod(0o644)
        with self.assertRaisesRegex(t.private.LabError, "PRIVATE_INPUT_REQUIRED"):
            self.load(mutation=True)
        path.chmod(0o600)
        os.link(path, self.directory / "linked")
        with self.assertRaisesRegex(t.private.LabError, "PRIVATE_INPUT_REQUIRED"):
            self.load(mutation=True)
        (self.directory / "linked").unlink()
        path.unlink()
        path.symlink_to(self.directory / "metadata.json")
        with self.assertRaises(OSError):
            self.load(mutation=True)
        with self.assertRaisesRegex(t.private.LabError, "PRIVATE_INPUT_REQUIRED"):
            t.private_input(self.directory / "metadata.json", 1)
        (self.directory / "recovery-evidence.json").write_bytes(b"changed")
        with self.assertRaisesRegex(t.private.LabError, "RECOVERY_EVIDENCE_DRIFT"):
            self.load()

    def test_mac_cli_refuses_before_any_opt_access_or_write(self):
        for action in ("run", "inspect", "recover"):
            with patch.object(t.platform, "system", return_value="Darwin"), patch.object(t.private, "private_dir") as access:
                with self.assertRaisesRegex(t.private.LabError, "TARGET_ROOT_LINUX_ARM64_REQUIRED"):
                    getattr(t, action)(self.directory, self.hash)
                access.assert_not_called()
        if sys.platform == "darwin":
            result = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "tests/hardware/routerkit_target_fault.py"),
                "run", "--run-root", str(self.directory), "--reviewed-plan-sha256", self.hash], capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(json.loads(result.stdout)["reason"], "TARGET_ROOT_LINUX_ARM64_REQUIRED")
            self.assertEqual(result.stderr, b"")
            self.assertNotIn(str(self.directory).encode(), result.stdout)
        self.assertFalse((self.directory / "run-intent.json").exists())

    def test_unknown_outcomes_and_receipt_schema_never_authorize_replay(self):
        with patch.object(t, "load_plan", return_value=self.plan):
            t.private.write(self.directory / "run-intent.json", {"plan_sha256": self.hash})
            self.assertEqual(t.inspect(self.directory, self.hash)["status"], "UNKNOWN_UPDATE_OUTCOME_NO_REPLAY")
            t.private.write(self.directory / "recover-intent.json", {"plan_sha256": self.hash})
            self.assertEqual(t.inspect(self.directory, self.hash)["status"], "UNKNOWN_RECOVERY_OUTCOME_NO_REPLAY")
            valid = t.completion(self.plan, self.hash)
            for value in ({}, dict(valid, plan_sha256="0" * 64), dict(valid, fresh_process_noop=1)):
                path = self.directory / "complete.json"
                path.write_bytes(t.encode(value)); path.chmod(0o600)
                with self.assertRaisesRegex(t.private.LabError, "COMPLETE_RECEIPT_INVALID"):
                    t.inspect(self.directory, self.hash)
            path.write_bytes(t.encode(valid))
            self.assertEqual(t.inspect(self.directory, self.hash)["status"], "COMPLETE_RECEIPT_PRESENT_HARDWARE_UNVERIFIED")


    def test_sealed_snapshot_binds_consumed_bytes_when_signed_set_is_swapped(self):
        # Both sets are structurally arbitrary here; the owning signature tests
        # verify crypto separately. This tests identity even for another valid
        # signed set: the consumer sees only the immutable original snapshot.
        self.load(mutation=True)
        t.seal_inputs(self.directory, self.plan, self.hash)
        for name in t.INPUTS:
            (self.directory / name).write_bytes(b"another-valid-signed-input-set")
        with self.assertRaisesRegex(t.private.LabError, "INPUT_DRIFT"):
            self.load(mutation=True)
        with patch.object(t, "target_platform"), patch.object(t, "source_identity", return_value=self.source):
            self.assertEqual(t.load_plan(self.directory, self.hash, mutation=True, sealed=True), self.plan)
        for name in t.INPUTS:
            self.assertEqual((self.directory / "sealed" / name).read_bytes(), b"fixture")
            self.assertEqual((self.directory / "sealed" / name).stat().st_mode & 0o777, 0o400)
        with self.assertRaises(FileExistsError):
            t.seal_inputs(self.directory, self.plan, self.hash)

    def test_two_crypto_valid_signed_sets_cannot_swap_sealed_execution_input(self):
        from tests.test_routerkit_update import PackageTests, p as package
        PackageTests.setUpClass()
        fixture = PackageTests()
        fixture.setUp()
        try:
            first_metadata = (fixture.base / "build/release.json").read_bytes()
            first_signature = (fixture.base / "signature").read_bytes()
            second = dict(fixture.meta, sequence=2, version="1.0.1")
            second_path = fixture.base / "second-release.json"
            second_path.write_bytes(t.encode(second)); second_path.chmod(0o600)
            second_signature = fixture.base / "second-signature"
            subprocess.run([fixture.openssl, "pkeyutl", "-sign", "-inkey", str(fixture.private), "-rawin",
                "-in", str(second_path), "-out", str(second_signature)], check=True,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
            second_signature.chmod(0o600)
            for metadata, signature in ((fixture.base / "build/release.json", fixture.base / "signature"),
                                        (second_path, second_signature)):
                verified = package.obtain(fixture.trust, metadata_file=metadata, signature_file=signature, openssl=fixture.openssl)
                self.assertIn(verified["sequence"], (1, 2))
            originals = {"metadata.json": first_metadata, "signature.bin": first_signature,
                         "package.tar": (fixture.base / "build/routerkit.tar").read_bytes(), "xray.zip": b"fixture-archive-not-hardware"}
            for name, data in originals.items():
                (self.directory / name).write_bytes(data)
            self.plan["inputs"] = {name: t.digest(data) for name, data in originals.items()}
            self.save()
            self.load(mutation=True)
            t.seal_inputs(self.directory, self.plan, self.hash)
            # Another correctly signed/valid metadata envelope arrives between
            # preflight and worker. Worker still consumes only the first seal.
            (self.directory / "metadata.json").write_bytes(second_path.read_bytes())
            (self.directory / "signature.bin").write_bytes(second_signature.read_bytes())
            self.load(mutation=True, sealed=True)
            sealed_value = package.obtain(fixture.trust, metadata_file=self.directory / "sealed/metadata.json",
                signature_file=self.directory / "sealed/signature.bin", openssl=fixture.openssl)
            self.assertEqual(sealed_value["sequence"], 1)
            self.assertEqual(sealed_value["package"], second["package"])
        finally:
            fixture.doCleanups()

    def test_changed_input_during_copy_fails_before_any_dispatch(self):
        original_check = t.private_input
        source = self.directory / "package.tar"
        changed = []
        def checked(path, maximum, **kwargs):
            result = original_check(path, maximum, **kwargs)
            if path == source and not changed:
                changed.append(True)
                source.write_bytes(b"swapped-after-validation")
            return result
        with patch.object(t, "private_input", side_effect=checked), self.assertRaisesRegex(t.private.LabError, "INPUT_CHANGED_WHILE_SEALING"):
            t.copy_input(source, self.directory / "snapshot", 1024)
        self.assertFalse((self.directory / "run-intent.json").exists())


class ParserBoundaryTests(unittest.TestCase):
    def test_subprocess_unknown_and_malformed_arguments_never_echo_or_touch_target(self):
        marker = "FIXTURE_PRIVATE_ARG_DO_NOT_ECHO"
        private_value = "/fixture-private/" + marker + "/value"
        common = ["prepare", "--run-root", private_value, "--revision", "a" * 40,
                  "--phase", "mutating", "--window-start", "1", "--window-seconds", "3600",
                  "--inputs-directory", private_value, "--recovery-evidence-file", private_value]
        invalid_int = list(common)
        invalid_int[invalid_int.index("--window-start") + 1] = private_value
        invalid_phase = list(common)
        invalid_phase[invalid_phase.index("--phase") + 1] = private_value
        cases = [[], [private_value], ["run", "--run-root", private_value],
                 ["run", "--run-root", private_value, "--reviewed-plan-sha256"],
                 ["run", "--run-root", private_value, "--reviewed-plan-sha256", "f" * 64,
                  "--" + marker, private_value], invalid_int, invalid_phase]
        script = ROOT / "tests/hardware/routerkit_target_fault.py"
        # This subprocess fixture traps the real module's first target boundary.
        # It exposes no flag or substitute transport in the public entrypoint.
        trap = "\n".join([
            "import importlib.util, os, sys",
            "spec = importlib.util.spec_from_file_location('parser_fixture', sys.argv[1])",
            "module = importlib.util.module_from_spec(spec)",
            "spec.loader.exec_module(module)",
            "def forbidden_target(): os._exit(91)",
            "module.target_platform = forbidden_target",
            "raise SystemExit(module.main(sys.argv[2:]))",
        ])
        for args in cases:
            for launch in ([sys.executable, "-I", "-B", str(script)],
                           [sys.executable, "-I", "-B", "-c", trap, str(script)]):
                with self.subTest(args=args, trapped="-c" in launch):
                    completed = subprocess.run([*launch, *args], capture_output=True, timeout=15)
                    self.assertEqual(completed.returncode, 1)
                    self.assertEqual(completed.stderr, b"")
                    self.assertEqual(json.loads(completed.stdout), t.result("BLOCKED_PRESERVE_EVIDENCE_NO_REPLAY", "CLI_ARGUMENTS_INVALID"))
                    self.assertNotIn(marker.encode(), completed.stdout + completed.stderr)
                    self.assertNotIn(private_value.encode(), completed.stdout + completed.stderr)

    def test_help_keeps_successful_exit_and_usage(self):
        script = ROOT / "tests/hardware/routerkit_target_fault.py"
        for args in (["--help"], ["run", "--help"], ["prepare", "--help"]):
            with self.subTest(args=args):
                completed = subprocess.run([sys.executable, "-I", "-B", str(script), *args], capture_output=True, timeout=15)
                self.assertEqual(completed.returncode, 0)
                self.assertEqual(completed.stderr, b"")
                self.assertIn(b"usage:", completed.stdout)
                self.assertIn(b"--help", completed.stdout)


@unittest.skipUnless(os.name == "posix", "Owned direct POSIX process fixture")
class ProcessTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="target-protocol-")).resolve()
        self.directory.chmod(0o700)
        self.c, self.u, self.sandbox, self.generation, _, _ = synthetic.seed(self.directory)
        self.plan = {"nonce": "a" * 64, "phase": "mutating", "window": {"end": time.time() + 3600},
                     "target": {"active_sha256": self.c.digest(self.c.read(self.sandbox / self.c.ACTIVE)[0]),
                                "tuple_sha256": t.tuple_digest(self.u.snapshot(self.sandbox))}}
        self.hash = "b" * 64
        self.spawned = []
        self.signal_checks = []
        self.original_spawn = subprocess.Popen

    def spawn_fixture(self, argv, **kwargs):
        argv = [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--fixture", argv[-1]]
        process = self.original_spawn(argv, **kwargs)
        self.spawned.append(process)
        original_kill = process.kill
        def kill():
            paths = [self.directory / name for name in ("interrupt-intent.json", "update-cleanup-intent.json", "recover-cleanup-intent.json", "verify-cleanup-intent.json")]
            receipts = [json.loads(path.read_bytes()) for path in paths if path.exists()]
            self.assertTrue(any(r["plan_sha256"] == self.hash and r["signal"] == "SIGKILL" for r in receipts))
            self.signal_checks.append(process.pid)
            original_kill()
        process.kill = kill
        return process

    def epoch(self, pid):
        return (pid, "fixture", 0, 0)

    def child(self, action, **kwargs):
        with patch.object(t, "ROOT", self.sandbox), patch.object(t, "guard"), \
             patch.object(t.subprocess, "Popen", side_effect=self.spawn_fixture), patch.object(self.c, "epoch", side_effect=self.epoch):
            return t.child(self.directory, self.plan, self.hash, action, self.c, **kwargs)

    def test_actual_journal_phases_owned_kill_and_fresh_frozen_recovery(self):
        for phase in ("mutating", "committed"):
            if phase == "committed":
                self.setUp()  # independent immutable fixture directory
            self.plan["phase"] = phase
            state = self.child("update")
            self.assertEqual(state["phase"], phase)
            self.assertEqual(self.spawned[-1].returncode, -signal.SIGKILL)
            self.assertEqual(json.loads((self.directory / "interrupt-intent.json").read_bytes())["plan_sha256"], self.hash)
            self.assertEqual(self.c.load_journal(self.sandbox)["phase"], phase)
            t.private.write(self.directory / "fixture-plan.json", self.plan)
            before_inspect = (self.sandbox / self.c.JOURNAL).read_bytes()
            inspected = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve()),
                "--inspect-fixture", str(self.directory), self.hash], capture_output=True, timeout=15)
            self.assertEqual(inspected.returncode, 0, inspected.stderr)
            self.assertEqual(json.loads(inspected.stdout)["status"], "OWNED_PROCESS_INTERRUPTED_RECOVERY_REQUIRED")
            self.assertEqual(before_inspect, (self.sandbox / self.c.JOURNAL).read_bytes())
            first = self.child("recover")
            second = self.child("verify")
            self.assertTrue(first["recovered"])
            self.assertFalse(second["recovered"])
            self.assertEqual(first["side"], "after" if phase == "committed" else "before")
            self.assertEqual(len({p.pid for p in self.spawned}), 3)
            self.assertFalse((self.sandbox / self.c.JOURNAL).exists())
            synthetic.verify_tuple(self.directory, self.c, first["side"])
            with self.assertRaises(ProcessLookupError):
                os.kill(self.spawned[-1].pid, 0)

    def test_spoofed_nonce_pid_epoch_and_phase_do_not_authorize_signal(self):
        original_receive = t.receive
        for field, replacement in (("pid", os.getpid()), ("nonce", "c" * 64), ("epoch", [0, "foreign", 0, 0])):
            self.setUp()
            def receive(channel):
                event = original_receive(channel)
                if event.get("event") == "ready":
                    event[field] = replacement
                return event
            with patch.object(t, "receive", side_effect=receive), self.assertRaisesRegex(t.private.LabError, "WORKER_IDENTITY_MISMATCH"):
                self.child("update")
            self.assertFalse((self.directory / "interrupt-intent.json").exists())
            self.assertIsNotNone(self.spawned[-1].returncode)  # own cleanup only
            self.assertEqual(json.loads((self.directory / "update-cleanup-intent.json").read_bytes())["outcome"], "unknown-no-replay")
        self.setUp()
        def receive(channel):
            event = original_receive(channel)
            if event.get("event") == "paused":
                event["journal_sha256"] = "0" * 64
            return event
        with patch.object(t, "receive", side_effect=receive), self.assertRaisesRegex(t.private.LabError, "PHASE_ATTESTATION_MISMATCH"):
            self.child("update")
        self.assertFalse((self.directory / "interrupt-intent.json").exists())
        self.assertTrue((self.sandbox / self.c.JOURNAL).exists())

    def test_no_durable_cleanup_intent_or_expired_window_never_signals(self):
        original_receive = t.receive
        def wrong_nonce(channel):
            event = original_receive(channel)
            if event.get("event") == "ready":
                event["nonce"] = "0" * 64
            return event
        with patch.object(t, "receive", side_effect=wrong_nonce), \
             patch.object(t.private, "write", side_effect=OSError("fixture fsync failure")), \
             self.assertRaisesRegex(t.private.LabError, "WORKER_IDENTITY_MISMATCH"):
            self.child("update")
        self.assertEqual(self.signal_checks, [])
        self.assertNotEqual(self.spawned[-1].returncode, -signal.SIGKILL)
        self.setUp()
        self.plan["window"]["end"] = time.time() + 60
        with self.assertRaisesRegex(t.private.LabError, "INTERRUPTION_WINDOW_CLOSED"):
            self.child("update")
        self.assertEqual(self.signal_checks, [])
        self.assertEqual(self.spawned[-1].returncode, 74)  # fixed child exits on EOF
        self.assertFalse((self.directory / "interrupted.json").exists())
        self.assertTrue((self.sandbox / self.c.JOURNAL).exists())

    def test_original_publisher_and_validator_must_succeed_before_pause(self):
        channel = unittest.mock.Mock()
        original = self.c.publish
        for failing in ("publish", "validate"):
            with patch.object(t, "ROOT", self.sandbox), patch.object(t, "phase_state", side_effect=t.private.LabError("VALIDATION_REJECTED")):
                self.c.publish = unittest.mock.Mock(side_effect=t.private.LabError("PUBLISH_REJECTED")) if failing == "publish" else original
                t.install_observer(self.c, self.plan, channel)
                with self.assertRaises(t.private.LabError):
                    self.c.publish(self.sandbox, self.sandbox / self.c.JOURNAL, self.c.encode({"phase": "mutating"}))
                channel.sendall.assert_not_called()
        self.c.publish = original


class FrozenDispatchTests(unittest.TestCase):
    def test_real_dispatch_preimport_lock_handoff_and_main_signature_guard(self):
        # Only device/root observations are relocated in this fixture. The real
        # frozen dispatch/recover/active and updater.main/installed-trust parser
        # and signature rejection execute. No target tool flag can select this.
        directory = Path(tempfile.mkdtemp(prefix="target-dispatch-")).resolve()
        c, _, sandbox, _, _, _ = synthetic.seed(directory)
        files = {}
        for path in sorted((ROOT / "scripts").glob("*")):
            if path.is_file() and path.suffix in (".py", ".sh"):
                data = path.read_bytes()
                files["scripts/" + path.name] = {"sha256": c.digest(data), "size": len(data), "mode": 0o600}
        release = c.digest(c.encode(files))
        generation = sandbox / c.RELEASES / release
        for name in files:
            c.mkdir(sandbox, (generation / name).parent)
            c.publish(sandbox, generation / name, (ROOT / name).read_bytes())
        active = c.active(sandbox)[0]
        active.update(release=release, files=files)
        c.publish(sandbox, sandbox / c.ACTIVE, c.encode(active))
        for name, data, mode in (("lib/routerkit/control-v1/routerkit_control.py", (ROOT / "scripts/routerkit_control.py").read_bytes(), 0o600),
                                 ("etc/init.d/S00routerkit-recover", c.BOOT, 0o755), ("bin/routerkit", c.CLI, 0o755)):
            c.mkdir(sandbox, (sandbox / name).parent)
            c.publish(sandbox, sandbox / name, data, mode)
        # A fixture-only public key, no private key or production authority.
        key = bytes.fromhex("302a300506032b6570032100") + b"Q" * 32
        trust = {"schema": "routerkit.update-trust.v1", "public_key_der": key.hex(), "fingerprint": c.digest(key),
                 "metadata_url": "https://github.com/AlexMyln/netcraze-xray-routerkit/releases/download/fixture/release.json", "minimum_sequence": 1}
        c.publish(sandbox, sandbox / "etc/routerkit/update-trust.json", c.encode(trust))
        for name, data in (("metadata.json", b"{}"), ("signature.bin", b"short-invalid-signature")):
            (directory / name).write_bytes(data)
            (directory / name).chmod(0o600)
        original_recover, original_updater, original_publish = c.recover, t.updater, c.publish
        sealed = directory / "sealed"
        sealed.mkdir(mode=0o700)
        for name in ("metadata.json", "signature.bin"):
            shutil.copyfile(directory / name, sealed / name)
            (sealed / name).chmod(0o400)
        reviewed = {"phase": "mutating", "target": {"tuple_sha256": t.tuple_digest(__import__("routerkit_update").snapshot(sandbox))}, "source": {"files": {name: row["sha256"] for name, row in files.items()}}}
        events, owned = [], []
        storage = active["storage"]
        saved_modules = {name: module for name, module in sys.modules.items() if name.startswith("routerkit") or name == "check_public_data"}
        saved_path = list(sys.path)
        for name in saved_modules:
            if name != "routerkit_control":
                sys.modules.pop(name, None)
        sys.modules["routerkit_control"] = c
        try:
            with contextlib.ExitStack() as stack:
                stack.enter_context(patch.object(t, "ROOT", sandbox))
                stack.enter_context(patch.object(c, "Path", side_effect=lambda value: sandbox if str(value) == "/opt" else Path(value)))
                stack.enter_context(patch.object(c, "require_target", return_value=storage))
                def recovery(root, **kwargs):
                    events.append("frozen-recovery")
                    return original_recover(root, **kwargs)
                stack.enter_context(patch.object(c, "recover", side_effect=recovery))
                def accepted_import(control, selected, plan):
                    self.assertEqual(events, ["frozen-recovery"])
                    self.assertIs(control, c)
                    self.assertTrue(c._HELD)  # actual same-process lock stays held
                    events.append("accepted-import")
                    sys.path.insert(0, str(selected / "scripts"))
                    import routerkit_update as owner
                    self.assertIs(owner.c, c)
                    self.assertEqual(Path(owner.__file__), generation / "scripts/routerkit_update.py")
                    stack.enter_context(patch.object(owner, "Path", side_effect=lambda value: sandbox if str(value) == "/opt" else Path(value)))
                    owned.append(stack.enter_context(patch.object(owner.Runtime, "guard", return_value=storage)))
                    return original_updater(control, selected, plan)
                stack.enter_context(patch.object(t, "updater", side_effect=accepted_import))
                output = io.StringIO()
                with c.locked(sandbox), contextlib.redirect_stdout(output):
                    self.assertEqual(w.dispatch_update(c, generation, directory, reviewed, unittest.mock.Mock()), 1)
                self.assertEqual(json.loads(output.getvalue())["result"], "SIGNATURE_INVALID")
                self.assertEqual(events, ["frozen-recovery", "accepted-import"])
                self.assertEqual(owned[0].call_count, 2)  # adapter + real main
                self.assertFalse((sandbox / c.JOURNAL).exists())
                with patch.object(c, "recover", side_effect=AssertionError("read-only recovery")), \
                     patch.object(c, "publish", side_effect=AssertionError("read-only write")):
                    self.assertEqual(t.readonly_tuple(c, generation, reviewed["source"]), reviewed["target"]["tuple_sha256"])
                drift = copy.deepcopy(reviewed)
                drift["target"]["tuple_sha256"] = "0" * 64
                with self.assertRaisesRegex(t.private.LabError, "REVIEWED_CURRENT_TUPLE_DRIFT"):
                    original_updater(c, generation, drift)
        finally:
            for name in list(sys.modules):
                if name.startswith("routerkit") or name == "check_public_data":
                    sys.modules.pop(name, None)
            sys.modules.update(saved_modules)
            sys.path[:] = saved_path
            # The observer wraps only a publisher inside the owned test child;
            # this in-process test restores it after signature rejection.
            c.publish = original_publish


class PrepareTests(unittest.TestCase):
    def test_readonly_target_snapshot_has_no_opt_writes_import_or_recovery(self):
        directory = Path(tempfile.mkdtemp(prefix="target-prepare-")).resolve()
        c, _, sandbox, _, _, _ = synthetic.seed(directory)
        files = {}
        for path in sorted((ROOT / "scripts").glob("*.py")):
            data = path.read_bytes()
            files["scripts/" + path.name] = {"sha256": c.digest(data), "size": len(data), "mode": 0o600}
        release = c.digest(c.encode(files))
        generation = sandbox / c.RELEASES / release
        for name in files:
            c.mkdir(sandbox, (generation / name).parent)
            c.publish(sandbox, generation / name, (ROOT / name).read_bytes())
        active = c.active(sandbox)[0]
        active.update(release=release, files=files, storage={"device": "/dev/sdz1", "major": 1, "minor": 2, "filesystem_id": "e" * 32})
        c.publish(sandbox, sandbox / c.ACTIVE, c.encode(active))
        c.mkdir(sandbox, sandbox / "lib/routerkit/control-v1")
        c.publish(sandbox, sandbox / "lib/routerkit/control-v1/routerkit_control.py", (ROOT / "scripts/routerkit_control.py").read_bytes())
        source = {"revision": "a" * 40, "closure_sha256": "b" * 64, "files": {n: r["sha256"] for n, r in files.items()},
            "adapter": "source-only-target-package-v1", "frozen_abi": 1,
            "python_version": "fixture", "host_platform": "fixture", "adapter_sha256": "c" * 64}
        target = {"storage": active["storage"], "boot_epoch": "f" * 64,
                  "active_sha256": c.digest(c.read(sandbox / c.ACTIVE)[0]),
                  "tuple_sha256": t.tuple_digest(__import__("routerkit_update").snapshot(sandbox))}
        recovery = {"schema": "routerkit.target-recovery-review.v1", "target_sha256": t.digest(t.encode(target)),
            "management_evidence_sha256": "b" * 64, "checkpoint_sha256": "c" * 64,
            "independent_management_verified": True, "restore_path_verified": True}
        t.private.write(directory / "external-recovery.json", recovery)
        inputs = directory / "inputs"
        inputs.mkdir(mode=0o700)
        for name in t.INPUTS:
            (inputs / name).write_bytes(b"fixture-input"); (inputs / name).chmod(0o600)
        output = directory / "candidate"
        before = {p: p.read_bytes() for p in sandbox.rglob("*") if p.is_file()}
        with patch.object(t, "target_platform"), patch.object(t, "ROOT", sandbox), \
             patch.object(t, "source_identity", return_value=source), patch.object(t, "frozen_control", return_value=c), \
             patch.object(c, "require_target", return_value=target["storage"]), patch.object(c, "boot_identity", return_value=target["boot_epoch"]), \
             patch.object(c, "publish", side_effect=AssertionError("opt write")), \
             patch.object(c, "recover", side_effect=AssertionError("recovery in read-only prepare")), \
             patch.object(t, "updater", side_effect=AssertionError("mutation owner in prepare")), \
             patch.object(t, "readonly_tuple", return_value=target["tuple_sha256"]):
            result = t.prepare(output, source["revision"], "mutating", int(time.time()) + 600, 3600, inputs, directory / "external-recovery.json")
            self.assertEqual(result["status"], "CANDIDATE_PLAN_REQUIRES_INDEPENDENT_REVIEW")
            plan = t.decode(t.private.read(output / "plan.json"))
            self.assertEqual(plan["target"], target)
            self.assertEqual(plan["inputs"], {n: t.digest(b"fixture-input") for n in t.INPUTS})
            self.assertEqual(result["candidate_plan_sha256"], t.digest((output / "plan.json").read_bytes()))
            self.assertFalse(result["hardware_validated"])
            drift = copy.deepcopy(plan)
            drift["source"]["files"]["scripts/routerkit_update.py"] = "0" * 64
            with self.assertRaisesRegex(t.private.LabError, "INSTALLED_OWNER_SOURCE_UNREVIEWED"):
                t.reviewed_owner(c, generation, drift)
        self.assertEqual(before, {p: p.read_bytes() for p in sandbox.rglob("*") if p.is_file()})
        self.assertFalse((output / "run-intent.json").exists())
        protected_snapshot = directory / "snapshot.json"
        with patch.object(t, "observe", return_value=(c, source, target, generation)):
            self.assertEqual(t.snapshot(protected_snapshot, source["revision"])["status"], "READONLY_SNAPSHOT_REQUIRES_EXTERNAL_RECOVERY_REVIEW")
            self.assertEqual(t.decode(t.private.read(protected_snapshot))["target"], target)
            with self.assertRaises(t.private.LabError):
                t.snapshot(protected_snapshot, source["revision"])


class SourceIdentityTests(unittest.TestCase):
    def test_clean_committed_raw_source_and_adapter_hash_are_bound(self):
        directory = Path(tempfile.mkdtemp(prefix="target-reviewed-source-")).resolve()
        for name in ("scripts", "tests/hardware"):
            shutil.copytree(ROOT / name, directory / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        shutil.copyfile(ROOT / ".gitignore", directory / ".gitignore")
        env = dict(os.environ, GIT_AUTHOR_NAME="AlexMyln", GIT_COMMITTER_NAME="AlexMyln",
                   GIT_AUTHOR_EMAIL="163651322+AlexMyln@users.noreply.github.com",
                   GIT_COMMITTER_EMAIL="163651322+AlexMyln@users.noreply.github.com")
        for args in (("init",), ("add", "scripts", "tests/hardware", ".gitignore"), ("commit", "-m", "Reviewed source fixture")):
            subprocess.run(["git", *args], cwd=directory, env=env, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=directory).decode().strip()
        original_repo = t.private.REPO
        try:
            with patch.object(t, "REPO", directory):
                identity = t.source_identity(revision)
                self.assertEqual(identity["files"]["scripts/routerkit_control.py"], t.FROZEN)
                self.assertEqual(identity["adapter_sha256"], t.digest(t.encode({name: identity["files"][name] for name in
                    ("tests/hardware/routerkit_target_fault.py", t.WORKER)})))
                with self.assertRaisesRegex(t.private.LabError, "REVISION_MISMATCH"):
                    t.source_identity("0" * 40)
                worker = directory / t.WORKER
                worker.write_bytes(worker.read_bytes() + b"\n# unreviewed drift\n")
                with self.assertRaisesRegex(t.private.LabError, "CLEAN_COMMITTED_CHECKOUT_REQUIRED"):
                    t.source_identity(revision)
        finally:
            t.private.REPO = original_repo


class ArtifactTests(unittest.TestCase):
    def test_frozen_bytes_and_both_payload_allowlists(self):
        self.assertEqual(t.digest((ROOT / "scripts/routerkit_control.py").read_bytes()), t.FROZEN)
        def load(path, name):
            spec = importlib.util.spec_from_file_location(name, ROOT / path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
        schema = load("scripts/routerkit_package_schema.py", "target_schema")
        builder = load("desktop/packaging/build.py", "target_builder")
        for name in ("tests/hardware/routerkit_target_fault.py", t.WORKER, "tests/test_routerkit_target_fault.py"):
            self.assertFalse(schema.allowed_content(name))
            self.assertFalse(builder.allowed(name))
        source = (ROOT / "scripts/routerkit_control.py").read_bytes()
        self.assertNotIn(b"routerkit_target", source)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--inspect-fixture"]:
        inspect_fixture(sys.argv[2], sys.argv[3])
    elif sys.argv[1:2] == ["--fixture"]:
        fixture_worker(int(sys.argv[2]))
    else:
        unittest.main()
