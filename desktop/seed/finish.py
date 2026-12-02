"""Target-only final prerequisite proof. A READY receipt is not RouterKit health."""
import json
import os
from pathlib import Path
import subprocess
import sys


def main():
    if sys.platform != "linux" or os.geteuid() != 0 or os.uname().machine not in ("arm64", "aarch64"):
        raise RuntimeError("SEED_TARGET_REQUIRED")
    base = Path("/opt/etc/routerkit-seed")
    scripts = Path("/opt/lib/routerkit-seed/runtime/scripts")
    sys.path.insert(0, str(scripts))
    from routerkit_update import Runtime
    storage = Runtime().guard(Path("/opt"))
    expected = (base / "volume").read_text().strip().replace("-", "").lower()
    if storage["filesystem_id"] != expected:
        raise RuntimeError("STORAGE_IDENTITY_MISMATCH")
    lock = json.loads((base / "lock.json").read_bytes())
    import hashlib
    cron = Path("/opt/etc/init.d/S10cron")
    if hashlib.sha256(cron.read_bytes()).hexdigest() != lock["cron_init_sha256"]:
        raise RuntimeError("SEED_CRON_PIN_MISMATCH")
    cron.chmod(0o644)  # Owner enables it only after explicit recurring opt-in.
    env = {"PATH": "/opt/bin:/opt/sbin:/usr/bin:/bin", "HOME": "/opt/root", "LANG": "C"}
    for package in lock["packages"]:
        result = subprocess.run(["/opt/bin/opkg", "-f", str(base / "opkg.conf"), "status", package["name"]],
                                env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10)
        fields = dict(line.split(": ", 1) for line in result.stdout.decode().splitlines() if ": " in line)
        if (result.returncode or fields.get("Version") != package["version"]
                or fields.get("Status") not in ("install ok installed", "install user installed")):
            raise RuntimeError("SEED_PACKAGE_READBACK_FAILED")
    # No claim that Python alone solves the signed runtime cold-start boundary.
    # A later authenticated runtime capsule must still pass Runtime.guard and
    # TargetWorker.accept_bundle before any profile/RouterKit operation.
    path = Path("/opt/var/lib/routerkit-seed/state")
    with path.open("w") as stream:
        stream.write("prerequisites-verified-runtime-capsule-required\n")
        stream.flush()
        os.fsync(stream.fileno())
    # The source/CI candidate has no trust or runtime capsule. Never improvise
    # one, open an unauthenticated listener, or run the ordinary Home panel.
    capsule = base / "capsule"
    if not capsule.is_dir():
        return
    from routerkit_first_install import TargetWorker
    from routerkit_seed_service import provision
    import routerkit_control as control
    TargetWorker().accept_bundle(storage=storage, trust_file=capsule / "trust.json",
        metadata=capsule / "release.json", signature=capsule / "release.sig", archive=capsule / "routerkit.tar",
        expected_source=(base / "source-commit").read_text())
    bind = (base / "bind").read_text().strip()
    provision(Path("/opt"), bind=bind, storage=storage)
    subprocess.Popen(["/opt/bin/python3", "-I", "-B", str(scripts / "routerkit_seed_service.py")],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True, close_fds=True, env=env, cwd="/opt")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Raw package/OS exceptions belong only in protected diagnostics.
        raise SystemExit(3)
