"""Pre-confirmation trust/closure checks; no hardware authority or target writes."""
from pathlib import Path
import tempfile
import subprocess
from unittest.mock import patch
import unittest

from .native_lab import fixture, load_fixture, x509
from routerkit_installer.provisioning import validate_payload
from routerkit_installer.errors import InstallError
import routerkit_seed as seed


@unittest.skipUnless(x509, 'desktop pinned crypto dependencies')
class ProvisioningTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='routerkit-provision-test-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.verified = fixture(self.root)
        self.authority = self.root / 'app/provisioning/seed-authority.json'
        self.config = seed.load(self.authority.read_bytes())

    def test_chosen_directory_never_supplies_authority(self):
        self.authority.unlink()
        (self.root / 'bundle/seed-authority.json').write_bytes(seed.encode(self.config))
        with self.assertRaisesRegex(InstallError, 'RELEASE_PROVISIONING_REQUIRED'):
            load_fixture(self.root)

    def test_seed_builder_uses_standard_package_tree_not_desktop_data_closure(self):
        import importlib.util
        from .synthetic import ROOT
        path = ROOT / 'desktop/packaging/seed.py'
        spec = importlib.util.spec_from_file_location('seed_builder_qa', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        files = seed.members(self.verified.data)
        metadata = seed.load(files['etc/routerkit-seed/capsule/release.json'][1])
        repository = self.root / 'source'
        repository.mkdir()
        for name in metadata['files']:
            target = repository / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(files['lib/routerkit-seed/runtime/' + name][1])
        def git(*args):
            subprocess.run(['git', *args], cwd=repository, check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        git('init', '-q')
        git('config', 'core.autocrlf', 'false')
        git('config', 'user.name', 'RouterKit Test')
        git('config', 'user.email', "163651322+AlexMyln@users.noreply.github.com")
        git('add', '--', *metadata['files'])
        git('commit', '-q', '-m', 'Synthetic standard package source')
        with patch.object(module, 'ROOT', repository):
            actual = module.public_runtime()
        self.assertEqual({name: seed.sha(data) for name, data in actual.items()},
                         {name: record['sha256'] for name, record in metadata['files'].items()})

    def test_source_lock_authority_and_payload_corruption_fail_before_format(self):
        for key, value in (('source_commit', 'b' * 40), ('lock_sha256', 'b' * 64), ('keys', {'ephemeral': '00' * 32})):
            with self.subTest(key=key):
                self.authority.write_bytes(seed.encode({**self.config, key: value}))
                with self.assertRaises(InstallError):
                    load_fixture(self.root)
        self.authority.write_bytes(seed.encode(self.config))
        archive = self.root / 'bundle/seed.tar.gz'
        archive.write_bytes(archive.read_bytes() + b'corrupt')
        with self.assertRaisesRegex(InstallError, 'INSTALL_BUNDLE_VERIFICATION_FAILED'):
            load_fixture(self.root)

    def test_runtime_authority_and_complete_bootstrap_tree_are_verified(self):
        files = seed.members(self.verified.data)
        public = self.root / 'app/public-runtime'
        with self.assertRaisesRegex(InstallError, 'INSTALL_RUNTIME_AUTHORITY_MISMATCH'):
            validate_payload(self.verified, {**self.config, 'runtime_fingerprint': 'b' * 64}, public)
        for name in ('etc/routerkit-seed/capsule/routerkit.tar',
                     'lib/routerkit-seed/runtime/scripts/routerkit_seed_http.py',
                     'lib/routerkit-seed/runtime/scripts/routerkit_first_install.py'):
            with self.subTest(name=name):
                changed = dict(files)
                changed.pop(name)
                candidate = seed.VerifiedSeed(self.verified.metadata, seed.archive(changed))
                with self.assertRaises(InstallError):
                    validate_payload(candidate, self.config, public)


if __name__ == '__main__':
    unittest.main()
