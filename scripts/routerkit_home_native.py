"""Selected registered-client transactions on the existing native semantic core.

Local ndmc capability failures are specific handoffs. No firmware update, broad
routing, raw command API, model inference, or router-admin credentials.
"""
from __future__ import annotations
import json
import re
import shlex
from dataclasses import replace
from pathlib import Path
import routerkit_control as c
import routerkit_netcraze_live as live
import routerkit_netcraze_live_compat as compat
import routerkit_netcraze_external as external
from routerkit_netcraze_plan import load_local_endpoint_manifest
from routerkit_devices import normalize_trusted_device_mac

STATE = 'var/lib/routerkit/panel/native.json'
PENDING = 'var/lib/routerkit/panel/native-pending.json'


def fail(code):
    raise c.ControlError(code, 1)


def registered(raw):
    """Strict native saved-config host-name records; unknown forms never select."""
    result = {}
    for row in raw.splitlines():
        if not re.match(r'^known\s+host(?:\s|$)', row.strip()):
            continue
        try:
            words = shlex.split(row)
        except ValueError:
            fail('REGISTERED_INVENTORY_UNPROVEN')
        if words[:2] != ['known', 'host']:
            continue
        if len(words) != 4:
            fail('REGISTERED_INVENTORY_UNPROVEN')
        mac = normalize_trusted_device_mac(words[3])
        label = words[2]
        if not label or len(label) > 128 or any(ord(ch) < 32 for ch in label) or mac in result:
            fail('REGISTERED_INVENTORY_UNPROVEN')
        result[mac] = label
        if len(result) > 256:
            fail('REGISTERED_INVENTORY_UNPROVEN')
    return result


def reference(mac):
    return c.digest(('routerkit-device:' + mac).encode())[:24]


def load(root):
    item = c.optional(root / STATE)
    if not item:
        return {}
    if item[1] & 0o077:
        fail('PRIVATE_STATE_REQUIRED')
    value = c.decode(item[0])
    if not isinstance(value, dict) or len(value) > 256:
        fail('NATIVE_STATE_UNPROVEN')
    return value


def store(root, name, value):
    c.mkdir(root, (root / name).parent)
    c.publish(root, root / name, c.encode(value))


def manifest(root):
    candidates = [root / 'etc/routerkit/routerkit-local-endpoints.json',
                  root / 'etc/xray/configs/routerkit-local-endpoints.json']
    existing = [path for path in candidates if path.exists() or path.is_symlink()]
    if not existing:
        fail('ENDPOINT_MANIFEST_REQUIRED')
    manifests = [load_local_endpoint_manifest(path) for path in existing]
    if any(value != manifests[0] for value in manifests):
        fail('ENDPOINT_MANIFEST_CONFLICT')
    return manifests[0]


def inventory(root, transport):
    raw, state = live.read_state(transport)
    hosts = registered(raw)
    saved = load(root)
    try:
        plan = compat.build_live_plan(manifest(root), state)
        mapping = {b.policy_id: b.slot for b in plan.bindings if b.policy_action == 'reuse' and b.proxy_action == 'reuse'}
    except (live.LiveAdapterError, OSError, ValueError):
        mapping = {}
    return {'native_result': 'RECOVERY_HANDOFF' if (root / PENDING).exists() else 'AVAILABLE',
            'devices': [{'id': reference(mac), 'label': label, 'slot': mapping.get(state.assignment_map.get(mac)),
                         'path': 'vpn' if state.assignment_map.get(mac) in mapping else 'normal',
                         'can_restore': mac in saved} for mac, label in sorted(hosts.items())]}


def expected_normal(state, mac, previous):
    assignments = dict(state.assignments)
    if previous is None:
        assignments.pop(mac, None)
    else:
        assignments[mac] = previous
    return replace(state, assignments=tuple(sorted(assignments.items())))


def validate_normal(state, previous):
    if previous is not None:
        policies = [p for p in state.policies if p.object_id == previous]
        if len(policies) != 1 or not policies[0].global_interfaces or any(i.startswith('Proxy') for i in policies[0].global_interfaces):
            fail('ORDINARY_PATH_SELECTION_REQUIRED')
        return {'policy': previous, 'interfaces': list(policies[0].global_interfaces)}
    # None is the explicitly retained ordinary Default path, including its guard.
    if not state.default_guard:
        fail('ORDINARY_PATH_UNPROVEN')
    return {'policy': None, 'guard': list(state.default_guard)}


