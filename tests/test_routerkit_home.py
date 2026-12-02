"""Synthetic common VPN actions, exact native selected-client semantics and recovery."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from dataclasses import replace
SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import routerkit_control as c
import routerkit_home as home
import routerkit_home_native as native
import routerkit_netcraze_live as live
import routerkit_netcraze_external as external
import routerkit_subscription as subscription
import routerkit_mutation as mutation
from tests.json_sources import outbound
import tests.test_routerkit_panel as fixtures
from tests.test_routerkit_netcraze_external import brownfield_state, render_state

MAC, OTHER = fixtures.MAC, fixtures.OTHER

class NativeTransport:
    def __init__(self, state):
        self.state = state
        self.startup = state
        self.commands = []
        self.ignore_assignment = False
        self.ignore_save = False
        self.other_drift = False
        self.no_startup = False
    def raw(self, state):
        return 'known host "Ноутбук" %s\nknown host "Телефон" %s\n' % (MAC, OTHER) + render_state(state)
    def command(self, command):
        self.commands.append(command)
        if command == 'show running-config':
            return self.raw(self.state)
        if command == 'more startup-config':
            return '' if self.no_startup else self.raw(self.startup)
        if command == 'system configuration save':
            if not self.ignore_save:
                self.startup = self.state
        elif command.startswith('ip hotspot host ') and not self.ignore_assignment:
            words = command.split(); values = dict(self.state.assignments); values[words[3]] = words[5]
            if self.other_drift:
                values[OTHER] = 'Policy1'
            self.state = replace(self.state, assignments=tuple(sorted(values.items())))
        elif command.startswith('no ip hotspot host ') and not self.ignore_assignment:
            values = dict(self.state.assignments); values.pop(command.split()[4], None)
            self.state = replace(self.state, assignments=tuple(sorted(values.items())))
        return ''

class NativeTests(fixtures.PrivateRoot):
    def setUp(self):
        super().setUp()
        self.put('etc/xray/configs/routerkit-local-endpoints.json', home.generator().build_local_endpoint_manifest([{'port': 1082}, {'port': 1083}, {'port': 1084}]))
        self.transport = NativeTransport(brownfield_state(assignments=((OTHER, 'Policy2'),)))
        self.params = {'device': native.reference(MAC), 'slot': 1, 'confirm': True}
        self.health = patch.object(subscription, 'verify'); self.verify = self.health.start(); self.addCleanup(self.health.stop)
    def test_authenticated_private_inventory_uses_registered_hosts_only(self):
        result = native.inventory(self.root, self.transport)
        self.assertEqual(len(result['devices']), 2)
        self.assertNotIn(MAC, json.dumps(result))
        self.assertEqual(result['devices'][1]['slot'], 3)
        self.assertEqual(native.registered('ip hotspot host %s policy Policy0' % MAC), {})
        self.assertEqual(native.registered('unrelated private setting "\nknown host Sample %s' % MAC), {MAC: 'Sample'})
    def test_exact_reuse_assignment_and_saved_default_return_preserve_others(self):
        before = self.transport.state
        with c.mutation(self.root):
            result = native.change(self.root, self.transport, self.params)
        self.assertTrue(result['saved_verified'])
        self.assertEqual(self.transport.state.assignment_map[MAC], 'Policy0')
        self.assertEqual(self.transport.state.assignment_map[OTHER], 'Policy2')
        self.assertFalse(any(command.startswith('interface ') or command.startswith('ip policy ') for command in self.transport.commands))
        with c.mutation(self.root):
            result = native.change(self.root, self.transport, {'device': native.reference(MAC), 'confirm': True}, normal=True)
        self.assertEqual(result['result'], 'NORMAL_PATH_RESTORED')
        self.assertEqual(self.transport.state, before)
        self.assertEqual(self.transport.startup, before)
        self.verify.assert_called()
    def test_unselected_device_and_ordinary_path_unknown_fail_before_writes(self):
        self.error('SELECTED_REGISTERED_DEVICE_REQUIRED', lambda: native.change(self.root, self.transport, {**self.params, 'device': 'f' * 24}))
        self.error('SAVED_ORDINARY_PATH_REQUIRED', lambda: native.change(self.root, self.transport, self.params, normal=True))
        self.assertFalse(any(command == 'system configuration save' for command in self.transport.commands))
    def test_silent_native_noop_never_saves_unverified_state(self):
        self.transport.ignore_assignment = True
        self.error('NATIVE_APPLY_FAILED_ROLLED_BACK', lambda: native.change(self.root, self.transport, self.params))
        # Only a read-back-verified recovery save is permitted.
        saves = [i for i, cmd in enumerate(self.transport.commands) if cmd == 'system configuration save']
        self.assertEqual(len(saves), 1)
        self.assertIn('no ip hotspot host %s policy' % MAC, self.transport.commands[:saves[0]])
        self.assertNotIn(MAC, self.transport.state.assignment_map)
    def test_startup_checkpoint_failure_writes_nothing(self):
        self.transport.no_startup = True
        self.error('STARTUP_CHECKPOINT_REQUIRED', lambda: native.change(self.root, self.transport, self.params))
        self.assertFalse((self.root / native.PENDING).exists())
        self.assertFalse(any(command.startswith('ip hotspot host ') for command in self.transport.commands))
    def test_other_client_drift_refuses_save_and_retains_recovery(self):
        self.transport.other_drift = True
        self.error('NATIVE_RECOVERY_HANDOFF', lambda: native.change(self.root, self.transport, self.params))
        self.assertNotIn('system configuration save', self.transport.commands)
        self.assertTrue((self.root / native.PENDING).exists())
        self.error('NATIVE_RECOVERY_HANDOFF', lambda: native.change(self.root, self.transport, self.params))
    def test_normal_return_refuses_later_operator_assignment(self):
        native.change(self.root, self.transport, self.params)
        # Non-VPN policy no longer matches a RouterKit-owned assignment.
        ordinary = live.PolicyState('Policy9', 'Ordinary', ('PPPoE0',))
        self.transport.state = replace(self.transport.state, policies=self.transport.state.policies + (ordinary,), assignments=((MAC, 'Policy9'), (OTHER, 'Policy2')))
        self.error('DEVICE_ASSIGNMENT_DRIFT', lambda: native.change(self.root, self.transport, self.params, normal=True))
    def test_brownfield_vpn_noop_needs_no_guessed_normal_path(self):
        self.transport.state = self.transport.startup = brownfield_state(assignments=((MAC, 'Policy0'), (OTHER, 'Policy2')))
        self.assertEqual(native.change(self.root, self.transport, self.params)['result'], 'UNCHANGED')
        self.assertNotIn('system configuration save', self.transport.commands)

    def test_brownfield_vpn_explicit_default_return_changes_only_selected_host(self):
        self.transport.state = self.transport.startup = brownfield_state(assignments=((MAC, 'Policy0'), (OTHER, 'Policy2')))
        before = self.transport.state
        result = native.change(self.root, self.transport, {**self.params, 'normal_path': 'default'}, normal=True)
        self.assertEqual(result['result'], 'NORMAL_PATH_RESTORED')
        self.assertNotIn(MAC, self.transport.state.assignment_map)
        self.assertEqual(self.transport.state.assignment_map[OTHER], 'Policy2')
        self.assertEqual(self.transport.state.default_guard, before.default_guard)

    def test_unsaved_policy_drift_is_a_prewrite_handoff(self):
        self.transport.startup = brownfield_state()
        self.error('STARTUP_STATE_DRIFT', lambda: native.change(self.root, self.transport, self.params))
        self.assertFalse(any(command.startswith('ip hotspot host ') for command in self.transport.commands))

    def test_missing_policy_proxy_creation_uses_existing_planner_exact_commands(self):
        state = brownfield_state(profile_count=0, policy_count=0)
        packet = external.build_external_transaction(native.manifest(self.root), state, device_mac=MAC, profile_slot=1)
        transport = self.transport
        transport.state = transport.startup = state
        original = transport.command
        staged = [False]
        def command(cmd):
            value = original(cmd)
            if cmd.startswith('ip hotspot host '):
                expected = external._expected_post_state(native.manifest(self.root), external.validate_external_transaction(packet, native.manifest(self.root)), state, device_mac=MAC)
                transport.state = expected
                staged[0] = True
            return value
        transport.command = command
        self.assertEqual(native.change(self.root, transport, self.params)['result'], 'ASSIGNED')
        actual_writes = [cmd for cmd in transport.commands if cmd not in ('show running-config', 'more startup-config', 'system configuration save')]
        self.assertEqual(actual_writes, packet['commands'])
        self.assertTrue(staged[0])

class SourceTests(fixtures.PrivateRoot):
    def setUp(self):
        super().setUp()
        self.backend = home.Home(self.root)
        self.nodes = [outbound(tag='First', shape='vnext'), outbound(tag='Second', shape='flat')]
        self.profiles = [{'name': 'primary', 'port': 1082}, {'name': 'fallback-1', 'port': 1083}]
        generator = home.generator()
        from routerkit_profile_source import parse_compatible_nodes
        from routerkit_xray import build_vless_outbound
        nodes = parse_compatible_nodes(json.dumps(self.nodes))
        self.put('etc/xray/configs/03_inbounds.json', generator.build_inbounds(self.profiles))
        self.put('etc/routerkit/routerkit-local-endpoints.json', generator.build_local_endpoint_manifest(self.profiles))
        self.put('etc/xray/configs/04_outbounds.json', {'outbounds': [build_vless_outbound(p, node) for p, node in zip(self.profiles, nodes)] + [{'tag': 'direct', 'protocol': 'freedom'}, {'tag': 'block', 'protocol': 'blackhole'}]})
        self.put('etc/xray/configs/05_routing.json', generator.build_routing(self.profiles))
        self.put('etc/xray/configs/99-extra.json', {'log': {'loglevel': 'warning'}})
        self.put('etc/init.d/S23xray-direct', b'accepted disabled init', 0o644)
        self.put('etc/routerkit/routing-overrides.json', {'schema': 'routerkit.routing-overrides.v1', 'direct_services': [], 'direct_domains': ['example.org']})
    def inspect(self, kind='json', source=None):
        result = self.backend.inspect_source({'kind': kind, 'source': source or json.dumps(list(reversed(self.nodes)))})
        self.candidate_id = result['candidate_id']
        return result
    def selection(self):
        return {'candidate_id': self.candidate_id, 'selection': [{'slot': 1, 'choice': 2}, {'slot': 2, 'choice': 1}], 'confirm': True, 'enroll': False}
    def test_profile_slots_follow_manifest_not_inbound_array_order(self):
        generator = home.generator()
        self.put('etc/xray/configs/03_inbounds.json', generator.build_inbounds(list(reversed(self.profiles))))
        self.assertEqual(self.backend.profiles(), self.profiles)

    def test_both_json_spellings_safe_display_and_explicit_slots(self):
        result = self.inspect()
        self.assertEqual(len(result['nodes']), 2)
        text = json.dumps(result)
        for field in ('vnext', 'publicKey', 'shortId', 'First', 'Second'):
            self.assertNotIn(field, text)
        self.assertEqual(result['slots'], [{'slot': 1, 'port': 1082}, {'slot': 2, 'port': 1083}])
    def test_selection_preserves_slots_extras_direct_overrides_disabled_init(self):
        self.inspect()
        preserved = {name: c.read(self.root / name) for name in ('etc/xray/configs/03_inbounds.json', 'etc/xray/configs/99-extra.json', 'etc/routerkit/routing-overrides.json', 'etc/init.d/S23xray-direct')}
        with patch.object(subscription, 'verify'), patch.object(subscription, 'apply_update', return_value='unchanged') as apply:
            result = self.backend.apply_source(self.selection())
        self.assertEqual(result['result'], 'UNCHANGED')
        self.assertEqual(apply.call_args.args[3], [1082, 1083])
        for name, data in preserved.items():
            self.assertEqual(c.read(self.root / name), data)
        self.assertFalse((self.root / 'etc/cron.d/routerkit-subscription').exists())
    def test_missing_or_duplicate_and_changed_source_choices_fail_closed(self):
        self.inspect()
        self.error('EXACT_INSTALLED_SLOTS_REQUIRED', lambda: self.backend.apply_source({**self.selection(), 'selection': [{'slot': 1, 'choice': 1}]}))
        self.put('etc/xray/configs/99-extra.json', {})
        self.error('SELECTION_STALE', lambda: self.backend.apply_source(self.selection()))
    def test_static_json_cannot_replace_protected_subscription(self):
        self.inspect()
        self.put('etc/routerkit/subscription/source.json', {'private': 'old protected source'})
        self.error('PROTECTED_SUBSCRIPTION_HANDOFF', lambda: self.backend.apply_source(self.selection()))
    def test_https_selection_enrollment_exact_bindings_preserves_disabled_schedule(self):
        class Resolved:
            payload = json.dumps(self.nodes)
        with patch('routerkit_profile_network.resolve_https_source', return_value=Resolved()):
            self.inspect('https', 'https://subscription.example/source')
        with patch.object(subscription, 'verify'), patch.object(subscription, 'apply_update', return_value='updated'):
            result = self.backend.apply_source({**self.selection(), 'enroll': True})
        source = subscription.load_source(self.root)
        self.assertEqual([binding['label'] for binding in source['bindings']], ['Second', 'First'])
        self.assertEqual(result['result'], 'UPDATED')
        self.assertFalse(subscription.cron_path(self.root).exists())
    def test_interleaved_sessions_and_cli_selection_reject_previous_candidate_without_writes(self):
        self.inspect()
        old_selection = self.selection()
        other = home.Home(self.root)
        changed = copy.deepcopy(list(reversed(self.nodes)))
        changed[1]['settings']['vnext'][0]['port'] = 1443
        latest = other.inspect_source({'kind': 'json', 'source': json.dumps(changed)})
        self.assertNotEqual(old_selection['candidate_id'], latest['candidate_id'])
        before = {p.relative_to(self.root): c.read(p) for p in self.root.rglob('*') if p.is_file()}
        # Both entry paths call the same validation/execute layer. Two instances
        # represent independent tabs/CLI processes, sharing protected state only.
        for backend in (self.backend, other):
            with patch.object(backend, 'gate'), patch.object(backend, 'gate_locked'), patch.object(subscription, 'apply_update') as apply, patch.object(c, 'publish') as write, patch.object(subscription, 'publish') as source_write, patch.object(subscription, 'restart') as restart:
                self.error('SELECTION_STALE', lambda: backend.execute({'action': 'source.apply', 'params': old_selection}))
                apply.assert_not_called(); write.assert_not_called(); source_write.assert_not_called(); restart.assert_not_called()
        self.assertEqual(before, {p.relative_to(self.root): c.read(p) for p in self.root.rglob('*') if p.is_file() and p.name != 'lock'})
        with patch.object(subscription, 'verify'), patch.object(subscription, 'apply_update', return_value='updated') as apply:
            other.apply_source({**old_selection, 'candidate_id': latest['candidate_id']})
        self.assertEqual(apply.call_args.args[2]['outbounds'][0]['settings']['vnext'][0]['port'], 1443)

    def test_stopped_runtime_real_initial_verify_fails_before_journal_or_writes(self):
        self.inspect()
        before = {p.relative_to(self.root): c.read(p) for p in self.root.rglob('*') if p.is_file()}
        # Actual subscription.verify -> actual runtime verifier sees no PID.
        # No mock of apply_update/verify can conceal a pre-write failure here.
        with patch.object(subscription, 'restart') as restart, patch.object(subscription, 'run_command') as command, patch.object(c, 'publish') as write, patch.object(c, 'mkdir') as mkdir, patch.object(subscription, 'publish') as source_write:
            with self.assertRaises(subscription.SubscriptionError):
                self.backend.apply_source(self.selection())
            restart.assert_not_called(); command.assert_not_called(); write.assert_not_called(); source_write.assert_not_called(); mkdir.assert_not_called()
        self.assertEqual(before, {p.relative_to(self.root): c.read(p) for p in self.root.rglob('*') if p.is_file()})
        self.assertFalse((self.root / 'var/lib/routerkit/panel/source-pending.json').exists())
    def test_source_crash_recovery_and_drift_fail_closed(self):
        before = c.read(self.root / 'etc/xray/configs/04_outbounds.json')[0].decode()
        after = before.replace('warning', 'error') + ' '
        self.put('var/lib/routerkit/panel/source-pending.json', {'schema': 1, 'before_outbounds': before, 'after_outbounds': after, 'before_source': None, 'after_source': None})
        self.put('etc/xray/configs/04_outbounds.json', after.encode())
        with patch.object(subscription, 'recover'), patch.object(subscription, 'xray_test'), patch.object(subscription, 'restart'), patch.object(subscription, 'verify'):
            self.backend.recover_source()
        self.assertEqual(c.read(self.root / 'etc/xray/configs/04_outbounds.json')[0].decode(), before)
        self.assertFalse((self.root / 'var/lib/routerkit/panel/source-pending.json').exists())
    def test_pending_source_blocks_independent_copied_writers(self):
        self.put('var/lib/routerkit/panel/source-pending.json', {})
        self.error('SOURCE_RECOVERY_REQUIRED', lambda: subscription.disable(self.root))
        with mutation.source_transaction():
            subscription.disable(self.root)
        self.error('SOURCE_RECOVERY_REQUIRED', lambda: subscription.disable(self.root))
    def test_pending_source_blocks_both_autostart_wrappers_under_common_lock(self):
        import routerkit_autostart as autostart
        self.put('var/lib/routerkit/panel/source-pending.json', {})
        paths = autostart.AutostartPaths(self.root)
        with patch.object(autostart, '_enable_autostart_locked') as enable, patch.object(autostart, '_disable_autostart_locked') as disable:
            self.error('SOURCE_RECOVERY_REQUIRED', lambda: autostart.enable_autostart(paths))
            self.error('SOURCE_RECOVERY_REQUIRED', lambda: autostart.disable_autostart(paths))
            enable.assert_not_called(); disable.assert_not_called()
    def test_removed_text_inputs_rejected(self):
        for value in ('vless://removed', 'ZXhhbXBsZQ==', '{"inbounds":[]}'):
            with self.assertRaises(Exception):
                self.backend.inspect_source({'kind': 'json', 'source': value})

class GenerationRaceTests(fixtures.PrivateRoot):
    def test_generation_switch_between_gate_and_mutation_rejects_stale_imports(self):
        backend = home.Home(self.root)
        storage = {'device': 'synthetic'}
        record = {'storage': storage}
        with patch.object(c, 'require_target', return_value=storage), patch.object(c, 'recover') as recover, patch.object(c, 'active', side_effect=[(record, backend.repo), (record, self.root / 'new-generation')]), patch.object(backend, 'inspect_source') as write, patch.object(backend, 'recover_source') as source_recovery:
            self.error('ACTIVE_GENERATION_REQUIRED', lambda: backend.execute({'action': 'source.inspect', 'params': {'kind': 'json', 'source': '{}'}}))
            write.assert_not_called(); source_recovery.assert_not_called()
            recover.assert_called_once_with(self.root)

if __name__ == '__main__':
    unittest.main()
