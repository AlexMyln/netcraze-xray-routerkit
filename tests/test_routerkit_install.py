import contextlib
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tests.test_routerkit_autostart import build_synthetic_runtime

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import routerkit_install as installer
import routerkit_routing as routing
import routerkit as cli


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root, self.proc = build_synthetic_runtime(self.base)
        self.paths = installer.AutostartPaths(self.root)
        self.source = self.base / "generated"
        self.source.mkdir(mode=0o700)
        self.write(self.paths.conf_dir / "04_outbounds.json", {"outbounds": [{"tag": "direct", "protocol": "freedom"}]})
        self.write(self.paths.conf_dir / "05_routing.json", {"routing": {"rules": []}})
        self.write(self.paths.conf_dir / "00_log.json", {"log": {"loglevel": "warning"}})
        self.write(self.paths.conf_dir / "99_custom.json", {"dns": {"servers": ["203.0.113.53"]}})
        for name in installer.FILES:
            self.write(self.source / name, json.loads((self.paths.conf_dir / name).read_text()))
        self.write(self.source / "04_outbounds.json", {"outbounds": [{"tag": "direct", "protocol": "freedom"}, {"tag": "block", "protocol": "blackhole"}]})
        self.original = installer.directory_snapshot(self.paths.conf_dir)
        self.init = {p: installer.read_regular(p) for p in (self.paths.s23, self.paths.s24)}
        self.checks = []
        self.events = []
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.test_xray = self.stack.enter_context(mock.patch.object(installer, "xray_test", side_effect=self.validate))
        self.run_init = self.stack.enter_context(mock.patch.object(installer, "_run_init", side_effect=self.init_command))
        self.verify = self.stack.enter_context(mock.patch.object(installer, "verify_runtime", return_value=SimpleNamespace(ok=True, identity=SimpleNamespace(pid=4321, same_epoch=lambda other: False))))
        self.output = io.StringIO()
        self.stack.enter_context(contextlib.redirect_stdout(self.output))

    def write(self, path, value):
        path.write_text(json.dumps(value))
        path.chmod(0o600)

    def validate(self, paths, directory):
        self.checks.append(directory)
        for name in installer.FILES:
            json.loads((directory / name).read_text())
        if directory != paths.conf_dir:
            self.assertEqual(installer.directory_snapshot(paths.conf_dir), self.original)
            self.assertEqual((directory / "99_custom.json").read_bytes(), self.original["99_custom.json"][0])
            self.events.append("stage-test")
        else:
            self.events.append("active-test")

    def init_command(self, paths, action, **kwargs):
        self.events.append(action)
        self.assertFalse(kwargs["emit_output"])
        if action in ("start", "restart"):
            self.assertTrue((paths.conf_dir / "04_outbounds.json").exists())

    def install(self):
        return installer.install(ROOT, self.root, self.source, proc_root=self.proc)

    def assert_restored(self):
        self.assertEqual(installer.directory_snapshot(self.paths.conf_dir), self.original)
        for path, before in self.init.items():
            self.assertEqual(installer.read_regular(path), before)

    def test_rejected_router_gate_starts_no_lock_checkpoint_or_install(self):
        with mock.patch.object(installer, "require_router", side_effect=installer.SubscriptionError("synthetic unsupported target")), \
                mock.patch.object(installer, "locked") as lock, \
                mock.patch.object(installer, "install") as apply, \
                mock.patch.object(installer.tempfile, "mkdtemp") as checkpoint, \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(installer.main([str(self.source)]), 1)
        lock.assert_not_called()
        checkpoint.assert_not_called()
        apply.assert_not_called()

    def test_staged_test_precedes_any_publication_and_keeps_extra_fragments(self):
        # Older installations may already have a public backups parent; each
        # individual checkpoint, not that unrelated parent, must be private.
        (self.root / "backups").mkdir(mode=0o755)
        checkpoint = self.install()
        self.assertEqual(self.events, ["stage-test", "active-test", "restart"])
        self.assertEqual(installer.directory_snapshot(checkpoint / "configs"), self.original)
        self.assertEqual(checkpoint.stat().st_mode & 0o777, 0o700)
        self.assertEqual(installer.directory_snapshot(self.paths.conf_dir)["99_custom.json"], self.original["99_custom.json"])
        for name in installer.FILES:
            self.assertEqual((self.paths.conf_dir / name).stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.paths.s23.stat().st_mode & 0o777, 0o644)
        self.assertEqual(self.paths.s24.stat().st_mode & 0o777, 0o644)

    def test_unsafe_shared_backup_parent_is_rejected(self):
        directory = self.root / "backups"
        directory.mkdir()
        directory.chmod(0o777)
        with self.assertRaisesRegex(installer.InstallError, "unsafe ownership or write"):
            self.install()
        self.assert_restored()
        self.run_init.assert_not_called()

    def test_backup_script_creates_private_new_checkpoint_and_archive(self):
        script = self.base / "backup.sh"
        script.write_text((ROOT / "scripts/backup.sh").read_text().replace("/opt", str(self.root)))
        parent = self.root / "backups"
        parent.mkdir(mode=0o755)
        old = parent / "old-checkpoint"
        old.mkdir(mode=0o755)
        old_mode = old.stat().st_mode
        result = subprocess.run(["sh", str(script)], capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0)
        new = [p for p in parent.iterdir() if p != old]
        self.assertEqual(len(new), 2)
        for path in new:
            self.assertEqual(path.stat().st_mode & 0o777, 0o700 if path.is_dir() else 0o600)
        self.assertEqual(old.stat().st_mode, old_mode)

    def test_invalid_future_configuration_never_changes_working_files_or_runtime(self):
        def reject(paths, directory):
            self.assertEqual(installer.directory_snapshot(paths.conf_dir), self.original)
            raise installer.InstallError("synthetic rejection")
        self.test_xray.side_effect = reject
        with self.assertRaises(installer.InstallError):
            self.install()
        self.assert_restored()
        self.run_init.assert_not_called()

    def test_additional_user_fragment_participates_in_candidate_validation(self):
        def reject_custom(paths, directory):
            self.assertIn("99_custom.json", {p.name for p in directory.iterdir()})
            raise installer.InstallError("synthetic custom-fragment rejection")
        self.test_xray.side_effect = reject_custom
        with self.assertRaises(installer.InstallError):
            self.install()
        self.assert_restored()

    def test_persistent_routing_is_only_applied_in_staging(self):
        state = routing.state_path(self.root)
        state.parent.mkdir(mode=0o700)
        routing.write_overrides(state, routing.RoutingOverrides(direct_domains=("example.org",)))
        prior = self.test_xray.side_effect
        def validate(paths, directory):
            prior(paths, directory)
            route = json.loads((directory / "05_routing.json").read_text())
            self.assertEqual(route["routing"]["rules"][0]["domain"], ["domain:example.org"])
        self.test_xray.side_effect = validate
        self.install()
        self.assertEqual(json.loads(self.original["05_routing.json"][0])["routing"]["rules"], [])
        self.assertEqual(routing.load_overrides(state), routing.RoutingOverrides(direct_domains=("example.org",)))

    def test_failures_during_directory_and_init_publication_restore_all_old_files(self):
        real_replace = os.replace
        for target in (self.paths.conf_dir, self.paths.s23):
            with self.subTest(target=target.name):
                failed = []
                def replace(src, dst, **kwargs):
                    if Path(dst) == target and not failed:
                        failed.append(True)
                        raise OSError("synthetic publication error")
                    return real_replace(src, dst, **kwargs)
                with mock.patch.object(installer.os, "replace", side_effect=replace):
                    with self.assertRaisesRegex(installer.InstallError, "restored"):
                        self.install()
                self.assert_restored()
        self.run_init.assert_not_called()

    def test_s24_mode_failure_restores_config_and_init_modes(self):
        with mock.patch.object(installer, "_safe_chmod", side_effect=OSError("synthetic chmod error")):
            with self.assertRaisesRegex(installer.InstallError, "restored"):
                self.install()
        self.assert_restored()
        self.run_init.assert_not_called()

    def test_active_validation_failure_restores_state_without_restart(self):
        self.test_xray.side_effect = [None, installer.InstallError("synthetic active rejection")]
        with self.assertRaisesRegex(installer.InstallError, "restored"):
            self.install()
        self.assert_restored()
        self.run_init.assert_not_called()

    def test_runtime_failure_stops_candidate_and_recovers_previous_runtime(self):
        self.run_init.side_effect = [installer.AutostartError("synthetic restart failure"), None, None]
        with self.assertRaisesRegex(installer.InstallError, "restored"):
            self.install()
        self.assert_restored()
        self.assertEqual([c.args[1] for c in self.run_init.call_args_list], ["restart", "stop", "start"])
        self.assertEqual(self.test_xray.call_args_list[-1].args[1], self.paths.conf_dir)

    def test_restart_noop_cannot_accept_new_config_with_the_old_process(self):
        identity = SimpleNamespace(pid=4321, same_epoch=lambda other: True)
        self.verify.return_value = SimpleNamespace(ok=True, identity=identity)
        with mock.patch.object(installer, "_read_process_identity", side_effect=installer.AutostartError("stopped")):
            with self.assertRaisesRegex(installer.InstallError, "restored"):
                self.install()
        self.assert_restored()
        self.assertEqual([c.args[1] for c in self.run_init.call_args_list], ["restart", "stop", "start"])

    def test_failed_recovery_returns_distinct_unproven_status_and_keeps_checkpoint(self):
        self.run_init.side_effect = installer.AutostartError("synthetic failure")
        with self.assertRaisesRegex(installer.InstallError, "UNPROVEN") as caught:
            self.install()
        self.assertEqual(caught.exception.exit_code, 3)
        self.assert_restored()
        self.assertTrue(any((self.root / "backups").iterdir()))

    def test_successful_stop_noop_does_not_claim_rollback(self):
        identity = SimpleNamespace(pid=4321, same_epoch=lambda other: True)
        self.verify.side_effect = [SimpleNamespace(ok=True, identity=identity),
                                   SimpleNamespace(ok=False, identity=identity),
                                   SimpleNamespace(ok=False, identity=identity)]
        with mock.patch.object(installer, "_read_process_identity", return_value=identity):
            with self.assertRaisesRegex(installer.InstallError, "UNPROVEN") as caught:
                self.install()
        self.assertEqual(caught.exception.exit_code, 3)
        self.assert_restored()

    def test_catchable_signal_after_publication_restores_previous_state(self):
        real_replace = os.replace
        def replace(src, dst, **kwargs):
            result = real_replace(src, dst, **kwargs)
            if Path(dst) == self.paths.conf_dir and Path(src).name == "candidate":
                os.kill(os.getpid(), signal.SIGTERM)
            return result
        with mock.patch.object(installer.os, "replace", side_effect=replace):
            with self.assertRaisesRegex(installer.InstallError, "restored") as caught:
                self.install()
        self.assertEqual(caught.exception.exit_code, 143)
        self.assert_restored()
        self.run_init.assert_not_called()

    def test_first_start_failure_without_pid_receipt_cannot_claim_cleanup(self):
        shutil.rmtree(self.paths.conf_dir)
        self.paths.pid_file.unlink()
        self.paths.s23.unlink()
        self.paths.s24.unlink()
        self.test_xray.side_effect = None
        self.verify.return_value = SimpleNamespace(ok=False, identity=None)
        # Start may have spawned a process before losing its PID receipt. A
        # successful stop is insufficient without independent ownership proof.
        self.run_init.side_effect = [installer.AutostartError("synthetic lost receipt"), None]
        with self.assertRaisesRegex(installer.InstallError, "UNPROVEN") as caught:
            self.install()
        self.assertEqual(caught.exception.exit_code, 3)
        self.assertFalse(self.paths.conf_dir.exists())
        self.assertFalse(self.paths.s23.exists())
        self.assertEqual([c.args[1] for c in self.run_init.call_args_list], ["start", "stop"])

    def test_init_drift_during_staging_is_preserved_before_publication(self):
        def validate(paths, directory):
            self.paths.s24.write_text("#!/bin/sh\n# synthetic independent edit\n")
        self.test_xray.side_effect = validate
        with self.assertRaisesRegex(installer.InstallError, "stopped before publication"):
            self.install()
        self.assertEqual(installer.directory_snapshot(self.paths.conf_dir), self.original)
        self.assertIn("independent edit", self.paths.s24.read_text())
        self.run_init.assert_not_called()

    def test_first_install_starts_before_healthcheck_and_autostart(self):
        shutil.rmtree(self.paths.conf_dir)
        self.original = None
        self.paths.pid_file.unlink()
        self.paths.s23.unlink()
        self.paths.s24.unlink()
        # First install has no extra fragment to preserve.
        self.test_xray.side_effect = lambda *_args: self.events.append("test")
        def run(command, **kwargs):
            if command[1].endswith("install-xray-direct.sh"):
                self.install()
            elif command[1].endswith("healthcheck.sh"):
                self.events.append("healthcheck")
                self.assertIn("start", self.events)
                self.assertEqual(self.paths.s23.stat().st_mode & 0o777, 0o644)
            else:
                self.events.append("autostart")
                self.assertIn("healthcheck", self.events)
            return subprocess.CompletedProcess(command, 0)
        steps = cli.build_router_apply_steps(str(self.source), ROOT, include_preflight=False, include_backup=False)
        steps.append(cli.CommandStep("autostart apply", ["python3", "enable-after-health"]))
        with mock.patch.object(cli.subprocess, "run", side_effect=run):
            self.assertEqual(cli.run_steps(steps), 0)
        self.assertEqual(self.events, ["test", "test", "start", "healthcheck", "autostart"])

    def test_unsafe_candidate_or_active_symlinks_are_rejected_before_writes(self):
        target = self.source / "04_outbounds.json"
        target.unlink()
        target.symlink_to(self.paths.conf_dir / "04_outbounds.json")
        with self.assertRaises(installer.InstallError):
            self.install()
        self.assert_restored()
        self.run_init.assert_not_called()

    def test_xray_test_never_discloses_helper_stdout_stderr(self):
        # Invoke the original function captured before patching through its module source.
        import importlib.util
        spec = importlib.util.spec_from_file_location("install_suppression_test", ROOT / "scripts/routerkit_install.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.paths.xray.write_text("#!/bin/sh\nprintf 'synthetic-private-output'\nprintf 'synthetic-private-error' >&2\nexit 1\n")
        with self.assertRaisesRegex(module.InstallError, "rejected"):
            module.xray_test(self.paths, self.source)
        self.assertNotIn("synthetic-private", self.output.getvalue())
