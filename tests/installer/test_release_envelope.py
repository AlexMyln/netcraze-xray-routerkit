"""Real CLI/signature/unpack reconstruction with memory-only ephemeral signing."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'desktop')]
try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
except ImportError:
    Ed25519PrivateKey = None
from routerkit_control import encode, digest


@unittest.skipUnless(os.name == 'posix' and Ed25519PrivateKey, 'POSIX and pinned desktop cryptography required')
class ReleaseEnvelopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='routerkit-release-test-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / 'repo'
        subprocess.run(['git', 'clone', '-q', '--shared', str(ROOT), str(self.repo)], check=True)
        self.commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=self.repo).decode().strip()
        self.key = Ed25519PrivateKey.generate()  # never serialized or written
        self.trust = {'schema': 'routerkit.update-trust.v1',
                      'public_key_der': self.key.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo).hex(),
                      'metadata_url': 'https://github.com/AlexMyln/netcraze-xray-routerkit/releases/download/v1/release.json',
                      'minimum_sequence': 1}
        self.trust['fingerprint'] = digest(bytes.fromhex(self.trust['public_key_der']))
        self.write('trust.json', encode(self.trust))
        self.expires = str(int(time.time()) + 86400)
        self.common = ['--source', str(self.repo), '--trust', str(self.root / 'trust.json'),
                       '--source-commit', self.commit, '--version', '1.0.0', '--sequence', '1',
                       '--expires', self.expires, '--package-url',
                       'https://github.com/AlexMyln/netcraze-xray-routerkit/releases/download/v1/routerkit.tar']

    def write(self, name, data):
        p = self.root / name
        p.write_bytes(data)
        p.chmod(0o600)
        return p

    def cli(self, mode, *args, ok=True, common=None):
        result = subprocess.run([sys.executable, str(ROOT / 'tools/release/envelope.py'), mode,
                                 *(self.common if common is None else common), *map(str, args)],
                                capture_output=True, timeout=90)
        self.assertEqual(result.returncode, 0 if ok else 1, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def prepare(self):
        self.cli('prepare', '--output', self.root / 'request')
        return self.root / 'request'

    def assemble(self):
        request = self.prepare()
        self.write('signature', self.key.sign((request / 'signing-input.bin').read_bytes()))
        self.cli('assemble', '--candidate', request, '--signature', self.root / 'signature', '--output', self.root / 'bundle')
        return self.root / 'bundle'

    def test_end_to_end_independent_client_and_seed_application_boundary(self):
        bundle = self.assemble()
        result = self.cli('verify', '--candidate', bundle)
        self.assertFalse(result['hardware_tested'])
        self.assertFalse(result['published'])
        spec = importlib.util.spec_from_file_location('release_test_provision', ROOT / 'desktop/packaging/provision.py')
        provision = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(provision)
        lock = json.loads((bundle / 'application/public-runtime/manifests/entware-seed.json').read_bytes())
        import routerkit_seed
        config = {'source_commit': self.commit, 'lock_sha256': digest(routerkit_seed.encode(lock))}
        manifest, public, bootstrap = provision.application(bundle / 'application', config)
        self.assertEqual(manifest['hardware_acceptance'], [])
        self.assertFalse(manifest['production_provisioned'])
        self.assertIsNone(manifest['release_authority'])
        import routerkit_package
        metadata = routerkit_package.obtain(self.trust, metadata_file=bundle / 'release.json', signature_file=bundle / 'release.sig')
        routerkit_package.unpack(bundle / 'routerkit.tar', metadata, self.root / 'independent-unpack')
        self.assertEqual({n for n in public if routerkit_package.allowed_content(n)}, set(metadata['files']))
        self.assertTrue(bootstrap)
        packaging_spec = importlib.util.spec_from_file_location('release_preview_payload', ROOT / 'desktop/packaging/build.py')
        packaging = importlib.util.module_from_spec(packaging_spec)
        packaging_spec.loader.exec_module(packaging)
        self.assertFalse(packaging.allowed('tools/release/envelope.py'))
        self.assertFalse(packaging.allowed('desktop/packaging/provision.py'))
        self.assertFalse(any(n.startswith('tools/') or n.startswith('desktop/packaging/') for n in public))

    def test_real_seed_provisioner_consumes_runtime_capsule_with_empty_acceptance(self):
        import routerkit_seed as seed
        from .native_lab import fixture
        verified = fixture(self.root / 'synthetic')
        files = seed.members(verified.data)
        lock = seed.load(files['etc/routerkit-seed/lock.json'][1])
        (self.repo / 'manifests/entware-seed.json').write_bytes(seed.encode(lock))
        subprocess.run(['git', 'add', '--', 'manifests/entware-seed.json'], cwd=self.repo, check=True)
        identity = 'AlexMyln <163651322+AlexMyln@users.noreply.github.com>'
        env = {**os.environ, 'GIT_AUTHOR_NAME': 'AlexMyln', 'GIT_AUTHOR_EMAIL': identity.split('<')[1][:-1],
               'GIT_COMMITTER_NAME': 'AlexMyln', 'GIT_COMMITTER_EMAIL': identity.split('<')[1][:-1]}
        subprocess.run(['git', 'commit', '-q', '-m', 'Private synthetic seed closure'], cwd=self.repo, env=env, check=True)
        self.commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=self.repo).decode().strip()
        self.common[self.common.index('--source-commit') + 1] = self.commit
        bundle = self.assemble()
        app = bundle / 'application'
        public = {p.relative_to(app / 'public-runtime').as_posix(): p.read_bytes()
                  for p in (app / 'public-runtime').rglob('*') if p.is_file()}
        public.pop('manifests/entware-seed.json')
        bootstrap = {p.name: p.read_bytes() for p in (app / 'seed-bootstrap').iterdir()}
        artifacts = seed.validate_closure(lock, files)
        initial = (self.root / 'synthetic/installer.tar.gz').read_bytes()
        artifacts[lock['installer']['sha256']] = initial
        capsule = {n: (bundle / n).read_bytes() for n in ('trust.json', 'release.json', 'release.sig', 'routerkit.tar')}
        payload = seed.build(lock, artifacts, bootstrap, public, capsule, self.commit)
        self.write('seed.tar.gz', payload)
        key = Ed25519PrivateKey.generate()
        config = {'schema': 'routerkit.seed-authority.v1', 'source_commit': self.commit,
                  'lock_sha256': seed.sha(seed.encode(lock)), 'runtime_fingerprint': self.trust['fingerprint'],
                  'keys': {'ephemeral': key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()}}
        self.write('seed-authority.json', seed.encode(config))
        self.write('contract.json', seed.encode(verified.metadata['native_contract']))
        self.write('acceptance.json', b'[]\n')
        common = ['--application-root', str(app), '--authority', str(self.root / 'seed-authority.json')]
        def cli(mode, *args):
            result = subprocess.run([sys.executable, str(ROOT / 'desktop/packaging/provision.py'), mode,
                                     *common, *map(str, args)], capture_output=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        cli('prepare', '--seed', self.root / 'seed.tar.gz', '--native-contract', self.root / 'contract.json',
            '--acceptance', self.root / 'acceptance.json', '--installer', self.root / 'synthetic/installer.tar.gz',
            '--key-id', 'ephemeral', '--output', self.root / 'seed-request')
        self.write('seed-signature', key.sign((self.root / 'seed-request/signing-input.bin').read_bytes()))
        cli('assemble', '--request', self.root / 'seed-request', '--signature', self.root / 'seed-signature',
            '--output', self.root / 'seed-bundle')
        cli('verify', '--bundle', self.root / 'seed-bundle', '--installer', self.root / 'synthetic/installer.tar.gz')

    def test_wrong_signature_purpose_key_and_request_corruption(self):
        request = self.prepare()
        for sig in (self.key.sign(b'routerkit.seed.v2\0' + (request / 'release.json').read_bytes()),
                    Ed25519PrivateKey.generate().sign((request / 'release.json').read_bytes()), b'x' * 63):
            self.write('signature', sig)
            self.cli('assemble', '--candidate', request, '--signature', self.root / 'signature', '--output', self.root / 'bad', ok=False)
            self.assertFalse((self.root / 'bad').exists())
        self.write('signature', self.key.sign((request / 'release.json').read_bytes()))
        (request / 'signing-input.bin').write_bytes(b'changed')
        self.cli('assemble', '--candidate', request, '--signature', self.root / 'signature', '--output', self.root / 'bad', ok=False)

    def test_exact_pins_corruption_and_private_inputs(self):
        bundle = self.assemble()
        for flag, val in (('--source-commit', 'b' * 40), ('--sequence', '2'), ('--expires', '1'),
                          ('--version', '1.0.1'), ('--package-url', 'https://example.com/package.tar')):
            common = self.common.copy()
            common[common.index(flag) + 1] = val
            self.cli('verify', '--candidate', bundle, common=common, ok=False)
        for name in ('release.json', 'routerkit.tar', 'release.sig', 'trust.json',
                     'application/seed-bootstrap/start', 'application/public-runtime/manifests/entware-seed.json',
                     'application/public-runtime/scripts/routerkit.py'):
            path = bundle / name
            self.assertTrue(path.is_file(), name)
            old = path.read_bytes()
            path.write_bytes(old + b'corrupt')
            self.cli('verify', '--candidate', bundle, ok=False)
            path.write_bytes(old)
        trust = self.root / 'trust.json'
        trust.chmod(0o644)
        self.cli('verify', '--candidate', bundle, ok=False)
        trust.chmod(0o600)
        os.link(trust, self.root / 'hardlink')
        self.cli('verify', '--candidate', bundle, ok=False)
        (self.root / 'hardlink').unlink()
        data = trust.read_bytes()
        trust.unlink()
        target = self.write('real-trust', data)
        trust.symlink_to(target)
        self.cli('verify', '--candidate', bundle, ok=False)

    def test_reproducible_crlf_checkout_untracked_exclusion_and_drift(self):
        request = self.prepare()
        subprocess.run(['git', 'config', 'core.autocrlf', 'true'], cwd=self.repo, check=True)
        subprocess.run(['git', 'checkout-index', '-f', '-a'], cwd=self.repo, check=True)
        (self.repo / 'scripts/unknown_operator.py').write_text('private untracked data')
        self.cli('prepare', '--output', self.root / 'crlf')
        self.assertEqual((request / 'routerkit.tar').read_bytes(), (self.root / 'crlf/routerkit.tar').read_bytes())
        self.cli('prepare', '--output', request, ok=False)
        wide = self.root / 'wide'
        wide.mkdir(mode=0o755)
        self.cli('prepare', '--output', wide / 'output', ok=False)
        self.assertFalse((wide / 'output').exists())
        (self.repo / 'scripts/routerkit.py').write_bytes(b'changed')
        self.cli('prepare', '--output', self.root / 'drift', ok=False)

    def test_replace_refs_cannot_relabel_content_or_commit(self):
        request = self.prepare()
        # Replace a tree blob with different bytes, without changing real commit.
        original = subprocess.check_output(['git', 'rev-parse', 'HEAD:scripts/routerkit.py'], cwd=self.repo).decode().strip()
        replacement = subprocess.check_output(['git', 'hash-object', '-w', '--stdin'], cwd=self.repo, input=b'wrong bytes\n').decode().strip()
        subprocess.run(['git', 'replace', original, replacement], cwd=self.repo, check=True)
        self.cli('prepare', '--output', self.root / 'replaced')
        self.assertEqual((request / 'routerkit.tar').read_bytes(), (self.root / 'replaced/routerkit.tar').read_bytes())


if __name__ == '__main__':
    unittest.main()
