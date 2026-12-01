import importlib.util
import os
import subprocess
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import routerkit_autostart as autostart
import routerkit_autostart_fd as fdscan


class FakeScanner:
    def __init__(self, entries):
        self.entries = list(entries)

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return None

    def __iter__(self):
        return iter(self.entries)


class AutostartFdScannerTests(unittest.TestCase):
    def test_accepts_xray_like_process_with_more_than_729_descriptors(self):
        with tempfile.TemporaryDirectory() as directory:
            proc = Path(directory)
            fd_dir = proc / "4321" / "fd"
            fd_dir.mkdir(parents=True)
            for index in range(800):
                (fd_dir / str(index)).symlink_to("/dev/null")
            expected = {"9001", "9002", "9003"}
            for offset, inode in enumerate(sorted(expected), start=800):
                (fd_dir / str(offset)).symlink_to("socket:[{}]".format(inode))

            observed = fdscan.socket_inodes_for_pid(proc, 4321)

        self.assertEqual(observed, expected)

    def test_scan_remains_fail_closed_above_explicit_bound(self):
        entries = [SimpleNamespace(path="/proc/fake/fd/{}".format(index)) for index in range(fdscan.MAX_PID_FD_ENTRIES + 1)]
        with mock.patch.object(fdscan.os, "scandir", return_value=FakeScanner(entries)):
            with mock.patch.object(fdscan.os, "readlink", return_value="/dev/null") as readlink:
                observed = fdscan.socket_inodes_for_pid(Path("/proc"), 4321)

        self.assertIsNone(observed)
        self.assertEqual(readlink.call_count, fdscan.MAX_PID_FD_ENTRIES)

    def test_core_always_uses_bounded_scanner_without_entrypoint_import(self):
        self.assertIs(autostart._socket_inodes_for_pid, fdscan.socket_inodes_for_pid)

    def test_fresh_standalone_worker_and_installed_bundle_verify_high_fd(self):
        # Fresh interpreters never import the CLI shim or any test modules.
        # Check the actual verifier as reached by the standalone cron worker.
        from routerkit_subscription import BUNDLE
        from tests.test_routerkit_autostart import build_synthetic_runtime
        code = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import routerkit_subscription as worker
import routerkit_autostart as core
from routerkit_autostart_fd import socket_inodes_for_pid, MAX_PID_FD_ENTRIES
assert MAX_PID_FD_ENTRIES == 4096
assert core._socket_inodes_for_pid is socket_inodes_for_pid
paths = core.AutostartPaths(Path(sys.argv[2]))
result = worker.verify_runtime(paths, proc_root=Path(sys.argv[3]))
assert result.ok == (sys.argv[4] == 'pass'), result.messages
assert 'routerkit_autostart_public_entrypoint_test' not in sys.modules
"""
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            bundle = base / "bundle"
            bundle.mkdir()
            for name in BUNDLE:
                shutil.copy2(SCRIPTS / name, bundle / name)
            opt, proc = build_synthetic_runtime(base / "runtime")
            fd_dir = proc / "4321/fd"
            for index in range(3, 801):
                (fd_dir / str(index + 10)).symlink_to("/dev/null")
            for count, expected in ((801, "pass"), (4096, "pass"), (4097, "fail")):
                for index in range(len(list(fd_dir.iterdir())), count):
                    (fd_dir / str(index + 10)).symlink_to("/dev/null")
                for scripts in (SCRIPTS, bundle):
                    env = dict(os.environ)
                    env.pop("PYTHONPATH", None)
                    result = subprocess.run([sys.executable, "-c", code, str(scripts), str(opt), str(proc), expected],
                                            cwd=base, env=env, capture_output=True, text=True, timeout=10)
                    self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
