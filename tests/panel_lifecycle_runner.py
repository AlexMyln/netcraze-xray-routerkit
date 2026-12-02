"""Private relocated-root process adapter for the real panel lifecycle test.

Not packaged. Only target hardware/runtime identity and the synthetic update
input are adapted; supervisor, frozen dispatch, HTTPS/auth, jobs, integrity,
generation imports and tuple publication execute their production code.
"""
import copy
import os
from pathlib import Path
import sys
import time

SOURCE = Path(__file__).resolve().parents[1] / 'scripts'
ROOT = Path(sys.argv[1])
MODE, ARGS = sys.argv[2], sys.argv[3:]
sys.path.insert(0, str(SOURCE))
import routerkit_control as c


def epoch(pid):
    try:
        os.kill(pid, 0)
        return pid, 'synthetic', 1, 1
    except ProcessLookupError:
        return None


def target(root, device=None):
    return c.decode(c.read(ROOT / c.ACTIVE)[0])['storage']


c.require_target, c.epoch = target, epoch
if MODE == 'source-worker':
    import routerkit_home as home
    import routerkit_panel as panel
    import routerkit_subscription as subscription
    backend = home.Home(ROOT)
    backend.gate = backend.gate_locked = lambda: None
    c.active = lambda root: ({'release': 'synthetic'}, backend.repo)
    subscription.verify = lambda *args, **kwargs: None  # synthetic accepted runtime
    def interrupted_apply(root, snapshot, updated, ports):
        c.publish(root, root / 'etc/xray/configs/04_outbounds.json', subscription.encode(updated))
        home.put(root, 'test-worker-waiting.json', {'pid': os.getpid()})
        while True: time.sleep(.05)
    subscription.apply_update = interrupted_apply
    panel.Jobs(ROOT).run(ARGS[0], backend)
elif MODE == 'supervise':
    import routerkit_panel_boot as boot
    boot.ROOT = ROOT
    # Private synthetic diagnostics, never included in package/public artifacts.
    real_spawn = boot.subprocess.Popen
    def spawn(*args, **kwargs):
        fd = os.open(ROOT / 'test-child.log', os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
        try:
            kwargs['stderr'] = fd
            return real_spawn(*args, **kwargs)
        finally: os.close(fd)
    boot.subprocess.Popen = spawn
    boot.serve(c)
elif MODE == 'panel':
    # Real frozen dispatch recovers/checks the accepted tree before exec. Its
    # exec target is wrapped only to install relocated hardware adapters in the
    # fresh process, before calling the actual generation's panel entrypoint.
    real_exec = os.execve
    def relocated_exec(binary, argv, env):
        real_exec(sys.executable, [sys.executable, '-I', '-B', __file__, str(ROOT), 'entry', *argv[3:]], env)
    c.Path = lambda value: ROOT if str(value) == '/opt' else Path(value)
    c.os.execve = relocated_exec
    c.dispatch(['cli', 'panel', *ARGS])
elif MODE == 'entry':
    entry, command = Path(ARGS[0]), ARGS[1:]
    # Discard source imports so all panel/action/update modules belong to the
    # exact accepted generation selected by frozen dispatch in this process.
    sys.path[0] = str(entry.parent)
    del sys.modules['routerkit_control']
    import routerkit_control as c
    c.require_target, c.epoch = target, epoch
    import routerkit_panel as panel
    import routerkit_home as home
    import routerkit_update as update

    class SyntheticRuntime:
        def __init__(self): self.serial = 1
        def verify(self, *args): pass
        def identity(self, root): return 99, str(self.serial), 1, self.serial
        def stop(self, *args): pass
        def exited(self, identity): return True
        def start(self, *args): self.serial += 1
        def schedules(self, *args): pass

    class RelocatedHome(home.Home):
        def __init__(self, root=ROOT): super().__init__(ROOT)
        def snapshot(self):
            return {'schema': 'synthetic.lifecycle', 'generation': self.repo.name, 'pid': os.getpid()}
        def execute(self, request):
            action, params = home.validate_request(request)
            if action != 'update.apply': raise c.ControlError('SYNTHETIC_UPDATE_ONLY')
            self.gate()
            with c.mutation(ROOT):
                self.gate_locked()
                before = update.snapshot(ROOT)
                after = copy.deepcopy(before)
                accepted = home.private_json(ROOT, 'test-next-active.json')
                after[c.ACTIVE] = c.encode(accepted), 0o600
                result = update.execute(ROOT, before, after, ROOT / c.RELEASES / accepted['release'], SyntheticRuntime())
            # The job deliberately outlives daemon replacement after commit.
            home.put(ROOT, 'test-worker-waiting.json', {'pid': os.getpid()})
            deadline = time.monotonic() + 30
            while not (ROOT / 'test-finish-job').exists():
                if time.monotonic() > deadline: raise c.ControlError('SYNTHETIC_JOB_TIMEOUT')
                time.sleep(.05)
            return {'result': result}

    panel.Path = lambda value: ROOT if str(value) == '/opt' else Path(value)
    panel.Home = RelocatedHome
    raise SystemExit(panel.main(command[1:]))
else:
    raise ValueError('Unknown test entry')
