"""Fixed isolated-target child; inherited private socket only, no product flag."""
import os
from pathlib import Path
import socket
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import routerkit_target_fault as target


def recover(control, plan, repeated):
    # This is the actual unchanged frozen recovery. No synthetic service or
    # filesystem replacement exists in the target path. boot=True never starts.
    journal = control.load_journal(target.ROOT) if not repeated else control.decode(
        control.read(target.ROOT / control.STATE / "previous.json")[0])
    control.validate_journal(target.ROOT, journal)
    before = {name: entry["before"] for name, entry in journal["entries"].items() if entry["before"] is not None}
    target.require(target.digest(target.encode(before)) == plan["target"]["tuple_sha256"], "RECOVERY_BEFORE_TUPLE_DRIFT")
    target.require(journal["phase"] == plan["phase"] and
        journal["entries"][control.ACTIVE]["before"]["sha256"] == plan["target"]["active_sha256"], "RECOVERY_TARGET_DRIFT")
    target.require(control.recover(target.ROOT, boot=True) is not repeated, "RECOVERY_OUTCOME_UNPROVEN")
    side = "after" if plan["phase"] == "committed" else "before"
    for name, entry in journal["entries"].items():
        item = control.optional(target.ROOT / name)
        actual = None if item is None else {"sha256": control.digest(item[0]), "mode": item[1]}
        target.require(actual == entry[side], "RECOVERY_TUPLE_UNPROVEN")
    control.active(target.ROOT)  # tree proof, no generation imports or start
    return {"recovered": not repeated, "side": side, "boot_mode": True}


def dispatch_update(control, generation, directory, plan, channel):
    # Execute the real frozen dispatch. Its only exec handoff is held
    # in this separately pinned lab child so the process-local observer
    # survives; no target/recovery/storage gate is replaced.
    inputs = directory / "sealed"
    arguments = ["update", "apply", "--yes", "--metadata-file", str(inputs / "metadata.json"),
        "--signature-file", str(inputs / "signature.bin"), "--package-file", str(inputs / "package.tar"),
        "--xray-archive", str(inputs / "xray.zip")]
    original_exec = control.os.execve
    called, results = [], []
    def instrumented_handoff(binary, argv, env):
        control.os.execve = original_exec
        expected = [str(target.ROOT / "bin/python3"), "-I", "-B",
                    str(generation / "scripts/routerkit.py"), *arguments]
        target.require(not called and binary == expected[0] and argv == expected,
                       "FROZEN_DISPATCH_HANDOFF_MISMATCH")
        target.require(env == {"PATH": "/opt/sbin:/opt/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            "HOME": "/opt", "PYTHONDONTWRITEBYTECODE": "1"}, "DISPATCH_ENVIRONMENT_MISMATCH")
        called.append(True)
        # dispatch has now performed target -> locked frozen recovery
        # -> accepted tree/storage checks, before any generation import.
        owner = target.updater(control, generation, plan)
        target.install_observer(control, plan, channel)
        results.append(owner.main(arguments[1:]))  # all signature/package/runtime gates
    control.os.execve = instrumented_handoff
    try:
        control.dispatch(["cli", *arguments])
    finally:
        control.os.execve = original_exec
    return results[0] if results else None


def main():
    target.target_platform()  # before even reading inherited input on a Mac
    target.require(len(sys.argv) == 2 and sys.argv[1].isdigit(), "PRIVATE_CHANNEL_REQUIRED")
    channel = socket.socket(fileno=int(sys.argv[1]))
    channel.settimeout(target.TIMEOUT)
    try:
        request = target.receive(channel)
        target.keys(request, "directory reviewed_hash plan action", "WORKER_REQUEST_INVALID")
        directory = Path(request["directory"])
        action = request["action"]
        target.require(action in ("update", "recover", "verify"), "ACTION_REJECTED")
        plan = target.load_plan(directory, request["reviewed_hash"], mutation=True, sealed=True)
        target.require(target.encode(plan) == target.encode(request["plan"]), "PARENT_PLAN_CHANGED")
        control = target.frozen_control()
        target.guard(control, plan)
        target.private.send(channel, {"event": "ready", "pid": os.getpid(), "epoch": list(control.epoch(os.getpid())),
            "nonce": plan["nonce"], "plan_sha256": request["reviewed_hash"]})
        target.require(target.receive(channel) == {"event": "go"}, "PARENT_HANDSHAKE_REQUIRED")
        with control.locked(target.ROOT):
            target.guard(control, plan)
            target.require(target.encode(target.load_plan(directory, request["reviewed_hash"], mutation=True, sealed=True)) == target.encode(plan), "LOCKED_PLAN_DRIFT")
            if action != "update":
                if action == "recover":
                    target.interruption(directory, plan, request["reviewed_hash"], control)
                outcome = recover(control, plan, repeated=action == "verify")
                target.private.send(channel, {"event": "complete", "result": outcome})
                return 0
            target.require(not os.path.lexists(target.ROOT / control.JOURNAL), "UNEXPECTED_PENDING_JOURNAL")
            _, generation = target.accepted(control, plan)
            dispatch_update(control, generation, directory, plan, channel)
            # Even UNCHANGED or a completed update is not a fault PASS. Preserve
            # unknown outcome; NEVER retry an update that missed its pause.
            raise target.private.LabError("REQUESTED_PHASE_NOT_OBSERVED_NO_REPLAY")
    except Exception:
        return 1  # no raw product errors/paths/configs on protocol/stdout
    finally:
        channel.close()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        raise SystemExit(1)
