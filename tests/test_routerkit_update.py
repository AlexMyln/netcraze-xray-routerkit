"""Synthetic release authorities, tuples and process adapters; never a router."""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from unittest.mock import patch
import zipfile

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import routerkit_control as c
import routerkit_package as p
import routerkit_update as u
from routerkit_profile_source import load_json_payload
from routerkit_update_candidate import validate
from tests.json_sources import outbound

class FakeRuntime:
    def __init__(self):
        self.events = []
        self.health_failure = False
        self.running = True
        self.epoch = 1
    def guard(self, root, storage=None):
        return storage or {"device": "/dev/sda1", "major": 8, "minor": 1, "filesystem_id": "01" * 16}
    def version(self, binary, version, root):
        self.events.append("version")
    def validate(self, root, generation, binary, directory):
        self.events.append("validate")
    def verify(self, root, generation, traffic=True):
        self.events.append("health" if traffic else "runtime")
        if traffic and self.health_failure:
            raise c.ControlError("HEALTH_FAILED", 1)
    def identity(self, root):
        return (99, str(self.epoch), 1, self.epoch)
    def exited(self, identity):
        return not self.running or identity != self.identity(None)
    def schedules(self, root, generation):
        self.events.append("schedule")
    def stop(self, root, hashes):
        self.events.append("stop")
        self.running = False
        return []
    def start(self, root, generation):
        self.events.append("start")
        self.epoch += 1
        self.running = True

class TupleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="routerkit-update-test-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.runtime = FakeRuntime()
        self.files = {}
        for name, data in (("scripts/routerkit.py", b"# accepted code\n"), ("templates/S23xray-direct", b"# accepted init\n")):
            self.files[name] = {"sha256": c.digest(data), "size": len(data), "mode": 0o600}
        self.identity = c.digest(c.encode(self.files))
        self.generation = self.root / c.RELEASES / self.identity
        for name, record in self.files.items():
            data = b"# accepted code\n" if name.endswith(".py") else b"# accepted init\n"
            self.put(str(self.generation.relative_to(self.root) / name), data)
        active = {"schema": 1, "release": self.identity, "files": self.files, "sequence": 1, "version": "1.0.0",
                  "storage": {"device": "/dev/sda1", "major": 8, "minor": 1, "filesystem_id": "01" * 16}}
        active["provenance"] = {"source_commit": "a" * 40, "package_sha256": "b" * 64, "xray_version": "v1.0.0", "xray_archive_sha256": "c" * 64}
        active["binary_sha256"] = c.digest(b"accepted binary")
        self.put(c.ACTIVE, c.encode(active))
        self.put("sbin/xray", b"accepted binary", 0o755)
        self.put("etc/init.d/S23xray-direct", c.S23, 0o755)
        self.put("etc/cron.d/routerkit-subscription", u.CRON.encode())
        self.put(u.PROTECTED[0], b'{"protected":"synthetic source and exact bindings"}')
        self.put(u.PROTECTED[1], b'{"direct_services":[]}')
        self.put("etc/xray/configs/03_inbounds.json", b'{"inbounds":[]}')
        self.put("etc/xray/configs/04_outbounds.json", b'{"outbounds":[]}')
        self.put("etc/xray/configs/05_routing.json", b'{"routing":{}}')
        self.put("etc/xray/configs/06-extra.json", b'{"log":{"loglevel":"warning"}}')
        self.put("etc/xray/configs/routerkit-local-endpoints.json", b'{"synthetic":"manifest"}')
        self.put("native-sentinel", b"policy/client/default/dns/wifi/firewall unchanged")
        c.mkdir(self.root, self.root / "var/run")
        c.mkdir(self.root, self.root / "lib/routerkit/subscription")
        self.before = u.snapshot(self.root)
        self.after = dict(self.before)
        self.after["sbin/xray"] = (b"candidate binary", 0o755)
        self.after[c.ACTIVE] = (c.encode(dict(active, binary_sha256=c.digest(b"candidate binary"))), 0o600)
        self.after["lib/routerkit/subscription/worker.py"] = (b"# candidate worker", 0o600)
    def put(self, name, data, mode=0o600):
        path = self.root / name
        c.mkdir(self.root, path.parent)
        c.publish(self.root, path, data, mode)
    def recovery_adapter(self):
        stack = contextlib.ExitStack()
        stack.enter_context(patch.object(c, "stop", side_effect=self.runtime.stop))
        stack.enter_context(patch.object(c, "raw_init", side_effect=lambda root, generation, action: self.runtime.start(root, generation)))
        stack.enter_context(patch.object(c, "verify", side_effect=self.runtime.verify))
        stack.enter_context(patch.object(c, "run"))
        return stack
    def assert_side(self, mapping):
        for name, item in mapping.items():
            self.assertEqual(c.optional(self.root / name), item, name)
        self.assertEqual(c.read(self.root / "native-sentinel")[0], b"policy/client/default/dns/wifi/firewall unchanged")
    def test_success_commit_preserves_tuple_and_disabled_autostart(self):
        self.before["etc/init.d/S23xray-direct"] = (c.S23, 0o644)
        self.put("etc/init.d/S23xray-direct", c.S23, 0o644)
        self.after["etc/init.d/S23xray-direct"] = self.before["etc/init.d/S23xray-direct"]
        self.assertEqual(u.execute(self.root, self.before, self.after, self.generation, self.runtime), "UPDATED")
        self.assert_side(self.after)
        self.assertLess(self.runtime.events.index("stop"), self.runtime.events.index("start"))
        self.assertTrue((self.root / u.PREVIOUS).is_file())
        self.assertFalse((self.root / c.JOURNAL).exists())
    def test_health_failure_restores_every_byte_and_mode(self):
        self.runtime.health_failure = True
        with self.recovery_adapter(), self.assertRaisesRegex(c.ControlError, "ROLLED_BACK"):
            u.execute(self.root, self.before, self.after, self.generation, self.runtime)
        self.assert_side(self.before)
    def test_recovery_drift_or_corrupt_checkpoint_fails_closed(self):
        c.checkpoint(self.root, self.before, self.after, was_running=True)
        self.put("etc/xray/configs/06-extra.json", b"unrelated drift")
        with self.recovery_adapter(), self.assertRaisesRegex(c.ControlError, "TUPLE_DRIFT"):
            c.recover(self.root)
        self.assertEqual(self.runtime.events, [])
        self.assertTrue((self.root / c.JOURNAL).exists())
    def test_corrupt_blob_and_path_injection_fail_without_writes(self):
        value = c.checkpoint(self.root, self.before, self.after, was_running=True)
        blob = self.root / c.STATE / "tuple" / value["entries"]["sbin/xray"]["before"]["sha256"]
        blob.write_bytes(b"corrupt")
        with self.assertRaisesRegex(c.ControlError, "CHECKPOINT_CORRUPT"):
            c.recover(self.root)
        self.assert_side(self.before)
        value["entries"]["../../escape"] = {"before": None, "after": None}
        c.publish(self.root, self.root / c.JOURNAL, c.encode(value))
        with self.assertRaises(c.ControlError):
            c.load_journal(self.root)
    def test_every_publication_and_fsync_boundary_recovers_fresh_state(self):
        # Fail each publication, then reconstruct solely from on-disk journal.
        for failure in range(1, 220):
            with self.subTest(boundary=failure):
                for name, item in self.before.items():
                    if item:
                        self.put(name, *item)
                    elif (self.root / name).exists():
                        (self.root / name).unlink()
                if (self.root / c.JOURNAL).exists():
                    (self.root / c.JOURNAL).unlink()
                u.clean_checkpoint(self.root)
                calls = [0]
                original = os.fsync
                def failing(fd):
                    calls[0] += 1
                    original(fd)
                    if calls[0] == failure:
                        raise OSError("synthetic fsync boundary")
                with patch.object(c.os, "fsync", side_effect=failing), self.recovery_adapter():
                    try:
                        u.execute(self.root, self.before, self.after, self.generation, self.runtime)
                    except (c.ControlError, OSError):
                        pass
                if (self.root / c.JOURNAL).exists():
                    # No in-memory transaction object is passed to recovery.
                    with self.recovery_adapter():
                        c.recover(self.root)
                accepted_binary = c.read(self.root / "sbin/xray")[0]
                self.assertIn(accepted_binary, (b"accepted binary", b"candidate binary"))
                self.assert_side(self.after if accepted_binary == b"candidate binary" else self.before)
    def test_boot_recovery_restores_before_starting_any_code(self):
        value = c.checkpoint(self.root, self.before, self.after, was_running=True)
        c.write_side(self.root, value, "after", schedules=False)
        with self.recovery_adapter():
            self.assertTrue(c.recover(self.root, boot=True))
        self.assert_side(self.before)
        self.assertNotIn("start", self.runtime.events)
    def test_committed_crash_finishes_forward(self):
        value = c.checkpoint(self.root, self.before, self.after, was_running=True)
        c.write_side(self.root, value, "after", schedules=False)
        value["phase"] = "committed"
        c.publish(self.root, self.root / c.JOURNAL, c.encode(value))
        with self.recovery_adapter():
            c.recover(self.root, boot=True)
        self.assert_side(self.after)
    def test_shared_competing_writer_and_no_env_bypass(self):
        code = 'import sys; from pathlib import Path; sys.path.insert(0,sys.argv[1]); import routerkit_control as c;\nwith c.mutation(Path(sys.argv[2])): pass'
        with c.locked(self.root):
            result = subprocess.run([sys.executable, "-B", "-c", code, str(SCRIPTS), str(self.root)], capture_output=True,
                env=dict(os.environ, ROUTERKIT_SKIP_LOCK="1"), timeout=5)
            self.assertNotEqual(result.returncode, 0)
        c.checkpoint(self.root, self.before, self.after, was_running=True)
        with self.assertRaisesRegex(c.ControlError, "RECOVERY_REQUIRED"):
            with c.mutation(self.root):
                self.fail("pending writer entered")
    def test_recovery_in_separate_process_does_not_import_candidate(self):
        damaged = c.decode(self.after[c.ACTIVE][0])
        damaged["release"] = "d" * 64  # candidate generation is absent/corrupt
        self.after[c.ACTIVE] = (c.encode(damaged), 0o600)
        value = c.checkpoint(self.root, self.before, self.after, was_running=True)
        c.write_side(self.root, value, "after", schedules=False)
        # The stable recovery is copied outside both candidate and accepted trees.
        seed = self.root / "seed.py"
        seed.write_bytes((SCRIPTS / "routerkit_control.py").read_bytes())
        code = '''import importlib.util, sys
from pathlib import Path
spec=importlib.util.spec_from_file_location("frozen",sys.argv[1]); c=importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
c.stop=lambda *args: []
with c.locked(Path(sys.argv[2])): c.recover(Path(sys.argv[2]),boot=True)
'''
        result = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(seed), str(self.root)], capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assert_side(self.before)

class PackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.openssl = shutil.which("openssl")
        if not cls.openssl:
            raise unittest.SkipTest("OpenSSL is required")
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="routerkit-package-test-")
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.repo = SCRIPTS.parent
        self.meta = p.build(self.repo, self.base / "build", version="1.0.0", sequence=1,
            expires=int(time.time()) + 86400, source_commit="a" * 40,
            package_url="https://github.com/" + p.REPOSITORY + "/releases/download/example/routerkit.tar")
        self.private = self.base / "ephemeral"
        for args in (("genpkey", "-algorithm", "ED25519", "-out", str(self.private)),
                     ("pkey", "-in", str(self.private), "-pubout", "-outform", "DER", "-out", str(self.base / "public"))):
            subprocess.run([self.openssl] + list(args), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=10)
        key = (self.base / "public").read_bytes()
        self.trust = {"schema": p.TRUST_SCHEMA, "public_key_der": key.hex(), "fingerprint": c.digest(key),
            "metadata_url": "https://github.com/" + p.REPOSITORY + "/releases/download/channel/release.json", "minimum_sequence": 1}
        subprocess.run([self.openssl, "pkeyutl", "-sign", "-inkey", str(self.private), "-rawin", "-in", str(self.base / "build/release.json"),
            "-out", str(self.base / "signature")], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        (self.base / "trust").write_bytes(c.encode(self.trust))
        (self.base / "trust").chmod(0o600)
    def test_authenticated_package_and_reproducible_build(self):
        trust = p.load_trust(self.base / "trust")
        value = p.obtain(trust, metadata_file=self.base / "build/release.json", signature_file=self.base / "signature", openssl=self.openssl)
        destination = self.base / "code"
        destination.mkdir(mode=0o700)
        p.unpack(self.base / "build/routerkit.tar", value, destination)
        c.verify_tree(destination, value["files"])
        other = p.build(self.repo, self.base / "second", version="1.0.0", sequence=1, expires=value["expires"], source_commit="a" * 40,
                        package_url=value["package"]["url"])
        self.assertEqual(value, other)
    def test_bad_signature_hash_version_arch_and_expiration(self):
        data = (self.base / "build/release.json").read_bytes()
        signature = (self.base / "signature").read_bytes()
        with self.assertRaisesRegex(c.ControlError, "SIGNATURE_INVALID"):
            p.verify_signature(data + b" ", signature, self.trust, self.openssl)
        for change in ({"version": "1.0"}, {"sequence": 0}, {"expires": 1}, {"compatibility": {"architecture": "x86_64"}}, {"source_commit": "main"}):
            with self.subTest(change=change), self.assertRaises(c.ControlError):
                p.validate_metadata(c.encode(dict(self.meta, **change)))
        bad = copy.deepcopy(self.meta)
        bad["package"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(c.ControlError, "PACKAGE_HASH_INVALID"):
            p.unpack(self.base / "build/routerkit.tar", bad, self.base / "none")
    def test_archive_link_traversal_duplicate_and_unknown_member(self):
        for name, kind in (("../escape", tarfile.REGTYPE), ("scripts/routerkit.py", tarfile.SYMTYPE), ("unknown", tarfile.REGTYPE)):
            with self.subTest(name=name):
                archive = self.base / "bad.tar"
                with tarfile.open(str(archive), "w") as tar:
                    info = tarfile.TarInfo(name)
                    info.type = kind
                    info.linkname = "../../escape" if kind == tarfile.SYMTYPE else ""
                    tar.addfile(info)
                archive.chmod(0o600)
                value = copy.deepcopy(self.meta)
                value["package"].update(sha256=c.digest(archive.read_bytes()), size=archive.stat().st_size)
                with self.assertRaises(c.ControlError):
                    p.unpack(archive, value, self.base / "bad-code")
    def test_workstation_apply_rejected_before_any_write_or_execution(self):
        for mode in ("apply", "adopt", "rollback"):
            with patch.object(c, "platform") as system, patch.object(u, "apply") as apply, patch.object(u, "download_pinned_archive") as download:
                system.system.return_value = "Darwin"
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(u.main([mode, "--yes"]), 1)
                apply.assert_not_called()
                download.assert_not_called()
    def test_check_plan_never_execute_target_or_write_opt(self):
        args = ["--trust-file", str(self.base / "trust"), "--metadata-file", str(self.base / "build/release.json"),
                "--signature-file", str(self.base / "signature"), "--package-file", str(self.base / "build/routerkit.tar")]
        for mode in ("check", "plan"):
            with patch.object(c, "publish", side_effect=AssertionError("router write")), patch.object(c, "run", side_effect=AssertionError("target execution")), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(u.main([mode] + args), 0)
    def test_no_implicit_trust_or_private_key_in_package(self):
        self.assertNotIn("ephemeral", self.meta["files"])
        for name in self.meta["files"]:
            self.assertFalse(name.endswith((".key", ".pem", ".secret")))
        bad = dict(self.trust, public_key_der="00" * 44)
        (self.base / "trust").write_bytes(c.encode(bad))
        with self.assertRaises(c.ControlError):
            p.load_trust(self.base / "trust")


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.fixture = TupleTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.root
        self.runtime = self.fixture.runtime
        # Adoption begins from an existing normal RouterKit install, without
        # any package entrypoint. No synthetic switch exists in the public CLI.
        (self.root / c.ACTIVE).unlink()
        shutil.rmtree(self.root / c.RELEASES)
        self.fixture.put("etc/init.d/S23xray-direct", (SCRIPTS.parent / "templates/S23xray-direct").read_bytes(), 0o644)
        self.repo = self.root / "synthetic-reviewed-source"
        for name in ("scripts", "templates", "manifests", "routing", "assets"):
            shutil.copytree(SCRIPTS.parent / name, self.repo / name, ignore=shutil.ignore_patterns("__pycache__"))
        self.accepted_archive = self.root / "synthetic-pinned.zip"
        with zipfile.ZipFile(str(self.accepted_archive), "w") as archive:
            archive.writestr("xray", b"accepted binary")
        self.accepted_archive.chmod(0o600)
        pin_path = self.repo / "manifests/xray-artifacts.json"
        pin = c.decode(pin_path.read_bytes())
        pin["artifacts"]["linux-arm64"]["sha256"] = c.digest(self.accepted_archive.read_bytes())
        pin_path.write_bytes(c.encode(pin))
    def adopt(self):
        return u.adopt(self.root, self.repo, device="/dev/sda1", runtime=self.runtime, archive=self.accepted_archive)
    def candidate(self, sequence=1):
        base = self.root / "test-artifacts"
        base.mkdir(exist_ok=True)
        meta = p.build(SCRIPTS.parent, base / "package", version="1.0.0", sequence=sequence,
            expires=int(time.time()) + 86400, source_commit="a" * 40,
            package_url="https://github.com/" + p.REPOSITORY + "/releases/download/example/routerkit.tar")
        archive = base / "xray.zip"
        with zipfile.ZipFile(str(archive), "w") as zipped:
            zipped.writestr("xray", b"synthetic accepted Xray candidate")
        archive.chmod(0o600)
        # Synthetic authority pins its own synthetic artifact, outside Git.
        meta["xray"]["artifacts"]["linux-arm64"]["sha256"] = c.digest(archive.read_bytes())
        staged = base / "staged"
        staged.mkdir(mode=0o700, exist_ok=True)
        # Stage the same full dependency closure as the package; adjust only its
        # synthetic pin to match the signed manifest under test.
        for name in meta["files"]:
            target = staged / name
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            data = (SCRIPTS.parent / name).read_bytes()
            if name == "manifests/xray-artifacts.json":
                data = c.encode(meta["xray"])
                meta["files"][name] = {"sha256": c.digest(data), "size": len(data), "mode": 0o600}
            target.write_bytes(data)
            target.chmod(0o600)
        return meta, staged, archive
    def test_adoption_binds_binary_hash_to_verified_pinned_archive(self):
        self.assertEqual(self.adopt(), "UPDATED")
        accepted, _ = c.active(self.root)
        self.assertEqual(accepted["binary_sha256"], c.digest(b"accepted binary"))
        self.assertEqual(accepted["provenance"]["xray_archive_sha256"], c.digest(self.accepted_archive.read_bytes()))

    def test_exact_version_impostor_is_rejected_before_adoption_writes(self):
        from routerkit_bootstrap_apply import ProcessResult
        self.fixture.put("sbin/xray", b"different binary with matching version/banner", 0o755)
        init = c.read(self.root / "etc/init.d/S23xray-direct")
        with patch.object(self.runtime, "version", side_effect=u.Runtime().version) as version, \
             patch.object(u, "run_bounded_process", return_value=ProcessResult(0, b"Xray 26.11.9 (Xray, Penetrates Everything.) synthetic", b"")), \
             self.assertRaisesRegex(c.ControlError, "INSTALLED_XRAY_ARTIFACT_MISMATCH"):
            self.adopt()
        version.assert_called_once()
        for name in (c.ACTIVE, "lib/routerkit/control-v1/routerkit_control.py", "etc/init.d/S00routerkit-recover", "bin/routerkit"):
            self.assertFalse((self.root / name).exists(), name)
        self.assertEqual(c.read(self.root / "etc/init.d/S23xray-direct"), init)
        self.assertNotIn("stop", self.runtime.events)
        self.assertNotIn("start", self.runtime.events)

    def test_adopt_update_noop_rollback_and_highwater(self):
        self.assertEqual(self.adopt(), "UPDATED")
        self.assertEqual(self.adopt(), "UNCHANGED")
        u.installed_entrypoints(self.root)
        before = u.snapshot(self.root)
        meta, staged, archive = self.candidate()
        self.assertEqual(u.apply(self.root, meta, staged, archive=archive, runtime=self.runtime), "UPDATED")
        after = u.snapshot(self.root)
        self.assertEqual(c.active(self.root)[0]["sequence"], 1)
        for name, item in before.items():
            if name != c.ACTIVE and name != "sbin/xray":
                self.assertEqual(after[name], item)
        self.assertEqual(u.apply(self.root, meta, staged, archive=archive, runtime=self.runtime), "UNCHANGED")
        with self.fixture.recovery_adapter():
            self.assertEqual(u.rollback(self.root, self.runtime), "ROLLED_BACK")
        self.assertEqual(u.snapshot(self.root), before)
        bad = dict(meta, sequence=0)
        with self.assertRaisesRegex(c.ControlError, "REPLAY_REJECTED"):
            u.apply(self.root, bad, staged, archive=archive, runtime=self.runtime)
    def test_rollback_drift_does_not_publish_a_blocking_journal(self):
        self.adopt()
        meta, staged, archive = self.candidate()
        u.apply(self.root, meta, staged, archive=archive, runtime=self.runtime)
        self.fixture.put("etc/xray/configs/06-extra.json", b"legitimate later edit")
        with self.assertRaisesRegex(c.ControlError, "TUPLE_DRIFT"):
            u.rollback(self.root, self.runtime)
        self.assertFalse((self.root / c.JOURNAL).exists())
        self.assertTrue((self.root / u.PREVIOUS).exists())

    def test_adopted_runtime_rejects_standalone_binary_replacement(self):
        from routerkit_bootstrap_apply import apply_bootstrap_transaction, BootstrapApplyError
        self.adopt()
        with self.assertRaisesRegex(BootstrapApplyError, "package update"):
            apply_bootstrap_transaction({}, target_root=self.root)

    def test_invalid_pin_or_missing_source_stops_before_cutover(self):
        self.adopt()
        before = u.snapshot(self.root)
        meta, staged, archive = self.candidate()
        archive.write_bytes(b"wrong archive")
        with self.assertRaisesRegex(c.ControlError, "XRAY_HASH_INVALID"):
            u.apply(self.root, meta, staged, archive=archive, runtime=self.runtime)
        self.assertEqual(u.snapshot(self.root), before)
        (self.root / u.PROTECTED[0]).unlink()
        self.fixture.put("lib/routerkit/subscription/old.py", b"# old worker")
        with self.assertRaisesRegex(c.ControlError, "JSON_SOURCE_HANDOFF"):
            u.expected_after(self.root, u.snapshot(self.root), c.active(self.root)[0], c.active(self.root)[1], self.root / "sbin/xray")
    def test_complete_package_has_isolated_cli_dependency_closure(self):
        self.adopt()
        generation = c.active(self.root)[1]
        result = subprocess.run([sys.executable, "-I", "-B", str(generation / "scripts/routerkit.py"), "--help"], capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        c.verify_tree(generation, c.active(self.root)[0]["files"])
    def test_new_xray_version_and_health_failure_keep_checkpoint(self):
        self.adopt()
        before = u.snapshot(self.root)
        meta, staged, archive = self.candidate()
        self.runtime.health_failure = True
        with self.fixture.recovery_adapter(), self.assertRaisesRegex(c.ControlError, "ROLLED_BACK"):
            u.apply(self.root, meta, staged, archive=archive, runtime=self.runtime)
        self.assertEqual(u.snapshot(self.root), before)
        self.assertTrue((self.root / u.PREVIOUS).exists())

class JsonCandidateTests(unittest.TestCase):
    def test_both_json_shapes_and_direct_extra_preservation(self):
        for shape in ("vnext", "flat"):
            with self.subTest(shape=shape), tempfile.TemporaryDirectory(prefix="routerkit-json-test-") as temporary:
                root = Path(temporary)
                directory = root / "etc/xray/configs"
                directory.mkdir(parents=True, mode=0o700)
                values = {"03_inbounds.json": {"inbounds": [{"tag": "socks-primary", "listen": "127.0.0.1", "port": 1082, "protocol": "socks"}]},
                    "04_outbounds.json": {"outbounds": [outbound(tag="vless-primary", shape=shape), {"tag": "direct", "protocol": "freedom"}, {"tag": "block", "protocol": "blackhole"}]},
                    "05_routing.json": {"routing": {"rules": []}}, "06-extra.json": {"log": {"loglevel": "warning"}}}
                for name, value in values.items():
                    (directory / name).write_bytes(c.encode(value))
                    (directory / name).chmod(0o600)
                before = {p.name: p.read_bytes() for p in directory.iterdir()}
                with patch("routerkit_update_candidate.run") as binary_test:
                    validate(root, root / "new-xray", directory)
                    binary_test.assert_called_once()
                    self.assertEqual(binary_test.call_args.args[0][0], str(root / "new-xray"))
                self.assertEqual({p.name: p.read_bytes() for p in directory.iterdir()}, before)
    def test_legacy_source_response_is_explicit_prewrite_handoff(self):
        from routerkit_update_candidate import SourceHandoff
        with patch("routerkit_update_candidate.load_json_payload", return_value={}), patch("routerkit_update_candidate.export_installed"), \
             patch("routerkit_update_candidate.reconcile_candidate_state"), patch("routerkit_update_candidate.source_path") as source, \
             patch("routerkit_update_candidate.load_source", side_effect=ValueError("synthetic legacy")), tempfile.TemporaryDirectory() as temporary:
            source.return_value.exists.return_value = True
            root = Path(temporary)
            for name in ("03_inbounds.json", "04_outbounds.json"):
                (root / name).write_bytes(b"{}")
                (root / name).chmod(0o600)
            with self.assertRaises(SourceHandoff):
                validate(root, root / "xray", root)

class ProcessContractTests(unittest.TestCase):
    def test_helper_timeout_reaps_child_group(self):
        with self.assertRaisesRegex(c.ControlError, "HELPER_FAILED"):
            c.run([sys.executable, "-c", "import time; time.sleep(10)"], timeout=0.03)
    def test_catchable_signal_rolls_back_after_start_attempt(self):
        fixture = TupleTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        def interrupted(root, generation):
            os.kill(os.getpid(), signal.SIGTERM)
        with fixture.recovery_adapter(), patch.object(fixture.runtime, "start", side_effect=interrupted), u.interrupted(), self.assertRaisesRegex(c.ControlError, "ROLLED_BACK"):
            u.execute(fixture.root, fixture.before, fixture.after, fixture.generation, fixture.runtime)
        fixture.assert_side(fixture.before)
    def test_sigkill_after_each_rename_recovers_in_new_process(self):
        for boundary in range(1, 12):
            fixture = TupleTests()
            fixture.setUp()
            try:
                c.checkpoint(fixture.root, fixture.before, fixture.after, was_running=True)
                code = '''import sys, os, signal
from pathlib import Path
sys.path.insert(0,sys.argv[1]); import routerkit_control as c
root=Path(sys.argv[2]); value=c.load_journal(root); original=os.replace; count=[0]
def killed(a,b):
 original(a,b); count[0]+=1
 if count[0]==int(sys.argv[3]): os.kill(os.getpid(),signal.SIGKILL)
os.replace=killed
c.write_side(root,value,"after",schedules=False)
'''
                result = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(SCRIPTS), str(fixture.root), str(boundary)], capture_output=True, timeout=10)
                self.assertIn(result.returncode, (-signal.SIGKILL, 0), result.stderr.decode())
                with fixture.recovery_adapter():
                    c.recover(fixture.root, boot=True)
                fixture.assert_side(fixture.before)
            finally:
                fixture.doCleanups()


class ExactVersionTests(unittest.TestCase):
    def test_new_binary_requires_exact_semantic_version_with_official_banner(self):
        from routerkit_bootstrap_apply import ProcessResult
        for output, good in ((b"Xray 26.11.9", True),
                             (b"Xray 26.11.9 (Xray, Penetrates Everything.) synthetic build", True),
                             (b"Xray 26.11.90", False), (b"Xray 26.11.9-custom", False)):
            with self.subTest(output=output), patch.object(u, "run_bounded_process", return_value=ProcessResult(0, output, b"")):
                if good:
                    u.Runtime().version(Path("candidate"), "26.11.9", Path("."))
                else:
                    with self.assertRaisesRegex(c.ControlError, "XRAY_VERSION_INVALID"):
                        u.Runtime().version(Path("candidate"), "26.11.9", Path("."))


class ExactEpochTests(unittest.TestCase):
    def fake_proc(self, fixture):
        proc = fixture.root / "synthetic-proc"
        process = proc / "99"
        process.mkdir(parents=True)
        command = [str(fixture.root / "sbin/xray"), "run", "-confdir", str(fixture.root / "etc/xray/configs")]
        (process / "cmdline").write_bytes(b"\0".join(s.encode() for s in command) + b"\0")
        (process / "exe").write_bytes(b"accepted binary")
        return proc
    def test_stop_noop_is_unproven_and_pid_reuse_is_not_signalled(self):
        for reused in (True, False):
            fixture = TupleTests()
            fixture.setUp()
            try:
                proc = self.fake_proc(fixture)
                real_path = Path
                def path(value):
                    return proc if value == "/proc" else real_path(value)
                old, other = (99, "1", 1, 1), (99, "2", 1, 2)
                count = [0]
                def identity(pid):
                    count[0] += 1
                    return old if not reused or count[0] <= 2 else other
                with patch.object(c, "Path", side_effect=path), patch.object(c, "epoch", side_effect=identity), patch.object(c.os, "kill") as kill, patch.object(c.time, "monotonic", side_effect=range(0, 1000, 20)):
                    if reused:
                        c.stop(fixture.root, {c.digest(b"accepted binary")})
                        kill.assert_not_called()
                    else:
                        with self.assertRaisesRegex(c.ControlError, "STOP_UNPROVEN"):
                            c.stop(fixture.root, {c.digest(b"accepted binary")})
            finally:
                fixture.doCleanups()

class LauncherRecoveryTests(unittest.TestCase):
    def fixture(self):
        fixture = TupleTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        return fixture
    @unittest.skipUnless(sys.platform.startswith("linux"), "real synthetic process-group evidence uses Linux /proc")
    def test_orphan_launcher_group_is_reaped_before_recovery(self):
        fixture = self.fixture()
        template = fixture.generation / "templates/S23xray-direct"
        template.write_bytes(b"#!/bin/sh\nsleep 30 &\nwait\n")
        template.chmod(0o600)
        value = c.checkpoint(fixture.root, fixture.before, fixture.after, was_running=True)
        child = subprocess.Popen(["/bin/sh", str(template), "start"], start_new_session=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            identity = c.epoch(child.pid)
            self.assertIsNotNone(identity)
            lock = fixture.root / "var/run/xray-direct.lock"
            lock.mkdir(mode=0o700)
            fixture.put(str((lock / "owner").relative_to(fixture.root)), (str(child.pid) + " " + identity[1] + "\n").encode())
            c.stop_launchers(fixture.root, value)
            child.wait(timeout=5)
            self.assertEqual(child.returncode, -signal.SIGKILL)
            c.clear_launcher_lock(fixture.root, value)
            self.assertFalse(lock.exists())
        finally:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait(timeout=5)
    def test_new_boot_clears_torn_known_lock_but_unknown_content_blocks(self):
        fixture = self.fixture()
        value = c.checkpoint(fixture.root, fixture.before, fixture.after, was_running=True)
        value["boot_epoch"] = "0" * 64
        lock = fixture.root / "var/run/xray-direct.lock"
        lock.mkdir(mode=0o700)
        fixture.put(str((lock / "owner").relative_to(fixture.root)), b"synthetic torn owner")
        c.clear_launcher_lock(fixture.root, value)
        self.assertFalse(lock.exists())
        lock.mkdir(mode=0o700)
        fixture.put(str((lock / "unknown").relative_to(fixture.root)), b"preserve")
        with self.assertRaisesRegex(c.ControlError, "LAUNCHER_LOCK_UNPROVEN"):
            c.clear_launcher_lock(fixture.root, value)
    def test_recovery_failure_prevents_active_import_and_autostart(self):
        fixture = self.fixture()
        real_path = Path
        def path(value):
            return fixture.root if value == "/opt" else real_path(value)
        with patch.object(c, "Path", side_effect=path), patch.object(c, "require_target"), patch.object(c, "recover", side_effect=c.ControlError("UNPROVEN")), patch.object(c, "active") as active, patch.object(c.os, "execve") as execute, patch.object(c, "raw_init") as init:
            with self.assertRaises(c.ControlError):
                c.dispatch(["service", "start"])
            active.assert_not_called()
            execute.assert_not_called()
            init.assert_not_called()


if __name__ == "__main__":
    unittest.main()
