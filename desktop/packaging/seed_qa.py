"""Linux QEMU userspace proof; this never claims a USB/kernel/router test."""
import argparse
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import routerkit_seed as s


def service_checks(lock, files):
    """Real locked bytes, relocated source path, no host cron/process control.

    All command effects in rc.func are shell functions scoped to a private
    harness. The pinned scripts themselves supply the dispatch/start/stop logic.
    This is a dependency/logic proof, not an Entware service or kernel test.
    """
    s.validate_closure(lock, files)
    installed = {'opt/' + n: entry for n, entry in files.items()}
    guarded = 0
    for package in lock['packages']:
        blob = files['lib/routerkit-seed/packages/' + package['filename']][1]
        installed.update(s.ipk(blob, package))
        outer = s.members(blob)
        control = s.members(outer['control.tar.gz'][1])
        for name in ('postinst', 'prerm'):
            body = control.get(name, (None, b''))[1]
            if b'. /opt/lib/functions.sh' in body:
                s.need(re.search(rb'^\[ -s /opt/lib/functions\.sh \] \|\| exit 0\s*\n\. /opt/lib/functions\.sh\s*$',
                                 body, re.M) is not None, 'SEED_OPTIONAL_HOOK_CHANGED')
                guarded += 1
    s.service_closure(lock, installed)
    s.need('opt/lib/functions.sh' not in installed and guarded > 0, 'SEED_OPTIONAL_HOOK_CHANGED')
    helper = installed['opt/etc/init.d/rc.func'][1]
    cron = installed['opt/etc/init.d/S10cron'][1]
    source = b'. /opt/etc/init.d/rc.func'
    s.need(cron.count(source) == 1, 'SEED_SERVICE_SCHEMA_CHANGED')
    wrapper = b'''#!/bin/sh
pidof() { [ "$*" = cron ] || exit 93; [ ! -f "$STATE/running" ] || printf '42\n'; }
cron() { [ "$*" = -s ] || exit 93; printf 'start\n' >> "$STATE/calls"; : > "$STATE/running"; }
killall() { [ "$*" = cron ] || exit 93; printf 'stop\n' >> "$STATE/calls"; /bin/rm -f "$STATE/running"; }
logger() { printf '%s\n' "$*" >> "$STATE/logger"; }
sleep() { [ "$*" = 1 ] || exit 93; /bin/sleep 0.01; }
expr() { [ "$#" = 3 ] && [ "$2" = + ] && [ "$3" = 1 ] || exit 93; printf '%s\n' "$(($1 + 1))"; }
. "$SERVICE"
'''
    with tempfile.TemporaryDirectory(prefix='routerkit-cron-harness-') as temporary:
        root = Path(temporary)
        for name, data in (('rc.func', helper), ('S10cron', cron.replace(source, b'. "$HARNESS_HELPER"')), ('probe', wrapper)):
            path = root / name
            path.write_bytes(data)
            path.chmod(0o600)
        for action, expected in (('check', 1), ('start', 0), ('check', 0), ('start', 0), ('stop', 0), ('check', 1)):
            result = subprocess.run(['/bin/sh', str(root / 'probe'), action], stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=8, cwd=root,
                env={'STATE': str(root), 'SERVICE': str(root / 'S10cron'), 'HARNESS_HELPER': str(root / 'rc.func'),
                     'PATH': '/usr/bin:/bin', 'LANG': 'C'})
            s.need(result.returncode == expected, 'SEED_CRON_HARNESS_FAILED')
        s.need((root / 'calls').read_bytes() == b'start\nstop\n' and not (root / 'running').exists(),
               'SEED_CRON_HARNESS_FAILED')
    return guarded


def materialize(root, files):
    # Fresh private test root only. Preflight every parent before creating files.
    for name in files:
        for p in PurePosixPath(name).parents:
            if str(p) != ".":
                s.need(files.get(str(p), ("dir",))[0] == "dir", "SEED_UNSAFE_LINK")
    for name, (kind, data, link, mode) in sorted(files.items(), key=lambda x: (len(PurePosixPath(x[0]).parts), x[0])):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if kind == "dir":
            path.mkdir(exist_ok=True)
        elif kind == "link":
            path.symlink_to(link)
        else:
            path.write_bytes(data)
            path.chmod(mode)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--seed", type=Path, required=True)
    args = parser.parse_args()
    qemu = shutil.which("qemu-aarch64")
    s.need(sys.platform == "linux" and qemu is not None, "LINUX_QEMU_REQUIRED")
    lock = s.lock_validate(s.load((ROOT / "manifests/entware-seed.json").read_bytes()))
    seed_files = s.members(args.seed.read_bytes())
    guarded = service_checks(lock, seed_files)
    files = {"opt/" + n: entry for n, entry in seed_files.items()}
    for p in lock["packages"]:
        for n, entry in s.ipk((args.cache / p["sha256"]).read_bytes(), p).items():
            files[n] = entry
    with tempfile.TemporaryDirectory(prefix="routerkit-arm64-userspace-") as temporary:
        root = Path(temporary)
        materialize(root, files)
        def run(binary, *extra):
            r = subprocess.run([qemu, "-L", str(root), "-E", "LD_LIBRARY_PATH=/opt/lib", str(root / "opt/bin" / binary), *extra],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45,
                env={"PATH": "/usr/bin:/bin", "LANG": "C"})
            if r.returncode:
                # Only public runtime text, never target/private input.
                print(r.stderr.decode(errors="replace")[:2000], file=sys.stderr)
            s.need(r.returncode == 0, "ARM64_USERSPACE_FAILED")
            return r.stdout.decode()
        value = run("python3", "-I", "-c", "import sys,ssl,lzma,zlib,ctypes,json,hashlib; assert sys.version_info[:3]==(3,14,7); ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT); print('python-ssl-closure-ok')")
        s.need("python-ssl-closure-ok" in value, "ARM64_PYTHON_FAILED")
        s.need("OpenSSL 3.5.9" in run("openssl", "version"), "ARM64_OPENSSL_FAILED")
        s.need("curl 8.23.0" in run("curl", "--version"), "ARM64_CURL_FAILED")
        run("opkg", "--version")
        # Exact BusyBox applets used by the pinned rc.func. Help probes perform
        # no process enumeration/signalling or syslog delivery on the CI host.
        s.need(run('expr', '2', '+', '1').strip() == '3', 'ARM64_SERVICE_APPLET_FAILED')
        run('sleep', '0')
        for applet in ('pidof', 'killall', 'logger'):
            result = subprocess.run([qemu, '-L', str(root), '-E', 'LD_LIBRARY_PATH=/opt/lib',
                str(root / 'opt/bin' / applet), '--help'], stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10,
                env={'PATH': '/usr/bin:/bin', 'LANG': 'C'})
            s.need(result.returncode in (0, 1) and ('Usage: ' + applet).encode() in result.stdout + result.stderr,
                   'ARM64_SERVICE_APPLET_FAILED')
        # Busybox detach primitive, no seed guard or target install is bypassed.
        # The child is a harmless native sleep process on this CI runner.
        started = time.monotonic()
        run("busybox", "start-stop-daemon", "-S", "-b", "-x", "/bin/sleep", "--", "2")
        s.need(time.monotonic() - started < 1.8, "ARM64_DETACH_FAILED")
    print(json.dumps({"result": "ARM64_USERSPACE_PASS", "packages": len(lock["packages"]),
        "cron_shell_harness": True, "optional_hooks_checked": guarded,
        "usb_tested": False, "native_os_tested": False, "hardware_accepted": False}))


if __name__ == "__main__":
    main()
