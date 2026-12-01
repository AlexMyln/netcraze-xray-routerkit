"""Target delegation and fail-closed gates, not hardware proof."""
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "desktop"))
from routerkit_first_install import compile_selection, TargetWorker
from routerkit_installer.source import Source
from routerkit_profile_source import ProfileSourceError
from tests.json_sources import outbound


def selection():
    source = Source()
    result = source.inspect("json", json.dumps([outbound(), outbound(tag="Second", shape="flat", host="second.example")]))
    return source.selected(result["candidate_id"], [2, 1])


class CompileTests(unittest.TestCase):
    def test_common_compilation_retains_both_shapes_and_exact_slots(self):
        documents = compile_selection(selection())
        self.assertEqual([p["port"] for p in documents["03_inbounds.json"]["inbounds"]], [1082, 1083])
        values = documents["04_outbounds.json"]["outbounds"]
        self.assertIn("address", values[0]["settings"])
        self.assertIn("vnext", values[1]["settings"])

    def test_tampered_selection_and_source_fail_without_target_effects(self):
        selected = selection()
        for key, value in (("choices", [1, 1]), ("payload_sha256", "a" * 64), ("recurring", True), ("profiles", {})):
            changed = copy.deepcopy(selected)
            changed[key] = value
            with self.assertRaises(ProfileSourceError):
                compile_selection(changed)


@unittest.skipIf(os.name == "nt", "Entware owning runtime modules use POSIX primitives")
class TargetTests(unittest.TestCase):
    def test_workstation_cannot_execute_or_unpack_target_bundle(self):
        import routerkit_control as c
        worker = TargetWorker()
        with patch.object(c, "mkdir") as mkdir, patch("routerkit_package.unpack") as unpack:
            with self.assertRaises(c.ControlError):
                worker.execute("a" * 32, "runtime", {}, storage={})
            with self.assertRaises(c.ControlError):
                worker.accept_bundle(storage={}, trust_file=Path("unused"), metadata=Path("unused"),
                    signature=Path("unused"), archive=Path("unused"), expected_source="a" * 40)
            mkdir.assert_not_called()
            unpack.assert_not_called()

    def run_runtime(self, failed=False):
        import routerkit_control as c
        events = []
        with tempfile.TemporaryDirectory(prefix="routerkit-first-worker-") as temporary:
            worker = TargetWorker()
            worker.root = Path(temporary)
            worker.root.chmod(0o700)
            with patch("routerkit_update.Runtime.guard", side_effect=lambda *a: events.append("guard")), \
                 patch("routerkit_bootstrap_apply.apply_bootstrap_transaction", side_effect=lambda *a, **k: events.append("bootstrap")), \
                 patch("routerkit_install.install", side_effect=lambda *a: events.append("install")), \
                 patch("routerkit_healthcheck.healthcheck", side_effect=lambda *a: events.append("health") or int(failed)), \
                 patch("routerkit_autostart.enable_autostart", side_effect=lambda *a, **k: events.append("autostart") or SimpleNamespace(runtime_verified=True)), \
                 patch("routerkit_update.adopt", side_effect=lambda *a, **k: events.append("adopt")), \
                 patch("routerkit_subscription.enable") as cron, patch.object(c, "run") as run:
                if failed:
                    with self.assertRaisesRegex(c.ControlError, "FIRST_INSTALL_HEALTH_FAILED"):
                        worker.runtime({"selection": selection()}, storage={}, repo=ROOT)
                else:
                    result = worker.runtime({"selection": selection()}, storage={"device": "synthetic"}, repo=ROOT)
                    self.assertTrue(result["adopted"])
                self.assertEqual([Path(args.args[0][1]).name for args in run.call_args_list], ["preflight.sh", "backup.sh"])
                cron.assert_not_called()
        return events

    def test_health_failure_never_enables_autostart_or_adopts(self):
        self.assertEqual(self.run_runtime(True), ["guard", "bootstrap", "guard", "install", "health"])

    def test_target_runtime_order_and_static_source_does_not_enroll_cron(self):
        self.assertEqual(self.run_runtime(), ["guard", "bootstrap", "guard", "install", "health", "autostart", "adopt"])

    def test_bundle_uses_signed_owner_and_exact_source_pin(self):
        import routerkit_control as c
        import routerkit_package as package
        from tests.test_routerkit_update import PackageTests
        PackageTests.setUpClass()
        fixture = PackageTests("test_authenticated_package_and_reproducible_build")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        worker = TargetWorker()
        worker.root = fixture.base / "target"
        worker.root.mkdir(mode=0o700)
        values = {"storage": {"device": "synthetic"}, "trust_file": fixture.base / "trust", "metadata": fixture.base / "build/release.json",
                  "signature": fixture.base / "signature", "archive": fixture.base / "build/routerkit.tar", "expected_source": "a" * 40}
        original = package.obtain
        def obtain(*a, **kw):
            kw["openssl"] = fixture.openssl
            return original(*a, **kw)
        with patch("routerkit_update.Runtime.guard"), patch.object(package, "obtain", side_effect=obtain):
            with self.assertRaisesRegex(c.ControlError, "INSTALL_SOURCE_PIN_MISMATCH"):
                worker.accept_bundle(**dict(values, expected_source="b" * 40))
            result = worker.accept_bundle(**values)
            c.verify_tree(worker.root / "lib/routerkit/first-install/runtime", result["files"])
            with self.assertRaisesRegex(c.ControlError, "FIRST_INSTALL_BUNDLE_REVIEW_REQUIRED"):
                worker.accept_bundle(**values)


if __name__ == "__main__":
    unittest.main()
