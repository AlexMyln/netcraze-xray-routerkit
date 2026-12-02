"""Wire-shaped synthetic native server. Never a real firmware compatibility claim."""
import copy
import datetime
from email.parser import BytesParser
from email.policy import default
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import ipaddress
from pathlib import Path
import ssl
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

from routerkit_installer.native import Native
from routerkit_installer.native_install import NativeInstall
from routerkit_installer.private import Store
from routerkit_installer import native_schema as ns
from routerkit_installer.errors import InstallError
from routerkit_seed import VerifiedSeed

try:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
except ImportError:
    x509 = None


VERSION = {"model": "Synthetic product", "hw_id": "SYNTHETIC-ARM64", "title": "synthetic-v1",
           "release": "synthetic-release", "sandbox": "synthetic", "arch": "arm64", "ndm": {"exact": "synthetic-build-1"}}
IDENTIFICATION = {"serial": "SYNTHETIC-TARGET-ONE", "hwid": "SYNTHETIC-ARM64", "mac": "02:00:00:00:00:62",
                  "servicetag": "SYNTHETIC-SERVICE", "cid": "SYNTHETIC-CUSTOMER"}
TARGET = ns.target(VERSION, IDENTIFICATION)
VOLUME = "-".join(("0" * 8, "0" * 4, "4" + "0" * 3, "8" + "0" * 3, "0" * 10 + "62"))


def inventory():
    return {"FlashStorage": {"bus": "mtd", "removable": False, "ejectable": False,
        "serial": "0000", "size": 117964800, "state": "ACTIVE", "partition": {}},
        "Media0": {"bus": "usb", "usb": {"port": 1, "version": "3.10"}, "removable": True,
        "ejectable": True, "serial": "SYNTHETIC-USB-ONE", "size": 8 * 1024**3,
        "initialize-supported": ["ntfs", "ext4"], "state": "ACTIVE", "partition": {}}}


def components():
    return {"firmware": {"version": TARGET["release"], "sandbox": TARGET["sandbox"]},
        "local": {"sandbox": TARGET["sandbox"]}, "component": {
            name: {"installed": TARGET["release"] if name == "base" else "", "queued": name == "base"}
            for name in ("base", *ns.REQUIRED)}}


