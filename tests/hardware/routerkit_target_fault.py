#!/usr/bin/env python3
"""Source-only, separately reviewed isolated-target updater interruption adapter.

No target/PID/command/transport override. A private externally reviewed plan is
required; its hash is a review binding, never a signature or hardware result.
"""
from __future__ import annotations
import argparse
import contextlib
import io
import importlib.util
import os
from pathlib import Path
import platform
import re
import signal
import socket
import subprocess
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import routerkit_canary as private

REPO = Path(__file__).resolve().parents[2]
WORKER = "tests/hardware/routerkit_target_worker.py"
FROZEN = "ebd1f240d56416e56bfdd8b37726fb59da565d381e1ee84da678d95bdbfccfa1"
ROOT = Path("/opt")
SCOPE = "one-isolated-target-signed-package-owned-child-sigkill"
SCHEMA = "routerkit.target-fault-plan.v1"
INPUTS = {"metadata.json": 1024 * 1024, "signature.bin": 4096,
          "package.tar": 16 * 1024 * 1024, "xray.zip": 128 * 1024 * 1024}
TIMEOUT = 240  # includes the owning candidate validation; no unattended campaign
RESERVE = 900
require, encode, decode, digest = private.require, private.encode, private.decode, private.digest


def keys(value, expected, code="PLAN_INVALID"):
    require(isinstance(value, dict) and set(value) == set(expected.split()), code)


