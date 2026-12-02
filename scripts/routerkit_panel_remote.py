"""Protected optional remote intent and read-only native planning.

No native writes, origin activation, trust enrollment or authentication delegation.
The documented command projection is source/synthetic only; exact firmware and
upstream CA/name/auth/browser acceptance are still mandatory capability handoffs.
"""
from __future__ import annotations
import hashlib
from pathlib import Path
import re
import secrets
import shlex
import ssl
from urllib.parse import urlsplit

import routerkit_control as c

REQUEST = 'var/lib/routerkit/panel/remote-request.json'
PLAN = 'var/lib/routerkit/panel/remote-plan.json'
SCHEMA = 'routerkit.panel.remote-request.v1'
PLAN_SCHEMA = 'routerkit.panel.remote-plan.v1'
CAPABILITY = 'native_authenticated_https_web_application'
PORTS = (443, 5083, 5443, 8083, 8443, 65083)
SCOPES = {'cloud', 'domain', 'native_https'}
ID = re.compile(r'[0-9a-f]{32}')
LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?')
USER = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,31}')
BLOCKERS = (
    'EXACT_FIRMWARE_REMOTE_ACCEPTANCE_REQUIRED',
    'ROUTER_MODE_AND_CLOUD_COMPONENT_REQUIRED',
    'CLOUD_FIRMWARE_ELIGIBILITY_REQUIRED',
    'CRAZEDNS_DOMAIN_AND_HTTPS_LISTENER_REQUIRED',
    'UPSTREAM_CA_AND_HOSTNAME_VERIFICATION_UNPROVEN',
    'ROUTER_LOCAL_HTTPS_UPSTREAM_UNPROVEN',
    'NATIVE_AUTH_LOGIN_POST_COOKIE_ACCEPTANCE_REQUIRED',
    'EXTERNAL_HOST_ORIGIN_ENROLLMENT_INACTIVE',
    'READBACK_SAVE_ROLLBACK_ACCEPTANCE_REQUIRED',
)
TRANSACTION = (
    'accepted_exact_model_channel_display_build_routerkit_revision_and_operation',
    'fresh_private_startup_checkpoint_and_unchanged_prestate',
    'trusted_upstream_certificate_success_wrong_ca_and_hostname_refusal',
    'preserve_external_host_and_origin_without_forced_rewrite',
    'native_auth_then_separate_panel_login_cookie_csrf_post_logout',
    'exact_running_readback_before_save_and_exact_saved_readback',
    'functional_external_https_and_independent_lan_recovery',
    'exact_reverse_delta_readback_then_save_or_unknown_outcome_no_replay',
)


def fail(code):
    raise c.ControlError(code, 1)


def validate_params(action, params):
    """Shared HTTP/CLI typed boundary; no URL fetch, credentials or raw CLI."""
    if action == 'remote.request':
        origin, user, consent = params['external_origin'], params['native_user'], params['consent']
        if not isinstance(origin, str) or len(origin) > 253 or not isinstance(user, str) or not USER.fullmatch(user):
            fail('REMOTE_REQUEST_INVALID')
        try:
            parsed = urlsplit(origin)
            host, port = parsed.hostname, parsed.port or 443
        except ValueError:
            fail('REMOTE_ORIGIN_INVALID')
        # Exact canonical HTTPS origin, DNS only; no userinfo/path/query/fragment,
        # Unicode, wildcard, trailing dot, implicit default-port aliases or IPs.
        if (not host or len(host.split('.')) < 3 or any(not LABEL.fullmatch(x) for x in host.split('.'))
                or all(x.isdigit() for x in host.split('.')) or port not in PORTS
                or origin != 'https://' + host + ((':' + str(port)) if port != 443 else '')):
            fail('REMOTE_ORIGIN_INVALID')
        if (not isinstance(consent, dict) or set(consent) != SCOPES
                or any(type(v) is not bool or not v for v in consent.values())):
            fail('REMOTE_SCOPE_REQUIRED')
    else:
        if not isinstance(params['request_id'], str) or not ID.fullmatch(params['request_id']):
            fail('REMOTE_REQUEST_INVALID')


def read(root, name):
    value = c.optional(Path(root) / name)
    if value is None:
        return None
    if value[1] & 0o077:
        fail('PRIVATE_STATE_REQUIRED')
    return c.decode(value[0])


def write(root, name, value):
    path = Path(root) / name
    c.mkdir(root, path.parent)
    c.publish(root, path, c.encode(value))


def request(root):
    value = read(root, REQUEST)
    if value is None:
        return None
    if (not isinstance(value, dict) or set(value) != {'schema', 'id', 'binding', 'params'}
            or value['schema'] != SCHEMA or not isinstance(value['id'], str) or not ID.fullmatch(value['id'])
            or not isinstance(value['binding'], str) or not re.fullmatch('[0-9a-f]{64}', value['binding'])
            or not isinstance(value['params'], dict)
            or set(value['params']) != {'external_origin', 'native_user', 'consent'}):
        fail('REMOTE_STATE_REVIEW_REQUIRED')
    validate_params('remote.request', value['params'])
    return value


