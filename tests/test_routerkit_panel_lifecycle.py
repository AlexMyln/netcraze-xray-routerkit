"""Fresh-process generation dispatch/recovery and stable panel lifecycle proofs."""
import contextlib
import copy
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
SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import routerkit_control as c
import routerkit_update as update
import routerkit_package as package
import routerkit_panel as panel
import routerkit_panel_boot as boot
import tests.test_routerkit_update as tuples
import tests.test_routerkit_panel as fixtures

class SetupTests(fixtures.PrivateRoot):
    def test_first_setup_uses_hidden_separate_password_tls_and_own_autostart(self):
        c.mkdir(self.root, self.root / 'bin')
        c.mkdir(self.root, self.root / 'etc/init.d')
        (self.root / 'bin/openssl').symlink_to(shutil.which('openssl'))
        calls = []
        real_run = c.run
        def run(command, timeout=60):
            calls.append(command)
            if command[-1] != 'start':
                return real_run(command, timeout)
        with patch.object(panel.Home, 'gate'), patch.object(panel.Home, 'profiles'), patch.object(panel, 'listener_ready', return_value=True), patch.object(c, 'run', side_effect=run):
            result = panel.setup(self.root, '127.0.0.1', 8443, 'home', fixtures.PASSWORD)
        config = panel.load_config(self.root)
        self.assertEqual(config['origin'], 'https://127.0.0.1:8443')
        self.assertEqual(result['result'], 'TLS_TRUST_REQUIRED')
        self.assertEqual(result['remote_access'], 'DISABLED')
        self.assertNotIn(fixtures.PASSWORD, json.dumps(config))
        self.assertEqual((self.root / 'etc/init.d/S80routerkit-panel').stat().st_mode & 0o777, 0o755)
        self.assertEqual(c.read(self.root / 'lib/routerkit/panel-v1/routerkit_panel_boot.py')[0], (SCRIPTS / 'routerkit_panel_boot.py').read_bytes())
        self.assertFalse((self.root / 'etc/init.d/S23xray-direct').exists())
        self.assertFalse(any('password' in str(arg) for command in calls for arg in command))
        with patch.object(panel.Home, "gate"):
            self.error("PANEL_ALREADY_CONFIGURED", lambda: panel.setup(self.root, "127.0.0.1", 8443, "home", fixtures.PASSWORD))
    def test_invalid_public_bind_rejected_before_openssl_or_service(self):
        with patch.object(panel.Home, 'gate'), patch.object(panel.Home, 'profiles'), patch.object(c, 'run') as run:
            self.error('PRIVATE_BIND_REQUIRED', lambda: panel.setup(self.root, '203.0.113.1', 8443, 'home', fixtures.PASSWORD))
        run.assert_not_called()
        self.assertFalse((self.root / panel.CONFIG).exists())
    def test_bootstrap_imports_only_frozen_control_and_recovers_before_active(self):
        events = []
        class Frozen:
            def require_target(self, *args):
                return {'device': 'synthetic'}
            @contextlib.contextmanager
            def locked(self, root):
                events.append('lock'); yield
            def recover(self, root): events.append('recover')
            def active(self, root):
                events.append('active'); return {'release': 'generation', 'storage': {'device': 'synthetic'}}, self
        self.assertEqual(boot.accepted(Frozen()), 'generation')
        self.assertEqual(events, ['lock', 'recover', 'active'])
        source = (SCRIPTS / 'routerkit_panel_boot.py').read_text()
        self.assertNotIn('import routerkit_panel', source)
        self.assertIn("start_new_session=True", source)
    def test_panel_package_compatibility_keeps_old_adoption_and_frozen_boot(self):
        update.panel_compatibility(self.root, {}, self.root)  # old #62 without panel
        self.put(panel.CONFIG, {})
        self.error('PANEL_PACKAGE_HANDOFF', lambda: update.panel_compatibility(self.root, {}, self.root))
        required = {'scripts/routerkit_home.py', 'scripts/routerkit_home_native.py', 'scripts/routerkit_panel.py', 'scripts/routerkit_panel_boot.py', 'assets/panel/index.html', 'assets/panel/app.js', 'assets/panel/style.css'}
        for name in required:
            self.put('candidate/' + name, b'synthetic')
        self.put('lib/routerkit/panel-v1/routerkit_panel_boot.py', b'accepted stable bootstrap')
        self.error('PANEL_BOOT_ABI_HANDOFF', lambda: update.panel_compatibility(self.root, dict.fromkeys(required), self.root / 'candidate'))
    def test_old_package_without_panel_is_allowed_but_incomplete_panel_is_not(self):
        self.assertTrue(package.PANEL_FILES.issuperset({'assets/panel/app.js', 'scripts/routerkit_panel.py'}))
        # Validation happens before candidate imports; use the existing synthetic
        # signed-envelope fixture metadata and add a partial panel record.
        with tempfile.TemporaryDirectory(prefix='routerkit-panel-package-') as temporary:
            value = package.build(SCRIPTS.parent, Path(temporary), version='1.0.0', sequence=1,
                expires=int(time.time())+1000, source_commit='a'*40,
                package_url='https://github.com/AlexMyln/netcraze-xray-routerkit/releases/download/synthetic/routerkit.tar')
            old = copy.deepcopy(value)
            for name in package.PANEL_FILES:
                old['files'].pop(name)
            package.validate_metadata(c.encode(old))
            value['files'].pop('assets/panel/style.css')
            self.error('PANEL_FILES_INCOMPLETE', lambda: package.validate_metadata(c.encode(value)))

    def test_web_asset_allowlist_is_exact(self):
        for name in ('assets/panel/index.html', 'assets/panel/app.js', 'assets/panel/style.css'):
            self.assertTrue(package.allowed_content(name))
        for name in ('assets/panel/private.json', 'assets/panel/../app.js', 'assets/panel/nested/app.js', 'assets/panel/config.secret', '/assets/panel/app.js'):
            self.assertFalse(package.allowed_content(name))

