"""Offline provisioning CLI/atomic output; test signers exist only in private temp.

The same tool-produced fixture also drives the real native/seed Qt end-to-end.
No hardware acceptance entry or permanent private signing key is manufactured.
"""
import copy
import json
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tarfile
import unittest
from unittest.mock import patch

from .native_lab import fixture, provision, ROOT, x509
from routerkit_installer.errors import InstallError
from routerkit_installer.private import Store
import routerkit_seed as seed


@unittest.skipUnless(x509, 'pinned desktop cryptography dependency')
class BundleToolingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='routerkit-bundle-tool-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        Store(self.root)  # owner-only POSIX or protected owner/SYSTEM DACL
        self.value = fixture(self.root)
        self.app = self.root / 'app-input'
        self.config = seed.load((self.root / 'app/provisioning/seed-authority.json').read_bytes())
        self.contract = self.value.metadata['native_contract']
        self.installer = self.root / 'installer.tar.gz'

    def prepare(self, **kw):
        values = dict(app_root=self.app, archive=self.root / 'unsigned-seed.tar.gz', config=self.config,
                      key_id='ephemeral', contract=self.contract, accepted=[], destination=self.root / 'new-request',
                      installer=self.installer)
        values.update(kw)
        return provision.prepare(**values)

    def assemble(self, **kw):
        values = dict(request_root=self.root / 'request', signature=self.root / 'external-seed.sig',
                      app_root=self.app, config=self.config, destination=self.root / 'new-bundle')
        values.update(kw)
        return provision.assemble(**values)

    def test_fresh_cli_prepare_external_signature_assemble_and_verify(self):
        inputs = {'authority.json': self.config, 'contract.json': self.contract, 'acceptance.json': []}
        for name, value in inputs.items():
            (self.root / name).write_bytes(seed.encode(value))
        common = ['--application-root', str(self.app), '--authority', str(self.root / 'authority.json')]
        script = ROOT / 'desktop/packaging/provision.py'
        modes = [
            ['prepare', *common, '--seed', str(self.root / 'unsigned-seed.tar.gz'), '--installer', str(self.installer),
             '--native-contract', str(self.root / 'contract.json'), '--acceptance', str(self.root / 'acceptance.json'),
             '--key-id', 'ephemeral', '--output', str(self.root / 'cli-request')],
            ['assemble', *common, '--request', str(self.root / 'cli-request'), '--signature', str(self.root / 'external-seed.sig'),
             '--output', str(self.root / 'cli-bundle')],
            ['verify', *common, '--bundle', str(self.root / 'cli-bundle'), '--installer', str(self.installer)]]
        for args in modes:
            result = subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            report = json.loads(result.stdout)
            self.assertNotIn(str(self.root), result.stdout + result.stderr)
        self.assertFalse(report['install_eligible'])
        self.assertEqual(report['hardware_acceptance_count'], 0)
        public, _ = provision.verify(self.root / 'cli-bundle', self.app, self.config, installer=self.installer)
        with self.assertRaisesRegex(seed.SeedError, 'EXACT_FIRMWARE_ACCEPTANCE_REQUIRED'):
            public.eligible(self.contract['firmware'], 'initialize-ext4')
        self.assertEqual((self.root / 'cli-request/signing-input.bin').read_bytes(),
                         (self.root / 'request/signing-input.bin').read_bytes())

    def test_wrong_authority_signature_and_purpose_leave_no_output(self):
        bad = self.root / 'wrong.sig'
        bad.write_bytes(b'0' * 64)
        with self.assertRaisesRegex(seed.SeedError, 'SEED_SIGNATURE_INVALID'):
            self.assemble(signature=bad)
        changed = copy.deepcopy(self.config)
        changed['keys']['ephemeral'] = '00' * 32
        with self.assertRaisesRegex(InstallError, 'PROVISION_SIGNING_REQUEST_CHANGED'):
            self.assemble(config=changed)
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        ephemeral = Ed25519PrivateKey.generate()
        changed = copy.deepcopy(self.config)
        changed['keys']['ephemeral'] = ephemeral.public_key().public_bytes_raw().hex()
        self.prepare(config=changed)
        bad.write_bytes(ephemeral.sign((self.root / 'new-request/seed.json').read_bytes()))
        with self.assertRaisesRegex(seed.SeedError, 'SEED_SIGNATURE_INVALID'):
            self.assemble(request_root=self.root / 'new-request', config=changed, signature=bad)
        # A caller cannot silently change the purpose bytes before signing.
        (self.root / 'request/signing-input.bin').write_bytes((self.root / 'request/seed.json').read_bytes())
        with self.assertRaisesRegex(InstallError, 'PROVISION_SIGNING_REQUEST_CHANGED'):
            self.assemble()
        self.assertFalse((self.root / 'new-bundle').exists())

    def test_independent_authority_stays_pinned_during_bundle_reread(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        replacement = Ed25519PrivateKey.generate()
        changed = copy.deepcopy(self.config)
        changed['keys']['ephemeral'] = replacement.public_key().public_bytes_raw().hex()
        candidate = self.root / 'app'
        original = provision.load_bundle
        def swap(**kw):
            (candidate / 'provisioning/seed-authority.json').write_bytes(seed.encode(changed))
            encoded = (candidate / 'provisioning/bundle/seed.json').read_bytes()
            (candidate / 'provisioning/bundle/seed.sig').write_bytes(replacement.sign(seed.DOMAIN + encoded))
            return original(**kw)
        with patch.object(provision, 'load_bundle', side_effect=swap):
            with self.assertRaisesRegex(InstallError, 'INSTALL_AUTHORITY_MISMATCH'):
                provision.verify(candidate, self.app, self.config, installer=self.installer)

    def test_no_synthetic_or_implicit_hardware_acceptance(self):
        row = {'target': self.contract['firmware'], 'operation': 'initialize-ext4', 'evidence': 'synthetic'}
        with self.assertRaisesRegex(InstallError, 'SEED_ACCEPTANCE_INVALID'):
            self.prepare(accepted=[row])
        self.assertFalse((self.root / 'new-request').exists())
        wrong = copy.deepcopy(self.contract)
        wrong['firmware']['arch'] = 'mips'
        with self.assertRaisesRegex(InstallError, 'SEED_ARM64_REQUIRED'):
            self.prepare(contract=wrong)
        self.assertFalse((self.root / 'new-request').exists())

    def test_preview_data_cannot_embed_ephemeral_authority_in_build(self):
        from .test_packaging import build
        authority_file = self.root / 'independent-authority.json'
        authority_file.write_bytes(seed.encode(self.config))
        with self.assertRaisesRegex(InstallError, 'EXACT_FIRMWARE_ACCEPTANCE_REQUIRED'):
            build.provision_data(self.app, self.root / 'app', authority_file, self.installer)
        self.assertFalse((self.app / 'provisioning').exists())

    def test_wrong_source_lock_bootstrap_and_original_installer(self):
        for field in ('source_commit', 'lock_sha256', 'runtime_fingerprint'):
            value = {**self.config, field: 'b' * len(self.config[field])}
            with self.subTest(field=field), self.assertRaises(InstallError):
                self.prepare(config=value)
        self.installer.write_bytes(self.installer.read_bytes() + b'corrupt')
        with self.assertRaisesRegex(seed.SeedError, 'SEED_HASH_MISMATCH'):
            self.prepare()
        self.assertFalse((self.root / 'new-request').exists())

    def test_modified_bootstrap_loader_and_unexpected_seed_file_are_rejected(self):
        original = seed.members(self.value.data)
        for name in ('etc/routerkit-seed/start', 'bin/busybox', 'unexpected-file'):
            files = dict(original)
            if name in files:
                kind, data, target, mode = files[name]
                files[name] = kind, data + b'changed', target, mode
            else:
                files[name] = 'file', b'not-owned', None, 0o600
            archive = self.root / 'changed.tar.gz'
            archive.write_bytes(seed.archive(files))
            with self.subTest(name=name), self.assertRaises(InstallError):
                self.prepare(archive=archive)
        # Ownership/PAX metadata is not discarded merely because file bytes
        # match. Native extraction must receive the builder's root-owned entries.
        output = io.BytesIO()
        with tarfile.open(fileobj=io.BytesIO(self.value.data), mode='r:gz') as source, \
             tarfile.open(fileobj=output, mode='w:gz', format=tarfile.USTAR_FORMAT) as target:
            for member in source:
                member.uid = 1
                target.addfile(member, source.extractfile(member) if member.isfile() else None)
        archive.write_bytes(output.getvalue())
        with self.assertRaisesRegex(InstallError, 'INSTALL_SEED_RECONSTRUCTION_MISMATCH'):
            self.prepare(archive=archive)
        self.assertFalse((self.root / 'new-request').exists())

    def test_atomic_output_no_overwrite_private_modes_and_extra_files_rejected(self):
        destination = self.root / 'new-bundle'
        original = provision.write
        def fail(root, name, body):
            original(root, name, body)
            if name == 'provisioning/bundle/seed.json':
                raise OSError('synthetic interruption')
        with patch.object(provision, 'write', side_effect=fail), self.assertRaises(OSError):
            self.assemble()
        self.assertFalse(destination.exists())
        self.assertFalse(list(self.root.glob('.routerkit-provision-*')))
        self.assertFalse(self.assemble()['install_eligible'])
        with self.assertRaisesRegex(InstallError, 'PROVISION_OUTPUT_EXISTS'):
            self.assemble()
        if os.name == 'posix':
            for path in destination.rglob('*'):
                self.assertEqual(path.stat().st_mode & 0o777, 0o700 if path.is_dir() else 0o600)
        (destination / 'private.key').write_bytes(b'forbidden extra file')
        with self.assertRaisesRegex(InstallError, 'INSTALL_BUNDLE_UNEXPECTED_CONTENT'):
            provision.verify(destination, self.app, self.config, installer=self.installer)

    def test_arriving_empty_directory_is_not_replaced_at_publish(self):
        destination = self.root / 'arriving-output'
        publish = provision.publish_directory
        identities = []
        def arrive(source, target):
            target.mkdir(mode=0o700)
            identities.append(target.stat().st_ino)
            return publish(source, target)
        with patch.object(provision, 'publish_directory', side_effect=arrive):
            with self.assertRaisesRegex(InstallError, 'PROVISION_OUTPUT_EXISTS'):
                self.prepare(destination=destination)
        self.assertTrue(destination.is_dir())
        self.assertEqual(list(destination.iterdir()), [])
        self.assertEqual(destination.stat().st_ino, identities[0])
        self.assertFalse(list(self.root.glob('.routerkit-provision-*')))

    @unittest.skipUnless(os.name == 'nt', 'actual NTFS junction boundary')
    def test_windows_junction_root_is_rejected(self):
        import _winapi
        junction = self.root / 'junction-app'
        _winapi.CreateJunction(str(self.app), str(junction))
        self.addCleanup(junction.rmdir)
        with self.assertRaisesRegex(InstallError, 'PROVISION_INPUT_INVALID'):
            self.prepare(app_root=junction)

    @unittest.skipIf(os.name == 'nt', 'POSIX symlinks; Windows tool rejects reparse attributes')
    def test_symlinked_input_does_not_publish_output(self):
        archive = self.root / 'linked.tar.gz'
        archive.symlink_to(self.root / 'unsigned-seed.tar.gz')
        with self.assertRaisesRegex(InstallError, 'PROVISION_INPUT_INVALID'):
            self.prepare(archive=archive)
        self.assertFalse((self.root / 'new-request').exists())


if __name__ == '__main__':
    unittest.main()