def binding(root):
    # Import after panel initialization; no frozen bootstrap or ABI changes.
    from routerkit_panel import load_config
    config = load_config(root)
    cert, mode = c.read(Path(root) / 'etc/routerkit/panel/server.crt', 65536)
    if mode & 0o077:
        fail('TLS_PRIVATE_FILE_REQUIRED')
    try:
        fingerprint = hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.decode())).hexdigest()
    except (ValueError, UnicodeError):
        fail('TLS_CERTIFICATE_INVALID')
    active = c.active(root)[0]
    digest = c.digest(c.encode({'origin': config['origin'], 'certificate_sha256': fingerprint, 'active': active}))
    return digest, config, fingerprint


def handoff(*, requested=False, request_id=None, blockers=BLOCKERS, **extra):
    value = {'result': 'NATIVE_HTTPS_PROXY_HANDOFF', 'configured': False,
             'capability': CAPABILITY, 'requested': requested, 'blockers': list(blockers),
             'required_evidence': ['router_mode_and_component_inventory', 'explicit_cloud_domain_consent',
                 'verified_https_upstream_to_entware', 'upstream_certificate_trust',
                 'exact_external_host_origin_enrollment', 'native_readback_then_verified_save'],
             'automatic_router_writes': False, 'native_mutation_authorized': False,
             'save_authorized': False, 'origin_enrollment_active': False,
             'panel_authentication': 'separate_panel_password', **extra}
    if request_id is not None:
        value['request_id'] = request_id
    return value


def status(root, access='home'):
    try:
        value = request(root)
    except (c.ControlError, ValueError, OSError):
        # Optional remote damage must not take the LAN service down.
        return handoff(blockers=('REMOTE_STATE_REVIEW_REQUIRED',))
    if value is None:
        return (handoff(blockers=('REMOTE_REQUEST_REQUIRED',) + BLOCKERS) if access == 'remote-handoff'
                else {'result': 'DISABLED', 'configured': False, 'requested': False, 'automatic_router_writes': False})
    return handoff(requested=True, request_id=value['id'])


def prepare(root, params):
    validate_params('remote.request', params)
    desired = {k: params[k] for k in ('external_origin', 'native_user', 'consent')}
    digest, _, _ = binding(root)
    old = request(root)
    if old:
        if old['params'] != desired or old['binding'] != digest:
            fail('REMOTE_REQUEST_CONFLICT')
        return handoff(requested=True, request_id=old['id'], request_state='reused')
    value = {'schema': SCHEMA, 'id': secrets.token_hex(16), 'binding': digest, 'params': desired}
    write(root, REQUEST, value)
    return handoff(requested=True, request_id=value['id'], request_state='created')


def selected(root, identifier):
    value = request(root)
    if not value or value['id'] != identifier:
        fail('REMOTE_REQUEST_STALE')
    return value


def forget(root, identifier):
    selected(root, identifier)
    # Cancels intent only: there is no implemented remote write to undo. Never
    # describe this as disabling a native exposure configured by another owner.
    if c.optional(Path(root) / PLAN) is not None:
        c.remove(root, Path(root) / PLAN)
    c.remove(root, Path(root) / REQUEST)
    return {'result': 'REMOTE_REQUEST_FORGOTTEN', 'configured': False, 'native_state_changed': False}


def snapshot(raw):
    """Strict documented command-group projection, not a firmware acceptance.

    Flat CLI and indented saved groups are equivalent. Unknown proxy properties
    are retained for conflict detection. Everything else is hashed privately so
    readback cannot silently accept unrelated state changes. Output is PRIVATE.
    """
    if (not isinstance(raw, str) or not raw.strip() or len(raw.encode()) > 1024 * 1024
            or '\x00' in raw or len(raw.splitlines()) > 8192):
        fail('REMOTE_NATIVE_SCHEMA_UNPROVEN')
    apps, permissions, rest = {}, set(), []
    default_guard_seen = False
    group = None
    for line in raw.splitlines():
        if len(line) > 8192:
            fail('REMOTE_NATIVE_SCHEMA_UNPROVEN')
        stripped = line.strip()
        if not stripped or stripped.startswith('!') or stripped.startswith('#'):
            if stripped == '!':
                group = None
            continue
        try:
            tokens = shlex.split(stripped, comments=False)
        except ValueError:
            fail('REMOTE_NATIVE_SCHEMA_UNPROVEN')
        if not tokens:
            fail('REMOTE_NATIVE_SCHEMA_UNPROVEN')
        if tokens[:3] == ['ip', 'hotspot', 'default-policy'] and len(tokens) > 3:
            default_guard_seen = True
        if stripped == 'exit' and group:
            group = None
            continue
        if not line[:1].isspace():
            group = None
        if tokens[:3] == ['ip', 'http', 'proxy']:
            if len(tokens) < 4 or not LABEL.fullmatch(tokens[3]):
                fail('REMOTE_NATIVE_SCHEMA_UNPROVEN')
            name = tokens[3]
            if len(tokens) == 4:
                if name in apps:
                    fail('REMOTE_NATIVE_SCHEMA_UNPROVEN')
                apps[name] = []
                group = ('proxy', name)
            else:
                apps.setdefault(name, []).append(tokens[4:])
        elif tokens[:1] == ['user'] and len(tokens) >= 2:
            if len(tokens) == 2:
                group = ('user', tokens[1])
                rest.append(tokens)
            elif tokens[2:] == ['tag', 'http-proxy']:
                permissions.add(tokens[1])
            else:
                rest.append(tokens)
        elif group and group[0] == 'proxy' and line[:1].isspace():
            apps[group[1]].append(tokens)
        elif group and group[0] == 'user' and line[:1].isspace() and tokens == ['tag', 'http-proxy']:
            permissions.add(group[1])
        else:
            # Include indentation/group context in the guard of unrelated state.
            rest.append([bool(line[:1].isspace()), *tokens])
    # The existing RouterKit native parser contract retains this Default guard.
    # Error/status text or a proxy-only fragment cannot prove object absence.
    if not default_guard_seen:
        fail('REMOTE_NATIVE_SCHEMA_UNPROVEN')
    if len(apps) > 64 or sum(map(len, apps.values())) > 1024:
        fail('REMOTE_NATIVE_SCHEMA_UNPROVEN')
    for props in apps.values():
        keys = [tuple(p[:2]) if p[:1] in (['domain'], ['ssl']) else tuple(p[:1]) for p in props]
        if any(not p for p in props) or len(set(keys)) != len(keys):
            fail('REMOTE_NATIVE_SCHEMA_UNPROVEN')
    return {'webapps': {k: sorted(v) for k, v in sorted(apps.items())},
            'http_proxy_users': sorted(permissions), 'unrelated_sha256': c.digest(c.encode(rest))}


