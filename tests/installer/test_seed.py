"""Ephemeral authorities only; no target code or permanent key in artifacts."""
import copy
import io
import json
from pathlib import Path
import tarfile
import unittest

import routerkit_seed as s

ROOT = Path(__file__).resolve().parents[2]
try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:
    Ed25519PrivateKey = None


class LockTests(unittest.TestCase):
    def setUp(self):
        self.lock = s.load((ROOT / "manifests/entware-seed.json").read_bytes())

    def test_real_dated_closure_is_exact_and_pinned(self):
        s.lock_validate(self.lock)
        self.assertEqual(len(self.lock["packages"]), 51)
        self.assertNotIn("dropbear", [p["name"] for p in self.lock["packages"]])

    def test_native_syntax_allowlist_cannot_supply_desktop_firmware_acceptance(self):
        import routerkit_netcraze_live as native
        self.assertIn('nc3812-netcrazeos-5.1.8', native.SUPPORTED_CONTRACTS)
        exact = dict(model='NC-3812', title='5.1.8', release='5.01.C.8.0-2',
                     firmware_release='5.1.8', sandbox='stable', arch='aarch64')
        seed = s.VerifiedSeed({'schema': 'routerkit.seed.v2', 'acceptance': []}, b'')
        for operation in ('snapshot', 'components', 'initialize-ext4', 'seed-upload', 'opkg-activate', 'runtime-reboot'):
            with self.subTest(operation=operation), self.assertRaisesRegex(s.SeedError, 'EXACT_FIRMWARE_ACCEPTANCE_REQUIRED'):
                seed.eligible(exact, operation)
        # In-memory gate test only; no signed bundle or hardware row is created.
        seed.metadata['acceptance'] = [{'target': exact, 'operation': 'snapshot', 'evidence': 'hardware'}]
        for field, value in (('model', 'NC-3811'), ('title', '5.1.80'), ('release', '5.01.C.8.0-3'),
                             ('sandbox', 'preview'), ('arch', 'arm64')):
            with self.subTest(field=field), self.assertRaisesRegex(s.SeedError, 'EXACT_FIRMWARE_ACCEPTANCE_REQUIRED'):
                seed.eligible({**exact, field: value}, 'snapshot')
        self.assertEqual(self.lock["providers"], {"ca-certs": "ca-bundle"})

    def test_missing_dependency_provider_wrong_arch_versioned_url_hash(self):
        for change in (lambda v: v["packages"].pop(),
                       lambda v: v["providers"].update({"ca-certs": "libc"}),
                       lambda v: v["packages"][0].update(architecture="mips"),
                       lambda v: v["packages"][0].update(url="http://bin.entware.net/a.ipk"),
                       lambda v: v["packages"][0].update(sha256="bad"),
                       lambda v: v["packages"][0]["depends"].append("libc | other")):
            with self.subTest(change=change):
                value = copy.deepcopy(self.lock)
                change(value)
                with self.assertRaises(s.SeedError):
                    s.lock_validate(value)

    def test_archives_reject_traversal_link_parent_duplicate_devices_and_modes(self):
        for name, kind, link, mode in (("../escape", "file", "", 0o600),
                                       ("/absolute", "file", "", 0o600),
                                       ("x", "link", "../escape", 0o777),
                                       ("x", "file", "", 0o4755),
                                       ("x", "device", "", 0o600)):
            data = io.BytesIO()
            with tarfile.open(fileobj=data, mode="w:gz") as tar:
                m = tarfile.TarInfo(name)
                m.mode = mode
                if kind == "link":
                    m.type, m.linkname = tarfile.SYMTYPE, link
                if kind == "device":
                    m.type = tarfile.CHRTYPE
                tar.addfile(m)
            with self.assertRaises(s.SeedError):
                s.members(data.getvalue())
        files = {"x": ("link", b"", "safe", 0o777), "x/file": ("file", b"bad", None, 0o600)}
        with self.assertRaises(s.SeedError):
            s.members(s.archive(files))

    def test_service_support_is_pinned_source_only_with_bounded_identity(self):
        support = self.lock['service_support']
        self.assertEqual(s.artifact_records(self.lock)[-1], support['package'])
        self.assertNotIn(support['package'], self.lock['packages'])
        for version in (None, 7, '', 'v' * 81, '../1', '1/../../escape', '1\\escape'):
            value = copy.deepcopy(self.lock)
            value['service_support']['package']['version'] = version
            with self.subTest(version=version), self.assertRaises(s.SeedError):
                s.lock_validate(value)
        for change in (lambda v: v.pop('service_support'),
                       lambda v: v['service_support']['files'].update({'etc/init.d/rc.unslung': {}}),
                       lambda v: v['service_support']['package'].update(filename='../support.ipk'),
                       lambda v: v['service_support']['package'].update(url='http://bin.entware.net/support.ipk')):
            value = copy.deepcopy(self.lock)
            change(value)
            with self.assertRaises(s.SeedError):
                s.lock_validate(value)

    def test_target_scripts_are_guarded_detached_and_offline(self):
        start = (ROOT / "desktop/seed/start").read_text()
        install = (ROOT / "desktop/seed/install.sh").read_text()
        self.assertIn("start-stop-daemon -S -b", start)
        for required in ("/proc/mounts", "/sys/class/block/", "blkid -s UUID", "mkdir /opt/var/lib/routerkit-seed/claim", "sha256sum -c"):
            self.assertIn(required, install)
        self.assertNotIn("opkg update", install)
        self.assertNotIn("curl", install)
        self.assertLess(install.index('blkid -s UUID'), install.index('opkg -f'))