class GenerationTests(unittest.TestCase):
    def setUp(self):
        self.fixture = tuples.TupleTests(); self.fixture.setUp(); self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.root
        self.original = c.active(self.root)[0]
        self.a = self.stage('A', 1)
        self.b = self.stage('B', 2)
        self.fixture.put(c.ACTIVE, c.encode(self.a))
        self.before = update.snapshot(self.root)
        self.after = dict(self.before)
        self.after[c.ACTIVE] = (c.encode(self.b), 0o600)
        c.mkdir(self.root, self.root / 'bin')
        (self.root / 'bin/python3').symlink_to(sys.executable)
    def stage(self, marker, sequence):
        with tempfile.TemporaryDirectory(prefix='routerkit-generation-') as temporary:
            source = Path(temporary)
            data = ('import json\nprint(json.dumps({"generation":%r}))\n' % marker).encode()
            (source / 'scripts').mkdir(); (source / 'scripts/routerkit.py').write_bytes(data); (source / 'scripts/routerkit.py').chmod(0o600)
            files = {'scripts/routerkit.py': {'sha256': c.digest(data), 'size': len(data), 'mode': 0o600}}
            identity, path = update.stage_generation(self.root, source, files)
        return dict(self.original, files=files, release=identity, version='1.0.' + str(sequence), sequence=sequence)
    def fresh_dispatch(self):
        # Tests inject a temporary target only in this private runner; production
        # frozen ABI and root/USB gates have byte-identical source.
        code = '''import sys\nfrom pathlib import Path\nsys.path.insert(0,sys.argv[1])\nimport routerkit_control as c\nroot=Path(sys.argv[2]);P=Path\nc.Path=lambda value:P(value) if str(value)!="/opt" else root\nc.require_target=lambda *a,**k:c.decode(c.read(root/c.ACTIVE)[0])["storage"]\nc.dispatch(["cli","panel","status"])\n'''
        result = subprocess.run([sys.executable, '-I', '-B', '-c', code, str(SCRIPTS), str(self.root)], capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)
    def test_fresh_dispatch_uses_new_generation_after_commit(self):
        self.assertEqual(self.fresh_dispatch()['generation'], 'A')
        self.assertEqual(update.execute(self.root, self.before, self.after, self.root / c.RELEASES / self.b['release'], self.fixture.runtime), 'UPDATED')
        self.assertEqual(self.fresh_dispatch()['generation'], 'B')
    def test_before_commit_recovery_happens_before_next_import(self):
        journal = c.checkpoint(self.root, self.before, self.after, was_running=False)
        journal['phase'] = 'mutating'; c.publish(self.root, self.root / c.JOURNAL, c.encode(journal))
        c.write_side(self.root, journal, 'after', schedules=False)
        with self.fixture.recovery_adapter():
            c.recover(self.root, boot=True)
        self.assertEqual(self.fresh_dispatch()['generation'], 'A')
    def test_committed_recovery_goes_forward_then_fresh_import(self):
        journal = c.checkpoint(self.root, self.before, self.after, was_running=False)
        journal['phase'] = 'committed'; c.publish(self.root, self.root / c.JOURNAL, c.encode(journal))
        with self.fixture.recovery_adapter():
            c.recover(self.root, boot=True)
        self.assertEqual(self.fresh_dispatch()['generation'], 'B')
    def test_explicit_rollback_switches_back_to_old_generation_fresh_process(self):
        update.execute(self.root, self.before, self.after, self.root / c.RELEASES / self.b['release'], self.fixture.runtime)
        with self.fixture.recovery_adapter():
            self.assertEqual(update.rollback(self.root, self.fixture.runtime), 'ROLLED_BACK')
        self.assertEqual(self.fresh_dispatch()['generation'], 'A')

if __name__ == '__main__':
    unittest.main()
