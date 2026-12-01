#!/usr/bin/env python3
"""Panel supervisor ABI 1, installed once. Imports only frozen control before recovery.

No HTTP server or package imports here. A worker creates its own process session,
so terminating/replacing the web daemon cannot kill an in-flight update.
"""
import fcntl
import importlib.util
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path('/opt')
SELF = ROOT / 'lib/routerkit/panel-v1/routerkit_panel_boot.py'
ENV = {'PATH': '/opt/sbin:/opt/bin:/usr/sbin:/usr/bin:/sbin:/bin', 'HOME': '/opt', 'PYTHONDONTWRITEBYTECODE': '1'}


def control():
    path = ROOT / 'lib/routerkit/control-v1/routerkit_control.py'
    spec = importlib.util.spec_from_file_location('routerkit_frozen_control', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def accepted(c):
    c.require_target(ROOT)
    with c.locked(ROOT):
        c.recover(ROOT)
        record, generation = c.active(ROOT)
        if c.require_target(ROOT, record['storage']['device']) != record['storage']:
            raise c.ControlError('STORAGE_IDENTITY_MISMATCH')
        return record['release']


def terminate(child):
    if child and child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=8)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=5)


def serve(c):
    directory = ROOT / 'var/run/routerkit-panel'
    c.mkdir(ROOT, directory)
    lock_path = directory / 'supervisor.lock'
    fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    child = None
    try:
        meta = os.fstat(fd)
        if meta.st_nlink != 1 or meta.st_uid != os.geteuid() or meta.st_mode & 0o077:
            raise c.ControlError('PANEL_SUPERVISOR_LOCK')
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        epoch = c.epoch(os.getpid())
        if epoch is None:
            raise c.ControlError('PANEL_SUPERVISOR_IDENTITY')
        c.publish(ROOT, directory / 'pid.json', c.encode({'epoch': list(epoch)}))
        running = [True]
        def stop(signum, frame):
            running[0] = False
        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            signal.signal(sig, stop)
        release = None
        while running[0]:
            try:
                current = accepted(c)
                if child is None or child.poll() is not None or current != release:
                    terminate(child)
                    # Child enters frozen recovery dispatch anew. Never import a
                    # generation into the long-lived supervisor process.
                    child = subprocess.Popen([str(ROOT / 'bin/routerkit'), 'panel', 'serve'],
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                        env=ENV, start_new_session=True, close_fds=True)
                    release = current
            except c.ControlError as exc:
                if exc.code != 'BUSY':
                    # Recovery/drift failures close the old administrative surface.
                    terminate(child)
                    child = None
            time.sleep(2)
    finally:
        terminate(child)
        if 'epoch' in locals() and c.optional(directory / 'pid.json'):
            c.remove(ROOT, directory / 'pid.json')
        os.close(fd)


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or args[0] not in ('start', 'stop', 'restart', 'status', 'supervise'):
        return 2
    c = control()
    c.require_target(ROOT)
    pid_path = ROOT / 'var/run/routerkit-panel/pid.json'
    mode = args[0]
    if mode == 'supervise':
        serve(c)
        return 0
    if mode in ('stop', 'restart', 'status'):
        item = c.optional(pid_path)
        identity = None if item is None else tuple(c.decode(item[0])['epoch'])
        alive = identity is not None and c.epoch(identity[0]) == identity
        if alive:
            # Epoch/executable proof plus exact supervisor argv prevents PID reuse.
            cmd = Path('/proc/%d/cmdline' % identity[0]).read_bytes().rstrip(b'\0').split(b'\0')
            if cmd != [str(ROOT / 'bin/python3').encode(), b'-I', b'-B', str(SELF).encode(), b'supervise']:
                raise c.ControlError('PANEL_SUPERVISOR_IDENTITY')
        if mode == 'status':
            return 0 if alive else 1
        if alive:
            os.kill(identity[0], signal.SIGTERM)
            deadline = time.monotonic() + 12
            while c.epoch(identity[0]) == identity and time.monotonic() < deadline:
                time.sleep(0.1)
            if c.epoch(identity[0]) == identity:
                raise c.ControlError('PANEL_STOP_UNPROVEN')
        if mode == 'stop':
            return 0
    accepted(c)  # Recovery completes before any generation can be served.
    subprocess.Popen([str(ROOT / 'bin/python3'), '-I', '-B', str(SELF), 'supervise'],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        env=ENV, start_new_session=True, close_fds=True)
    return 0

if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception:
        # Logs do not contain private paths, sources, config or helper output.
        print('PANEL_SUPERVISOR_UNPROVEN', file=sys.stderr)
        raise SystemExit(1)
