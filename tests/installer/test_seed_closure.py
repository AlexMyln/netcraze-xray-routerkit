"""Real pinned vendor bytes, supplied by the seed CI cache; no downloads here.

Default offline unit runs may omit this cache. The Linux seed CI explicitly
runs this suite after downloading/verifying the lock, then runs QEMU probes.
No daemon, router hook or package lifecycle hook is executed by these tests.
"""
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest

import routerkit_seed as seed

ROOT = Path(__file__).resolve().parents[2]
CACHE = os.environ.get('ROUTERKIT_TEST_ENTWARE_CACHE')


@unittest.skipUnless(CACHE, 'real pinned Entware cache supplied by seed CI')
class RealClosureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lock = seed.lock_validate(seed.load((ROOT / 'manifests/entware-seed.json').read_bytes()))
        cls.artifacts = {p['sha256']: seed.checked((Path(CACHE) / p['sha256']).read_bytes(), p)
                         for p in seed.artifact_records(cls.lock)}
        cls.scripts = {p.name: p.read_bytes() for p in (ROOT / 'desktop/seed').iterdir() if p.is_file()}
        cls.data = seed.build(cls.lock, cls.artifacts, cls.scripts)
        cls.files = seed.members(cls.data)

    def test_real_closure_and_only_allowlisted_service_support(self):
        observed = seed.validate_closure(self.lock, self.files)
        support = self.lock['service_support']['package']
        self.assertEqual(observed[support['sha256']], self.artifacts[support['sha256']])
        self.assertEqual(self.files['etc/opkg.conf'][1], seed.OPKG_CONF)
        self.assertNotIn(b'http', self.files['etc/opkg.conf'][1])
        self.assertEqual(len([n for n in self.files if n.startswith('lib/routerkit-seed/packages/')]), 51)
        self.assertEqual([n for n in self.files if n.startswith('lib/routerkit-seed/support/')],
                         ['lib/routerkit-seed/support/' + support['filename']])
        for name in ('etc/init.d/rc.unslung', 'etc/passwd', 'etc/group', 'lib/functions.sh', 'bin/install'):
            self.assertNotIn(name, self.files)

    def test_old_closure_missing_helper_applet_config_or_provenance_fails(self):
        support = self.lock['service_support']['package']
        for name, code in (('etc/init.d/rc.func', 'SEED_SERVICE_DEPENDENCY_MISSING'),
                           ('bin/pidof', 'SEED_SERVICE_COMMAND_MISSING'),
                           ('etc/opkg.conf', 'SEED_OPKG_CONFIG_INVALID'),
                           ('lib/routerkit-seed/support/' + support['filename'], 'SEED_SERVICE_SUPPORT_REQUIRED')):
            changed = dict(self.files)
            changed.pop(name)
            with self.subTest(name=name), self.assertRaisesRegex(seed.SeedError, code):
                seed.validate_closure(self.lock, changed)
        changed = dict(self.files)
        name = 'lib/routerkit-seed/support/' + support['filename']
        changed[name] = ('file', self.files[name][1] + b'corrupt', None, 0o600)
        with self.assertRaisesRegex(seed.SeedError, 'SEED_HASH_MISMATCH'):
            seed.validate_closure(self.lock, changed)

    def test_exact_service_shell_logic_and_guarded_optional_package_hooks(self):
        spec = importlib.util.spec_from_file_location('seed_service_qa', ROOT / 'desktop/packaging/seed_qa.py')
        qa = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(qa)
        self.assertGreater(qa.service_checks(self.lock, self.files), 0)

    def test_gui_preconfirmation_and_reconstruction_require_real_support(self):
        from .native_lab import fixture, x509
        if not x509:
            self.skipTest('desktop pinned crypto dependencies')
        from routerkit_installer.provisioning import validate_payload
        from desktop.packaging import provision
        with tempfile.TemporaryDirectory(prefix='routerkit-real-closure-') as temporary:
            root = Path(temporary)
            sample = fixture(root)
            tiny = seed.members(sample.data)
            prefix = 'lib/routerkit-seed/runtime/'
            runtime = {n[len(prefix):]: entry[1] for n, entry in tiny.items() if n.startswith(prefix)}
            prefix = 'etc/routerkit-seed/capsule/'
            capsule = {n[len(prefix):]: entry[1] for n, entry in tiny.items() if n.startswith(prefix)}
            commit = sample.metadata['source_commit']
            data = seed.build(self.lock, self.artifacts, self.scripts, runtime, capsule, commit)
            config = seed.load((root / 'app/provisioning/seed-authority.json').read_bytes())
            public = root / 'app/public-runtime'
            validate_payload(seed.VerifiedSeed(sample.metadata, data), config, public)
            source = {**runtime, 'manifests/entware-seed.json': seed.encode(self.lock)}
            initial = root / 'real-installer.tar.gz'
            initial.write_bytes(self.artifacts[self.lock['installer']['sha256']])
            provision.reconstruct(data, initial, {'source_commit': commit}, source, self.scripts)
            changed = seed.members(data)
            changed.pop('etc/init.d/rc.func')
            broken = seed.archive(changed)
            with self.assertRaisesRegex(seed.SeedError, 'SEED_SERVICE_DEPENDENCY_MISSING'):
                validate_payload(seed.VerifiedSeed(sample.metadata, broken), config, public)
            with self.assertRaisesRegex(seed.SeedError, 'SEED_SERVICE_DEPENDENCY_MISSING'):
                provision.reconstruct(broken, initial, {'source_commit': commit}, source, self.scripts)


if __name__ == '__main__':
    unittest.main()
