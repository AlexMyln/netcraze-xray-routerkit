import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from .synthetic import Server, Transport, USER, SECRET, CLIENT_REF
from routerkit_installer.core import Installer, STAGES
from routerkit_installer.private import Store
from routerkit_installer.source import Source
from routerkit_installer.errors import InstallError
from tests.json_sources import outbound


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="routerkit-desktop-test-")
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.server = Server(self.base / "router")
        self.addCleanup(self.server.close)
        self.transport = Transport(self.server)
        self.transport.login(USER, SECRET)
        self.store = Store(self.base / "desktop")
        self.engine = Installer(self.transport, self.store)
        self.source = Source()
        value = self.source.inspect("json", json.dumps([outbound(tag="First", shape="vnext"), outbound(tag="Second", shape="flat", host="second.example")]))
        self.selection = self.source.selected(value["candidate_id"], [1, 2])
        self.params = {"devices": [{"device": CLIENT_REF, "slot": 1, "confirm": True, "normal_path": "current"}],
                       "panel_password": "fixture-" + "panel-access"}

    def confirm(self):
        value = self.engine.discover()
        self.engine.confirm(value, "usb-selected", erase=True, components_reboot=True)

    def test_vertical_slice_executes_common_target_worker_and_native_verifier(self):
        self.confirm()
        result = self.engine.apply(self.selection, **self.params)
        self.assertEqual(result["result"], "SYNTHETIC_COMPLETE")
        self.assertEqual(self.server.router.state["calls"], list(STAGES))
        disks = self.transport.snapshot()["disks"]
        self.assertEqual(disks[1]["filesystem"], "ntfs")
        self.assertEqual(self.server.router.state["native"]["other"], "Policy15")
        generated = self.base / "router/target-generated"
        value = json.loads((generated / "03_inbounds.json").read_text())
        self.assertEqual([v["listen"] for v in value["inbounds"]], ["127.0.0.1"] * 2)
        self.assertEqual(self.engine.safe_report(), result)
        public = json.dumps(result)
        for secret in (SECRET, self.params["panel_password"], "TEST-USB", "router_id", "node.example", self.selection["payload_sha256"]):
            self.assertNotIn(secret, public)
        receipt = (self.base / "desktop/receipt.json").read_text()
        self.assertNotIn(self.params["panel_password"], receipt)
        self.assertNotIn("node.example", receipt)

    def test_target_and_firmware_and_isa_reject_before_any_write(self):
        for key, value in (("model", "NC-0000"), ("build", "unknown"), ("channel", "main"), ("arch", "mips")):
            original = copy.deepcopy(self.server.router.state)
            self.server.router.state["snapshot"]["target"][key] = value
            with self.assertRaises(InstallError):
                self.engine.discover()
            self.assertEqual(self.server.router.state["calls"], [])
            self.server.router.state = original

    def test_internal_ambiguous_and_existing_storage_never_formats(self):
        value = self.engine.discover()
        with self.assertRaises(InstallError):
            self.engine.confirm(value, "missing", erase=True, components_reboot=True)
        self.server.router.state["snapshot"]["disks"][0]["internal"] = True
        with self.assertRaises(InstallError):
            self.engine.confirm(self.transport.snapshot(), "usb-selected", erase=True, components_reboot=True)
        self.server.router.state["snapshot"]["runtime"] = "entware"
        with self.assertRaisesRegex(InstallError, "EXISTING_INSTALLATION_HANDOFF"):
            self.engine.discover()

    def test_confirmation_is_explicit_and_bound_to_fresh_inventory(self):
        value = self.engine.discover()
        with self.assertRaisesRegex(InstallError, "STORAGE_CONFIRMATION_REQUIRED"):
            self.engine.confirm(value, "usb-selected", erase=False, components_reboot=True)
        self.server.router.state["snapshot"]["disks"][0]["serial"] = "SWAPPED"
        with self.assertRaisesRegex(InstallError, "TARGET_CHANGED"):
            self.engine.confirm(value, "usb-selected", erase=True, components_reboot=True)

    def test_noop_component_write_cannot_advance_or_save(self):
        self.confirm()
        self.server.router.noop = "components"
        with self.assertRaisesRegex(InstallError, "COMPONENT_READBACK_MISMATCH"):
            self.engine.apply(self.selection, **self.params)
        self.assertEqual(self.engine.receipt()["completed"], ["checkpoint"])
        self.assertNotIn("format", self.server.router.state["calls"])

    def test_disconnect_after_format_fresh_process_resumes_without_second_format(self):
        self.confirm()
        self.server.router.disconnect_after = "format"
        with self.assertRaisesRegex(InstallError, "CONNECTION_LOST"):
            self.engine.apply(self.selection, **self.params)
        self.server.router.disconnect_after = None
        # New interpreter reads the same private receipt; no in-memory cursor.
        script = """import json,sys
from pathlib import Path
from tests.installer.synthetic import Transport,USER,SECRET
from routerkit_installer.private import Store
from routerkit_installer.core import Installer
class Endpoint: pass
s=Endpoint();s.port=int(sys.argv[1])
t=Transport(s);t.login(USER,SECRET)
# Test transport eligibility is a local exact tuple policy, independent of server object.
from tests.installer.synthetic import EXACT_TARGET
t.eligible=lambda v: None if v['target']==EXACT_TARGET else (_ for _ in ()).throw(Exception())
engine=Installer(t,Store(Path(sys.argv[2])))
request=json.loads(sys.stdin.buffer.read())
print(json.dumps(engine.apply(request['selection'],**request['params'])))
"""
        # Transport synthetic verifier uses only socket/readback, no test-server state.
        env = dict(__import__("os").environ, PYTHONPATH=str(Path(__file__).resolve().parents[2] / "desktop") + __import__("os").pathsep + str(Path(__file__).resolve().parents[2]))
        result = subprocess.run([sys.executable, "-c", script, str(self.server.port), str(self.base / "desktop")],
            input=json.dumps({"selection": self.selection, "params": self.params}).encode(), capture_output=True, timeout=40, env=env)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertEqual(json.loads(result.stdout)["result"], "SYNTHETIC_COMPLETE")
        self.assertEqual(self.server.router.state["calls"].count("format"), 1)

    def test_unknown_operation_outcome_is_never_replayed(self):
        self.confirm()
        r = self.engine.receipt()
        r["pending"] = {"stage": "checkpoint", "id": "a" * 32, "request_digest": "b" * 64}
        self.store.write(r)
        with self.assertRaisesRegex(InstallError, "OPERATION_OUTCOME_UNKNOWN"):
            self.engine.apply(self.selection, **self.params)
        self.assertEqual(self.server.router.state["calls"], [])

    def test_cancel_is_safe_boundary_and_resume_is_idempotent(self):
        self.confirm()
        def progress(stage):
            if stage == "format":
                self.engine.cancel.set()
        with self.assertRaisesRegex(InstallError, "CANCELLED"):
            self.engine.apply(self.selection, progress=progress, **self.params)
        self.engine.cancel.clear()
        self.engine.apply(self.selection, **self.params)
        self.assertEqual(self.server.router.state["calls"].count("format"), 1)

    def test_mount_swap_and_network_failure_preserve_last_stage(self):
        self.confirm()
        self.server.router.state["snapshot"]["network"]["wan"] = False
        with self.assertRaisesRegex(InstallError, "ORDINARY_NETWORK_UNHEALTHY"):
            self.engine.apply(self.selection, **self.params)
        self.assertEqual(self.server.router.state["calls"], [])
        self.server.router.state["snapshot"]["network"]["wan"] = True
        self.server.router.state["snapshot"]["opt"] = {"disk": "usb-other", "filesystem": "ext4", "mount": "/opt"}
        with self.assertRaisesRegex(InstallError, "OPT_STORAGE_CHANGED"):
            self.engine.apply(self.selection, **self.params)

    def test_corrupt_upload_stops_before_activation(self):
        self.confirm()
        self.server.router.bundle += b"corruption"
        with self.assertRaisesRegex(InstallError, "TARGET_OPERATION_REVIEW_REQUIRED"):
            self.engine.apply(self.selection, **self.params)
        self.assertNotIn("activate", self.server.router.state["calls"])

    def test_resume_cannot_change_confirmed_device_or_source_scope(self):
        self.confirm()
        self.engine.cancel.set()
        with self.assertRaisesRegex(InstallError, "CANCELLED"):
            self.engine.apply(self.selection, **self.params)
        self.engine.cancel.clear()
        with self.assertRaisesRegex(InstallError, "CONFIRMED_DEVICE_SCOPE_CHANGED"):
            self.engine.apply(self.selection, devices=[], panel_password=self.params["panel_password"])
        changed = copy.deepcopy(self.selection)
        changed["choices"] = [2, 1]
        with self.assertRaisesRegex(InstallError, "CONFIRMED_SOURCE_SCOPE_CHANGED"):
            self.engine.apply(changed, **self.params)
        self.assertEqual(self.server.router.state["calls"], [])

    def test_two_process_lock_and_receipt_permissions(self):
        self.confirm()
        if sys.platform != "win32":
            self.assertEqual((self.base / "desktop/receipt.json").stat().st_mode & 0o777, 0o600)
        with self.store.locked():
            with self.assertRaisesRegex(InstallError, "INSTALLER_BUSY"):
                with Store(self.base / "desktop").locked():
                    pass


class SourceTests(unittest.TestCase):
    def test_source_selection_exact_candidate_and_json_shapes(self):
        source = Source()
        value = source.inspect("json", json.dumps([outbound(tag="A"), outbound(tag="B", shape="flat", host="b.example")]))
        selection = source.selected(value["candidate_id"], [2, 1])
        self.assertEqual(selection["profiles"]["profiles"][0]["outbound"]["tag"], "B")
        with self.assertRaises(InstallError):
            source.selected(value["candidate_id"], [1, 1])
        with self.assertRaisesRegex(InstallError, "STATIC_SOURCE_CANNOT_REFRESH"):
            source.selected(value["candidate_id"], [1], recurring=True)
        source.inspect("json", json.dumps(outbound()))
        with self.assertRaisesRegex(InstallError, "SOURCE_CANDIDATE_CHANGED"):
            source.selected(value["candidate_id"], [1])

    def test_source_dependency_and_insecure_url_rejection(self):
        for value in ("http://node.example/sub", "vless:removed", '{"outbounds":[],"dns":{}}'):
            with self.assertRaises(InstallError):
                Source().inspect("https" if value.startswith("http") else "json", value)


if __name__ == "__main__":
    unittest.main()