def hash_value(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def target_platform():
    # This MUST precede /opt access, receipt creation, and target imports.
    require(platform.system() == "Linux" and platform.machine().lower() in ("arm64", "aarch64")
            and os.geteuid() == 0, "TARGET_ROOT_LINUX_ARM64_REQUIRED")


def frozen_control():
    data = (REPO / "scripts/routerkit_control.py").read_bytes()
    require(digest(data) == FROZEN, "FROZEN_SOURCE_DRIFT")
    spec = importlib.util.spec_from_file_location("routerkit_control", REPO / "scripts/routerkit_control.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def source_identity(revision):
    # Reuse the existing strict raw Git/clean closure implementation. No lab
    # executable or synthetic service boundary is imported into product code.
    previous = private.REPO
    optional_locks = os.environ.get("GIT_OPTIONAL_LOCKS")
    os.environ["GIT_OPTIONAL_LOCKS"] = "0"
    private.REPO = REPO
    try:
        value = private.source_identity(revision)
    finally:
        private.REPO = previous
        if optional_locks is None:
            os.environ.pop("GIT_OPTIONAL_LOCKS", None)
        else:
            os.environ["GIT_OPTIONAL_LOCKS"] = optional_locks
    require(WORKER in value["files"], "TARGET_ADAPTER_CLOSURE_REQUIRED")
    value["adapter"] = "source-only-target-package-v1"
    value["adapter_sha256"] = digest(encode({name: value["files"][name] for name in
        ("tests/hardware/routerkit_target_fault.py", WORKER)}))
    require(value["files"]["scripts/routerkit_control.py"] == FROZEN, "FROZEN_SOURCE_DRIFT")
    return value


def private_input(path, maximum, *, sealed=False):
    # Same owner/mode/link/drift checks as private receipts, with a bounded
    # streaming hash for the fixed archive input names (no archive extraction).
    import stat
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        m = os.fstat(fd)
        require(stat.S_ISREG(m.st_mode) and m.st_nlink == 1 and m.st_uid == os.geteuid()
                and stat.S_IMODE(m.st_mode) == (0o400 if sealed else 0o600) and m.st_size <= maximum, "PRIVATE_INPUT_REQUIRED")
        import hashlib
        h = hashlib.sha256()
        count = 0
        while True:
            data = os.read(fd, 1024 * 1024)
            if not data:
                break
            count += len(data)
            require(count <= maximum, "INPUT_BOUND")
            h.update(data)
        identity = lambda a: (a.st_dev, a.st_ino, a.st_size, a.st_mtime_ns, a.st_ctime_ns)
        require(identity(m) == identity(os.fstat(fd)) == identity(path.lstat()) and count == m.st_size, "INPUT_DRIFT")
        return h.hexdigest()
    finally:
        os.close(fd)



def copy_input(source, destination, maximum, *, expected=None, sealed=False):
    """Exclusive private snapshot. Digest the bytes actually copied, not a stat."""
    import hashlib
    wanted = private_input(source, maximum)
    require(expected is None or wanted == expected, "REVIEWED_INPUT_DRIFT")
    source_fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "wb") as stream:
            h, count = hashlib.sha256(), 0
            while True:
                data = os.read(source_fd, 1024 * 1024)
                if not data:
                    break
                count += len(data)
                require(count <= maximum, "INPUT_BOUND")
                h.update(data)
                stream.write(data)
            require(h.hexdigest() == wanted, "INPUT_CHANGED_WHILE_SEALING")
            stream.flush()
            os.fchmod(stream.fileno(), 0o400 if sealed else 0o600)
            os.fsync(stream.fileno())
        private.sync(destination.parent)
        require(private_input(destination, maximum, sealed=sealed) == wanted, "SEALED_INPUT_UNPROVEN")
        return wanted
    finally:
        os.close(source_fd)


def seal_inputs(directory, plan, reviewed_hash):
    private.write(directory / "seal-intent.json", {"plan_sha256": reviewed_hash})
    sealed = directory / "sealed"
    sealed.mkdir(mode=0o700)
    private.sync(directory)
    for name, maximum in INPUTS.items():
        copy_input(directory / name, sealed / name, maximum, expected=plan["inputs"][name], sealed=True)
    private.write(directory / "sealed.json", {"plan_sha256": reviewed_hash, "inputs": plan["inputs"]})


def reviewed_owner(control, generation, plan):
    active, selected = control.active(ROOT)
    require(selected == generation, "ACCEPTED_GENERATION_CHANGED")
    # Every installed Python owner/dependency must match the independently
    # reviewed lab source closure, not merely share frozen ABI 1.
    for name, record in active["files"].items():
        if name.endswith(".py"):
            require(plan["source"]["files"].get(name) == record["sha256"], "INSTALLED_OWNER_SOURCE_UNREVIEWED")
    require("scripts/routerkit_update.py" in active["files"], "INSTALLED_UPDATER_REQUIRED")


def observe(revision):
    target_platform()
    source = source_identity(revision)
    control = frozen_control()
    storage = control.require_target(ROOT)
    require(not os.path.lexists(ROOT / control.JOURNAL), "EXISTING_JOURNAL_RECOVERY_HANDOFF_REQUIRED")
    active, generation = control.active(ROOT)
    target = {"storage": storage, "boot_epoch": control.boot_identity(),
              "active_sha256": digest(control.read(ROOT / control.ACTIVE)[0])}
    require(active["storage"] == storage, "ACCEPTED_STORAGE_CHANGED")
    guard(control, {"target": target})
    target["tuple_sha256"] = readonly_tuple(control, generation, source)
    accepted(control, {"target": target})
    require(not os.path.lexists(ROOT / control.JOURNAL), "TARGET_CHANGED_DURING_SNAPSHOT")
    return control, source, target, generation


def snapshot(output, revision):
    _, source, target, _ = observe(revision)
    output = Path(output)
    private.private_dir(output.parent)
    require(output.is_absolute() and output == output.resolve() and not os.path.lexists(output)
            and REPO not in (output, *output.parents) and ROOT not in (output, *output.parents), "NEW_INDEPENDENT_SNAPSHOT_REQUIRED")
    private.write(output, {"schema": "routerkit.target-fault-snapshot.v1", "source": source, "target": target,
                          "target_sha256": digest(encode(target)), "hardware_validated": False, "write_authorized": False})
    return result("READONLY_SNAPSHOT_REQUIRES_EXTERNAL_RECOVERY_REVIEW")


def prepare(directory, revision, phase, start, seconds, inputs_directory, recovery_file):
    """Read-only /opt snapshot + private candidate. Never grants execution."""
    control, source, target, generation = observe(revision)
    recovery_raw = private.read(Path(recovery_file))
    review = decode(recovery_raw)
    keys(review, "schema target_sha256 management_evidence_sha256 checkpoint_sha256 independent_management_verified restore_path_verified", "RECOVERY_REVIEW_INVALID")
    require(review["schema"] == "routerkit.target-recovery-review.v1"
            and review["target_sha256"] == digest(encode(target))
            and all(hash_value(review[n]) for n in ("management_evidence_sha256", "checkpoint_sha256"))
            and review["independent_management_verified"] is True and review["restore_path_verified"] is True,
            "INDEPENDENT_RECOVERY_REVIEW_REQUIRED")
    directory, inputs_directory = Path(directory), Path(inputs_directory)
    private.private_dir(directory.parent)
    private.private_dir(inputs_directory)
    require(directory.is_absolute() and directory == directory.resolve() and not os.path.lexists(directory)
            and REPO not in (directory, *directory.parents) and ROOT not in (directory, *directory.parents), "NEW_INDEPENDENT_RUN_ROOT_REQUIRED")
    require(type(start) is int and type(seconds) is int and 1800 <= seconds <= 7200, "BOUNDED_WINDOW_REQUIRED")
    require(phase in ("mutating", "committed"), "PHASE_REJECTED")
    # Before creating private output, prove owners match reviewed source.
    # readonly_tuple used owning read-only dispatch; prepare never runs recovery.
    reviewed_owner(control, generation, {"source": source})
    guard(control, {"target": target})
    directory.mkdir(mode=0o700)
    private.sync(directory.parent)
    m = directory.stat()
    inputs = {name: copy_input(inputs_directory / name, directory / name, maximum) for name, maximum in INPUTS.items()}
    recovery_hash = copy_input(Path(recovery_file), directory / "recovery-evidence.json", private.MAX_BYTES, expected=digest(recovery_raw))
    plan = {"schema": SCHEMA, "source": source, "scope": SCOPE,
        "isolation": "dedicated-nonproduction-router-expendable-usb", "target": target,
        "recovery": {"target_sha256": digest(encode(target)), "evidence_sha256": recovery_hash,
                     "independent_management_verified": True, "restore_path_verified": True},
        "phase": phase, "window": {"start": start, "end": start + seconds},
        "nonce": private.secrets.token_hex(32), "root_identity": [m.st_dev, m.st_ino], "inputs": inputs}
    validate_plan(plan, start)  # candidate may be prepared before window opens
    guard(control, plan)
    accepted(control, plan)
    require(not os.path.lexists(ROOT / control.JOURNAL), "TARGET_CHANGED_DURING_PREPARE")
    private.write(directory / "plan.json", plan)
    value = result("CANDIDATE_PLAN_REQUIRES_INDEPENDENT_REVIEW")
    value["candidate_plan_sha256"] = digest(encode(plan))
    return value


def validate_plan(value, now, *, check_window=True):
    keys(value, "schema source scope isolation target recovery phase window nonce root_identity inputs")
    require(value["schema"] == SCHEMA and value["scope"] == SCOPE
            and value["isolation"] == "dedicated-nonproduction-router-expendable-usb", "ISOLATED_SCOPE_REQUIRED")
    require(value["phase"] in ("mutating", "committed"), "PHASE_REJECTED")
    require(hash_value(value["nonce"]), "NONCE_INVALID")
    keys(value["window"], "start end")
    start, end = value["window"]["start"], value["window"]["end"]
    require(type(start) is int and type(end) is int and 1800 <= end - start <= 7200, "BOUNDED_WINDOW_REQUIRED")
    require(not check_window or start <= now < end, "WINDOW_CLOSED")
    require(isinstance(value["root_identity"], list) and len(value["root_identity"]) == 2
            and all(type(n) is int and n >= 0 for n in value["root_identity"]), "ROOT_IDENTITY_INVALID")
    keys(value["inputs"], " ".join(INPUTS))
    require(all(hash_value(h) for h in value["inputs"].values()), "INPUT_HASH_INVALID")
    keys(value["target"], "storage boot_epoch active_sha256 tuple_sha256")
    target = value["target"]
    require(all(hash_value(target[n]) for n in ("boot_epoch", "active_sha256", "tuple_sha256")), "TARGET_BINDING_INVALID")
    keys(target["storage"], "device major minor filesystem_id")
    s = target["storage"]
    require(isinstance(s["device"], str) and re.fullmatch(r"/dev/sd[a-z]+[1-9][0-9]*", s["device"])
            and all(type(s[n]) is int and s[n] >= 0 for n in ("major", "minor"))
            and isinstance(s["filesystem_id"], str) and re.fullmatch(r"[0-9a-f]{32}", s["filesystem_id"])
            and int(s["filesystem_id"], 16) != 0, "STORAGE_BINDING_INVALID")
    keys(value["recovery"], "target_sha256 evidence_sha256 independent_management_verified restore_path_verified")
    r = value["recovery"]
    require(r["target_sha256"] == digest(encode(target)) and hash_value(r["evidence_sha256"])
            and r["independent_management_verified"] is True and r["restore_path_verified"] is True,
            "INDEPENDENT_RECOVERY_REVIEW_REQUIRED")
    keys(value["source"], "revision closure_sha256 files adapter frozen_abi python_version host_platform adapter_sha256")
    require(value["source"]["adapter"] == "source-only-target-package-v1"
            and value["source"]["frozen_abi"] == 1 and hash_value(value["source"]["adapter_sha256"]), "LAB_BUILD_REVIEW_REQUIRED")
    return value


def load_plan(directory, reviewed_hash, *, mutation=False, inspection=False, sealed=False):
    target_platform()
    directory = Path(directory)
    private.private_dir(directory)
    require(REPO not in (directory, *directory.parents) and ROOT not in (directory, *directory.parents), "INDEPENDENT_RECEIPT_STORAGE_REQUIRED")
    raw = private.read(directory / "plan.json")
    require(hash_value(reviewed_hash) and digest(raw) == reviewed_hash, "EXTERNALLY_REVIEWED_PLAN_HASH_REQUIRED")
    value = validate_plan(decode(raw), int(time.time()), check_window=not inspection)
    m = directory.stat()
    require(value["root_identity"] == [m.st_dev, m.st_ino], "RUN_ROOT_CHANGED")
    require(encode(source_identity(value["source"]["revision"])) == encode(value["source"]), "REVIEWED_SOURCE_DRIFT")
    require(private_input(directory / "recovery-evidence.json", private.MAX_BYTES) == value["recovery"]["evidence_sha256"], "RECOVERY_EVIDENCE_DRIFT")
    if mutation:
        require(int(time.time()) + TIMEOUT < value["window"]["end"] - RESERVE, "CLEANUP_RESERVE_REQUIRED")
        input_root = directory / "sealed" if sealed else directory
        if sealed:
            private.private_dir(input_root)
            require(decode(private.read(directory / "sealed.json")) == {"plan_sha256": reviewed_hash, "inputs": value["inputs"]}, "SEALED_RECEIPT_DRIFT")
        for name, maximum in INPUTS.items():
            require(private_input(input_root / name, maximum, sealed=sealed) == value["inputs"][name], "REVIEWED_INPUT_DRIFT")
    return value


def guard(control, plan):
    target_platform()
    storage = plan["target"]["storage"]
    require(control.require_target(ROOT, storage["device"]) == storage, "TARGET_STORAGE_CHANGED")
    require(control.boot_identity() == plan["target"]["boot_epoch"], "TARGET_BOOT_CHANGED_NO_REPLAY")
    control.chain(ROOT, ROOT / "lib/routerkit/control-v1/routerkit_control.py")
    require(control.read(ROOT / "lib/routerkit/control-v1/routerkit_control.py") ==
            ((REPO / "scripts/routerkit_control.py").read_bytes(), 0o600), "INSTALLED_FROZEN_DRIFT")


def accepted(control, plan):
    raw = control.read(ROOT / control.ACTIVE)[0]
    require(digest(raw) == plan["target"]["active_sha256"], "ACCEPTED_RUNTIME_CHANGED")
    active, generation = control.active(ROOT)
    require(active["storage"] == plan["target"]["storage"], "ACCEPTED_STORAGE_CHANGED")
    require(control.read(ROOT / control.ACTIVE)[0] == raw and encode(active) == encode(control.decode(raw)), "ACCEPTED_RUNTIME_CHANGED")
    return active, generation


def import_owner(control, generation, plan):
    reviewed_owner(control, generation, plan)
    sys.modules["routerkit_control"] = control
    sys.path.insert(0, str(generation / "scripts"))
    import routerkit_update
    require(Path(routerkit_update.__file__).resolve() == generation / "scripts/routerkit_update.py"
            and routerkit_update.c is control, "UPDATER_IMPORT_OR_LOCK_INSTANCE_DRIFT")
    return routerkit_update


def updater(control, generation, plan):
    # Called only after owning frozen recovery + tree proof on a writer path.
    owner = import_owner(control, generation, plan)
    owner.Runtime().guard(ROOT)
    owner.installed_entrypoints(ROOT)
    require(tuple_digest(owner.snapshot(ROOT)) == plan["target"]["tuple_sha256"], "REVIEWED_CURRENT_TUPLE_DRIFT")
    return owner


def tuple_digest(mapping):
    # Hash only; protected sources/configs never leave the private snapshot.
    return digest(encode({name: {"sha256": digest(item[0]), "mode": item[1]}
                          for name, item in mapping.items() if item is not None}))


def readonly_tuple(control, generation, source):
    """Owning read-only frozen dispatch proves the exact generation pre-import."""
    original_exec, values = control.os.execve, []
    saved_environment = {k: v for k, v in os.environ.items() if k.startswith("ROUTERKIT_")}
    for key in saved_environment:
        del os.environ[key]
    def snapshot_handoff(binary, argv, env):
        control.os.execve = original_exec
        expected = [str(ROOT / "bin/python3"), "-I", "-B", str(generation / "scripts/routerkit.py"), "update", "status"]
        require(not values and binary == expected[0] and argv == expected
                and env == {"PATH": "/opt/sbin:/opt/bin:/usr/sbin:/usr/bin:/sbin:/bin", "HOME": "/opt", "PYTHONDONTWRITEBYTECODE": "1"}, "READONLY_DISPATCH_HANDOFF_MISMATCH")
        owner = import_owner(control, generation, {"source": source})
        values.append(tuple_digest(owner.snapshot(ROOT)))
    control.os.execve = snapshot_handoff
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            control.dispatch(["cli", "update", "status"])
    finally:
        control.os.execve = original_exec
        os.environ.update(saved_environment)
    require(len(values) == 1, "READONLY_SNAPSHOT_UNPROVEN")
    return values[0]


def phase_state(control, plan):
    guard(control, plan)
    journal = control.load_journal(ROOT)
    control.validate_current(ROOT, journal)
    require(journal["phase"] == plan["phase"], "DURABLE_PHASE_MISMATCH")
    require(journal["entries"][control.ACTIVE]["before"]["sha256"] == plan["target"]["active_sha256"], "JOURNAL_TARGET_MISMATCH")
    before = {name: entry["before"] for name, entry in journal["entries"].items() if entry["before"] is not None}
    require(digest(encode(before)) == plan["target"]["tuple_sha256"], "JOURNAL_BEFORE_TUPLE_MISMATCH")
    return {"phase": journal["phase"], "journal_sha256": digest(control.read(ROOT / control.JOURNAL, 1024 * 1024)[0]),
            "floor_sha256": digest(control.read(ROOT / control.STATE / "floor.json")[0])}


def install_observer(control, plan, channel):
    original = control.publish
    def observed(root, path, data, mode=0o600):
        original(root, path, data, mode)  # original file + directory fsync first
        if root == ROOT and path == ROOT / control.JOURNAL and control.decode(data)["phase"] == plan["phase"]:
            state = phase_state(control, plan)  # owning validators AFTER publish
            private.send(channel, dict(state, event="paused", nonce=plan["nonce"]))
            # There is no resume/go-after-pause message. EOF also exits without
            # catchable updater rollback; only a live verified parent can kill.
            try:
                channel.settimeout(TIMEOUT)
                channel.recv(1)
            finally:
                os._exit(74)
    control.publish = observed


def verified_epoch(control, process, expected):
    require(process.returncode is None and process.poll() is None
            and control.epoch(process.pid) == expected and expected is not None, "OWNED_CHILD_IDENTITY_LOST")


def child(directory, plan, reviewed_hash, action, control):
    parent, peer = socket.socketpair()
    parent.settimeout(TIMEOUT)
    process, epoch = None, None
    try:
        process = subprocess.Popen([str(ROOT / "bin/python3"), "-I", "-B", str(REPO / WORKER), str(peer.fileno())],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            cwd=REPO, env={"PATH": "/opt/bin:/opt/sbin:/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
            close_fds=True, pass_fds=(peer.fileno(),))
        epoch = control.epoch(process.pid)
        require(epoch is not None, "OWNED_CHILD_IDENTITY_REQUIRED")
        peer.close()
        private.send(parent, {"directory": str(directory), "reviewed_hash": reviewed_hash, "plan": plan, "action": action})
        ready = receive(parent)
        require(encode(ready) == encode({"event": "ready", "pid": process.pid, "epoch": list(epoch),
                          "nonce": plan["nonce"], "plan_sha256": reviewed_hash}), "WORKER_IDENTITY_MISMATCH")
        verified_epoch(control, process, epoch)
        private.send(parent, {"event": "go"})
        event = receive(parent)
        if action == "update":
            state = phase_state(control, plan)  # independent parent readback
            require(event == dict(state, event="paused", nonce=plan["nonce"]), "PHASE_ATTESTATION_MISMATCH")
            private.write(directory / "phase-observed.json", dict(state, plan_sha256=reviewed_hash))
            verified_epoch(control, process, epoch)
            require(time.time() < plan["window"]["end"] - RESERVE, "INTERRUPTION_WINDOW_CLOSED")
            private.write(directory / "interrupt-intent.json", dict(state, plan_sha256=reviewed_hash, signal="SIGKILL"))
            verified_epoch(control, process, epoch)
            process.kill()  # unreaped direct Popen child only; no killpg/attach
            require(process.wait(timeout=15) == -signal.SIGKILL, "INTERRUPTION_UNPROVEN")
            require(phase_state(control, plan) == state, "JOURNAL_CHANGED_DURING_INTERRUPTION")
            private.write(directory / "interrupted.json", dict(state, plan_sha256=reviewed_hash))
            return state
        require(encode(event) == encode({"event": "complete", "result": {"recovered": action == "recover",
            "side": "after" if plan["phase"] == "committed" else "before", "boot_mode": True}}), "RECOVERY_UNPROVEN")
        require(process.wait(timeout=15) == 0, "RECOVERY_WORKER_FAILED")
        return event["result"]
    finally:
        peer.close()
        parent.close()
        if process is not None and process.returncode is None and process.poll() is None:
            # Error cleanup never claims successful interruption/recovery and
            # cannot kill a saved/reused PID or an exec with changed identity.
            if epoch is not None and control.epoch(process.pid) == epoch:
                # Error cleanup is also a signal: its separate intent must be
                # durable first and the reviewed window must still be open.
                permitted = False
                try:
                    private.write(directory / (action + "-cleanup-intent.json"),
                        {"plan_sha256": reviewed_hash, "signal": "SIGKILL", "outcome": "unknown-no-replay"})
                    permitted = time.time() < plan["window"]["end"] - RESERVE
                except (OSError, private.LabError):
                    pass
                if permitted and process.poll() is None and control.epoch(process.pid) == epoch:
                    process.kill()
                    process.wait(timeout=15)
                else:
                    # EOF tells the fixed child to exit at its protocol boundary.
                    # No unjournalled/out-of-window signal, no recovery claim.
                    try:
                        process.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        pass


def receive(channel):
    # Reuse the existing framed bounded reader with this target deadline,
    # keeping the synthetic worker's separate timeout unchanged on disk.
    previous = private.TIMEOUT
    private.TIMEOUT = TIMEOUT
    try:
        return private.receive(channel)
    finally:
        private.TIMEOUT = previous


def interruption(directory, plan, reviewed_hash, control):
    value = decode(private.read(directory / "interrupted.json"))
    require(value == dict(phase_state(control, plan), plan_sha256=reviewed_hash), "INTERRUPTED_RECEIPT_DRIFT")
    require(decode(private.read(directory / "interrupt-intent.json")) == dict(value, signal="SIGKILL"), "INTERRUPT_INTENT_DRIFT")
    require(decode(private.read(directory / "phase-observed.json")) == value, "PHASE_RECEIPT_DRIFT")
    return value


def completion(plan, reviewed_hash):
    return {"schema": "routerkit.target-fault-complete.v1", "plan_sha256": reviewed_hash,
            "side": "after" if plan["phase"] == "committed" else "before", "frozen_boot_recovery": True,
            "fresh_process_noop": True, "hardware_validated": False, "physical_fault_tested": False}


def run(directory, reviewed_hash):
    plan = load_plan(directory, reviewed_hash, mutation=True)
    control = frozen_control()
    with private.locked(directory):
        guard(control, plan)
        with control.locked(ROOT):
            require(not os.path.lexists(ROOT / control.JOURNAL), "EXISTING_JOURNAL_RECOVERY_HANDOFF_REQUIRED")
            require(control.recover(ROOT, boot=True) is False, "UNEXPECTED_RECOVERY")
            _, generation = accepted(control, plan)
            updater(control, generation, plan).Runtime().verify(ROOT, generation, True)
        seal_inputs(directory, plan, reviewed_hash)
        # This intent is never removed. A crash/timeout prohibits update replay.
        private.write(directory / "run-intent.json", {"plan_sha256": reviewed_hash})
        child(directory, plan, reviewed_hash, "update", control)
    return result("OWNED_PROCESS_INTERRUPTED_RECOVERY_REQUIRED")


def recover(directory, reviewed_hash):
    plan = load_plan(directory, reviewed_hash, mutation=True, sealed=True)
    control = frozen_control()
    with private.locked(directory):
        require(not os.path.lexists(directory / "complete.json"), "RECOVERY_ALREADY_COMPLETED_NO_REPLAY")
        interrupted = interruption(directory, plan, reviewed_hash, control)
        private.write(directory / "recover-intent.json", {"plan_sha256": reviewed_hash})
        child(directory, plan, reviewed_hash, "recover", control)
        child(directory, plan, reviewed_hash, "verify", control)
        require(digest(control.read(ROOT / control.STATE / "floor.json")[0]) == interrupted["floor_sha256"], "SEQUENCE_FLOOR_DRIFT")
        private.write(directory / "complete.json", completion(plan, reviewed_hash))
    return result("FROZEN_RECOVERY_COMPLETE_SERVICE_START_HANDOFF")


def inspect(directory, reviewed_hash):
    # Read-only; may inspect an expired window. Identity/window expiry requires
    # separate reviewed handoff, never automatically creates a replacement plan.
    plan = load_plan(directory, reviewed_hash, inspection=True)
    if os.path.lexists(directory / "complete.json"):
        require(encode(decode(private.read(directory / "complete.json"))) == encode(completion(plan, reviewed_hash)), "COMPLETE_RECEIPT_INVALID")
        return result("COMPLETE_RECEIPT_PRESENT_HARDWARE_UNVERIFIED")
    if os.path.lexists(directory / "recover-intent.json"):
        return result("UNKNOWN_RECOVERY_OUTCOME_NO_REPLAY")
    if os.path.lexists(directory / "interrupted.json"):
        interruption(directory, plan, reviewed_hash, frozen_control())
        return result("OWNED_PROCESS_INTERRUPTED_RECOVERY_REQUIRED")
    if os.path.lexists(directory / "run-intent.json"):
        return result("UNKNOWN_UPDATE_OUTCOME_NO_REPLAY")
    if os.path.lexists(directory / "seal-intent.json"):
        return result("UNKNOWN_INPUT_SEAL_OUTCOME_NO_REPLAY")
    return result("REVIEWED_PLAN_PRESENT_TARGET_NOT_EXECUTED")


def result(status, reason=None):
    value = {"schema": "routerkit.target-fault-result.v1", "status": status,
             "hardware_validated": False, "hardware_acceptance": "not_tested",
             "physical_fault_tested": False, "production_authority": False}
    if reason:
        value["reason"] = reason
    return value


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse messages may contain private paths, values or option names.
        # Keep help's normal SystemExit(0), but never print raw parse failures.
        raise private.LabError("CLI_ARGUMENTS_INVALID")


def main(argv=None):
    p = Parser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    snap = sub.add_parser("snapshot", help="Read-only target/source snapshot; no /opt writes")
    snap.add_argument("--output-file", type=Path, required=True)
    snap.add_argument("--revision", required=True)
    prep = sub.add_parser("prepare", help="Read-only target snapshot; writes private candidate only, no authority")
    prep.add_argument("--run-root", type=Path, required=True)
    prep.add_argument("--revision", required=True)
    prep.add_argument("--phase", choices=("mutating", "committed"), required=True)
    prep.add_argument("--window-start", type=int, required=True)
    prep.add_argument("--window-seconds", type=int, required=True)
    prep.add_argument("--inputs-directory", type=Path, required=True)
    prep.add_argument("--recovery-evidence-file", type=Path, required=True)
    for name in ("run", "inspect", "recover"):
        mode = sub.add_parser(name)
        mode.add_argument("--run-root", type=Path, required=True)
        mode.add_argument("--reviewed-plan-sha256", required=True)
    try:
        args = p.parse_args(argv)
        if args.action == "snapshot":
            value = snapshot(args.output_file, args.revision)
        elif args.action == "prepare":
            value = prepare(args.run_root, args.revision, args.phase, args.window_start, args.window_seconds,
                            args.inputs_directory, args.recovery_evidence_file)
        else:
            value = {"run": run, "inspect": inspect, "recover": recover}[args.action](args.run_root, args.reviewed_plan_sha256)
        print(encode(value).decode(), end="")
        return 0
    except Exception as error:
        code = str(error) if isinstance(error, private.LabError) else getattr(error, "code", "TARGET_OPERATION_UNPROVEN")
        if not isinstance(code, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{1,80}", code):
            code = "TARGET_GUARD_FAILED"
        print(encode(result("BLOCKED_PRESERVE_EVIDENCE_NO_REPLAY", code)).decode(), end="")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
