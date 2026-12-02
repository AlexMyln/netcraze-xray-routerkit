"""Real Qt through the native/seed transport, no legacy fixture RPC path."""
import functools
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from .native_lab import NativeLab, USER, SECRET, x509, load_fixture
from routerkit_installer.private import Store
from routerkit_installer.native_stages import NativeStages
from tests.json_sources import outbound

try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QPushButton
    from routerkit_installer.gui import Wizard
except ImportError:
    QApplication = None


@unittest.skipUnless(QApplication is not None and x509 is not None, 'desktop pinned GUI/crypto dependencies')
class NativeGuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        # Reopened synthetic windows must not launch host PowerShell discovery.
        gateway = patch('routerkit_installer.gui.default_gateway', return_value='')
        gateway.start()
        self.addCleanup(gateway.stop)
        self.tmp = tempfile.TemporaryDirectory(prefix='routerkit-native-gui-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.lab = NativeLab(self.root)
        self.addCleanup(self.lab.close)
        self.opened = []
        self.windows = []
        self.window = self.new_window()
        self.addCleanup(self.close_windows)

    def new_window(self, *, provision=True):
        kwargs = {}
        if provision:
            kwargs['provisioning_loader'] = lambda _: load_fixture(self.root / 'release')
        w = Wizard(store=Store(self.root / 'desktop'), transport_factory=self.lab.wire,
                   opener=self.opened.append, stage_factory=functools.partial(NativeStages, timeout=3, interval=.02), **kwargs)
        self.windows.append(w)
        w.show()
        QTest.qWait(30)
        return w

    def wait(self, predicate, timeout=20):
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            self.app.processEvents()
            if predicate():
                return
            # The real app.exec() releases Python's GIL between UI events.
            # A QTest polling loop must likewise let local HTTPS server threads
            # run, especially on macOS; otherwise hundreds of reads starve.
            time.sleep(.005)
        self.fail('Native GUI state timed out: ' + self.window.error.text())

    def idle(self):
        self.wait(lambda: self.window.task is None or not self.window.task.isRunning())
        self.app.processEvents()

    def login(self, page=1):
        self.window.address.setText('https://192.168.1.1')
        self.window.login.setText(USER)
        self.window.password.setText(SECRET)
        QTest.mouseClick(self.window.connect_button, Qt.LeftButton)
        self.wait(lambda: self.window.pages.currentIndex() == page)
        self.idle()

    def choose(self):
        self.login()
        self.assertEqual(self.window.disks.count(), 3)  # placeholder + two USBs; internal flash excluded
        self.assertEqual(self.lab.mutations, [])
        self.window.disks.setCurrentIndex(1)
        self.idle()
        self.window.erase.setChecked(True)
        self.window.reboot.setChecked(True)
        QTest.mouseClick(self.window.findChild(QPushButton, 'confirm-storage'), Qt.LeftButton)
        self.wait(lambda: self.window.pages.currentIndex() == 2)
        self.idle()
        self.window.source_input.setText(json.dumps([outbound(tag='One'), outbound(tag='Two', shape='flat', host='second.example')]))
        self.window.inspect_source()
        self.wait(lambda: self.window.nodes.count() == 2)
        self.idle()
        for i in range(2):
            self.window.nodes.item(i).setCheckState(Qt.Checked)
        self.window.devices.item(0).setCheckState(Qt.Checked)
        self.window.panel_password.setText('synthetic-panel-password')

    def close_windows(self):
        for window in self.windows:
            if window.engine:
                window.engine.cancel.set()
            end = time.monotonic() + 15
            while window.task and window.task.isRunning() and time.monotonic() < end:
                self.app.processEvents()
                time.sleep(.005)
            window.close()
            self.app.processEvents()

    def test_native_gui_full_path_and_fresh_window_handoff_after_seed_retirement(self):
        self.choose()
        QTest.mouseClick(self.window.theme, Qt.LeftButton)
        QTest.mouseClick(self.window.apply_button, Qt.LeftButton)
        self.wait(lambda: self.window.pages.currentIndex() == 4)
        self.idle()
        self.assertEqual(self.window.report['result'], 'SYNTHETIC_COMPLETE')
        self.assertIn(self.lab.fingerprint, self.window.final_text.text())
        self.assertTrue(self.lab.retired)
        QTest.mouseClick(self.window.open_button, Qt.LeftButton)
        self.assertEqual(self.opened[-1].toString(), 'https://127.0.0.1:8443')
        self.assertEqual(self.window.password.text(), '')
        self.assertIsNone(self.window.source.payload)
        self.window.close()
        self.window = self.new_window()
        self.login(page=4)
        self.assertIn('Синтетический стенд', self.window.notice.text())
        self.assertEqual(self.lab.mutations.count('format'), 1)
        self.assertEqual(self.lab.mutations.count('reboot'), 1)

    def test_registered_client_read_is_off_gui_thread(self):
        main = threading.get_ident()
        reads = []
        original = NativeStages.devices
        def devices(adapter):
            reads.append(threading.get_ident())
            return original(adapter)
        with patch.object(NativeStages, 'devices', devices):
            self.login()
        self.assertTrue(reads)
        self.assertTrue(all(identifier != main for identifier in reads))
        self.assertEqual(self.lab.mutations, [])

    def test_pending_seed_job_survives_cancel_and_window_restart_without_source_repost(self):
        release = threading.Event()
        self.lab.jobs.gates['runtime'] = release
        self.addCleanup(release.set)
        self.choose()
        QTest.mouseClick(self.window.apply_button, Qt.LeftButton)
        self.wait(lambda: any(r['action'] == 'runtime' for r in self.lab.jobs.records.values()))
        QTest.mouseClick(self.window.cancel_button, Qt.LeftButton)
        self.idle()
        self.window.close()
        self.window = self.new_window()
        self.login(page=2)
        self.assertIsNone(self.window.candidate)
        self.assertFalse(self.window.devices.isEnabled())
        release.set()
        self.window.panel_password.setText('synthetic-panel-password')
        QTest.mouseClick(self.window.apply_button, Qt.LeftButton)
        self.wait(lambda: self.window.pages.currentIndex() == 4)
        self.idle()
        self.assertEqual(sum(r['action'] == 'runtime' for r in self.lab.jobs.records.values()), 1)
        self.assertEqual(self.lab.mutations.count('format'), 1)

    def test_mounted_usb_plan_is_visible_before_single_erase_confirmation(self):
        self.lab.media['Media0']['partition'] = {'Partition1': {'id': 'Partition1', 'uuid': 'AABBCCDDEEFF0011',
            'fstype': 'ntfs', 'state': 'MOUNTED', 'used-by': []}}
        self.choose()
        text = self.window.storage_plan_label.toPlainText()
        for value in ('AABBCCDDEEFF0011', 'SWAP + EXT4', 'SYNTHETIC-USB-ONE', 'MOUNTED'):
            self.assertIn(value, text)
        self.assertTrue(self.window.storage_plan_label.isReadOnly())
        self.assertEqual(self.lab.mutations, [])
        self.assertEqual(self.window.engine.receipt()['storage_plan']['partitions'][0]['uuid'], 'AABBCCDDEEFF0011')
        QTest.mouseClick(self.window.apply_button, Qt.LeftButton)
        self.wait(lambda: self.window.pages.currentIndex() == 4)
        self.idle()
        self.assertEqual(self.lab.mutations.count('storage-unmount'), 1)
        self.assertEqual(self.lab.mutations.count('format'), 1)

    def test_certificate_review_rejects_before_factory_until_independent_confirmation(self):
        from .test_native_install import NativeInstallTests
        from routerkit_installer.native_tls import Certificate
        from routerkit_installer.errors import InstallError
        from unittest.mock import Mock
        fixture = NativeInstallTests('test_scoped_leaf_pin_is_checked_before_any_auth_or_native_request')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        cert = Certificate.read('https://192.168.1.1', Path(fixture.tmp.name) / 'test.crt')
        self.window.address.setText(cert.origin)
        self.window.review_certificate(cert)
        self.assertIn(cert.sha256, self.window.certificate_note.text())
        self.assertFalse(self.window.certificate_confirm.isChecked())
        self.window.factory = Mock(side_effect=InstallError('AUTH_REJECTED'))
        self.window.connect_router()
        self.idle()
        self.window.factory.assert_not_called()
        self.assertEqual(self.lab.mutations, [])
        self.window.certificate_confirm.setChecked(True)
        self.window.connect_router()
        self.idle()
        self.window.factory.assert_called_once()
        self.assertEqual(self.window.tls_trust.load(cert.origin), cert)
        self.assertIsNone(self.window.tls_trust.store.read()['identity'])
        self.assertNotIn(SECRET, self.window.tls_trust.store.path('receipt.json').read_text())

    def test_uppercase_https_reuses_saved_leaf_pin_and_authenticated_identity(self):
        from .test_native_install import NativeInstallTests, VERSION, IDENTIFICATION, TARGET
        from routerkit_installer.native import Native
        from routerkit_installer.native_tls import Certificate
        from routerkit_installer.errors import InstallError
        from unittest.mock import Mock
        fixture = NativeInstallTests('test_scoped_leaf_pin_is_checked_before_any_auth_or_native_request')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        cert = Certificate.read('https://192.168.1.1', Path(fixture.tmp.name) / 'test.crt')
        self.window.tls_trust.enroll(cert, confirmed=True)
        made = []
        def factory(endpoint, **kwargs):
            wire = Native(endpoint, **kwargs)
            wire.login = lambda *_: setattr(wire, 'authenticated', True)
            wire.read = lambda kind: VERSION if kind == 'version' else IDENTIFICATION
            made.append((endpoint, wire))
            return wire
        initial = factory(cert.origin, certificate=cert)
        initial.authenticated = True
        self.window.tls_trust.bind(initial)
        self.assertEqual(self.window.tls_trust.store.read()['identity'], TARGET['identity_sha256'])
        self.window.factory = Mock(side_effect=factory)
        self.window.provisioning_loader = Mock(side_effect=InstallError('RELEASE_PROVISIONING_REQUIRED'))
        self.window.address.setText('HTTPS://192.168.1.1:443/')
        self.window.connect_router()
        self.idle()
        self.window.factory.assert_called_once()
        self.assertEqual(made[-1][0], cert.origin)
        self.assertEqual(made[-1][1].certificate_sha256, cert.sha256)
        self.assertEqual(made[-1][1].expected_identity, TARGET['identity_sha256'])
        for endpoint in ('HTTPS://192.168.1.2', 'HTTPS://192.168.1.1:8443'):
            self.window.address.setText(endpoint)
            self.window.connect_router()
            self.idle()
        self.window.factory.assert_called_once()  # changed scope never constructs another wire
        self.assertEqual(self.lab.mutations, [])

    def test_unprovisioned_public_gui_is_diagnostic_and_never_writes(self):
        self.window.close()
        self.window = self.new_window(provision=False)
        self.window.address.setText('https://192.168.1.1')
        self.window.login.setText(USER)
        self.window.password.setText(SECRET)
        QTest.mouseClick(self.window.connect_button, Qt.LeftButton)
        self.idle()
        self.assertIn('Запись закрыта', self.window.error.text())
        self.assertIsNone(self.window.engine)
        self.assertEqual(self.lab.mutations, [])


if __name__ == '__main__':
    unittest.main()
