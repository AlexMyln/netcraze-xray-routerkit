"""Linux QEMU userspace proof; this never claims a USB/kernel/router test."""
import argparse
import io
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import routerkit_seed as s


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
    files = {"opt/" + n: entry for n, entry in s.members(args.seed.read_bytes()).items()}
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
        # Busybox detach primitive, no seed guard or target install is bypassed.
        # The child is a harmless native sleep process on this CI runner.
        started = time.monotonic()
        run("busybox", "start-stop-daemon", "-S", "-b", "-x", "/bin/sleep", "--", "2")
        s.need(time.monotonic() - started < 1.8, "ARM64_DETACH_FAILED")
    print(json.dumps({"result": "ARM64_USERSPACE_PASS", "packages": len(lock["packages"]),
        "usb_tested": False, "native_os_tested": False, "hardware_accepted": False}))


if __name__ == "__main__":
    main()