@unittest.skipUnless(x509, "desktop pinned cryptography dependency")
class NativeInstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.store = Store(root / "private")
        self.events, self.files = [], {}
        self.media, self.opkg, self.catalog = inventory(), {}, components()
        self.corrupt = self.silent = self.disconnect = False
        self.uptime = 100
        self.put = None
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
        now = datetime.datetime.now(datetime.timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(minutes=1))
            .not_valid_after(now + datetime.timedelta(hours=1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost"),
                x509.IPAddress(ipaddress.IPv4Address("192.168.1.1")), x509.IPAddress(ipaddress.IPv4Address("127.0.0.1"))]), critical=False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True).sign(key, hashes.SHA256()))
        cert_path, key_path = root / "test.crt", root / "test.key"
        cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        key_path.chmod(0o600)
        test = self
        class Handler(BaseHTTPRequestHandler):
            def setup(self):
                self.request.settimeout(3)
                super().setup()
            def log_message(self, *_):
                pass
            def reply(self, value, raw=False):
                body = value if raw else json.dumps(value).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream" if raw else "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            def do_GET(self):
                test.events.append(("GET", self.path))
                values = {"/rci/show/version": VERSION, "/rci/show/identification": IDENTIFICATION, "/rci/show/media": test.media,
                    "/rci/show/rc/opkg": test.opkg, "/rci/show/sc/opkg": test.opkg,
                    "/rci/components/list": test.catalog}
                values["/rci/show/system"] = {"uptime": test.uptime}
                if self.path == "/ci/startup-config":
                    return self.reply(b"synthetic private startup checkpoint", True)
                if self.path.startswith("/ci/"):
                    data = test.files[self.path[4:]]
                    return self.reply(data + b"corrupt" if test.corrupt else data, True)
                self.reply(values[self.path])
            def do_POST(self):
                data = self.rfile.read(int(self.headers["Content-Length"]))
                if self.path == "/fui":
                    mime = BytesParser(policy=default).parsebytes(b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\nMIME-Version: 1.0\r\n\r\n" + data)
                    parts = list(mime.iter_parts())
                    test.assertEqual(parts[0].get_payload(decode=True), b"12345")
                    test.files[test.put["filename"]] = parts[1].get_payload(decode=True)
                    test.events.append(("POST", "/fui"))
                    return self.reply({})
                v = json.loads(data)
                test.events.append(("POST", v))
                if "media" in v and not test.silent:
                    test.assertEqual(v, {"media": {"initialize": {"name": "Media0", "preset": "ext4"}}})
                    test.media["Media0"]["partition"] = {
                        "Partition1": {"id": "Partition1", "uuid": "synthetic-swap", "fstype": "swap", "state": "UNMOUNTED", "used-by": []},
                        "Partition2": {"id": "Partition2", "uuid": VOLUME, "fstype": "ext4", "state": "MOUNTED", "used-by": []}}
                if "put" in v:
                    test.put = v["put"]
                    return self.reply({"put": {"port": {"port": 12345}}})
                if 'mount' in v.get('system', {}) and not test.silent:
                    expected = [{'filesystem': p['uuid'] + ':', 'no': True} for p in test.media['Media0']['partition'].values() if p['state'] == 'MOUNTED']
                    test.assertEqual(v, {'system': {'mount': expected}})
                    for p in test.media['Media0']['partition'].values():
                        if p['uuid'] + ':' in {row['filesystem'] for row in v['system']['mount']}:
                            p['state'] = 'UNMOUNTED'
                if "opkg" in v and not test.silent:
                    test.opkg.update(v["opkg"])
                if "components" in v:
                    if "install" in v["components"]:
                        for item in v["components"]["install"]:
                            test.catalog["component"][item["component"]]["queued"] = True
                    elif "commit" in v["components"]:
                        for item in test.catalog["component"].values():
                            item["installed"] = TARGET["release"]
                        test.uptime = 1
                if test.disconnect and ("media" in v or "mount" in v.get("system", {})):
                    self.connection.close()
                    return
                self.reply({})
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert_path, key_path)
        self.server.socket = context.wrap_socket(self.server.socket, server_side=True, do_handshake_on_connect=False)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.close)
        # Only test address injection. No loopback/test option in the public app.
        self.channel = Native.__new__(Native)
        self.channel.scheme, self.channel.host, self.channel.port = "https", "127.0.0.1", self.server.server_port
        self.channel.context = ssl.create_default_context(cafile=str(cert_path))
        self.channel.cookie, self.channel.authenticated = "test=session", True
        self.seed = VerifiedSeed({"acceptance": []}, b"synthetic seed payload")
        # Test-only acceptance injection. Empty production policy always rejects.
        self.acceptance = patch.object(self.seed, "eligible", return_value=None)
        self.acceptance.start()
        self.addCleanup(self.acceptance.stop)
        self.api = NativeInstall(self.channel, self.store, self.seed)
        self.api.checkpoint(TARGET)
        self.selected = ns.identity(ns.external(self.api.inventory(), "Media0"))

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)

    def format(self):
        return self.api.initialize("a" * 32, TARGET, "Media0", self.selected)

    def test_wire_format_upload_binding_activate_and_verified_save(self):
        self.assertEqual(self.format()["volume"], VOLUME)
        self.api.upload_seed("b" * 32, TARGET, "a" * 32)
        result = self.api.activate("c" * 32, TARGET, "a" * 32, "b" * 32)
        self.assertEqual(result["runtime"], "SEED_TARGET_READINESS_REQUIRED")
        self.assertEqual(self.files[VOLUME + ":/install/routerkit-seed.tar.gz"], self.seed.data)
        self.assertIn(("POST", {"system": {"configuration": {"save": {}}}}), self.events)
        self.assertEqual(self.events[-1], ("GET", "/rci/show/sc/opkg"))

    def mounted_plan(self):
        self.media['Media0']['partition'] = {'Partition1': {'id': 'Partition1', 'uuid': 'AABBCCDDEEFF0011',
            'fstype': 'ntfs', 'state': 'MOUNTED', 'used-by': []}}
        return self.api.storage_plan(TARGET, 'Media0')

    def test_mounted_usb_requires_explicit_unmount_receipt_and_exact_partition_plan(self):
        plan = self.mounted_plan()
        self.assertEqual(self.api.unmount('b' * 32, TARGET, plan)['plan'], ns.unmounted_plan(plan))
        self.assertEqual(self.api.initialize('a' * 32, TARGET, 'Media0', self.selected, storage_plan=plan, unmount_id='b' * 32)['volume'], VOLUME)
        writes = [v for m, v in self.events if m == 'POST']
        self.assertEqual(writes[:2], [{'system': {'mount': [{'filesystem': 'AABBCCDDEEFF0011:', 'no': True}]}},
            {'media': {'initialize': {'name': 'Media0', 'preset': 'ext4'}}}])
        self.assertFalse(any('configuration' in v.get('system', {}) for v in writes))

    def test_mounted_plan_cannot_skip_the_separate_unmount_receipt(self):
        plan = self.mounted_plan()
        self.media['Media0']['partition']['Partition1']['state'] = 'UNMOUNTED'
        with self.assertRaisesRegex(InstallError, 'NATIVE_UNMOUNT_RECEIPT_REQUIRED'):
            self.api.initialize('a' * 32, TARGET, 'Media0', self.selected, storage_plan=plan)
        self.assertFalse(any(m == 'POST' for m, _ in self.events))

    def test_unmount_lost_response_is_queried_by_fresh_adapter_without_replay(self):
        plan = self.mounted_plan()
        self.disconnect = True
        with self.assertRaisesRegex(InstallError, 'NATIVE_CONNECTION_FAILED'):
            self.api.unmount('b' * 32, TARGET, plan)
        fresh = NativeInstall(self.channel, Store(self.store.directory), self.seed)
        self.assertTrue(fresh.unmount_status('b' * 32)['unmounted'])
        with self.assertRaisesRegex(InstallError, 'CONFIRMED_USB_PLAN_CHANGED'):
            fresh.unmount('b' * 32, TARGET, plan)
        self.assertEqual(sum('mount' in v.get('system', {}) for m, v in self.events if m == 'POST'), 1)

    def test_noop_unmount_prohibits_format_and_replay(self):
        plan = self.mounted_plan()
        self.silent = True
        with self.assertRaisesRegex(InstallError, 'OPERATION_OUTCOME_UNKNOWN'):
            self.api.unmount('b' * 32, TARGET, plan)
        self.silent = False
        with self.assertRaisesRegex(InstallError, 'MOUNTED_STORAGE_HANDOFF'):
            self.format()
        with self.assertRaisesRegex(InstallError, 'NATIVE_OUTCOME_QUERY_REQUIRED'):
            self.api.unmount('b' * 32, TARGET, plan)
        self.assertFalse(any('media' in v for m, v in self.events if m == 'POST'))

    def test_changed_partition_uuid_use_busy_duplicate_and_opt_are_rejected_before_unmount(self):
        for kind in ('uuid', 'used', 'busy', 'duplicate', 'opkg', 'port', 'size', 'serial', 'internal'):
            self.opkg = {}
            plan = self.mounted_plan()
            part = self.media['Media0']['partition']['Partition1']
            if kind == 'port': self.media['Media0']['usb']['port'] = 2
            if kind == 'size': self.media['Media0']['size'] += 1024
            if kind == 'serial': self.media['Media0']['serial'] = 'OTHER-USB'
            if kind == 'internal': self.media['Media0']['bus'] = 'mtd'
            if kind == 'uuid': part['uuid'] = '1122334455667788'
            if kind == 'used': part['used-by'] = ['cifs']
            if kind == 'busy': part['state'] = 'UNMOUNTING'
            if kind == 'duplicate': self.media['FlashStorage']['partition'] = {'Partition1': copy.deepcopy(part)}
            if kind == 'opkg': self.opkg = {'disk': {'disk': 'elsewhere:/'}}
            with self.subTest(kind=kind), self.assertRaises(InstallError):
                self.api.unmount('b' * 32, TARGET, plan)
            self.media = inventory()
        self.assertFalse(any(m == 'POST' for m, _ in self.events))

    def test_unmounting_poll_and_partial_result_never_repeat_native_write(self):
        plan = self.mounted_plan()
        self.silent = True
        with self.assertRaisesRegex(InstallError, 'OPERATION_OUTCOME_UNKNOWN'):
            self.api.unmount('b' * 32, TARGET, plan)
        part = self.media['Media0']['partition']['Partition1']
        part['state'] = 'UNMOUNTING'
        with self.assertRaisesRegex(InstallError, 'OPERATION_STILL_RUNNING'):
            self.api.unmount_status('b' * 32)
        part['state'] = 'UNMOUNTED'
        self.assertTrue(self.api.unmount_status('b' * 32)['unmounted'])
        part['state'] = 'MOUNTED'
        with self.assertRaisesRegex(InstallError, 'OPERATION_OUTCOME_UNKNOWN'):
            self.api.unmount_status('b' * 32)
        self.assertEqual(sum(m == 'POST' for m, _ in self.events), 1)

    def test_partial_unmount_is_not_permission_to_repeat_or_initialize(self):
        self.mounted_plan()
        self.media['Media0']['partition']['Partition2'] = {'id': 'Partition2', 'uuid': '1122334455667788',
            'fstype': 'fat', 'state': 'MOUNTED', 'used-by': []}
        plan = self.api.storage_plan(TARGET, 'Media0')
        self.silent = True
        with self.assertRaisesRegex(InstallError, 'OPERATION_OUTCOME_UNKNOWN'):
            self.api.unmount('b' * 32, TARGET, plan)
        self.media['Media0']['partition']['Partition1']['state'] = 'UNMOUNTED'
        with self.assertRaisesRegex(InstallError, 'CONFIRMED_USB_PLAN_CHANGED'):
            self.api.unmount_status('b' * 32)
        with self.assertRaisesRegex(InstallError, 'NATIVE_UNMOUNT_RECEIPT_REQUIRED'):
            self.api.initialize('a' * 32, TARGET, 'Media0', self.selected, storage_plan=plan, unmount_id='b' * 32)
        self.assertEqual(sum(m == 'POST' for m, _ in self.events), 1)

    def test_initialize_acceptance_does_not_grant_new_unmount_operation(self):
        from routerkit_seed import SeedError
        self.mounted_plan()
        def eligible(target, operation):
            if operation == 'storage-unmount':
                raise SeedError('EXACT_FIRMWARE_ACCEPTANCE_REQUIRED')
        self.seed.eligible.side_effect = eligible
        with self.assertRaisesRegex(InstallError, 'EXACT_FIRMWARE_ACCEPTANCE_REQUIRED'):
            self.api.storage_plan(TARGET, 'Media0')
        self.assertFalse(any(m == 'POST' for m, _ in self.events))

    def test_partition_change_after_unmount_prevents_initialization(self):
        plan = self.mounted_plan()
        self.api.unmount('b' * 32, TARGET, plan)
        self.media['Media0']['partition']['Partition1']['uuid'] = 'CHANGED'
        with self.assertRaisesRegex(InstallError, 'CONFIRMED_USB_PLAN_CHANGED'):
            self.api.initialize('a' * 32, TARGET, 'Media0', self.selected, storage_plan=plan, unmount_id='b' * 32)
        self.assertFalse(any('media' in v for m, v in self.events if m == 'POST'))

    def test_scoped_leaf_pin_is_checked_before_any_auth_or_native_request(self):
        self.events.clear()
        self.channel.certificate_sha256 = '0' * 64
        with self.assertRaisesRegex(InstallError, 'TLS_ENROLLMENT_CERTIFICATE_CHANGED'):
            self.channel.read('media')
        self.assertEqual(self.events, [])

    def test_unselected_disabled_opkg_stays_valid_through_activation(self):
        self.opkg = {"disk": {"disk": "", "no": True}}
        self.format()
        self.api.upload_seed("b" * 32, TARGET, "a" * 32)
        self.assertTrue(self.api.activate("c" * 32, TARGET, "a" * 32, "b" * 32)["configured"])

    def test_unconfigured_opkg_does_not_ignore_existing_or_unknown_fields(self):
        for value in ({"disk": {"disk": "", "no": 1}},
                      {"disk": {"disk": "", "no": True}, "initrc": {"path": "/opt/existing"}},
                      {"disk": {"disk": "other:/"}}, {"unknown": True}):
            with self.subTest(value=value):
                self.opkg = value
                with self.assertRaisesRegex(InstallError, "EXISTING_INSTALLATION_HANDOFF"):
                    self.format()
        self.assertFalse(any(isinstance(v, dict) and "media" in v for _, v in self.events))

    def test_disconnect_fresh_process_status_does_not_duplicate_format(self):
        self.disconnect = True
        with self.assertRaisesRegex(InstallError, "NATIVE_CONNECTION_FAILED"):
            self.format()
        fresh = NativeInstall(self.channel, Store(self.store.directory), self.seed)
        self.assertEqual(fresh.format_status("a" * 32)["volume"], VOLUME)
        with self.assertRaisesRegex(InstallError, "NATIVE_OUTCOME_QUERY_REQUIRED"):
            fresh.initialize("a" * 32, TARGET, "Media0", self.selected)
        self.assertEqual(sum(isinstance(v, dict) and "media" in v for _, v in self.events), 1)

    def test_unknown_silent_format_blocks_replay_and_other_jobs(self):
        self.silent = True
        with self.assertRaisesRegex(InstallError, "OPERATION_OUTCOME_UNKNOWN"):
            self.format()
        with self.assertRaisesRegex(InstallError, "NATIVE_PENDING_REVIEW_REQUIRED"):
            self.api.initialize("b" * 32, TARGET, "Media0", self.selected)

    def test_internal_existing_opt_ambiguous_changed_usb_are_rejected(self):
        for mutate in (lambda m: m["Media0"].update(bus="mtd"),
                       lambda m: m["Media0"].update(serial="OTHER-USB"),
                       lambda m: m["FlashStorage"].update(partition={"Partition1": {"id": "Partition1", "uuid": "synthetic-internal", "fstype": "ubifs", "state": "MOUNTED", "used-by": ["opkg"]}})):
            self.media = inventory()
            mutate(self.media)
            with self.assertRaises(InstallError):
                self.format()
        self.assertFalse(any(isinstance(v, dict) and "media" in v for _, v in self.events))

    def test_corrupt_upload_and_noop_activation_never_save(self):
        self.format()
        self.corrupt = True
        with self.assertRaisesRegex(InstallError, "NATIVE_UPLOAD_CORRUPT"):
            self.api.upload_seed("b" * 32, TARGET, "a" * 32)
        self.assertFalse(any(isinstance(v, dict) and "system" in v for _, v in self.events))

    def test_changed_uploaded_archive_before_activation_cannot_execute_or_save(self):
        self.format()
        self.api.upload_seed("b" * 32, TARGET, "a" * 32)
        self.files[VOLUME + ':/install/routerkit-binding.tar.gz'] += b'corrupt'
        with self.assertRaisesRegex(InstallError, 'NATIVE_UPLOAD_CORRUPT'):
            self.api.activate('c' * 32, TARGET, 'a' * 32, 'b' * 32)
        self.assertFalse(any(isinstance(v, dict) and ('opkg' in v or 'system' in v) for _, v in self.events))

    def test_component_exact_catalog_noop_and_minimal_queue(self):
        result = self.api.queue_components("d" * 32, TARGET)
        self.assertTrue(result["commit_required"])
        self.assertEqual(result["plan"]["missing"], list(ns.REQUIRED))
        self.catalog = components()
        for v in self.catalog["component"].values():
            v.update(installed=TARGET["release"], queued=True)
        self.assertEqual(self.api.queue_components("e" * 32, TARGET), {"changed": False, "reboot": False})
        self.catalog["firmware"]["version"] = "synthetic-build-NEW"
        with self.assertRaisesRegex(InstallError, "COMPONENT_FIRMWARE_CHANGE_FORBIDDEN"):
            self.api.queue_components("f" * 32, TARGET)

    def test_component_commit_reconnect_proof_keeps_network_gate_open(self):
        self.api.queue_components("d" * 32, TARGET)
        self.assertEqual(self.api.commit_components("e" * 32, TARGET, "d" * 32)["state"], "reconnect-required")
        observed = self.api.component_status("e" * 32)
        self.assertTrue(observed["reboot_observed"])
        self.assertEqual(observed["network"], "ORDINARY_NETWORK_RECOVERY_PROOF_REQUIRED")

    def test_silent_opkg_no_save_and_unknown_activation_is_not_repeated(self):
        self.format()
        self.api.upload_seed("b" * 32, TARGET, "a" * 32)
        self.silent = True
        with self.assertRaisesRegex(InstallError, "OPKG_READBACK_FAILED"):
            self.api.activate("c" * 32, TARGET, "a" * 32, "b" * 32)
        with self.assertRaisesRegex(InstallError, "OPERATION_OUTCOME_UNKNOWN"):
            self.api.activation_status("c" * 32)
        self.assertFalse(any(isinstance(v, dict) and "system" in v for _, v in self.events))

    def test_healthy_runtime_initrc_handoff_and_reboot_never_claim_network_recovery(self):
        from routerkit_installer.seed_channel import SeedChannel
        from unittest.mock import Mock
        self.format()
        self.api.upload_seed("b" * 32, TARGET, "a" * 32)
        self.api.activate("c" * 32, TARGET, "a" * 32, "b" * 32)
        self.media["Media0"]["partition"]["Partition2"]["used-by"] = ["opkg"]
        channel = SeedChannel.__new__(SeedChannel)
        channel.binding = {"target": TARGET, "volume": VOLUME}
        channel.job = Mock(return_value={"state": "done", "result": {"runtime": "verified", "adopted": True, "autostart": True}})
        self.api.normal_initrc("d" * 32, TARGET, "a" * 32, channel, "e" * 32)
        self.assertEqual(self.opkg["initrc"]["path"], "/opt/etc/initrc")
        self.assertEqual(self.api.reboot("f" * 32, TARGET, "d" * 32)["state"], "ORDINARY_NETWORK_RECOVERY_PROOF_REQUIRED")
        with self.assertRaisesRegex(InstallError, "NATIVE_OUTCOME_QUERY_REQUIRED"):
            self.api.reboot("f" * 32, TARGET, "d" * 32)

    def test_public_seed_has_no_acceptance_and_http_cannot_deliver(self):
        self.acceptance.stop()
        with self.assertRaisesRegex(InstallError, "EXACT_FIRMWARE_ACCEPTANCE_REQUIRED"):
            self.format()
        self.channel.scheme = "http"
        with self.assertRaisesRegex(InstallError, "SEED_NATIVE_HTTPS_REQUIRED"):
            self.format()

    def test_idle_tcp_peer_cannot_block_tls_accept_or_other_operations(self):
        idle = socket.create_connection(("127.0.0.1", self.server.server_port), timeout=3)
        self.addCleanup(idle.close)
        self.assertEqual(self.format()["volume"], VOLUME)


if __name__ == "__main__":
    unittest.main()
