"""Actual Qt widgets/interactions on the OS executing this suite.

No screenshot-as-UI, hardcoded progress or production preview switch. macOS runs
are development QA only. CI runs these tests on Windows and Linux/Xvfb.
"""
import http.client
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from .synthetic import Server, Transport, USER, SECRET
from routerkit_installer.private import Store
from tests.json_sources import outbound

try:
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    from routerkit_installer.gui import Wizard
except ImportError:
    QApplication = None


@unittest.skipIf(QApplication is None, "Qt GUI dependencies are installed by desktop build CI")
class GuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        # Synthetic router tests supply their own address; OS discovery is
        # exercised by the separate packaged-window smoke, once per build.
        gateway = patch('routerkit_installer.gui.default_gateway', return_value='')
        gateway.start()
        self.addCleanup(gateway.stop)
        self.tmp = tempfile.TemporaryDirectory(prefix="routerkit-gui-test-")
        self.addCleanup(self.tmp.cleanup)
        self.server = Server(Path(self.tmp.name) / "router")
        self.addCleanup(self.server.close)
        self.opened = []
        self.window = Wizard(store=Store(Path(self.tmp.name) / "desktop"),
            transport_factory=lambda *a, **kw: Transport(self.server, *a, **kw), opener=self.opened.append)
        self.window.show()
        self.addCleanup(self.close_window)
        QTest.qWait(50)

    def wait(self, condition, timeout=15):
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            self.app.processEvents()
            if condition():
                return
            # app.exec() releases the GIL while idle. Let the local Python
            # server/worker progress here too, including on Windows runners.
            time.sleep(.005)
        self.fail("GUI expected state timed out: " + self.window.error.text())

    def close_window(self):
        if self.window.engine:
            self.window.engine.cancel.set()
        end = time.monotonic() + 15
        while self.window.task and self.window.task.isRunning() and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(.005)
        self.app.processEvents()
        self.window.close()
        self.app.processEvents()

    def idle(self):
        self.wait(lambda: self.window.task is None or not self.window.task.isRunning())
        self.app.processEvents()

    def capture(self, name):
        output = os.environ.get("ROUTERKIT_QA_OUTPUT")
        if output:
            path = Path(output)
            path.mkdir(parents=True, exist_ok=True)
            self.window.grab().save(str(path / (name + ".png")))

    def login(self):
        self.window.address.setText("http://192.168.1.1")
        self.window.login.setText(USER)
        self.window.password.setText(SECRET)
        QTest.mouseClick(self.window.connect_button, Qt.LeftButton)
        self.wait(lambda: self.window.pages.currentIndex() == 1)
        self.idle()

    def test_actual_wizard_complete_and_panel_assets_handoff(self):
        self.capture("01-login-light")
        QTest.mouseClick(self.window.theme, Qt.LeftButton)
        self.capture("02-login-dark")
        self.login()
        self.assertEqual(self.window.password.text(), "")
        self.assertIn("Синтетический", self.window.notice.text())
        self.assertEqual(self.window.disks.currentIndex(), 0)
        self.window.disks.setCurrentIndex(1)
        self.idle()
        self.window.erase.setChecked(True)
        self.window.reboot.setChecked(True)
        self.capture("03-storage")
        QTest.mouseClick(self.window.findChild(__import__("PySide6.QtWidgets", fromlist=["QPushButton"]).QPushButton, "confirm-storage"), Qt.LeftButton)
        self.wait(lambda: self.window.pages.currentIndex() == 2)
        self.idle()
        self.window.source_input.setText(json.dumps([outbound(tag="One"), outbound(tag="Two", shape="flat", host="second.example")]))
        self.window.inspect_source()
        self.wait(lambda: self.window.nodes.count() == 2)
        self.idle()
        self.window.nodes.item(0).setCheckState(Qt.Checked)
        self.window.nodes.item(1).setCheckState(Qt.Checked)
        self.window.devices.item(0).setCheckState(Qt.Checked)
        self.window.panel_password.setText("fixture-" + "panel-access")
        self.capture("04-source-selection")
        QTest.mouseClick(self.window.apply_button, Qt.LeftButton)
        self.wait(lambda: self.window.pages.currentIndex() == 4)
        self.idle()
        self.assertEqual(self.window.report["result"], "SYNTHETIC_COMPLETE")
        self.assertEqual(self.window.source_input.text(), "")
        self.assertEqual(self.window.panel_password.text(), "")
        self.assertIsNone(self.window.source.payload)
        self.capture("05-complete")
        QTest.mouseClick(self.window.open_button, Qt.LeftButton)
        self.assertEqual(len(self.opened), 1)
        self.assertEqual(self.opened[0].port(), self.server.port)
        connection = http.client.HTTPConnection("127.0.0.1", self.server.port)
        connection.request("GET", "/")
        response = connection.getresponse()
        self.assertEqual(response.status, 200)
        self.assertIn(b"RouterKit", response.read())
        connection.close()

    def test_erase_never_prechecked_and_errors_keep_secrets_hidden(self):
        self.login()
        self.assertFalse(self.window.erase.isChecked())
        self.assertFalse(self.window.reboot.isChecked())
        self.window.confirm_storage()
        self.idle()
        self.assertIn("Подтвердите", self.window.error.text())
        self.assertEqual(self.server.router.state["calls"], [])
        self.assertNotIn(SECRET, self.window.error.text())


if __name__ == "__main__":
    unittest.main()
