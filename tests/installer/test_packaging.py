"""Inspect the real PyInstaller archive contract; no test modules in artifacts."""
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import hashlib
import json
import tarfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("installer_packaging", ROOT / "desktop/packaging/build.py")
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)
smoke_spec = importlib.util.spec_from_file_location("installer_smoke", ROOT / "desktop/packaging/smoke.py")
smoke = importlib.util.module_from_spec(smoke_spec)
smoke_spec.loader.exec_module(smoke)
archive_spec = importlib.util.spec_from_file_location("installer_archive", ROOT / "desktop/packaging/archive.py")
portable = importlib.util.module_from_spec(archive_spec)
archive_spec.loader.exec_module(portable)
AVAILABLE = importlib.util.find_spec("PyInstaller") is not None


class PayloadTests(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "Linux portable mode preservation")
    def test_linux_archive_preserves_exec_bit_and_rejects_manifest_drift(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "source"
            app = source / "RouterKit-Installer"
            app.mkdir(parents=True)
            executable = app / "RouterKit-Installer"
            executable.write_bytes(b"synthetic ELF placeholder")
            executable.chmod(0o755)
            records = {"RouterKit-Installer": {"sha256": hashlib.sha256(executable.read_bytes()).hexdigest(), "size": executable.stat().st_size}}
            (source / "artifact-manifest.json").write_text(json.dumps({"files": records}))
            result = portable.archive(source, root / "output")
            with tarfile.open(result) as tar:
                member = tar.getmember("RouterKit-Installer/RouterKit-Installer")
                self.assertEqual(member.mode, 0o755)
                self.assertEqual(member.uid, 0)
            executable.write_bytes(b"changed")
            with self.assertRaisesRegex(RuntimeError, "ARTIFACT_CONTENT_CHANGED"):
                portable.archive(source, root / "other-output")
    def test_linux_close_uses_normal_window_manager_event(self):
        with patch.object(smoke.subprocess, "run") as run:
            smoke.linux_close("123")
            self.assertEqual([call.args[0] for call in run.call_args_list], [
                ["xdotool", "windowactivate", "--sync", "123"],
                ["xdotool", "key", "--clearmodifiers", "alt+F4"]])

    def test_linux_window_excludes_hidden_qt_helper_and_binds_pid(self):
        with patch.object(smoke.subprocess, "run") as run:
            smoke.linux_window(123)
            self.assertEqual(run.call_args.args[0], ["xdotool", "search", "--all", "--onlyvisible", "--pid", "123", "--name", "^RouterKit Installer$"])
    def test_payload_names_exclude_private_and_operator_copy_inputs(self):
        for value in ("tests/installer/synthetic.py", "scripts/routerkit_home 2.py", "generated/03_inbounds.json", "desktop/receipt.json"):
            self.assertFalse(build.allowed(value))
        self.assertTrue(build.allowed("scripts/routerkit_first_install.py"))

    def test_private_files_are_rejected_before_archive_inspection(self):
        for name in ("tests/example.txt", "generated/example.json", "private.key", "receipt.json"):
            with tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"synthetic")
                with self.assertRaisesRegex(RuntimeError, "ARTIFACT_"):
                    build.audit(root)

    def test_default_preview_cannot_publish_an_authority_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / '_internal/provisioning').mkdir(parents=True)
            (root / '_internal/install-bundle.json').write_text(json.dumps({'production_provisioned': False}))
            with self.assertRaisesRegex(RuntimeError, 'ARTIFACT_UNPROVISIONED_AUTHORITY_REJECTED'):
                build.audit(root)


@unittest.skipUnless(AVAILABLE, "PyInstaller is supplied by desktop build CI")
class ArchiveTests(unittest.TestCase):
    def test_archive_is_selected_by_exact_type_not_unstable_name(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / ("RouterKit-Installer.exe" if os.name == "nt" else "RouterKit-Installer")).write_bytes(b"synthetic executable")
            reader = Mock()
            reader.toc = {"PYZ-00.pyz": (0, 0, 0, 0, "z")}
            reader.open_embedded_archive.return_value = SimpleNamespace(toc={"routerkit_installer.gui": ()})
            with patch("PyInstaller.archive.readers.CArchiveReader", return_value=reader):
                result = build.audit(root)
                self.assertEqual(len(result), 1)
                reader.open_embedded_archive.assert_called_once_with("PYZ-00.pyz")
                reader.open_embedded_archive.return_value = SimpleNamespace(toc={"tests.installer.synthetic": ()})
                with self.assertRaisesRegex(RuntimeError, "ARTIFACT_TEST_MODULE_REJECTED"):
                    build.audit(root)
                reader.toc["second.pyz"] = (0, 0, 0, 0, "z")
                with self.assertRaisesRegex(RuntimeError, "ARTIFACT_PYTHON_ARCHIVE_REQUIRED"):
                    build.audit(root)


if __name__ == "__main__":
    unittest.main()
