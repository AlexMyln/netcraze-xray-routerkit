"""Fixed synthetic worker. Invoked only by the source-only parent via inherited FD.

Real updater execute/rollback and unchanged frozen recover, synthetic file tuple
and service adapter. Never signs packages, imports candidate code or runs /opt.
"""
import importlib.util
import os
from pathlib import Path
import socket
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import routerkit_canary as lab


def control_module(root):
    frozen = root / "frozen-control.py"
    lab.require(lab.digest(lab.read(frozen)) == lab.digest((lab.REPO / "scripts/routerkit_control.py").read_bytes()), "FROZEN_DRIFT")
    spec = importlib.util.spec_from_file_location("routerkit_lab_frozen", frozen)
    control = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(control)
    return control


def summary(control, mapping):
    return {name: None if item is None else {"sha256": control.digest(item[0]), "mode": item[1]}
            for name, item in mapping.items()}


def seed(root):
    sys.path.insert(0, str(lab.REPO / "scripts"))
    import routerkit_control as c
    import routerkit_update as u
    sandbox = root / "sandbox"
    sandbox.mkdir(mode=0o700)
    lab.sync(root)
    def put(name, data, mode=0o600):
        c.mkdir(sandbox, (sandbox / name).parent)
        c.publish(sandbox, sandbox / name, data, mode)
    files = {}
    # Neither generation is executable. Importing either would raise; recovery
    # verifies hashes before code, and synthetic services never import them.
    source = b'raise RuntimeError("SYNTHETIC_CANDIDATE_MUST_NOT_EXECUTE")\n'
    for name in ("scripts/routerkit.py", "templates/S23xray-direct"):
        files[name] = {"sha256": c.digest(source), "size": len(source), "mode": 0o600}
    release = c.digest(c.encode(files))
    generation = sandbox / c.RELEASES / release
    for name in files:
        put(str(generation.relative_to(sandbox) / name), source)
    active = {"schema": 1, "release": release, "files": files, "sequence": 1, "version": "1.0.0",
              "storage": {"device": "synthetic-no-device", "major": 0, "minor": 0, "filesystem_id": "synthetic"},
              "provenance": {"source_commit": "a" * 40, "package_sha256": "b" * 64,
                             "xray_version": "v0.0.0", "xray_archive_sha256": "c" * 64},
              "binary_sha256": c.digest(b"synthetic accepted binary")}
    put(c.ACTIVE, c.encode(active))
    put("sbin/xray", b"synthetic accepted binary", 0o755)
    put("etc/init.d/S23xray-direct", c.S23, 0o644)  # intentionally disabled
    put("etc/cron.d/routerkit-subscription", u.CRON.encode())
    put("etc/routerkit/subscription/source.json", b'{"synthetic":"protected JSON binding"}')
    put("etc/routerkit/routing-overrides.json", b'{"direct_services":[]}')
    put("etc/xray/configs/lab.json", b'{"synthetic":"unchanged extra fragment"}')
    put("native-sentinel", b"synthetic WAN DNS LAN WiFi management Default unrelated-client unchanged")
    put(c.STATE + "/floor.json", c.encode({"sequence": 2, "release": release}))
    c.mkdir(sandbox, sandbox / "var/run")
    c.mkdir(sandbox, sandbox / "lib/routerkit/subscription")
    before = u.snapshot(sandbox)
    after = dict(before)
    after["sbin/xray"] = (b"synthetic candidate binary", 0o755)
    after[c.ACTIVE] = (c.encode(dict(active, sequence=2, binary_sha256=c.digest(after["sbin/xray"][0]))), 0o600)
    after["lib/routerkit/subscription/worker.py"] = (b"# synthetic candidate worker\n", 0o600)
    lab.write(root / "expected.json", {"before": summary(c, before), "after": summary(c, after),
              "sentinel": c.digest(c.read(sandbox / "native-sentinel")[0]),
              "floor": c.digest(c.read(sandbox / c.STATE / "floor.json")[0])})
    # Copy frozen bytes, never an instrumented replacement.
    fd = os.open(root / "frozen-control.py", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write((lab.REPO / "scripts/routerkit_control.py").read_bytes())
        stream.flush()
        os.fsync(stream.fileno())
    lab.sync(root)
    return c, u, sandbox, generation, before, after


class SyntheticRuntime:
    def __init__(self, root):
        self.root, self.epoch, self.running = root, 1, True
    def guard(self, root, storage=None):
        lab.require(root == self.root and str(root) != "/opt", "SYNTHETIC_ROOT_REQUIRED")
        return storage
    def verify(self, root, generation, traffic=True):
        self.guard(root)
    def identity(self, root):
        return (0, str(self.epoch), 0, self.epoch)
    def exited(self, identity):
        return not self.running or identity != self.identity(self.root)
    def stop(self, root, hashes):
        self.guard(root)
        self.running = False
        return []
    def start(self, root, generation):
        self.guard(root)
        self.running = True
        self.epoch += 1
    def schedules(self, root, generation):
        self.guard(root)


def verify_tuple(root, control, side):
    sandbox = root / "sandbox"
    expected = lab.decode(lab.read(root / "expected.json"))
    for name, record in expected[side].items():
        control.chain(sandbox, sandbox / name)
        item = control.optional(sandbox / name)
        actual = None if item is None else {"sha256": control.digest(item[0]), "mode": item[1]}
        lab.require(record == actual, "TUPLE_UNPROVEN")
    for name, key in (("native-sentinel", "sentinel"), (control.STATE + "/floor.json", "floor")):
        lab.require(control.digest(control.read(sandbox / name)[0]) == expected[key], "UNRELATED_STATE_DRIFT")
    control.active(sandbox)


def update(root, plan, channel, roundtrip=False):
    c, u, sandbox, generation, before, after = seed(root)
    runtime = SyntheticRuntime(sandbox)
    # Also bind failure recovery before execute: no product service primitive
    # may scan/start/stop a host process if an unexpected apply error occurs.
    c.stop = runtime.stop
    c.raw_init = lambda target, accepted, action: runtime.start(target, accepted)
    c.verify = runtime.verify
    c.run = lambda *args, **kwargs: None
    if not roundtrip:
        original = c.publish
        def observed(target, path, data, mode=0o600):
            original(target, path, data, mode)
            if path == sandbox / c.JOURNAL and c.decode(data)["phase"] == plan["phase"]:
                journal = c.load_journal(sandbox)
                c.validate_current(sandbox, journal)
                lab.send(channel, {"event": "paused", "nonce": plan["nonce"], "phase": journal["phase"],
                                   "journal_sha256": lab.digest(lab.read(path))})
                # No continuation command exists. Parent kills its own verified
                # child, or EOF/timeout exits without catchable rollback.
                try:
                    channel.recv(1)
                finally:
                    os._exit(74)
        c.publish = observed
    with c.locked(sandbox):
        result = u.execute(sandbox, before, after, generation, runtime)
    lab.require(roundtrip and result == "UPDATED", "FAULT_NOT_OBSERVED")
    verify_tuple(root, c, "after")
    # Real rollback semantics with a synthetic service boundary, never native I/O.
    lab.require(u.rollback(sandbox, runtime=runtime) == "ROLLED_BACK", "ROLLBACK_UNPROVEN")
    verify_tuple(root, c, "before")
    lab.require(not (sandbox / c.JOURNAL).exists(), "PENDING_RECOVERY")
    return {"updated": True, "rolled_back": True, "tuple_verified": True,
            "disabled_autostart_preserved": True, "sequence_floor_preserved": True}


def recovery(root, plan, repeated):
    c = control_module(root)
    sandbox = root / "sandbox"
    starts, binary_writes = [], []
    original = c.publish
    def observed(target, path, data, mode=0o600):
        if path == sandbox / "sbin/xray":
            binary_writes.append(1)
        return original(target, path, data, mode)
    c.publish = observed
    c.stop = lambda *args: []  # no real service exists in this isolated tuple
    def forbidden(*args, **kwargs):
        starts.append(1)
        raise lab.LabError("TARGET_EXECUTION_FORBIDDEN")
    c.raw_init = c.run = c.verify = forbidden
    side = "after" if plan["phase"] == "committed" else "before"
    with c.locked(sandbox):
        recovered = c.recover(sandbox, boot=True)
    lab.require(recovered is not repeated, "RECOVERY_STATE_MISMATCH")
    verify_tuple(root, c, side)
    lab.require(not (sandbox / c.JOURNAL).exists(), "PENDING_RECOVERY")
    result = {"recovered": recovered, "side": side, "starts": len(starts), "tuple_verified": True}
    if repeated:
        result["binary_writes"] = len(binary_writes)
    return result


def main():
    # A private inherited socket is required, no root/action/command CLI flags.
    channel = socket.socket(fileno=int(sys.argv[1]))
    channel.settimeout(lab.TIMEOUT)
    try:
        request = lab.receive(channel)
        root = Path(request["root"])
        plan = lab.load_plan(root)
        lab.require(plan == request["plan"], "PLAN_CHANGED")
        action = request["action"]
        lab.require(action in ("interrupt", "roundtrip", "recover", "verify"), "ACTION_REJECTED")
        lab.send(channel, {"event": "ready", "pid": os.getpid(), "nonce": plan["nonce"],
                           "plan_sha256": lab.digest(lab.encode(plan))})
        lab.require(lab.receive(channel) == {"event": "go"}, "PARENT_HANDSHAKE_REQUIRED")
        if action in ("interrupt", "roundtrip"):
            result = update(root, plan, channel, roundtrip=action == "roundtrip")
        else:
            result = recovery(root, plan, repeated=action == "verify")
        lab.send(channel, {"event": "complete", "result": result})
        return 0
    except Exception:
        try:
            lab.send(channel, {"event": "error", "code": "WORKER_FAILED"})
        except OSError:
            pass
        return 1
    finally:
        channel.close()

if __name__ == "__main__":
    raise SystemExit(main())