def project(config, params, before):
    name = urlsplit(params['external_origin']).hostname.split('.')[0]
    desired = sorted([['domain', 'ndns'], ['upstream', 'https', config['bind'], str(config['port'])],
                      ['auth'], ['security-level', 'public'], ['preserve-host'], ['preserve-origin']])
    current = before['webapps'].get(name)
    action = 'create' if current is None else ('reuse' if current == desired else 'conflict')
    permission = 'reuse' if params['native_user'] in before['http_proxy_users'] else 'permission_required'
    after = c.decode(c.encode(before))
    if action != 'conflict':
        after['webapps'][name] = desired
    # Account permission is deliberately not granted: http-proxy is a global tag,
    # not an application-scoped ACL. Its exact scope is a separate operator gate.
    return {'web_application': action, 'native_account': permission,
            'name': name, 'desired_properties': desired, 'expected_projection': after}


def verify_projection(packet, raw, phase):
    """Offline readback check of a proposed projection; NEVER authorizes save."""
    if (phase not in ('pre', 'running', 'saved', 'rollback') or not packet.get('projection')
            or packet['projection']['web_application'] == 'conflict'):
        fail('REMOTE_PLAN_UNPROVEN')
    expected = packet['before'] if phase in ('pre', 'rollback') else packet['projection']['expected_projection']
    if snapshot(raw) != expected:
        fail('REMOTE_READBACK_MISMATCH')
    return {'result': 'PROJECTION_MATCH', 'native_mutation_authorized': False, 'save_authorized': False}


def plan(root, identifier, transport=None):
    value = selected(root, identifier)
    digest, config, fingerprint = binding(root)
    if digest != value['binding']:
        fail('REMOTE_REQUEST_STALE')
    blockers = list(BLOCKERS)
    packet = {'schema': PLAN_SCHEMA, 'request_id': identifier, 'binding': digest,
              'external_origin': value['params']['external_origin'],
              'upstream_origin': config['origin'], 'upstream_certificate_sha256': fingerprint,
              'native_user': value['params']['native_user'], 'transaction_requirements': list(TRANSACTION),
              'commands': [], 'rollback_commands': [], 'projection': None,
              'native_mutation_authorized': False, 'save_authorized': False, 'origin_enrollment_active': False}
    if transport is None:
        blockers.append('REMOTE_NATIVE_TRANSPORT_REQUIRED')
    else:
        try:
            before = snapshot(transport.command('show running-config'))
            startup = snapshot(transport.command('more startup-config'))
            packet.update(before=before, startup=startup, projection=project(config, value['params'], before))
            if before != startup:
                blockers.append('REMOTE_STARTUP_STATE_DRIFT')
            if packet['projection']['web_application'] == 'conflict':
                blockers.append('REMOTE_WEB_APPLICATION_CONFLICT')
            if packet['projection']['native_account'] != 'reuse':
                blockers.append('NATIVE_ACCOUNT_PERMISSION_REQUIRED')
        except Exception:
            # Transport failures can contain private native config. No raw error
            # text escapes; interrupts still propagate to the durable job owner.
            blockers.append('REMOTE_NATIVE_SCHEMA_UNPROVEN')
            packet['projection'] = None
    packet['blockers'] = blockers
    write(root, PLAN, packet)
    projection = packet['projection'] or {}
    return handoff(requested=True, request_id=identifier, blockers=blockers,
                   web_application=projection.get('web_application', 'unproven'),
                   native_account=projection.get('native_account', 'unproven'),
                   plan_recorded=True)