@unittest.skipUnless(Ed25519PrivateKey, "desktop pinned cryptography dependency")
class EnvelopeTests(unittest.TestCase):
    setUp = LockTests.setUp
    def capsule(self):
        files = {"etc/routerkit-seed/lock.json": ("file", s.encode(self.lock), None, 0o600)}
        data = s.archive(files)
        commit = "a" * 40
        lock_hash = s.sha(s.encode(self.lock))
        metadata = s.encode({"schema": "routerkit.seed.v1", "key_id": "ephemeral", "source_commit": commit,
            "target": "linux-arm64", "archive": {"size": len(data), "sha256": s.sha(data)}, "lock_sha256": lock_hash,
            "files": {n: {"kind": k, "sha256": s.sha(d), "target": t, "mode": m} for n, (k, d, t, m) in files.items()}, "acceptance": []})
        key = Ed25519PrivateKey.generate()
        return metadata, key.sign(s.DOMAIN + metadata), data, {"ephemeral": key.public_key().public_bytes_raw()}, {"source_commit": commit, "lock_sha256": lock_hash}

    def test_ephemeral_signature_does_not_confer_hardware_acceptance(self):
        metadata, signature, data, trust, pins = self.capsule()
        value = s.verify(metadata, signature, data, trust, **pins)
        with self.assertRaisesRegex(s.SeedError, "EXACT_FIRMWARE_ACCEPTANCE_REQUIRED"):
            value.eligible({"model": "SYNTHETIC"}, "initialize-ext4")
        for bad in (signature[:-1] + bytes([signature[-1] ^ 1]), b"0" * 64):
            with self.assertRaisesRegex(s.SeedError, "SEED_SIGNATURE_INVALID"):
                s.verify(metadata, bad, data, trust, **pins)

    def test_hash_source_lock_authority_and_purpose_are_independent_gates(self):
        m, sig, data, trust, pins = self.capsule()
        with self.assertRaisesRegex(s.SeedError, "SEED_HASH_MISMATCH"):
            s.verify(m, sig, data + b"corrupt", trust, **pins)
        with self.assertRaisesRegex(s.SeedError, "SEED_MANIFEST_INVALID"):
            s.verify(m, sig, data, trust, **{**pins, "source_commit": "b" * 40})
        with self.assertRaisesRegex(s.SeedError, "SEED_LOCK_MISMATCH"):
            s.verify(m, sig, data, trust, **{**pins, "lock_sha256": "b" * 64})
        with self.assertRaisesRegex(s.SeedError, "SEED_AUTHORITY_REQUIRED"):
            s.verify(m, sig, data, {}, **pins)


if __name__ == "__main__":
    unittest.main()
