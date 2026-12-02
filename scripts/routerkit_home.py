"""Common CLI/panel VPN actions. No HTTP, shell console, or transport bypass."""
from __future__ import annotations
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import secrets
import tempfile

import routerkit_control as c
from routerkit_runtime_config import profiles_from_document

MAX_BODY = 2 * 1024 * 1024
ACTIONS = {
    'health': set(), 'vpn.start': set(), 'vpn.stop': {'confirm'},
    'vpn.restart': set(), 'update.check': set(), 'update.apply': {'confirm'},
    'update.rollback': {'confirm'}, 'subscription.refresh': set(),
    'subscription.enable': {'confirm'}, 'subscription.disable': set(),
    'source.inspect': {'kind', 'source'},
    'source.apply': {'candidate_id', 'selection', 'confirm', 'enroll'},
    'source.recover': {'confirm'},
    'remote.request': {'external_origin', 'native_user', 'consent', 'confirm'},
    'remote.plan': {'request_id'}, 'remote.forget': {'request_id', 'confirm'},
    'routing.change': {'add_domains', 'remove_domains', 'add_services', 'remove_services'},
    'device.assign': {'device', 'slot', 'confirm', 'normal_path'},
    'device.normal': {'device', 'confirm', 'normal_path'},
}

def reject(code='REQUEST_REJECTED'):
    raise c.ControlError(code, 1)

def validate_request(value):
    if not isinstance(value, dict) or set(value) != {'action', 'params'}:
        reject()
    action, params = value['action'], value['params']
    if not isinstance(action, str) or action not in ACTIONS or not isinstance(params, dict) or set(params) != ACTIONS[action]:
        reject()
    for field in ('confirm', 'enroll'):
        if field in params and type(params[field]) is not bool:
            reject()
    if 'confirm' in params and not params['confirm']:
        reject('CONFIRMATION_REQUIRED')
    if action.startswith('remote.'):
        from routerkit_panel_remote import validate_params
        validate_params(action, params)
    if action == 'source.inspect' and (params['kind'] not in ('json', 'https') or not isinstance(params['source'], str) or not 1 <= len(params['source'].encode()) <= MAX_BODY - 4096):
        reject()
    if action == 'source.apply':
        if not isinstance(params['candidate_id'], str) or not re.fullmatch(r'[0-9a-f]{32}', params['candidate_id']):
            reject()
        values = params['selection']
        if not isinstance(values, list) or not 1 <= len(values) <= 3 or any(not isinstance(v, dict) or set(v) != {'slot', 'choice'} or type(v['slot']) is not int or type(v['choice']) is not int or not 1 <= v['slot'] <= 3 or v['choice'] < 1 for v in values):
            reject()
        if len({v['slot'] for v in values}) != len(values) or len({v['choice'] for v in values}) != len(values):
            reject()
    if action == 'routing.change':
        if any(not isinstance(v, list) or len(v) > 100 or any(not isinstance(x, str) or len(x) > 255 for x in v) for v in params.values()):
            reject()
    if action.startswith('device.') and (not isinstance(params['device'], str) or not re.fullmatch(r'[0-9a-f]{24}', params['device'])):
        reject()
    if action.startswith('device.') and params['normal_path'] not in ('saved', 'current', 'default'):
        reject()
    if action == 'device.normal' and params['normal_path'] == 'current':
        reject()
    if action == 'device.assign' and (type(params['slot']) is not int or params['slot'] not in (1, 2, 3)):
        reject()
    return action, params


def private_json(root, name, missing=None):
    item = c.optional(root / name)
    if item is None:
        return missing
    if item[1] & 0o077:
        reject('PRIVATE_STATE_REQUIRED')
    return c.decode(item[0])


def put(root, name, value):
    path = root / name
    c.mkdir(root, path.parent)
    c.publish(root, path, c.encode(value))


