#!/usr/bin/env python3
"""Bounded source-only fault laboratory. No hardware/transport/command adapter.

The process fault adapter is in tests, never an installed runtime switch. Same-UID
hostile processes are outside this laboratory's trust boundary. Receipts are
private evidence, not signatures or hardware acceptance.
"""
from __future__ import annotations
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import stat
import subprocess
import sys
import time

REPO = Path(__file__).resolve().parents[2]
WORKER = "tests/hardware/routerkit_canary_worker.py"
SCHEMA = "routerkit.canary-lab.v1"
SCOPE = "synthetic-files-owned-child-only"
TIMEOUT = 15
MAX_BYTES = 1024 * 1024
SCENARIOS = {
    "update-prepared": "prepared",
    "update-precommit": "mutating",
    "update-committed": "committed",
    "update-rollback": None,
}

# Acceptance IDs complement (do not replace) the owning firmware packet. There
# is no hardware executor or result-import/ledger-promotion command here.
HARDWARE_SCENARIOS = {
    "clean-gui": {
        "operations": ["bootstrap_install", "json_profiles", "native_policy", "panel_lan", "subscription", "reboot"],
        "checks": ["exact-target-usb-confirmation", "seed-entware-closure", "json-vnext-flat", "health-before-autostart",
                   "selected-client-readback-save", "fresh-generation-panel-tls", "explicit-subscription-enrollment", "ordinary-network-recovery"],
        "gate": "release-provisioning-and-exact-hardware-scope-required"},
    "rerun": {
        "operations": ["bootstrap_install", "json_profiles", "native_policy", "panel_lan", "subscription"],
        "checks": ["same-immutable-scope", "no-usb-reformat", "exact-native-reuse-no-save", "no-duplicate-workers",
                   "unchanged-refresh-no-restart", "default-and-unselected-clients-unchanged"],
        "gate": "accepted-clean-install-required"},
    "package-roundtrip": {
        "operations": ["package_update", "panel_lan"],
        "checks": ["check-plan-no-opt-writes", "isolated-test-authority", "apply-full-tuple", "reapply-unchanged",
                   "rollback-byte-modes", "sequence-floor-retained", "detached-panel-worker-fresh-generation"],
        "gate": "accepted-adoption-and-isolated-signed-artifacts-required"},
    "package-precommit-boot": {
        "operations": ["package_update", "reboot"],
        "checks": ["owned-worker-exact-build", "observed-durable-mutating-phase", "bounded-approved-interruption",
                   "frozen-recovery-before-import", "previous-full-tuple", "s00-no-start-s23-obeys-boot-bit", "ordinary-network-recovery"],
        "gate": "reviewed-target-instrumentation-and-interruption-window-required"},
    "package-committed-boot": {
        "operations": ["package_update", "reboot"],
        "checks": ["owned-worker-exact-build", "observed-durable-committed-phase", "bounded-approved-interruption",
                   "frozen-forward-completion", "accepted-schedules", "fresh-generation-no-second-binary-replacement", "ordinary-network-recovery"],
        "gate": "reviewed-target-instrumentation-and-interruption-window-required"},
    "subscription-recovery": {
        "operations": ["subscription"],
        "checks": ["protected-recurring-https-source", "changed-and-unchanged-cycle", "missing-ambiguous-node-preserves-config",
                   "own-worker-interruption", "next-worker-recovers-before-fetch", "scheduler-driven-cycle", "native-and-network-unchanged"],
        "gate": "reviewed-subscription-instrumentation-and-window-required"},
    "config-failure": {
        "operations": ["bootstrap_install", "json_profiles"],
        "checks": ["full-unpublished-candidate-rejected", "catchable-failure-private-checkpoint", "verified-old-bytes-and-modes",
                   "failed-health-autostart-disabled", "exit-three-preserves-management"],
        "gate": "catchable-failure-only-no-whole-install-power-loss-promise"},
}

class LabError(Exception):
    pass

def require(condition, code):
    if not condition:
        raise LabError(code)

def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()

def digest(data):
    return hashlib.sha256(data).hexdigest()

def decode(data):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, "DUPLICATE_KEY")
            result[key] = value
        return result
    return json.loads(data, object_pairs_hook=pairs)

def sync(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)

