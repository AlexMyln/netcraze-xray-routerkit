"""Source/synthetic optional remote planning; never a native write acceptance."""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import routerkit_control as c
import routerkit_home as home
import routerkit_panel as panel
import routerkit_panel_remote as remote
from tests.test_routerkit_panel import PrivateRoot

ORIGIN = 'https://panel.router.example'
PARAMS = {'external_origin': ORIGIN, 'native_user': 'operator',
          'consent': {'cloud': True, 'domain': True, 'native_https': True}, 'confirm': True}
CONFIG = {'bind': '192.168.1.1', 'port': 8443, 'origin': 'https://192.168.1.1:8443'}
BASE = 'ip hotspot default-policy permit\nsystem mode router\ninterface Home\n ip address 192.168.1.1 255.255.255.0\n!\nuser operator\n tag http-proxy\n!\n'


def desired(name='panel', *, nested=False):
    properties = remote.project(CONFIG, PARAMS, remote.snapshot(BASE))['desired_properties']
    if nested:
        return 'ip http proxy ' + name + '\n' + ''.join(' ' + ' '.join(p) + '\n' for p in properties) + '!\n'
    return ''.join('ip http proxy ' + name + ' ' + ' '.join(p) + '\n' for p in properties)


class Transport:
    def __init__(self, running=BASE, startup=None):
        self.running = running
        self.startup = running if startup is None else startup
        self.commands = []
    def command(self, command):
        self.commands.append(command)
        if command == 'show running-config':
            return self.running
        if command == 'more startup-config':
            return self.startup
        raise AssertionError('Remote planner attempted a mutation')


