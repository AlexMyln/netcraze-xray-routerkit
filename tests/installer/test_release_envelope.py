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
from unittest.mock import patch
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'desktop')]
try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
except ImportError:
    Ed25519PrivateKey = None
from routerkit_installer.private import encode
from routerkit_package_schema import digest


class PortableReleaseImportTests(unittest.TestCase):
    def test_test_module_loads_without_posix_control_or_fcntl(self):
        result = subprocess.run([sys.executable, '-c',
                                 "import sys; sys.modules['fcntl'] = None; import tests.installer.test_release_envelope"],
                                cwd=ROOT, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


@unittest.skipUnless(os.name == 'posix' and Ed25519PrivateKey, 'POSIX and pinned desktop cryptography required')
class ReleaseEnvelopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='routerkit-release-test-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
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

    def tool(self):
        spec = importlib.util.spec_from_file_location('release_review_tool', ROOT / 'tools/release/envelope.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_exact_candidate_inventory_rejects_extra_files_directories_and_links(self):
        bundle = self.assemble()
        request = self.root / 'request'
        for candidate, mode in ((request, 'assemble'), (bundle, 'verify')):
            for name, kind in (('operator-notes.txt', 'file'), ('application/private.key', 'file'),
                               ('application/test-authority', 'file'), ('unexpected', 'directory'),
                               ('application/seed-bootstrap/extra', 'symlink'),
                               ('application/public-runtime/scripts/extra', 'hardlink')):
                with self.subTest(mode=mode, name=name):
                    path = candidate / name
                    if kind == 'file':
                        path.write_bytes(b'synthetic private notes')
                        path.chmod(0o600)
                    elif kind == 'directory':
                        path.mkdir(mode=0o700)
                    elif kind == 'symlink':
                        path.symlink_to(candidate / 'release.json')
                    else:
                        os.link(candidate / 'release.json', path)
                    try:
                        extra = ['--signature', self.root / 'signature', '--output', self.root / 'rejected'] if mode == 'assemble' else []
                        self.cli(mode, '--candidate', candidate, *extra, ok=False)
                        self.assertFalse((self.root / 'rejected').exists())
                    finally:
                        path.rmdir() if kind == 'directory' else path.unlink()
                        if (self.root / 'rejected').exists():
                            shutil.rmtree(self.root / 'rejected')
        directory = bundle / 'application/seed-bootstrap'
        directory.chmod(0o755)
        self.cli('verify', '--candidate', bundle, ok=False)

    def test_copied_authority_signature_and_application_are_bound_before_publish(self):
        request = self.prepare()
        signature = self.key.sign((request / 'release.json').read_bytes())
        self.write('signature', signature)
        tool = self.tool()
        other = Ed25519PrivateKey.generate()
        der = other.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
        other_trust = {**self.trust, 'public_key_der': der.hex(), 'fingerprint': digest(der)}
        args = SimpleNamespace(mode='assemble', source=self.repo, source_commit=self.commit, trust=self.root / 'trust.json',
                               version='1.0.0', sequence=1, expires=int(self.expires), package_url=self.common[-1],
                               candidate=request, signature=self.root / 'signature', output=self.root / 'rejected')
        original = tool.provision.write
        for corruption in ('authority-pair', 'application'):
            with self.subTest(corruption=corruption):
                def write(root, relative, data):
                    original(root, relative, data)
                    if '.routerkit-provision-' not in str(root):
                        return
                    if corruption == 'authority-pair' and relative == 'trust.json':
                        (root / 'trust.json').write_bytes(encode(other_trust))
                        (root / 'release.sig').write_bytes(other.sign((request / 'release.json').read_bytes()))
                    elif corruption == 'application' and relative.endswith('public-runtime/scripts/routerkit.py'):
                        (root / relative).write_bytes(b'changed copy')
                try:
                    with patch.object(tool.provision, 'write', write):
                        with self.assertRaises((tool.InstallError, tool.ControlError)) as rejected:
                            tool.run(args)
                    self.assertIn(rejected.exception.code, ('SIGNATURE_INVALID', 'RELEASE_COPY_CHANGED'))
                    self.assertFalse(args.output.exists())
                finally:
                    if args.output.exists():
                        shutil.rmtree(args.output)

    def test_owned_temporary_alias_works_with_canonical_inputs(self):
        target = self.root / 'temporary-real'
        target.mkdir(mode=0o700)
        alias = self.root / 'temporary-alias'
        alias.symlink_to(target, target_is_directory=True)
        result = subprocess.run([sys.executable, str(ROOT / 'tools/release/envelope.py'), 'prepare',
                                 *self.common, '--output', str(self.root / 'aliased-temp-output')],
                                env={**os.environ, 'TMPDIR': str(alias)}, capture_output=True, timeout=90)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        # User-provided aliases remain forbidden, unlike tool-owned temporaries.
        trust_alias = self.root / 'trust-alias'
        trust_alias.symlink_to(self.root / 'trust.json')
        common = self.common.copy()
        common[common.index('--trust') + 1] = str(trust_alias)
        self.cli('prepare', '--output', self.root / 'bad-user-alias', common=common, ok=False)

    def test_opt_output_and_temporary_aliases_reject_before_any_write(self):
        tool = self.tool()
        alias = self.root / 'opt-alias'
        alias.symlink_to('/opt', target_is_directory=True)
        args = SimpleNamespace(mode='prepare', source=self.repo, source_commit=self.commit, trust=self.root / 'trust.json',
                               version='1.0.0', sequence=1, expires=int(self.expires), package_url=self.common[-1],
                               output=self.root / 'not-created')
        for area in ('output', 'temporary', 'cached-temporary'):
            for target in (Path('/opt/private-parent'), alias / 'private-parent'):
                with self.subTest(area=area, target_kind='direct' if target.parts[1] == 'opt' else 'alias'):
                    args.output = target / 'candidate' if area == 'output' else self.root / 'not-created'
                    with patch.dict(os.environ, {'TMPDIR': str(target) if area == 'temporary' else str(self.root)}), \
                         patch.object(tool.tempfile, 'tempdir', str(target) if area == 'cached-temporary' else None), \
                         patch.object(tool.tempfile, 'TemporaryDirectory', side_effect=AssertionError('temporary creation before guard')) as temporary, \
                         patch.object(tool, 'build') as build, \
                         patch.object(tool.provision, 'output') as output, \
                         patch.object(tool.provision, 'write') as write:
                        with self.assertRaises(tool.InstallError) as rejected:
                            tool.run(args)
                        self.assertEqual(rejected.exception.code, 'RELEASE_OPT_MUTATION_FORBIDDEN')
                        temporary.assert_not_called()
                        build.assert_not_called()
                        output.assert_not_called()
                        write.assert_not_called()
        self.assertFalse((self.root / 'not-created').exists())

    def test_parser_never_echoes_malformed_values_or_unknown_arguments(self):
        sensitive = 'synthetic-sensitive-value-do-not-echo'
        for args in ([sensitive], ['prepare', *self.common, '--output', '/synthetic/private/path', '--unknown', sensitive],
                     ['prepare', *self.common, '--sequence', sensitive, '--output', '/synthetic/private/path']):
            with self.subTest(args=args[:1]):
                result = subprocess.run([sys.executable, str(ROOT / 'tools/release/envelope.py'), *args],
                                        capture_output=True, timeout=20)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn(sensitive.encode(), result.stdout + result.stderr)
                self.assertNotIn(b'/synthetic/private/path', result.stdout + result.stderr)
                self.assertEqual(json.loads(result.stdout), {'result': 'RELEASE_ARGUMENTS_INVALID'})
                self.assertEqual(result.stderr, b'')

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
