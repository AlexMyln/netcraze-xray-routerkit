"""Bounded CI test runner. Not included in the public installer executable."""
import faulthandler
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

faulthandler.enable()
faulthandler.dump_traceback_later(180, exit=True)
try:
    names = ["core", "native", "seed", "native_install", "seed_channel", "seed_service", "provisioning", "native_stages", "gui", "native_gui", "packaging"]
    suite = unittest.defaultTestLoader.loadTestsFromNames(["tests.installer.test_" + name for name in names])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
finally:
    faulthandler.cancel_dump_traceback_later()
raise SystemExit(0 if result.wasSuccessful() else 1)