class RemoteTests(PrivateRoot):
    def setUp(self):
        super().setUp()
        self.binding = patch.object(remote, 'binding', return_value=('a' * 64, CONFIG, 'b' * 64))
        self.binding_mock = self.binding.start()
        self.addCleanup(self.binding.stop)
    def prepare(self, params=None):
        return remote.prepare(self.root, copy.deepcopy(params or PARAMS))
    def plan(self, transport=None):
        item = self.prepare()
        return remote.plan(self.root, item['request_id'], transport)
    def test_common_allowlist_requires_exact_scope_and_confirmation(self):
        home.validate_request({'action': 'remote.request', 'params': PARAMS})
        cases = [({'confirm': False}, 'CONFIRMATION_REQUIRED'), ({'confirm': 1}, 'REQUEST_REJECTED'),
                 ({'consent': {'cloud': True, 'domain': True}}, 'REMOTE_SCOPE_REQUIRED'),
                 ({'consent': {'cloud': True, 'domain': True, 'native_https': 1}}, 'REMOTE_SCOPE_REQUIRED'),
                 ({'consent': {'cloud': False, 'domain': True, 'native_https': True}}, 'REMOTE_SCOPE_REQUIRED'),
                 ({'native_user': 'operator\nuser admin tag http-proxy'}, 'REMOTE_REQUEST_INVALID')]
        for change, code in cases:
            with self.subTest(change=change):
                self.error(code, lambda: home.validate_request({'action': 'remote.request', 'params': {**PARAMS, **change}}))
        for action, params in [('remote.apply', {}), ('remote.enroll', {}),
                               ('remote.plan', {'request_id': 'a' * 32, 'command': 'anything'}),
                               ('remote.request', {**PARAMS, 'password': 'synthetic'}),
                               ('remote.request', {**PARAMS, 'acceptance': True})]:
            self.error('REQUEST_REJECTED', lambda: home.validate_request({'action': action, 'params': params}))
    def test_only_canonical_https_origins_and_documented_cloud_ports(self):
        for origin in [ORIGIN] + [ORIGIN + ':' + str(p) for p in remote.PORTS if p != 443]:
            remote.validate_params('remote.request', {**PARAMS, 'external_origin': origin})
        for origin in ['http://panel.router.example', ORIGIN + ':443', ORIGIN + '/', ORIGIN + '?x=y',
                       ORIGIN + '#x', ORIGIN + ':9000', 'https://user@panel.router.example',
                       'https://127.0.0.1', 'https://*.router.example', 'https://panel.router.example.',
                       'https://panel.ROUTER.example', 'https://panel.роутер.example',
                       'https://panel.router.example\r\nX-Forwarded-User: admin']:
            with self.subTest(origin=origin):
                self.error('REMOTE_ORIGIN_INVALID', lambda: remote.validate_params('remote.request', {**PARAMS, 'external_origin': origin}))
    def test_private_intent_reuse_conflict_and_safe_receipts(self):
        first, second = self.prepare(), self.prepare()
        self.assertEqual(first['request_id'], second['request_id'])
        self.assertEqual(second['request_state'], 'reused')
        state = remote.request(self.root)
        self.assertEqual(state['params']['external_origin'], ORIGIN)
        self.assertEqual((self.root / remote.REQUEST).stat().st_mode & 0o777, 0o600)
        for value in (first, second, remote.status(self.root)):
            self.assertNotIn(ORIGIN, json.dumps(value))
            self.assertNotIn('operator', json.dumps(value))
            self.assertFalse(value['configured'])
            self.assertFalse(value['automatic_router_writes'])
            self.assertFalse(value['origin_enrollment_active'])
        self.error('REMOTE_REQUEST_CONFLICT', lambda: self.prepare({**PARAMS, 'external_origin': 'https://other.router.example'}))
        self.assertEqual(remote.request(self.root), state)
    def test_tls_or_generation_drift_cannot_reuse_or_plan(self):
        identifier = self.prepare()['request_id']
        self.binding_mock.return_value = ('c' * 64, CONFIG, 'd' * 64)
        self.error('REMOTE_REQUEST_CONFLICT', self.prepare)
        transport = Transport()
        self.error('REMOTE_REQUEST_STALE', lambda: remote.plan(self.root, identifier, transport))
        self.assertEqual(transport.commands, [])
    def test_forget_requires_exact_request_and_changes_only_private_intent(self):
        identifier = self.prepare()['request_id']
        self.error('REMOTE_REQUEST_STALE', lambda: remote.forget(self.root, 'b' * 32))
        self.plan(Transport())
        result = remote.forget(self.root, identifier)
        self.assertEqual(result['result'], 'REMOTE_REQUEST_FORGOTTEN')
        self.assertFalse(result['native_state_changed'])
        self.assertFalse((self.root / remote.REQUEST).exists())
        self.assertFalse((self.root / remote.PLAN).exists())
        self.assertEqual(remote.status(self.root)['result'], 'DISABLED')
    def test_optional_corrupt_or_public_state_does_not_disable_lan(self):
        self.put(remote.REQUEST, {})
        self.assertEqual(remote.status(self.root)['blockers'], ['REMOTE_STATE_REVIEW_REQUIRED'])
        self.error('REMOTE_STATE_REVIEW_REQUIRED', self.prepare)
        self.put(remote.REQUEST, {}, 0o644)
        self.assertEqual(remote.status(self.root)['blockers'], ['REMOTE_STATE_REVIEW_REQUIRED'])
    def test_symlink_or_hardlink_state_is_not_trusted(self):
        import os
        self.prepare()
        os.link(self.root / remote.REQUEST, self.root / 'alias')
        self.assertEqual(remote.status(self.root)['blockers'], ['REMOTE_STATE_REVIEW_REQUIRED'])
        self.error('UNSAFE_FILE', self.prepare)
    def test_missing_transport_is_specific_handoff_and_protected_packet(self):
        result = self.plan()
        self.assertIn('REMOTE_NATIVE_TRANSPORT_REQUIRED', result['blockers'])
        packet = remote.read(self.root, remote.PLAN)
        self.assertEqual(packet['commands'], [])
        self.assertEqual(packet['rollback_commands'], [])
        self.assertFalse(packet['native_mutation_authorized'])
        self.assertFalse(packet['save_authorized'])
        self.assertEqual((self.root / remote.PLAN).stat().st_mode & 0o777, 0o600)
        self.assertNotIn('upstream_certificate_sha256', result)
    def test_create_projection_reads_only_and_never_authorizes_even_known_shape(self):
        transport = Transport()
        result = self.plan(transport)
        self.assertEqual(result['web_application'], 'create')
        self.assertEqual(result['native_account'], 'reuse')
        self.assertEqual(transport.commands, ['show running-config', 'more startup-config'])
        self.assertEqual(result['blockers'], list(remote.BLOCKERS))
        self.assertFalse(result['save_authorized'])
        packet = remote.read(self.root, remote.PLAN)
        self.assertIn(['upstream', 'https', '192.168.1.1', '8443'], packet['projection']['desired_properties'])
        self.assertIn(['preserve-origin'], packet['projection']['desired_properties'])
        self.assertNotIn(['force-origin', CONFIG['origin']], packet['projection']['desired_properties'])
        self.assertEqual(packet['commands'], [])
    def test_exact_reuse_still_requires_hardware_ca_auth_and_origin_acceptance(self):
        result = self.plan(Transport(BASE + desired()))
        self.assertEqual(result['web_application'], 'reuse')
        self.assertFalse(result['configured'])
        self.assertIn('UPSTREAM_CA_AND_HOSTNAME_VERIFICATION_UNPROVEN', result['blockers'])
        self.assertIn('EXTERNAL_HOST_ORIGIN_ENROLLMENT_INACTIVE', result['blockers'])
    def test_same_name_conflict_never_overwrites_or_downgrades_http_or_auth(self):
        for old, new in [('upstream https', 'upstream http'), (' auth\n', ' no auth\n'),
                         ('preserve-origin', 'force-origin https://192.168.1.1:8443'),
                         ('security-level public', 'security-level private')]:
            with self.subTest(setting=old):
                transport = Transport(BASE + desired(nested=True).replace(old, new))
                result = self.plan(transport)
                self.assertEqual(result['web_application'], 'conflict')
                self.assertIn('REMOTE_WEB_APPLICATION_CONFLICT', result['blockers'])
                self.assertEqual(transport.commands, ['show running-config', 'more startup-config'])
    def test_native_account_permission_is_not_implicitly_granted(self):
        result = self.plan(Transport(BASE.replace(' tag http-proxy\n', '')))
        self.assertEqual(result['native_account'], 'permission_required')
        self.assertIn('NATIVE_ACCOUNT_PERMISSION_REQUIRED', result['blockers'])
        self.assertEqual(remote.read(self.root, remote.PLAN)['commands'], [])
    def test_unsaved_drift_is_a_blocker_without_save(self):
        result = self.plan(Transport(BASE, BASE.replace('192.168.1.1', '192.168.1.2')))
        self.assertIn('REMOTE_STARTUP_STATE_DRIFT', result['blockers'])
        self.assertFalse(result['save_authorized'])
    def test_unreadable_unknown_or_partial_native_state_yields_no_delta(self):
        for raw in ['', 'status: ok\n', 'ip http proxy panel auth\n', 'ip http proxy\n', BASE + 'ip http proxy panel\n auth\n auth\n', '\x00', 'x' * 8193]:
            with self.subTest(raw=raw[:30]):
                result = self.plan(Transport(raw))
                self.assertEqual(result['web_application'], 'unproven')
                self.assertIn('REMOTE_NATIVE_SCHEMA_UNPROVEN', result['blockers'])
                self.assertIsNone(remote.read(self.root, remote.PLAN)['projection'])
        class Failed:
            def command(self, _):
                raise RuntimeError('private domain or credentials')
        result = self.plan(Failed())
        self.assertIn('REMOTE_NATIVE_SCHEMA_UNPROVEN', result['blockers'])
        self.assertNotIn('private domain', json.dumps(result))
    def test_projection_readback_preserves_unrelated_and_never_authorizes_save(self):
        self.plan(Transport())
        packet = remote.read(self.root, remote.PLAN)
        for phase, raw in [('pre', BASE), ('rollback', BASE), ('running', BASE + desired()), ('saved', BASE + desired(nested=True))]:
            result = remote.verify_projection(packet, raw, phase)
            self.assertFalse(result['save_authorized'])
        for raw in [BASE, BASE + desired().replace('upstream https', 'upstream http'),
                    BASE.replace('192.168.1.1', '192.168.1.2') + desired(),
                    BASE + desired() + 'ip http proxy other auth\n']:
            self.error('REMOTE_READBACK_MISMATCH', lambda: remote.verify_projection(packet, raw, 'running'))
    def test_source_projection_does_not_imply_ca_or_browser_contract(self):
        self.plan(Transport(BASE + desired(nested=True) + 'ip http proxy other\n upstream http 192.168.1.3 80\n!\n'))
        packet = remote.read(self.root, remote.PLAN)
        self.assertEqual(packet['projection']['web_application'], 'reuse')
        self.assertFalse(packet['origin_enrollment_active'])
        self.assertIn('native_auth_then_separate_panel_login_cookie_csrf_post_logout', packet['transaction_requirements'])
    def test_home_dispatch_runs_remote_under_gate_and_shared_mutation(self):
        backend = home.Home(self.root, Transport())
        with patch.object(backend, 'gate') as gate, patch.object(backend, 'gate_locked') as locked:
            result = backend.execute({'action': 'remote.request', 'params': PARAMS})
            gate.assert_called_once(); locked.assert_called_once()
            result = backend.execute({'action': 'remote.plan', 'params': {'request_id': result['request_id']}})
        self.assertEqual(result['web_application'], 'create')
        self.assertEqual(backend.transport.commands, ['show running-config', 'more startup-config'])
    def test_request_binding_uses_actual_config_certificate_and_active_generation(self):
        self.binding.stop()
        import ssl
        with patch.object(panel, 'load_config', return_value=CONFIG), patch.object(c, 'read', return_value=(b'public cert', 0o600)), patch.object(ssl, 'PEM_cert_to_DER_cert', return_value=b'public DER'), patch.object(c, 'active', return_value=({'release': 'one'}, None)) as active:
            one = remote.binding(self.root)[0]
            active.return_value = ({'release': 'two'}, None)
            two = remote.binding(self.root)[0]
        self.assertNotEqual(one, two)


if __name__ == '__main__':
    unittest.main()
