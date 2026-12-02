"""Inspect the real PyInstaller archive contract; no test modules in artifacts."""
import importlib.util
import os
from pathlib import Path
import sys
import subprocess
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
seed_spec = importlib.util.spec_from_file_location("installer_seed_build", ROOT / "desktop/packaging/seed.py")
seed_build = importlib.util.module_from_spec(seed_spec)
seed_spec.loader.exec_module(seed_build)
AVAILABLE = importlib.util.find_spec("PyInstaller") is not None


class PayloadTests(unittest.TestCase):
    def test_delivery_uses_committed_blobs_from_git_clean_crlf_checkout(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            def git(*args):
                return subprocess.check_output(['git', *args], cwd=root, stderr=subprocess.DEVNULL)
            git('init', '-q')
            git('config', 'user.name', 'RouterKit Test')
            git('config', 'user.email', "163651322+AlexMyln@users.noreply.github.com")
            git('config', 'core.autocrlf', 'true')
            names = ['scripts/routerkit.py', 'scripts/routerkit_first_install.py',
                     'scripts/routerkit_control.py', 'manifests/xray-artifacts.json']
            auxiliary = ['desktop/seed/start', 'desktop/requirements.lock', 'manifests/entware-seed.json']
            for name in names + auxiliary:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b'canonical-fixture\n')
            git('add', '--', *names, *auxiliary)
            git('commit', '-q', '-m', 'Synthetic committed byte fixture')
            expected = {name: git('show', 'HEAD:' + name) for name in names + auxiliary}
            (root / 'scripts/operator.py').write_bytes(b'untracked operator fixture\n')
            for name in names + auxiliary:
                (root / name).write_bytes(b'canonical-fixture\r\n')
            self.assertEqual(subprocess.run(['git', 'diff', '--quiet', 'HEAD', '--'], cwd=root).returncode, 0)
            for owner in (build, seed_build):
                with self.subTest(owner=owner.__name__), patch.object(owner, 'ROOT', root):
                    if owner is build:
                        destination = root / 'delivery'
                        records = owner.payload(destination)
                        delivered = {name: (destination / name).read_bytes() for name in records}
                    else:
                        delivered = owner.public_runtime()
                    expected_names = set(names) | ({'manifests/entware-seed.json'} if owner is build else set())
                    self.assertEqual(set(delivered), expected_names)
                    self.assertEqual(owner.committed_files(auxiliary, owner.source_commit(root)),
                                     {name: expected[name] for name in auxiliary})
                    for name, data in delivered.items():
                        self.assertEqual(data, expected[name])
                        self.assertEqual((root / name).read_bytes(), b'canonical-fixture\r\n')

    def test_replace_refs_cannot_substitute_committed_pin_or_delivery(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            def git(*args, data=None):
                return subprocess.check_output(['git', *args], cwd=root, input=data, stderr=subprocess.DEVNULL)
            git('init', '-q')
            git('config', 'user.name', 'RouterKit Test')
            git('config', 'user.email', "163651322+AlexMyln@users.noreply.github.com")
            git('config', 'core.autocrlf', 'false')
            names = ['scripts/routerkit.py', 'scripts/routerkit_first_install.py',
                     'scripts/routerkit_control.py', 'manifests/xray-artifacts.json']
            original = b'canonical source fixture\n'
            substituted = b'replacement source fixture\n'
            for name in names:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(original)
            git('add', '--', *names)
            git('commit', '-q', '-m', 'Synthetic immutable source')
            head = git('rev-parse', 'HEAD').decode().strip()
            original_blob = git('rev-parse', 'HEAD:' + names[0]).decode().strip()
            replacement_blob = git('hash-object', '-w', '--stdin', data=substituted).decode().strip()
            git('update-index', '--cacheinfo', '100644', replacement_blob, names[0])
            tree = git('write-tree').decode().strip()
            replacement_commit = git('commit-tree', tree, '-p', head, '-m', 'Synthetic replacement').decode().strip()
            (root / names[0]).write_bytes(substituted)
            git('replace', head, replacement_commit)
            # This forged tree is Git-clean only when replacement refs are honored.
            self.assertEqual(subprocess.run(['git', 'diff', '--quiet', 'HEAD', '--'], cwd=root).returncode, 0)
            for owner in (build, seed_build):
                with self.subTest(owner=owner.__name__, boundary='dirty-original-tree'):
                    with self.assertRaisesRegex(Exception, 'COMMITTED_SOURCE_REQUIRED'):
                        owner.source_commit(root)
            git('--no-replace-objects', 'read-tree', head)
            (root / names[0]).write_bytes(original)
            for boundary in ('commit', 'blob'):
                if boundary == 'blob':
                    git('replace', '-d', head)
                    git('replace', original_blob, replacement_blob)
                self.assertEqual(git('show', head + ':' + names[0]), substituted)
                for owner in (build, seed_build):
                    with self.subTest(owner=owner.__name__, boundary=boundary), patch.object(owner, 'ROOT', root):
                        self.assertEqual(owner.source_commit(root), head)
                        self.assertEqual(owner.committed_files([names[0]], head)[names[0]], original)
                        if owner is build:
                            destination = root / ('delivery-' + boundary)
                            delivered = owner.payload(destination)
                            self.assertEqual((destination / names[0]).read_bytes(), original)
                        else:
                            delivered = owner.public_runtime()
                            self.assertEqual(delivered[names[0]], original)
                        self.assertEqual(set(delivered), set(names))

    def test_builders_reject_uncommitted_source_but_preserve_untracked_operator_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            def git(*args):
                return subprocess.check_output(["git", *args], cwd=root, stderr=subprocess.DEVNULL).decode().strip()
            git("init", "-q")
            tracked = root / "source.py"
            tracked.write_text("committed\n")
            git("add", "source.py")
            git("config", "user.name", "RouterKit Test")
            git("config", "user.email", "163651322+AlexMyln@users.noreply.github.com")
            git("commit", "-q", "-m", "Synthetic source pin")
            expected = git("rev-parse", "HEAD")
            (root / "operator 2.py").write_text("preserved\n")
            for owner in (build, seed_build):
                self.assertEqual(owner.source_commit(root), expected)
                tracked.write_text("uncommitted\n")
                with self.assertRaisesRegex(Exception, "COMMITTED_SOURCE_REQUIRED"):
                    owner.source_commit(root)
                git("add", "source.py")
                with self.assertRaisesRegex(Exception, "COMMITTED_SOURCE_REQUIRED"):
                    owner.source_commit(root)
                tracked.write_text("committed\n")
                git("add", "source.py")
                self.assertEqual(owner.source_commit(root), expected)
            self.assertEqual((root / "operator 2.py").read_text(), "preserved\n")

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
