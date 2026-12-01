#!/usr/bin/env python3
"""Bounded config/init installation, with staging and catchable-error rollback.

This is the existing install step, not a binary or repository self-updater.
The retained owner-only checkpoint is also the manual power-loss recovery path.
"""
from __future__ import annotations

import os
import json
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

from routerkit_autostart import (
    AutostartError, AutostartPaths, TransactionSignals, _read_process_identity, _run_init, _safe_chmod,
    _require_directory_nonsymlink, verify_runtime,
)
from routerkit_private_io import PrivateFileError
from routerkit_mutation import writer
from routerkit_control import ControlError
from routerkit_routing import RoutingError, reconcile_candidate_state
from routerkit_runtime_config import RuntimeConfigError, configured_ports
from routerkit_subscription import SubscriptionError, locked, require_router

FILES = ("03_inbounds.json", "04_outbounds.json", "05_routing.json")
MAX_BYTES = 2 * 1024 * 1024


class InstallError(Exception):
    def __init__(self, message, exit_code=1):
        super().__init__(message)
        self.exit_code = exit_code


def read_regular(path, *, private=False):
    before = path.lstat()
    if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
            or before.st_uid != os.geteuid() or before.st_size > MAX_BYTES
            or (private and stat.S_IMODE(before.st_mode) & 0o077)):
        raise InstallError("Install input is not a safe bounded regular file.")
    fd = os.open(str(path), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        opened = os.fstat(fd)
        with os.fdopen(fd, "rb", closefd=False) as stream:
            data = stream.read(MAX_BYTES + 1)
        after = path.lstat()
        if (len(data) > MAX_BYTES or (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino)
                or (opened.st_dev, opened.st_ino, opened.st_size, opened.st_mtime_ns, opened.st_ctime_ns)
                != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)):
            raise InstallError("Install input changed during inspection.")
        return data, stat.S_IMODE(before.st_mode)
    finally:
        os.close(fd)


def directory_snapshot(directory):
    if not directory.exists() and not directory.is_symlink():
        return None
    if directory.is_symlink() or not directory.is_dir():
        raise InstallError("Xray config directory is unsafe.")
    result = {}
    total = 0
    for entry in directory.iterdir():
        if len(result) >= 64:
            raise InstallError("Xray config directory exceeds the bounded file count.")
        data, mode = read_regular(entry)
        total += len(data)
        if total > MAX_BYTES:
            raise InstallError("Xray config directory exceeds the bounded size.")
        result[entry.name] = (data, mode)
    return result


