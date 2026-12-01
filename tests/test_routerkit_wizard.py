import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class RemovedWizardTests(unittest.TestCase):
    def test_legacy_entry_point_rejects_before_input_or_writes(self):
        script = Path(__file__).resolve().parents[1] / "scripts/routerkit-wizard.py"
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "profiles.json"
            result = subprocess.run([sys.executable, str(script), "--profiles", str(target)],
                                    input="ignored", capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 2)
            self.assertIn("removed", result.stderr)
            self.assertFalse(target.exists())