def change(root, transport, params, *, normal=False):
    if (root / PENDING).exists():
        fail('NATIVE_RECOVERY_HANDOFF')
    raw, before = live.read_state(transport)
    hosts = registered(raw)
    matches = [mac for mac in hosts if reference(mac) == params['device']]
    if len(matches) != 1:
        fail('SELECTED_REGISTERED_DEVICE_REQUIRED')
    mac = matches[0]
    saved = load(root)
    endpoints = manifest(root)
    if normal:
        record = saved.get(mac)
        if params.get('normal_path') == 'default':
            record = {'policy': None, 'normal_semantics': validate_normal(before, None)}
        if not record:
            fail('SAVED_ORDINARY_PATH_REQUIRED')
        previous = record['policy']
        if validate_normal(before, previous) != record['normal_semantics']:
            fail('ORDINARY_PATH_DRIFT')
        current = before.assignment_map.get(mac)
        # Refuse to undo an unrelated operator assignment made after RouterKit.
        owned = compat.build_live_plan(endpoints, before)
        vpn_policies = {b.policy_id for b in owned.bindings if b.policy_action == b.proxy_action == 'reuse'}
        if current == previous:
            return {'result': 'UNCHANGED'}
        if current not in vpn_policies:
            fail('DEVICE_ASSIGNMENT_DRIFT')
        after = expected_normal(before, mac, previous)
        commands = ['no ip hotspot host %s policy' % mac if previous is None else 'ip hotspot host %s policy %s' % (mac, previous)]
        rollback = ['ip hotspot host %s policy %s' % (mac, current)]
        packet = None
    else:
        packet = external.build_external_transaction(endpoints, before, device_mac=mac, profile_slot=params['slot'], allow_move=True)
        external.verify_external_transaction(packet, endpoints, before, phase='pre')
        commands, rollback = packet['commands'], packet['rollback_commands']
        if not commands:
            external.verify_external_transaction(packet, endpoints, live.read_state(transport)[1])
            return {'result': 'UNCHANGED'}
        previous = before.assignment_map.get(mac)
        if mac not in saved:
            if params.get('normal_path') == 'saved':
                fail('SAVED_ORDINARY_PATH_REQUIRED')
            if params.get('normal_path') == 'default':
                previous = None
            normal_semantics = validate_normal(before, previous)
            saved[mac] = {'policy': previous, 'normal_semantics': normal_semantics}
        after = None
    if not commands:
        external.verify_external_transaction(packet, endpoints, live.read_state(transport)[1])
        return {'result': 'UNCHANGED'}
    # Saved checkpoint must be retrievable before any write. Never substitute a
    # running snapshot or restore a whole config from another hardware model.
    startup_raw = transport.command('more startup-config')
    if not startup_raw.strip() or not live.parse_running_config(startup_raw).default_guard:
        fail('STARTUP_CHECKPOINT_REQUIRED')
    if live.parse_running_config(startup_raw) != before:
        fail('STARTUP_STATE_DRIFT')
    store(root, PENDING, {'schema': 1, 'before_raw': raw, 'startup_raw': startup_raw,
                           'commands': commands, 'rollback_commands': rollback,
                           'before': external.state_fingerprint(before), 'phase': 'prepared'})
    # Re-read the entire planner-visible state immediately before writing.
    if external.state_fingerprint(live.read_state(transport)[1]) != external.state_fingerprint(before):
        c.remove(root, root / PENDING)
        fail('NATIVE_STATE_STALE')
    try:
        for command in commands:
            transport.command(command)
        observed = live.read_state(transport)[1]
        if packet:
            proof = external.verify_external_transaction(packet, endpoints, observed, phase='running')
            if not proof['save_authorized']:
                fail('NATIVE_SAVE_NOT_AUTHORIZED')
        elif observed != after:
            fail('NATIVE_READBACK_MISMATCH')
        # Exact projection also proves every other client and Default unchanged.
        transport.command('system configuration save')
        saved_state = live.parse_running_config(transport.command('more startup-config'))
        if packet:
            external.verify_external_transaction(packet, endpoints, saved_state, phase='saved')
        elif saved_state != after:
            fail('NATIVE_SAVED_MISMATCH')
        # Prove the functional runtime path after save, separately from objects.
        from routerkit_subscription import verify
        verify(root, [p.port for p in endpoints.profiles], traffic=True)
        store(root, STATE, saved)
        c.remove(root, root / PENDING)
        return {'result': 'NORMAL_PATH_RESTORED' if normal else 'ASSIGNED', 'other_clients_changed': False, 'saved_verified': True}
    except BaseException:
        # Never save a rollback that has not been read back exactly.
        try:
            for command in rollback:
                transport.command(command)
            if live.read_state(transport)[1] != before:
                fail('NATIVE_ROLLBACK_UNPROVEN')
            transport.command('system configuration save')
            if live.parse_running_config(transport.command('more startup-config')) != before:
                fail('NATIVE_ROLLBACK_UNPROVEN')
            c.remove(root, root / PENDING)
        except BaseException:
            fail('NATIVE_RECOVERY_HANDOFF')
        fail('NATIVE_APPLY_FAILED_ROLLED_BACK')
