"""Private subprocess QA entrypoint, excluded from public installers.

All secrets enter stdin. Only pure source/plan work runs locally in the lab;
there is no target /opt, RouterKit runtime gate flag, or shipped test transport.
"""
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'desktop'))

from tests.installer.native_lab import USER, SECRET, CLIENT_REF, load_fixture
from routerkit_installer.native import Native
from routerkit_installer.native_stages import NativeStages
from routerkit_installer.private import Store
from routerkit_installer.core import Installer
from routerkit_installer.source import Source
from routerkit_installer.errors import InstallError


def main():
    import ssl
    value = json.loads(sys.stdin.buffer.read(2 * 1024 * 1024))
    seed = load_fixture(Path(value['root']) / 'release')
    wire = Native.__new__(Native)
    wire.scheme, wire.host, wire.port = 'https', '127.0.0.1', value['port']
    wire.context = ssl.create_default_context(cafile=str(Path(value['root']) / 'lab.crt'))
    wire.close()
    wire.login(USER, SECRET)
    store = Store(Path(value['desktop']))
    transport = NativeStages(wire, store, seed, USER, SECRET, timeout=3, interval=.02)
    try:
        core = Installer(transport, store)
        if store.read() is None:
            discovered = core.discover()
            core.confirm(discovered, 'Media0', erase=True, components_reboot=True,
                         storage_plan=core.storage_plan(discovered, 'Media0'))
        source = Source()
        candidate = source.inspect('json', value['source'])
        selected = source.selected(candidate['candidate_id'], [1, 2])
        def progress(stage):
            if stage == value.get('crash_before'):
                os._exit(23)
        result = core.apply(selected, devices=[{'device': CLIENT_REF, 'slot': 1, 'confirm': True, 'normal_path': 'current'}],
                            panel_password=value['password'], progress=progress)
        print(json.dumps(result))
        return 0
    finally:
        transport.close()


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except InstallError as error:
        print(json.dumps({'result': error.code}))
        raise SystemExit(2)