def replace_file(path, data, mode):
    fd, name = tempfile.mkstemp(prefix=".routerkit-install-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
        os.replace(name, str(path))
    finally:
        if os.path.exists(name):
            os.unlink(name)


def xray_test(paths, candidate):
    try:
        result = subprocess.run([str(paths.xray), "run", "-test", "-confdir", str(candidate)],
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=45)
    except (OSError, subprocess.TimeoutExpired):
        raise InstallError("Xray configuration validation failed or timed out.") from None
    if result.returncode:
        raise InstallError("Xray rejected the candidate configuration.")


@writer("root")
def install(repo_root, root, source, *, proc_root=Path("/proc")):
    paths = AutostartPaths(root)
    template, _ = read_regular(repo_root / "templates/S23xray-direct")
    from routerkit_control import S23, ACTIVE
    if (root / ACTIVE).exists():
        template = S23
    generated = {name: read_regular(source / name, private=True)[0] for name in FILES}
    original = directory_snapshot(paths.conf_dir)
    saved_init = {}
    for path in (paths.s23, paths.s24):
        saved_init[path] = read_regular(path) if path.exists() or path.is_symlink() else None
    was_running = False
    before_runtime = None
    old_ports = None
    if paths.pid_file.exists() or paths.pid_file.is_symlink():
        old_ports = configured_ports(paths.conf_dir)
        before_runtime = verify_runtime(paths, proc_root=proc_root, expected_ports=old_ports)
        was_running = before_runtime.ok
        if not was_running:
            raise InstallError("Existing runtime could not be verified; preserve it for operator recovery.")
    backups = root / "backups"
    backups.mkdir(mode=0o700, parents=True, exist_ok=True)
    metadata = _require_directory_nonsymlink(backups, "Install checkpoint parent")
    if metadata.st_uid != os.geteuid() or stat.S_IMODE(metadata.st_mode) & 0o022:
        raise InstallError("Install checkpoint parent has unsafe ownership or write permissions.")
    checkpoint = Path(tempfile.mkdtemp(prefix="xray-routerkit-install-", dir=str(backups)))
    print("Private install checkpoint: " + str(checkpoint))
    candidate = checkpoint / "candidate"
    candidate.mkdir(mode=0o700)
    for name, (data, _mode) in (original or {}).items():
        replace_file(candidate / name, data, 0o600)
    for name, data in generated.items():
        replace_file(candidate / name, data, 0o600)
    # The routing helper reads persisted state from the real root and writes
    # only candidate files. All additional user fragments participate in test.
    reconcile_candidate_state(repo_root, root, candidate)
    ports = configured_ports(candidate)
    xray_test(paths, candidate)
    for path, snapshot in saved_init.items():
        if snapshot is not None:
            replace_file(checkpoint / path.name, snapshot[0], 0o600)
    manifest = {"schema": "routerkit.install-checkpoint.v1", "had_configs": original is not None,
                "was_running": was_running,
                "init_modes": {path.name: snapshot[1] if snapshot else None
                               for path, snapshot in saved_init.items()}}
    replace_file(checkpoint / "manifest.json", (json.dumps(manifest, sort_keys=True) + "\n").encode(), 0o600)
    paths.conf_dir.parent.mkdir(parents=True, exist_ok=True)
    paths.init_dir.mkdir(parents=True, exist_ok=True)
    moved = published = init_touched = runtime_attempted = False
    with TransactionSignals() as signals:
        try:
            signals.restore_mask()
            if signals.teardown_failure:
                raise InstallError("Install signal supervision could not be established.")
            signals.raise_if_requested()
            if directory_snapshot(paths.conf_dir) != original:
                raise InstallError("Active configuration changed before publication.")
            for path, snapshot in saved_init.items():
                current = read_regular(path) if path.exists() or path.is_symlink() else None
                if current != snapshot:
                    raise InstallError("Active init state changed before publication.")
            if original is not None:
                os.replace(str(paths.conf_dir), str(checkpoint / "configs"))
                moved = True
            signals.raise_if_requested()
            os.replace(str(candidate), str(paths.conf_dir))
            published = True
            signals.raise_if_requested()
            init_touched = True
            replace_file(paths.s23, template, 0o644)
            if saved_init[paths.s24] is not None:
                _safe_chmod(paths.s24, 0o644, "S24xray")
            xray_test(paths, paths.conf_dir)
            signals.raise_if_requested()
            runtime_attempted = True
            # A clean install must have a runtime before the next healthcheck.
            # Boot execution remains disabled until that healthcheck passes.
            _run_init(paths, "restart" if was_running else "start", signals=signals, emit_output=False)
            signals.raise_if_requested()
            runtime = verify_runtime(paths, proc_root=proc_root, expected_ports=ports)
            if not runtime.ok or runtime.identity is None:
                raise InstallError("Installed runtime or loopback listener verification failed.")
            if (was_running and (before_runtime.identity is None
                    or before_runtime.identity.same_epoch(runtime.identity))):
                raise InstallError("Restart did not prove a new Xray process epoch.")
            signals.raise_if_requested()
        except Exception as error:
            code = error.exit_code if isinstance(error, AutostartError) else 1
            if not (moved or published or init_touched or runtime_attempted):
                raise InstallError("Install stopped before publication; installer did not change active state.", code) from None
            failed = False
            with signals.recovery_critical():
                if runtime_attempted:
                    try:
                        identity = verify_runtime(paths, proc_root=proc_root, expected_ports=ports).identity
                        _run_init(paths, "stop", signals=signals, emit_output=False)
                        if identity is None:
                            # A missing/invalid PID receipt cannot prove cleanup
                            # after an attempted start, even if stop returns 0.
                            failed = True
                        else:
                            try:
                                after_stop = _read_process_identity(paths, proc_root, identity.pid)
                            except AutostartError:
                                after_stop = None
                            if after_stop is not None and identity.same_epoch(after_stop):
                                failed = True
                    except Exception:
                        failed = True
                try:
                    if published:
                        os.replace(str(paths.conf_dir), str(checkpoint / "rejected-configs"))
                    if moved:
                        os.replace(str(checkpoint / "configs"), str(paths.conf_dir))
                    if init_touched:
                        for path, snapshot in saved_init.items():
                            if snapshot is None:
                                if path.exists() or path.is_symlink():
                                    path.unlink()
                            else:
                                replace_file(path, *snapshot)
                    if directory_snapshot(paths.conf_dir) != original:
                        failed = True
                    for path, snapshot in saved_init.items():
                        if (read_regular(path) if path.exists() or path.is_symlink() else None) != snapshot:
                            failed = True
                    if was_running and runtime_attempted and not failed:
                        xray_test(paths, paths.conf_dir)
                        _run_init(paths, "start", signals=signals, emit_output=False)
                        if not verify_runtime(paths, proc_root=proc_root, expected_ports=old_ports).ok:
                            failed = True
                except Exception:
                    failed = True
            if failed:
                raise InstallError("Install failed; rollback is UNPROVEN. Use the private install checkpoint.", 3) from None
            raise InstallError("Install failed; previous configuration/init state restored.", code) from None
    print("Installed and runtime-verified; run healthcheck before enabling autostart.")
    return checkpoint


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) > 1:
        print("ERROR: install accepts one generated directory.", file=sys.stderr)
        return 1
    root = Path("/opt")
    try:
        # The shared architecture/literal-/opt storage gate must pass before
        # even creating the subscription lock or an install checkpoint.
        require_router()
        if not (root / "sbin/xray").is_file() or not os.access(str(root / "sbin/xray"), os.X_OK):
            raise InstallError("/opt/sbin/xray is unavailable.")
        with locked(root):
            install(Path(__file__).resolve().parents[1], root, Path(argv[0] if argv else "generated"))
        return 0
    except (InstallError, ControlError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        return exc.exit_code
    except (OSError, ValueError, PrivateFileError, RoutingError, RuntimeConfigError, AutostartError, SubscriptionError):
        print("ERROR: install preparation failed; active configuration was not changed.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