def generator():
    spec = importlib.util.spec_from_file_location('routerkit_generator', Path(__file__).with_name('generate-xray-profiles.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def profile_bindings(endpoints, profiles):
    by_port = {p['port']: p for p in profiles}
    if (set(by_port) != {p.port for p in endpoints.profiles}
            or any(p.host != '127.0.0.1' or p.protocol != 'socks5' or not p.enabled for p in endpoints.profiles)):
        reject('ENDPOINT_MANIFEST_CONFLICT')
    return [by_port[p.port] for p in sorted(endpoints.profiles, key=lambda p: p.slot)]


class Home:
    def __init__(self, root=Path('/opt'), transport=None):
        self.root = Path(root)
        self.repo = Path(__file__).resolve().parents[1]
        self.transport = transport

    def gate(self):
        c.require_target(self.root)
        with c.locked(self.root):
            c.recover(self.root)
            return self.gate_locked()

    def gate_locked(self):
        """Revalidate under the lock held through the action; never recover here."""
        record, path = c.active(self.root)
        if c.require_target(self.root, record['storage']['device']) != record['storage']:
            reject('STORAGE_IDENTITY_MISMATCH')
        if path != self.repo:
            reject('ACTIVE_GENERATION_REQUIRED')
        return record, path

    def profiles(self):
        profiles = profiles_from_document(private_json(self.root, 'etc/xray/configs/03_inbounds.json'))
        from routerkit_home_native import manifest
        endpoints = manifest(self.root)
        # Slot identity comes from the accepted manifest, never JSON array order.
        return profile_bindings(endpoints, profiles)

    def snapshot(self):
        from routerkit_autostart import AutostartPaths, verify_runtime
        from routerkit_subscription import inspect
        from routerkit_routing import load_overrides, state_path, available_service_names
        import routerkit_update as update
        # Caller holds the common writer lock across this bounded consistent read.
        profiles = self.profiles()
        runtime = verify_runtime(AutostartPaths(self.root), expected_ports=tuple(p['port'] for p in profiles))
        override = load_overrides(state_path(self.root))
        native = self.native_inventory()
        from routerkit_panel_remote import status as remote_status
        panel_config = private_json(self.root, 'etc/routerkit/panel/config.json', {})
        return {
            'schema': 'routerkit.home.v1', 'running': runtime.ok,
            'profiles': [{'slot': n + 1, 'label': 'Профиль %d' % (n + 1), 'port': p['port'], 'listening': runtime.ok and p['port'] in runtime.listeners} for n, p in enumerate(profiles)],
            'autostart': bool((self.root / 'etc/init.d/S23xray-direct').stat().st_mode & 0o111),
            'subscription': inspect(self.root), 'update': update.status(self.root),
            'rollback_available': (self.root / update.PREVIOUS).exists(),
            'rollback_boundary': 'package_tuple' if (self.root / update.PREVIOUS).exists() else 'none',
            'direct_domains': list(override.direct_domains) if override else [],
            'direct_services': list(override.direct_services) if override else [],
            'services': list(available_service_names(self.repo)), **native,
            'remote_access': remote_status(self.root, panel_config.get('access', 'home')),
        }

    def native_transport(self):
        from routerkit_netcraze_live import NdmcTransport, default_ndmc_path
        if self.transport is not None:
            return self.transport
        path = default_ndmc_path()
        if path is None:
            reject('NATIVE_TRANSPORT_REQUIRED')
        # Do not execute a PATH-substituted binary outside trusted Entware.
        actual = path.resolve(strict=True)
        if self.root not in actual.parents or actual.stat().st_uid != os.geteuid() or actual.stat().st_mode & 0o022:
            reject('NATIVE_TRANSPORT_REQUIRED')
        self.transport = NdmcTransport(actual)
        return self.transport

    def native_inventory(self):
        from routerkit_home_native import inventory
        try:
            return inventory(self.root, self.native_transport())
        except (c.ControlError, OSError, ValueError):
            return {'devices': [], 'native_result': 'NATIVE_TRANSPORT_REQUIRED'}
        except Exception:
            # Native helper output contains private config. Never forward it.
            return {'devices': [], 'native_result': 'NATIVE_STATE_UNPROVEN'}

    def inspect_source(self, params):
        from routerkit_profile_source import parse_compatible_nodes, safe_node_summary
        from routerkit_profile_network import resolve_https_source, normalize_https_source_value
        source = params['source']
        payload = resolve_https_source(normalize_https_source_value(source)).payload if params['kind'] == 'https' else source
        nodes = parse_compatible_nodes(payload)
        # A fresh opaque receipt binds this selection to these exact private
        # bytes and active snapshot. Another inspect invalidates the old receipt.
        candidate_id = secrets.token_hex(16)
        put(self.root, 'var/lib/routerkit/panel/source-candidate.json', {
            'candidate_id': candidate_id,
            'kind': params['kind'], 'source': source if params['kind'] == 'https' else None,
            'payload': payload, 'active_sha256': self.config_digest(),
        })
        return {'result': 'SELECTION_REQUIRED', 'candidate_id': candidate_id, 'kind': params['kind'], 'nodes': [safe_node_summary(node, i + 1) for i, node in enumerate(nodes)],
                'slots': [{'slot': i + 1, 'port': p['port']} for i, p in enumerate(self.profiles())]}

    def config_digest(self):
        from routerkit_subscription import active_snapshot
        return c.digest(c.encode({k: c.digest(v) for k, v in active_snapshot(self.root).items()}))

    def apply_source(self, params):
        from routerkit_profile_source import parse_compatible_nodes
        from routerkit_subscription import active_snapshot, apply_update, make_bindings, SCHEMA, source_path, publish, encode, state_dir, verify
        from routerkit_xray import build_vless_outbound
        candidate = private_json(self.root, 'var/lib/routerkit/panel/source-candidate.json')
        if not candidate or candidate.get('candidate_id') != params['candidate_id'] or candidate['active_sha256'] != self.config_digest():
            reject('SELECTION_STALE')
        profiles = self.profiles()
        choices = {v['slot']: v['choice'] for v in params['selection']}
        if set(choices) != set(range(1, len(profiles) + 1)):
            reject('EXACT_INSTALLED_SLOTS_REQUIRED')
        nodes = parse_compatible_nodes(candidate['payload'])
        selected = []
        for i, profile in enumerate(profiles, start=1):
            if choices[i] > len(nodes):
                reject('SELECTION_STALE')
            selected.append((profile, nodes[choices[i] - 1]))
        snapshot = active_snapshot(self.root)
        updated = json.loads(snapshot['04_outbounds.json'])
        for profile, node in selected:
            tag = 'vless-' + profile['name']
            indexes = [i for i, out in enumerate(updated['outbounds']) if out.get('tag') == tag]
            if len(indexes) != 1:
                reject('PROFILE_BINDING_UNPROVEN')
            updated['outbounds'][indexes[0]] = build_vless_outbound(profile, node)
        from routerkit_subscription import load_source
        has_source = source_path(self.root).exists()
        if (has_source or params['enroll']) and candidate['kind'] != 'https':
            reject('PROTECTED_SUBSCRIPTION_HANDOFF')
        if has_source or params['enroll']:
            bindings = make_bindings(snapshot, nodes, {'outbounds': updated['outbounds']})
            # Validate exact identities before any active write. Keep cron untouched.
            source_value = {'schema': SCHEMA, 'url': candidate['source'], 'bindings': bindings}
        else:
            source_value = None
        # Never start a deliberately stopped VPN on a failed import. Reuse the
        # subscription owner's initial local-runtime check before our checkpoint
        # or any source/config/directory publication.
        verify(self.root, [p['port'] for p in profiles])
        # Durable coupled outbound/source checkpoint: after a crash never silently
        # refresh the new outbounds from stale identities. Other mutations are gated.
        path = self.root / 'var/lib/routerkit/panel/source-pending.json'
        put(self.root, str(path.relative_to(self.root)), {
            'schema': 1, 'before_outbounds': snapshot['04_outbounds.json'].decode(),
            'after_outbounds': encode(updated).decode(),
            'before_source': c.optional(source_path(self.root))[0].decode() if has_source else None,
            'after_source': encode(source_value).decode() if source_value else None,
        })
        c.mkdir(self.root, state_dir(self.root))
        try:
            from routerkit_mutation import source_transaction
            with source_transaction():
                result = apply_update(self.root, snapshot, updated, [p['port'] for p in profiles])
            if source_value:
                c.mkdir(self.root, source_path(self.root).parent)
                publish(source_path(self.root), encode(source_value))
                load_source(self.root)
            c.remove(self.root, path)
            c.remove(self.root, self.root / 'var/lib/routerkit/panel/source-candidate.json')
            return {'result': result.upper()}
        except BaseException:
            self.recover_source()
            raise

    def recover_source(self):
        from routerkit_subscription import source_path, conf_dir, xray_test, restart, verify, recover, encode
        path = self.root / 'var/lib/routerkit/panel/source-pending.json'
        value = private_json(self.root, str(path.relative_to(self.root)))
        if not value:
            return
        if set(value) != {'schema', 'before_outbounds', 'after_outbounds', 'before_source', 'after_source'} or value['schema'] != 1:
            reject('SOURCE_RECOVERY_UNPROVEN')
        # First recover the narrower existing subscription publication, if any.
        from routerkit_mutation import source_transaction
        with source_transaction():
            recover(self.root)
        for target, before, after in ((conf_dir(self.root) / '04_outbounds.json', value['before_outbounds'], value['after_outbounds']),
                                      (source_path(self.root), value['before_source'], value['after_source'])):
            current = c.optional(target)
            data = current[0].decode() if current else None
            if data not in (before, after):
                reject('SOURCE_RECOVERY_UNPROVEN')
        c.publish(self.root, conf_dir(self.root) / '04_outbounds.json', value['before_outbounds'].encode())
        if value['before_source'] is None:
            if source_path(self.root).exists():
                c.remove(self.root, source_path(self.root))
        else:
            c.publish(self.root, source_path(self.root), value['before_source'].encode())
        xray_test(self.root, conf_dir(self.root))
        restart(self.root)
        verify(self.root, [p['port'] for p in self.profiles()])
        c.remove(self.root, path)

    def execute(self, request):
        action, params = validate_request(request)
        self.gate()
        # All mutations run in one detached main-thread process. Nested library
        # writers use the same-process lock contract, no child CLI lock inheritance.
        with c.mutation(self.root):
            self.gate_locked()
            if action == 'source.recover':
                self.recover_source()
                return {'result': 'SOURCE_RECOVERED'}
            from routerkit_mutation import require_source_consistent
            require_source_consistent(self.root)
            if action.startswith('remote.'):
                import routerkit_panel_remote as remote
                if action == 'remote.request':
                    return remote.prepare(self.root, params)
                if action == 'remote.forget':
                    return remote.forget(self.root, params['request_id'])
                try:
                    transport = self.native_transport()
                except Exception:
                    transport = None
                return remote.plan(self.root, params['request_id'], transport)
            if action.startswith('update.'):
                # Reuse the authenticated updater without duplicating its authority.
                import routerkit_update as update
                output = io.StringIO()
                with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
                    code = update.main([action.split('.')[1], '--yes'])
                try:
                    result = json.loads(output.getvalue())
                except ValueError:
                    reject('UPDATE_FAILED')
                if code:
                    reject(result.get('result', 'UPDATE_FAILED'))
                return result
            if action == 'health':
                from routerkit_healthcheck import probe
                from routerkit_subscription import verify
                verify(self.root, [p['port'] for p in self.profiles()])
                results = [probe(self.root, p) for p in (None, *[p['port'] for p in self.profiles()])]
                return {'result': 'HEALTHY' if all(results) else 'HEALTH_FAILED', 'direct': results[0], 'profiles': results[1:]}
            if action.startswith('vpn.'):
                c.raw_init(self.root, c.active(self.root)[1], action.split('.')[1])
                if action != 'vpn.stop':
                    c.verify(self.root, c.active(self.root)[1], traffic=True)
                else:
                    # Prove cleanup through the stable runtime stop, not HTTP success.
                    c.stop(self.root, {c.active(self.root)[0]['binary_sha256']})
                return {'result': 'STOPPED' if action == 'vpn.stop' else 'RUNNING', 'native_assignments_changed': False}
            if action.startswith('subscription.'):
                from routerkit_subscription import refresh, enable, disable
                mode = action.split('.')[1]
                result = refresh(self.root) if mode == 'refresh' else (enable(self.root, self.repo / 'scripts') if mode == 'enable' else disable(self.root))
                return {'result': str(result or mode).upper()}
            if action == 'source.inspect':
                return self.inspect_source(params)
            if action == 'source.apply':
                return self.apply_source(params)
            if action == 'routing.change':
                from routerkit_routing import build_plan, apply_plan
                plan, routing, ports = build_plan(self.repo, self.root, **params)
                apply_plan(self.repo, self.root, plan, routing, ports)
                return {'result': 'APPLIED'}
            if action.startswith('device.'):
                from routerkit_home_native import change
                return change(self.root, self.native_transport(), params, normal=action == 'device.normal')
        reject()
