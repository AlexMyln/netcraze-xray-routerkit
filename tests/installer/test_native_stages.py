import copy
import http.client
import json
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import unittest

from .native_lab import NativeLab, USER, SECRET, CLIENT_REF, x509, load_fixture
from routerkit_installer.native_stages import NativeStages
from routerkit_installer.private import Store
from routerkit_installer.core import Installer, STAGES
from routerkit_installer.source import Source
from routerkit_installer.errors import InstallError
from tests.json_sources import outbound


@unittest.skipUnless(x509, 'desktop pinned crypto dependencies')
class NativeStageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='routerkit-native-lab-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.lab = NativeLab(self.root)
        self.addCleanup(self.lab.close)
        self.store = Store(self.root / 'desktop')
        self.payload = json.dumps([outbound(tag='One'), outbound(tag='Two', shape='flat', host='second.example')])
        source = Source()
        candidate = source.inspect('json', self.payload)
        self.selection = source.selected(candidate['candidate_id'], [1, 2])
        self.params = {'devices': [{'device': CLIENT_REF, 'slot': 1, 'confirm': True, 'normal_path': 'current'}],
                       'panel_password': 'synthetic-panel-password'}

    def engine(self, seed=None):
        wire = self.lab.wire()
        wire.login(USER, SECRET)
        transport = NativeStages(wire, self.store, seed or self.lab.seed, USER, SECRET, timeout=3, interval=.02)
        self.addCleanup(transport.close)
        return Installer(transport, self.store)

    def confirm(self, engine):
        value = engine.discover()
        engine.confirm(value, 'Media0', erase=True, components_reboot=True)

    def test_vertical_native_seed_path_runs_common_worker_and_tls_panel_handoff(self):
        core = self.engine()
        self.confirm(core)
        report = core.apply(self.selection, **self.params)
        self.assertEqual(report['result'], 'SYNTHETIC_COMPLETE')
        self.assertEqual(report['completed'], list(STAGES))
        self.assertEqual(self.lab.mutations.count('format'), 1)
        self.assertEqual(self.lab.mutations.count('components-commit'), 1)
        self.assertEqual(self.lab.mutations.count('reboot'), 1)
        self.assertEqual(self.lab.mutations.count('file-upload'), 2)
        self.assertTrue(self.lab.retired)
        self.assertEqual(self.lab.backend.state['native']['other'], 'Policy15')
        generated = json.loads((self.lab.backend.root / 'target-generated/04_outbounds.json').read_text())['outbounds']
        self.assertIn('vnext', generated[0]['settings'])
        self.assertIn('address', generated[1]['settings'])
        c = http.client.HTTPSConnection('127.0.0.1', 8443, context=ssl.create_default_context(cafile=str(self.lab.cert_path)))
        c.request('GET', '/')
        response = c.getresponse()
        self.assertEqual(response.status, 200)
        self.assertIn(b'RouterKit', response.read())
        c.close()
        for path in self.store.directory.rglob('*.json'):
            data = path.read_text()
            self.assertNotIn(self.payload, data)
            self.assertNotIn(SECRET, data)
            self.assertNotIn(self.params['panel_password'], data)

    def test_public_policy_rejects_synthetic_authority_before_confirmation_or_write(self):
        public_seed = load_fixture(self.root / 'release', model_hardware=False)
        core = self.engine(public_seed)
        with self.assertRaisesRegex(InstallError, 'EXACT_FIRMWARE_ACCEPTANCE_REQUIRED'):
            core.discover()
        self.assertEqual(self.lab.mutations, [])

    def test_disconnects_are_resolved_by_reads_without_repeated_mutation(self):
        for fault in ('components-commit', 'format', 'upload', 'runtime', 'reboot', 'native', 'panel', 'retire'):
            # One full journey per source-level fault, independent private target.
            # Create another lab only after closing this one's fixed TLS ports.
            if fault != 'components-commit':
                self.lab.close()
                self.lab = NativeLab(self.root / fault)
                self.addCleanup(self.lab.close)
                self.store = Store(self.root / ('desktop-' + fault))
            self.lab.drop = fault
            core = self.engine()
            self.confirm(core)
            self.assertEqual(core.apply(self.selection, **self.params)['result'], 'SYNTHETIC_COMPLETE', fault)
            self.assertEqual(self.lab.mutations.count('format'), 1, fault)
            self.assertEqual(self.lab.mutations.count('reboot'), 1, fault)
            self.assertEqual(len(self.lab.jobs.records), 4, fault)

    def test_fresh_process_resume_keeps_usb_and_immutable_scope_without_second_format(self):
        values = {'root': str(self.root), 'port': self.lab.native_server.server_port, 'desktop': str(self.store.directory),
                  'source': self.payload, 'password': self.params['panel_password'], 'crash_before': 'upload'}
        script = str(Path(__file__).with_name('native_resume_worker.py'))
        first = subprocess.run([sys.executable, script], input=json.dumps(values).encode(), capture_output=True, timeout=25)
        self.assertEqual(first.returncode, 23, first.stdout.decode() + first.stderr.decode())
        self.assertEqual(self.lab.mutations.count('format'), 1)
        values.pop('crash_before')
        second = subprocess.run([sys.executable, script], input=json.dumps(values).encode(), capture_output=True, timeout=25)
        self.assertEqual(second.returncode, 0, second.stdout.decode() + second.stderr.decode())
        self.assertEqual(json.loads(second.stdout)['result'], 'SYNTHETIC_COMPLETE')
        self.assertEqual(self.lab.mutations.count('format'), 1)
        # A third fresh process can hand off from the durable completion receipt
        # after the temporary seed listener has retired.
        third = subprocess.run([sys.executable, script], input=json.dumps(values).encode(), capture_output=True, timeout=25)
        self.assertEqual(third.returncode, 0, third.stdout.decode() + third.stderr.decode())
        self.assertEqual(self.lab.mutations.count('reboot'), 1)

    def test_cancel_before_upload_then_fresh_adapter_resumes_and_reauthenticates(self):
        core = self.engine()
        self.confirm(core)
        def stop(stage):
            if stage == 'upload':
                core.cancel.set()
        with self.assertRaisesRegex(InstallError, 'CANCELLED_AT_SAFE_BOUNDARY'):
            core.apply(self.selection, progress=stop, **self.params)
        self.assertEqual(self.lab.mutations.count('format'), 1)
        self.assertEqual(self.lab.mutations.count('file-upload'), 0)
        core.transport.close()
        fresh = self.engine()
        self.lab.session = 'expired-cookie'
        self.assertEqual(fresh.apply(self.selection, **self.params)['result'], 'SYNTHETIC_COMPLETE')
        self.assertEqual(self.lab.mutations.count('format'), 1)

    def test_reconnect_rejects_changed_router_identity_before_new_write(self):
        core = self.engine()
        self.confirm(core)
        self.lab.identification['mac'] = '02:00:00:00:00:63'
        self.lab.session = 'expired-cookie'
        with self.assertRaisesRegex(InstallError, 'TARGET_OR_USB_CHANGED'):
            core.apply(self.selection, **self.params)
        self.assertEqual(self.lab.mutations, [])

    def test_resume_rejects_usb_swap_and_missing_native_receipt_without_reformat(self):
        core = self.engine()
        self.confirm(core)
        def stop(stage):
            if stage == 'upload':
                core.cancel.set()
        with self.assertRaisesRegex(InstallError, 'CANCELLED_AT_SAFE_BOUNDARY'):
            core.apply(self.selection, progress=stop, **self.params)
        before = list(self.lab.mutations)
        self.lab.media['Media0']['serial'] = 'SYNTHETIC-REPLACEMENT'
        with self.assertRaisesRegex(InstallError, 'TARGET_OR_USB_CHANGED'):
            self.engine().apply(self.selection, **self.params)
        self.assertEqual(self.lab.mutations, before)
        self.lab.media['Media0']['serial'] = 'SYNTHETIC-USB-ONE'
        # A lost target-side/native outcome is not permission to initialize again.
        (self.store.directory / 'native/native.json').unlink()
        with self.assertRaises(InstallError):
            self.engine().apply(self.selection, **self.params)
        self.assertEqual(self.lab.mutations, before)


if __name__ == '__main__':
    unittest.main()
