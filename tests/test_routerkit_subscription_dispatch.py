"""Fresh-process adopted CLI/cron integration with real exec and competing flock.

Only target paths/hardware/network evidence are adapted inside private children.
Production files and /opt are never used. No production root/lock bypass exists.
"""
import json
import os
from pathlib import Path
import shlex
import signal
import subprocess
import sys
import unittest
from unittest import mock

from tests import test_routerkit_update as updates
from tests import test_routerkit_subscription as subscriptions


# Each exec starts the production entrypoint in another real Python process.
# This private harness relocates literal /opt and supplies synthetic hardware /
# upstream evidence. Entry selection, subprocesses, writer locks and state writes
# are the actual owning code; no exec/run_command/flock result is mocked.
HARNESS = r'''
import builtins
import fcntl
import importlib.util
import json
import os
import pathlib
import runpy
import sys
from types import SimpleNamespace

RealPath = type(pathlib.Path())
root = RealPath(sys.argv[1])
args = sys.argv[2:]
while args and args[0] in ("-I", "-B"):
    args.pop(0)
script, args = RealPath(args[0]), args[1:]
trace = root / "dispatch.trace"
def record(event):
    with trace.open("a") as stream:
        stream.write(event + "\n")
prior = trace.read_text().splitlines() if trace.exists() else []
if sum(line.startswith("entry:") for line in prior) >= 8:
    raise SystemExit(92)
record("entry:" + script.name)

def relocated(*parts):
    path = RealPath(*parts)
    if path == RealPath("/opt") or RealPath("/opt") in path.parents:
        return root / path.relative_to("/opt")
    return path
relocated.cwd = RealPath.cwd
pathlib.Path = relocated
real_execv, real_execve = os.execv, os.execve
def map_arg(arg):
    if isinstance(arg, str) and (arg == "/opt" or arg.startswith("/opt/")):
        return str(relocated(arg))
    return arg
def execv(program, argv):
    return real_execv(map_arg(program), [map_arg(arg) for arg in argv])
def execve(program, argv, env):
    return real_execve(map_arg(program), [map_arg(arg) for arg in argv], env)
os.execv, os.execve = execv, execve
sys.executable = str(root / "bin/python3")

seed = root / "lib/routerkit/control-v1/routerkit_control.py"
spec = importlib.util.spec_from_file_location("routerkit_control", seed)
control = importlib.util.module_from_spec(spec)
sys.modules["routerkit_control"] = control
spec.loader.exec_module(control)
accepted, generation = control.active(root)
control.require_target = lambda *unused, **kwargs: accepted["storage"]
original_recover = control.recover
def recover(*args, **kwargs):
    record("recovery")
    return original_recover(*args, **kwargs)
control.recover = recover
sys.path.insert(0, str(generation / "scripts"))

original_import = builtins.__import__
configured = set()
def instrument(module):
    if id(module) in configured:
        return
    configured.add(id(module))
    record("import:subscription")
    module.require_router = lambda: None
    module.verify = lambda *args, **kwargs: None
    module.verify_cron = lambda *args, **kwargs: True
    module.fetch_nodes = lambda url: module.parse_compatible_nodes((root / "synthetic-nodes.payload").read_text())
    original_main, original_refresh, original_inspect = module.main, module.refresh, module.inspect
    def main(argv=None):
        record("main:" + (sys.argv[1] if argv is None else argv[0]))
        return original_main(argv)
    def refresh(*args, **kwargs):
        record("work:run")
        return original_refresh(*args, **kwargs)
    def inspect(*args, **kwargs):
        record("work:status")
        return original_inspect(*args, **kwargs)
    module.main, module.refresh, module.inspect = main, refresh, inspect

def importing(name, *args, **kwargs):
    result = original_import(name, *args, **kwargs)
    if name == "routerkit_subscription":
        instrument(sys.modules[name])
    return result
builtins.__import__ = importing

if script.name == "routerkit_subscription_check.py":
    # Prove the actual enable parent still owns the shared lock, in this fresh
    # child; then execute the real read-only checker under that competing flock.
    fd = os.open(root / "var/lib/routerkit/subscription/lock", os.O_RDWR)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            record("competing-flock:busy")
        else:
            raise SystemExit(93)
    finally:
        os.close(fd)

sys.argv = [str(script)] + args
if script.name == "routerkit_control.py":
    raise SystemExit(control.main())
elif script.name == "routerkit_subscription.py":
    # This is the implementation's __main__ path, without loading a second
    # module identity that would bypass the instrumentation above.
    module = original_import("routerkit_subscription")
    instrument(module)
    raise SystemExit(module.main())
else:
    runpy.run_path(str(script), run_name="__main__")
'''