def private_dir(path):
    require(path.is_absolute() and path == path.resolve(), "CANONICAL_PRIVATE_DIRECTORY_REQUIRED")
    for parent in (path, *path.parents):
        require(not parent.is_symlink(), "LINK_REJECTED")
    m = path.lstat()
    require(stat.S_ISDIR(m.st_mode) and m.st_uid == os.geteuid()
            and stat.S_IMODE(m.st_mode) == 0o700, "PRIVATE_DIRECTORY_REQUIRED")

def read(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        m = os.fstat(fd)
        require(stat.S_ISREG(m.st_mode) and m.st_uid == os.geteuid() and m.st_nlink == 1
                and stat.S_IMODE(m.st_mode) == 0o600 and m.st_size <= MAX_BYTES, "PRIVATE_FILE_REQUIRED")
        data = os.read(fd, MAX_BYTES + 1)
        after = os.fstat(fd)
        current = path.lstat()
        identity = lambda a: (a.st_dev, a.st_ino, a.st_size, a.st_mtime_ns, a.st_ctime_ns)
        require(len(data) <= MAX_BYTES and identity(m) == identity(after) == identity(current), "FILE_DRIFT")
        return data
    finally:
        os.close(fd)

def write(path, value):
    """No overwrite/replay. Durable intent precedes child creation or signal."""
    private_dir(path.parent)
    data = encode(value)
    require(len(data) <= MAX_BYTES, "RECEIPT_BOUND")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    sync(path.parent)

def git(*args):
    result = subprocess.run(["git", "--no-replace-objects", "-C", str(REPO), *args], stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10)
    require(result.returncode == 0, "FULL_REVIEWED_CHECKOUT_REQUIRED")
    return result.stdout

def source_identity(revision):
    require(isinstance(revision, str) and re.fullmatch(r"[0-9a-f]{40}", revision), "EXACT_REVISION_REQUIRED")
    require(git("rev-parse", "HEAD").decode().strip() == revision, "REVISION_MISMATCH")
    require(not git("status", "--porcelain=v1", "--untracked-files=all"), "CLEAN_COMMITTED_CHECKOUT_REQUIRED")
    names = git("ls-files", "-z", "scripts", "tests/hardware").decode().split("\0")
    names = sorted(n for n in names if n.endswith(".py"))
    require(WORKER in names and "scripts/routerkit_control.py" in names, "LAB_CLOSURE_MISSING")
    hashes = {}
    for name in names:
        p = REPO / name
        require(p.is_file() and not p.is_symlink(), "SOURCE_LINK_REJECTED")
        data = p.read_bytes()
        require(data == git("show", revision + ":" + name), "SOURCE_DRIFT")
        hashes[name] = digest(data)
    return {"revision": revision, "closure_sha256": digest(encode(hashes)), "files": hashes,
            "adapter": "source-only-synthetic-v1", "frozen_abi": 1,
            "python_version": sys.version.split()[0], "host_platform": sys.platform}

def target_binding():
    # A fixed type, never a model/channel/build that could match a hardware ledger.
    return {"kind": "synthetic-process", "model": None, "channel": None,
            "display_version": None, "exact_build": None, "hardware_validated": False}

def prepare(root, revision, scenario, isolation, scope):
    require(os.name == "posix", "POSIX_LAB_REQUIRED")
    require(os.geteuid() != 0, "UNPRIVILEGED_SYNTHETIC_LAB_REQUIRED")
    require(isolation == "synthetic-process" and scope == SCOPE, "SYNTHETIC_SCOPE_REQUIRED")
    require(scenario in SCENARIOS, "SCENARIO_REJECTED")
    identity = source_identity(revision)
    root = Path(root)
    private_dir(root.parent)
    require(root.is_absolute() and root == root.resolve() and not root.exists(), "NEW_CANONICAL_ROOT_REQUIRED")
    require(REPO not in (root, *root.parents) and Path("/opt") not in (root, *root.parents), "ISOLATED_ROOT_REQUIRED")
    root.mkdir(mode=0o700)
    sync(root.parent)
    m = root.stat()
    plan = {"schema": SCHEMA, "scope": scope, "scenario": scenario,
            "phase": SCENARIOS[scenario], "isolation": isolation, "target": target_binding(),
            "source": identity, "root_identity": [m.st_dev, m.st_ino], "nonce": secrets.token_hex(32)}
    write(root / "plan.json", plan)
    return public_result("PREPARED")

def load_plan(root):
    require(os.geteuid() != 0, "UNPRIVILEGED_SYNTHETIC_LAB_REQUIRED")
    root = Path(root)
    private_dir(root)
    require(Path("/opt") not in (root, *root.parents) and REPO not in (root, *root.parents), "ISOLATED_ROOT_REQUIRED")
    value = decode(read(root / "plan.json"))
    require(isinstance(value, dict) and set(value) == {"schema", "scope", "scenario", "phase", "isolation", "target", "source", "root_identity", "nonce"}, "PLAN_INVALID")
    require(value["schema"] == SCHEMA and value["scope"] == SCOPE
            and value["isolation"] == "synthetic-process" and value["target"] == target_binding(), "SYNTHETIC_SCOPE_REQUIRED")
    require(value["scenario"] in SCENARIOS and value["phase"] == SCENARIOS[value["scenario"]], "SCENARIO_REJECTED")
    require(isinstance(value["nonce"], str) and re.fullmatch(r"[0-9a-f]{64}", value["nonce"]), "PLAN_INVALID")
    m = root.stat()
    require(value["root_identity"] == [m.st_dev, m.st_ino], "ROOT_IDENTITY_MISMATCH")
    require(source_identity(value["source"]["revision"]) == value["source"], "LAB_IDENTITY_MISMATCH")
    return value

@contextlib.contextmanager
def locked(root):
    import fcntl
    path = root / "harness.lock"
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        m = os.fstat(fd)
        require(stat.S_ISREG(m.st_mode) and m.st_nlink == 1 and m.st_uid == os.geteuid()
                and stat.S_IMODE(m.st_mode) == 0o600, "UNSAFE_LAB_LOCK")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise LabError("LAB_BUSY") from None
        yield
    finally:
        os.close(fd)

def receive(channel):
    data = bytearray()
    deadline = time.monotonic() + TIMEOUT
    # One bounded JSON message per line; no stdout/regex phase inference.
    while len(data) <= 16384:
        remaining = deadline - time.monotonic()
        require(remaining > 0, "WORKER_DEADLINE_EXCEEDED")
        channel.settimeout(remaining)
        part = channel.recv(1)
        require(part, "WORKER_CHANNEL_CLOSED")
        data += part
        if part == b"\n":
            return decode(data)
    raise LabError("WORKER_MESSAGE_BOUND")

def send(channel, value):
    channel.sendall(encode(value))

def inspect_phase(root, plan):
    # Read-only owning parser. The harness never writes a product journal.
    sys.path.insert(0, str(REPO / "scripts"))
    import routerkit_control as control
    sandbox = root / "sandbox"
    private_dir(sandbox)
    journal = control.load_journal(sandbox)
    control.validate_current(sandbox, journal)
    require(journal["phase"] == plan["phase"], "DURABLE_PHASE_MISMATCH")
    return {"phase": journal["phase"], "journal_sha256": digest(read(sandbox / control.JOURNAL))}

def child(root, plan, action, pause=False):
    parent, peer = socket.socketpair()
    parent.settimeout(TIMEOUT)
    process = None
    try:
        # No caller-provided executable, argv, PID, environment or transport.
        process = subprocess.Popen([sys.executable, "-I", "-B", str(REPO / WORKER), str(peer.fileno())],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            cwd=REPO, env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
            close_fds=True, pass_fds=(peer.fileno(),))
        peer.close()
        send(parent, {"root": str(root), "plan": plan, "action": action})
        ready = receive(parent)
        require(ready == {"event": "ready", "pid": process.pid, "nonce": plan["nonce"],
                          "plan_sha256": digest(encode(plan))}, "WORKER_IDENTITY_MISMATCH")
        write(root / (action + "-child.json"), {"pid": process.pid, "plan_sha256": digest(encode(plan)),
              "action": action, "verified_own_child": True})
        send(parent, {"event": "go"})
        event = receive(parent)
        if pause:
            phase = inspect_phase(root, plan)
            require(event == dict(phase, event="paused", nonce=plan["nonce"]), "PHASE_ATTESTATION_MISMATCH")
            write(root / "phase-observed.json", dict(phase, plan_sha256=digest(encode(plan))))
            require(process.poll() is None, "WORKER_EXITED_BEFORE_FAULT")
            write(root / "interrupt-intent.json", {"pid": process.pid, "phase": phase, "signal": "SIGKILL"})
            # Popen's direct child remains ours until wait reaps it; no lookup,
            # killpg, saved PID, /proc scan or attach-to-existing-worker operation.
            process.kill()
            require(process.wait(timeout=TIMEOUT) == -signal.SIGKILL, "INTERRUPTION_UNPROVEN")
            require(inspect_phase(root, plan) == phase, "PHASE_CHANGED_DURING_FAULT")
            write(root / "interrupted.json", phase)
            return phase
        require(isinstance(event, dict) and event.get("event") == "complete", "WORKER_FAILED")
        require(process.wait(timeout=TIMEOUT) == 0, "WORKER_FAILED")
        result = event["result"]
        write(root / (action + "-result.json"), result)
        return result
    finally:
        peer.close()
        parent.close()
        if process is not None and process.poll() is None:
            # On timeout/error only our fixed child is reaped. No recovery claim.
            process.kill()
            process.wait(timeout=TIMEOUT)

def run(root):
    root = Path(root)
    plan = load_plan(root)
    with locked(root):
        write(root / "run-intent.json", {"plan_sha256": digest(encode(plan)), "action": "start-once"})
        if plan["phase"] is None:
            result = child(root, plan, "roundtrip")
            write_completion(root, plan, result)
            return public_result("SYNTHETIC_PASS")
        child(root, plan, "interrupt", pause=True)
        return public_result("INTERRUPTED_RECOVERY_REQUIRED")

def recover(root):
    root = Path(root)
    plan = load_plan(root)
    require(plan["phase"] is not None, "RECOVERY_NOT_APPLICABLE")
    with locked(root):
        require(decode(read(root / "interrupted.json")) == inspect_phase(root, plan), "PENDING_PHASE_DRIFT")
        write(root / "recover-intent.json", {"plan_sha256": digest(encode(plan)), "action": "boot-recovery-once"})
        result = child(root, plan, "recover")
        require(result == {"recovered": True, "side": "after" if plan["phase"] == "committed" else "before",
                           "starts": 0, "tuple_verified": True}, "RECOVERY_UNPROVEN")
        # A second NEW process proves recovery is now a no-op, with zero binary
        # replacements. This is synthetic boot=True, never actual boot evidence.
        repeated = child(root, plan, "verify")
        require(repeated == dict(result, recovered=False, binary_writes=0), "RECOVERY_NOT_IDEMPOTENT")
        write_completion(root, plan, {"recovery": result, "fresh_process_repeat": repeated})
        return public_result("SYNTHETIC_PASS")

def public_result(status):
    return {"schema": SCHEMA, "status": status, "evidence_kind": "synthetic-process",
            "hardware_validated": False, "hardware_acceptance": "not_tested", "production_authority": False}

def expected_completion(plan):
    if plan["phase"] is None:
        result = {"updated": True, "rolled_back": True, "tuple_verified": True,
                  "disabled_autostart_preserved": True, "sequence_floor_preserved": True}
    else:
        recovered = {"recovered": True, "side": "after" if plan["phase"] == "committed" else "before",
                     "starts": 0, "tuple_verified": True}
        result = {"recovery": recovered, "fresh_process_repeat": dict(recovered, recovered=False, binary_writes=0)}
    return {"schema": "routerkit.canary-complete.v1", "plan_sha256": digest(encode(plan)),
            "scenario": plan["scenario"], "result": result, "hardware_validated": False}

def write_completion(root, plan, result):
    expected = expected_completion(plan)
    # Canonical JSON equality is type-strict (True must not accept integer 1).
    require(encode(result) == encode(expected["result"]), "COMPLETION_RESULT_UNPROVEN")
    write(root / "complete.json", expected)

def inspect(root):
    root = Path(root)
    plan = load_plan(root)
    if (root / "complete.json").exists():
        try:
            value = decode(read(root / "complete.json"))
        except (ValueError, UnicodeError, RecursionError):
            raise LabError("COMPLETE_RECEIPT_INVALID") from None
        require(encode(value) == encode(expected_completion(plan)), "COMPLETE_RECEIPT_INVALID")
        return public_result("SYNTHETIC_COMPLETE_RECEIPT_PRESENT")
    if (root / "recover-intent.json").exists():
        return public_result("UNKNOWN_RECOVERY_OUTCOME_NO_REPLAY")
    if (root / "interrupted.json").exists():
        return public_result("INTERRUPTED_RECOVERY_REQUIRED")
    if (root / "run-intent.json").exists():
        return public_result("UNKNOWN_RUN_OUTCOME_NO_REPLAY")
    return public_result("PREPARED")

def campaign(packet_file, scenario, isolation, window_seconds):
    """Read-only planning over the existing owning packet, always not_tested."""
    require(isolation == "dedicated-nonproduction-router", "ISOLATED_HARDWARE_SCOPE_REQUIRED")
    require(scenario in HARDWARE_SCENARIOS and type(window_seconds) is int
            and 1800 <= window_seconds <= 7200, "BOUNDED_WINDOW_REQUIRED")
    sys.path.insert(0, str(REPO / "scripts"))
    import routerkit_firmware_compatibility as firmware
    raw = read(Path(packet_file))
    supplied = decode(raw)
    ledger = firmware.load()
    firmware.verify_repository(ledger)
    expected = firmware.packet(ledger, supplied["identity"])
    require(supplied == expected, "OWNING_FIRMWARE_PACKET_MISMATCH")
    case = HARDWARE_SCENARIOS[scenario]
    by_operation = {row["operation"]: row for row in expected["matrix"]}
    return {"schema": "routerkit.canary-campaign.v1", "scenario": scenario,
            "identity": expected["identity"], "firmware_packet_sha256": digest(raw),
            "isolation": isolation, "window_seconds": window_seconds, "cleanup_reserve_seconds": 900,
            "required_scope": ["one-dedicated-router", "one-expendable-usb", "one-selected-expendable-client",
                               "independent-management", "saved-startup-checkpoint", "exact-artifacts-and-recovery-path"],
            "operation_gates": [by_operation[op] for op in case["operations"]], "execution_gate": case["gate"],
            "checks": [{"id": check, "status": "not_tested", "evidence": None} for check in case["checks"]],
            "fault_adapter": "not_available_for_hardware", "instrumented_target_revision": None,
            "write_authorized": False, "hardware_validated": False, "production_authority": False}

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("--lab-root", required=True, type=Path)
    prep.add_argument("--revision", required=True)
    prep.add_argument("--scenario", required=True, choices=SCENARIOS)
    prep.add_argument("--isolation", required=True, choices=("synthetic-process",))
    prep.add_argument("--scope", required=True, choices=(SCOPE,))
    for name in ("run", "recover", "inspect"):
        sub.add_parser(name).add_argument("--lab-root", required=True, type=Path)
    future = sub.add_parser("campaign", help="Read-only scenario over an existing firmware packet; never executes hardware")
    future.add_argument("--packet-file", type=Path, required=True)
    future.add_argument("--scenario", choices=HARDWARE_SCENARIOS, required=True)
    future.add_argument("--isolation", choices=("dedicated-nonproduction-router",), required=True)
    future.add_argument("--window-seconds", type=int, required=True)
    args = parser.parse_args(argv)
    try:
        require(os.name == "posix", "POSIX_LAB_REQUIRED")
        if args.mode == "campaign":
            result = campaign(args.packet_file, args.scenario, args.isolation, args.window_seconds)
        elif args.mode == "prepare":
            result = prepare(args.lab_root, args.revision, args.scenario, args.isolation, args.scope)
        else:
            result = {"run": run, "recover": recover, "inspect": inspect}[args.mode](args.lab_root)
        print(encode(result).decode(), end="")
        return 0
    except Exception as error:
        # Only fixed guard identifiers, never raw paths/data/product output.
        code = str(error) if isinstance(error, LabError) else "LAB_OPERATION_FAILED"
        if not re.fullmatch(r"[A-Z][A-Z0-9_]{1,80}", code):
            code = "LAB_GUARD_FAILED"
        result = public_result("BLOCKED_INSPECT_PRIVATE_RECEIPTS_NO_REPLAY")
        result["reason"] = code
        print(encode(result).decode(), end="")
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
