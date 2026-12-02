#!/usr/bin/env python3
"""Explicit synthetic loopback asset preview. Test-only; never included in a package.

No network/device commands or production sources. Supply an owner-only password
file. Temporary state is deleted on exit. Production TLS is exercised separately.
"""
import argparse
import copy
import json
import os
from pathlib import Path
import secrets
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
from socketserver import ThreadingMixIn
import time
from unittest.mock import patch
SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import routerkit_control as c
import routerkit_panel as panel
import routerkit_panel_remote as remote
from routerkit_home import validate_request
from routerkit_profile_source import parse_compatible_nodes, safe_node_summary

class PreviewHome:
    def __init__(self, root, interrupted_source=False):
        self.root = root
        self.interrupted_source = interrupted_source
        self.repo = root / 'generation'
        for name, data in ((c.ACTIVE, b'{}'), ('sbin/xray', b'synthetic'), ('generation/entry.py', b'# synthetic')):
            path = root / name; c.mkdir(root, path.parent); c.publish(root, path, data)
        self.data = {'schema': 'routerkit.home.v1', 'running': True, 'autostart': False,
            'profiles': [{'slot': i, 'label': 'Профиль %d' % i, 'port': 1081 + i, 'listening': True} for i in (1, 2, 3)],
            'subscription': {'configured': False, 'enabled': False, 'interval_hours': 2},
            'update': {'result': 'ADOPTED', 'version': '0.0.0', 'production_channel_configured': False},
            'rollback_available': False, 'rollback_boundary': 'none', 'direct_domains': ['example.org'],
            'direct_services': [], 'services': ['example-service'], 'native_result': 'AVAILABLE',
            'devices': [{'id': str(i) * 24, 'label': name, 'slot': 1 if i == 1 else None, 'path': 'vpn' if i == 1 else 'normal', 'can_restore': True} for i, name in enumerate(('Ноутбук · пример', 'Телефон · пример', 'Телевизор · пример'), 1)]}
        self.source_kind = None
        self.candidate_id = None
    def gate_locked(self):
        return {}, self.repo
    def snapshot(self):
        if self.interrupted_source: raise c.ControlError('SOURCE_RECOVERY_REQUIRED')
        value = copy.deepcopy(self.data)
        value['remote_access'] = remote.status(self.root)
        return value
    def execute(self, request):
        action, params = validate_request(request)
        time.sleep(.3)
        with c.mutation(self.root):
            if action == 'source.recover':
                self.interrupted_source = False
                return {'result': 'SOURCE_RECOVERED'}
            if action.startswith('remote.'):
                # Explicit synthetic loopback preview only; no target transport.
                with patch.object(remote, 'binding', return_value=('a' * 64, {'bind': '192.168.1.1', 'port': 8443, 'origin': 'https://192.168.1.1:8443'}, 'b' * 64)):
                    if action == 'remote.request': return remote.prepare(self.root, params)
                    if action == 'remote.forget': return remote.forget(self.root, params['request_id'])
                    return remote.plan(self.root, params['request_id'])
            if action == 'health': return {'result': 'HEALTHY'}
            if action == 'vpn.stop': self.data['running'] = False; return {'result': 'STOPPED'}
            if action in ('vpn.start', 'vpn.restart'): self.data['running'] = True; return {'result': 'RUNNING'}
            if action == 'update.check': return {'result': 'TRUST_NOT_CONFIGURED'}
            if action.startswith('device.'):
                device = next(d for d in self.data['devices'] if d['id'] == params['device'])
                device['slot'] = params.get('slot'); device['path'] = 'vpn' if device['slot'] else 'normal'
                return {'result': 'ASSIGNED' if device['slot'] else 'NORMAL_PATH_RESTORED'}
            if action == 'routing.change':
                for kind in ('domains', 'services'):
                    values = set(self.data['direct_' + kind]); values.update(params['add_' + kind]); values.difference_update(params['remove_' + kind]); self.data['direct_' + kind] = sorted(values)
                return {'result': 'APPLIED'}
            if action == 'source.inspect':
                if params['kind'] != 'json': raise c.ControlError('SYNTHETIC_JSON_ONLY', 1)
                nodes = parse_compatible_nodes(params['source']); self.source_kind = params['kind']
                self.candidate_id = secrets.token_hex(16)
                return {'result': 'SELECTION_REQUIRED', 'candidate_id': self.candidate_id, 'kind': params['kind'], 'nodes': [safe_node_summary(n, i + 1) for i, n in enumerate(nodes)], 'slots': [{'slot': i, 'port': 1081 + i} for i in (1, 2, 3)]}
            if action == 'source.apply':
                if params['candidate_id'] != self.candidate_id: raise c.ControlError('SELECTION_STALE')
                self.candidate_id = None
                return {'result': 'UPDATED'}
            raise c.ControlError('SYNTHETIC_OPERATION_UNAVAILABLE', 1)

class PreviewHandler(panel.Handler):
    def reply(self, status, value, *, content_type='application/json; charset=utf-8', cookie=None):
        if content_type.startswith('text/html') and isinstance(value, bytes):
            banner = '<body><div class="notice" role="status">Синтетический preview · настоящий роутер не подключён</div>'.encode()
            value = value.replace(b'<body>', banner, 1)
        return super().reply(status, value, content_type=content_type, cookie=cookie)


class PreviewHTTPServer(panel.PanelServer):
    """Test-only loopback HTTP delivery for browser assets; TLS has separate tests."""
    def process_request_thread(self, request, address):
        try:
            request.settimeout(8)
            ThreadingMixIn.process_request_thread(self, request, address)
        finally:
            self.slots.release()

class PlainPreviewContext:
    def wrap_socket(self, sock, **kwargs):
        return sock

class PreviewJobs(panel.Jobs):
    def __init__(self, root, home):
        super().__init__(root)
        self.home = home
    def spawn(self, identifier):
        # Only this explicit preview uses an in-process synthetic worker.
        thread = threading.Thread(target=self.run, args=(identifier, self.home), daemon=True)
        thread.start()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=18443)
    parser.add_argument('--password-file', required=True)
    parser.add_argument('--interrupted-source', action='store_true', help='Synthetic pending-import UI fixture only')
    args = parser.parse_args()
    password_data, mode = c.read(Path(args.password_file), 1024)
    if mode & 0o077: raise ValueError('Private password file required')
    password = password_data.decode().strip()
    with tempfile.TemporaryDirectory(prefix='routerkit-panel-preview-') as temporary:
        root = Path(temporary)
        config = {'bind': '127.0.0.1', 'port': args.port, 'origin': 'http://127.0.0.1:%d' % args.port, 'password': panel.password_record(password)}
        home = PreviewHome(root, args.interrupted_source)
        with patch.object(panel, 'Handler', PreviewHandler), patch.object(c, 'active', return_value=({'release': 'synthetic'}, SCRIPTS.parent)), patch.object(c, 'epoch', side_effect=lambda pid: (pid, 'synthetic', 1, 1)):
            server = PreviewHTTPServer(config, home, PreviewJobs(root, home), tls_context=PlainPreviewContext())
            print('Synthetic loopback preview ready (production is HTTPS-only)', flush=True)
            try: server.serve_forever()
            finally: server.server_close()

if __name__ == '__main__': main()