class AdoptedSubscriptionDispatchTests(unittest.TestCase):
    def setUp(self):
        self.install = updates.PipelineTests()
        self.install.setUp()
        self.addCleanup(self.install.doCleanups)
        self.assertEqual(self.install.adopt(), "UPDATED")
        self.root = self.install.root
        self.control = updates.c
        self.generation = self.control.active(self.root)[1]
        self.subscription = subscriptions.sub
        source = subscriptions.SubscriptionTests()
        source.setUp()
        self.addCleanup(source.doCleanups)
        for name, value in source.original.items():
            self.put("etc/xray/configs/" + name, self.subscription.encode(value))
        self.put("etc/routerkit/subscription/source.json", self.subscription.encode(source.source))
        self.put("synthetic-nodes.payload", subscriptions.subscription(*source.links).encode())
        self.subscription.cron_path(self.root).unlink()  # accepted disabled schedule
        self.put("sbin/cron", b"#!/bin/sh\nexit 0\n", 0o755)
        self.put("etc/init.d/S10cron", b"#!/bin/sh\nexit 0\n", 0o755)
        harness = self.root / "private-harness.py"
        self.put(harness.name, HARNESS.encode())
        shim = ("#!/bin/sh\nexec " + shlex.quote(sys.executable) + " -I -B "
                + shlex.quote(str(harness)) + " " + shlex.quote(str(self.root)) + ' "$@"\n')
        self.put("bin/python3", shim.encode(), 0o755)
        self.trace = self.root / "dispatch.trace"
        self.seed = self.root / "lib/routerkit/control-v1/routerkit_control.py"
        self.worker = self.root / "lib/routerkit/subscription/routerkit-subscription.py"

    def put(self, name, data, mode=0o600):
        self.install.fixture.put(name, data, mode)

    def execute(self, script, *args, expected=0):
        self.trace.unlink(missing_ok=True)
        child = subprocess.Popen([str(self.root / "bin/python3"), str(script)] + list(args),
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        try:
            output, error = child.communicate(timeout=12)
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)
            child.communicate(timeout=5)
            self.fail("bounded synthetic dispatch did not terminate")
        self.assertEqual(child.returncode, expected, error.decode())
        return output.decode(), self.trace.read_text().splitlines()

    def test_installed_cli_and_copied_cron_entries_execute_status_run_once(self):
        for entry in ("installed-cli", "generation-cli", "copied-worker", "cron"):
            for mode in ("status", "run"):
                with self.subTest(entry=entry, mode=mode):
                    if entry == "installed-cli":
                        script, args = self.seed, ("cli", "subscription", mode)
                    elif entry == "generation-cli":
                        script, args = self.generation / "scripts/routerkit.py", ("subscription", mode)
                    else:
                        script, args = self.worker, (mode,)
                    output, events = self.execute(script, *args)
                    self.assertEqual(events.count("main:" + mode), 1, events)
                    self.assertEqual(events.count("work:" + mode), 1, events)
                    self.assertEqual(events.count("entry:routerkit_subscription.py"), 1, events)
                    self.assertLess(events.index("recovery"), events.index("main:" + mode))
                    if entry != "generation-cli":
                        self.assertLess(events.index("recovery"), events.index("import:subscription"))
                    self.assertIn('"configured": true' if mode == "status" else "SUBSCRIPTION_UNCHANGED", output)

    def test_enable_inspects_copied_bundle_with_parent_flock_really_busy(self):
        output, events = self.execute(self.seed, "cli", "subscription", "enable", "--yes")
        self.assertIn("SUBSCRIPTION_ENABLED", output)
        self.assertEqual(events.count("main:enable"), 1, events)
        self.assertEqual(events.count("work:run"), 1, events)
        self.assertEqual(events.count("work:status"), 1, events)
        self.assertEqual(events.count("entry:routerkit_subscription_check.py"), 1, events)
        self.assertEqual(events.count("competing-flock:busy"), 1, events)
        self.assertEqual(events.count("entry:routerkit_control.py"), 1, events)
        self.assertEqual(self.subscription.read(self.subscription.cron_path(self.root)), self.subscription.CRON.encode())

    def test_failed_recovery_prevents_implementation_import_and_work(self):
        self.put(self.control.JOURNAL, b"{}")
        for script, args in ((self.seed, ("cli", "subscription", "status")), (self.worker, ("run",))):
            with self.subTest(script=script.name):
                _, events = self.execute(script, *args, expected=3)
                self.assertIn("recovery", events)
                self.assertFalse(any(event.startswith(("main:", "work:", "import:subscription")) for event in events), events)


class InitialAdoptionRecoveryTests(unittest.TestCase):
    def test_health_failure_restores_old_bundle_without_new_checker(self):
        install = updates.PipelineTests()
        install.setUp()
        self.addCleanup(install.doCleanups)
        root, control, runtime = install.root, updates.c, install.runtime
        source = subscriptions.SubscriptionTests()
        source.setUp()
        self.addCleanup(source.doCleanups)
        sub = subscriptions.sub
        for name, value in source.original.items():
            install.fixture.put("etc/xray/configs/" + name, sub.encode(value))
        install.fixture.put("etc/routerkit/subscription/source.json", sub.encode(source.source))
        sub.cron_path(root).unlink()  # worker installed, accepted schedule disabled
        bundle = root / "lib/routerkit/subscription"
        for name in sub.BUNDLE:
            if name != "routerkit_subscription_check.py":
                install.fixture.put(str((bundle / name).relative_to(root)), (updates.SCRIPTS / name).read_bytes())
        old = {path.name: control.read(path) for path in bundle.iterdir()}
        self.assertNotIn("routerkit_subscription_check.py", old)
        shim = "#!/bin/sh\nexec " + shlex.quote(sys.executable) + ' "$@"\n'
        install.fixture.put("bin/python3", shim.encode(), 0o755)
        checks = []
        original_verify = runtime.verify
        def verify(root, generation, traffic=True):
            if traffic:
                checks.append("health")
                if len(checks) == 2:
                    raise control.ControlError("SYNTHETIC_NEW_RUNTIME_HEALTH_FAILURE", 1)
            return original_verify(root, generation, traffic)
        # Only physical runtime evidence is adapted. Recovery runs the actual
        # generation schedule checker and a fresh child importing the old bundle.
        real_run = control.run
        def run(command, timeout=60):
            if "schedule" in command:
                checks.append("fresh-schedule")
            return real_run(command, timeout)
        with mock.patch.object(runtime, "verify", side_effect=verify), \
             mock.patch.object(control, "stop", side_effect=runtime.stop), \
             mock.patch.object(control, "raw_init", side_effect=lambda root, generation, action: runtime.start(root, generation)), \
             mock.patch.object(control, "verify", side_effect=verify), \
             mock.patch.object(control, "run", side_effect=run), \
             self.assertRaisesRegex(control.ControlError, "ROLLED_BACK"):
            install.adopt()
        self.assertEqual({path.name: control.read(path) for path in bundle.iterdir()}, old)
        self.assertEqual(checks.count("fresh-schedule"), 1)
        self.assertFalse((root / control.JOURNAL).exists())
        self.assertTrue((root / updates.u.PREVIOUS).exists())


if __name__ == "__main__":
    unittest.main()
