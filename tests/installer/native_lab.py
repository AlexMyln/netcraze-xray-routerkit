"""Private synthetic native/seed lab. Never shipped or hardware evidence.

Real native TLS/auth/RCI/CI/fui, seed signatures and seed HTTP protocol; simulated
USB/NDM/kernel/runtime effects. Common JSON/strict-plan/native owners do the work.
"""
import ast
import copy
import datetime
from email.parser import BytesParser
from email.policy import default
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import importlib.util
import ipaddress
import json
from pathlib import Path
import secrets
import ssl
import threading
import time
import tarfile

from .synthetic import ROOT, Router, USER, SECRET, CLIENT, OTHER, CLIENT_REF
from .test_native_install import VERSION, IDENTIFICATION, TARGET, VOLUME, inventory, components
from routerkit_installer.native import Native, auth_response
from routerkit_installer import native_schema
from routerkit_installer.core import disk_binding
from routerkit_installer.private import Store
from routerkit_installer.provisioning import load_bundle
from routerkit_first_install_protocol import encode, request_digest
import routerkit_seed as seed
import routerkit_package_schema as package
from routerkit_seed_http import handler

try:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519, rsa
    from cryptography.x509.oid import NameOID
except ImportError:
    x509 = None

ROLES = {'wan': [{'id': 'PPPoE0', 'type': 'PPPoE'}], 'lan': [{'id': 'Bridge0', 'type': 'Bridge'}],
         'wifi': [{'id': 'WifiMaster0/AccessPoint0', 'type': 'AccessPoint'}]}
OPERATIONS = native_schema.OPERATIONS
_spec = importlib.util.spec_from_file_location('provision_tooling', ROOT / 'desktop/packaging/provision.py')
provision = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(provision)


class SyntheticSeed(seed.VerifiedSeed):
    """Only the absent hardware authority is modelled, for the named test tuple.

    Signature/closure/package/identity/readback/locks are not patched. The public
    verifier rejects this synthetic acceptance; this class is excluded from apps.
    """
    evidence = 'synthetic'

    def eligible(self, exact, operation):
        seed.need(exact == TARGET and self.metadata['acceptance'] == [] and operation in OPERATIONS,
                  'EXACT_FIRMWARE_ACCEPTANCE_REQUIRED')


def tgz(files):
    return seed.archive({n: ('file', data, None, 0o600) for n, data in files.items()})


def fixture(root):
    """A complete, coherent synthetic seed/capsule, signed by private temp keys."""
    root = Path(root)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    Store(root)
    app, bundle = root / 'app-input', root / 'bundle'
    app.mkdir(parents=True, mode=0o700)
    (app / 'public-runtime/manifests').mkdir(parents=True, mode=0o700)
    (app / 'public-runtime/scripts').mkdir(mode=0o700)
    bundle.mkdir(mode=0o700)
    source = 'a' * 40
    key = ed25519.Ed25519PrivateKey.generate()
    runtime_key = ed25519.Ed25519PrivateKey.generate()
    der = runtime_key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    # No vendor download or fake claim of one: this tiny dependency stands for
    # the package/OS boundary. Real Entware closure/QEMU is a separate CI job.
    ipk = tgz({'debian-binary': b'2.0\n', 'control.tar.gz': tgz({'control': b'Package: python3\nVersion: 0.0.0-synthetic\nArchitecture: aarch64-3.10\n'}),
               'data.tar.gz': tgz({'opt/share/synthetic-prerequisite': b'synthetic-only\n'})})
    elf = bytearray(64)
    elf[:5], elf[18:20] = b'\x7fELF\x02', b'\xb7\x00'
    initial = seed.archive({n: ('file', bytes(elf), None, 0o755) for n in ('bin/busybox', 'bin/opkg', 'lib/ld-2.27.so')})
    record = {'name': 'python3', 'version': '0.0.0-synthetic', 'architecture': 'aarch64-3.10',
        'filename': 'python3_0.0.0-synthetic_aarch64-3.10.ipk', 'depends': [], 'provides': [],
        'url': 'https://bin.entware.net/aarch64-k3.10/python3_0.0.0-synthetic_aarch64-3.10.ipk', 'sha256': seed.sha(ipk), 'size': len(ipk)}
    lock = {'schema': 'routerkit.entware-lock.v1', 'target': 'aarch64-k3.10', 'roots': ['python3'], 'providers': {},
        'packages': [record], 'installer': {'url': 'https://bin.entware.net/aarch64-k3.10/installer/aarch64-installer.tar.gz',
        'sha256': seed.sha(initial), 'size': len(initial)}, 'native_helper': {'path': '/bin/ndmc', 'evidence': 'static-firmware-only',
        'sha256': seed.sha(b'synthetic-helper'), 'size': len(b'synthetic-helper')}}
    public = {}
    for directory in ('scripts', 'templates', 'manifests', 'routing/services', 'assets/panel'):
        for path in (ROOT / directory).iterdir():
            name = path.relative_to(ROOT).as_posix()
            if package.allowed_content(name):
                public[name] = path.read_bytes()
    archive = io.BytesIO()
    records = {}
    with tarfile.open(fileobj=archive, mode='w', format=tarfile.USTAR_FORMAT) as tar:
        for name, data in sorted(public.items()):
            m = tarfile.TarInfo(name)
            m.mode, m.size = 0o600, len(data)
            tar.addfile(m, io.BytesIO(data))
            records[name] = {'sha256': seed.sha(data), 'size': len(data), 'mode': 0o600}
    worker = ast.parse(public['scripts/routerkit_subscription.py'])
    closure = next(ast.literal_eval(n.value) for n in worker.body if isinstance(n, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == 'BUNDLE' for t in n.targets))
    package_url = 'https://github.com/AlexMyln/netcraze-xray-routerkit/releases/download/fixture/routerkit.tar'
    metadata = encode({'schema': package.SCHEMA, 'repository': package.REPOSITORY, 'version': '0.0.0', 'sequence': 1,
        'expires': int(time.time()) + 3600, 'source_commit': source,
        'compatibility': {'control_abi': 1, 'architecture': 'linux-arm64', 'config_schema': 1, 'source_format': 'json'},
        'package': {'url': package_url, 'sha256': seed.sha(archive.getvalue()), 'size': len(archive.getvalue())},
        'files': records, 'xray': json.loads(public['manifests/xray-artifacts.json']), 'worker_bundle': list(closure)})
    trust = encode({'schema': package.TRUST_SCHEMA, 'public_key_der': der.hex(), 'fingerprint': seed.sha(der),
        'metadata_url': 'https://github.com/AlexMyln/netcraze-xray-routerkit/releases/download/fixture/release.json', 'minimum_sequence': 1})
    capsule = {'release.json': metadata, 'release.sig': runtime_key.sign(metadata), 'trust.json': trust, 'routerkit.tar': archive.getvalue()}
    scripts = {p.name: p.read_bytes() for p in (ROOT / 'desktop/seed').iterdir() if p.is_file()}
    payload = seed.build(lock, {record['sha256']: ipk, lock['installer']['sha256']: initial}, scripts, public, capsule, source)
    firmware = {k: TARGET[k] for k in native_schema.FIRMWARE}
    contract = {'schema': 'routerkit.native-contract.v1', 'firmware': firmware, 'roles': ROLES}
    config = {'schema': 'routerkit.seed-authority.v1', 'source_commit': source,
        'lock_sha256': seed.sha(seed.encode(lock)), 'runtime_fingerprint': seed.sha(der),
        'keys': {'ephemeral': key.public_key().public_bytes_raw().hex()}}
    public['manifests/entware-seed.json'] = seed.encode(lock)
    app_records = {}
    for name, data in public.items():
        path = app / 'public-runtime' / name
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.write_bytes(data)
        app_records[name] = {'sha256': seed.sha(data), 'size': len(data)}
    (app / 'install-bundle.json').write_bytes(seed.encode({'schema': 'routerkit.install-bundle.v1',
        'source_commit': source, 'target': 'linux-arm64', 'source_format': 'json', 'production_provisioned': False,
        'public_runtime': app_records, 'xray_manifest_sha256': seed.sha(public['manifests/xray-artifacts.json']),
        'seed_bootstrap': {n: {'sha256': seed.sha(b), 'size': len(b)} for n, b in scripts.items()}}))
    (app / 'seed-bootstrap').mkdir(mode=0o700)
    for name, data in scripts.items():
        (app / 'seed-bootstrap' / name).write_bytes(data)
    (root / 'unsigned-seed.tar.gz').write_bytes(payload)
    (root / 'installer.tar.gz').write_bytes(initial)
    provision.prepare(app, root / 'unsigned-seed.tar.gz', config, 'ephemeral', contract, [], root / 'request', installer=root / 'installer.tar.gz')
    # External signer model: only this test owns the ephemeral private key. The
    # actual tooling receives public pins and a detached signature, never a key.
    (root / 'external-seed.sig').write_bytes(key.sign((root / 'request/signing-input.bin').read_bytes()))
    provision.assemble(root / 'request', root / 'external-seed.sig', app, config, root / 'app')
    for name in ('seed.json', 'seed.sig', 'seed.tar.gz'):
        (bundle / name).write_bytes((root / 'app/provisioning/bundle' / name).read_bytes())
    for path in root.rglob('*'):
        if path.is_file():
            path.chmod(0o600)
    return load_fixture(root)


def load_fixture(root, *, model_hardware=True):
    value = load_bundle(Path(root) / 'bundle', release_root=Path(root) / 'app')
    return SyntheticSeed(value.metadata, value.data) if model_hardware else value


class LabJobs:
    def __init__(self, lab):
        self.lab = lab
        self.store = Store(lab.root / 'job-state')
        self.records = {}
        self.threads = []
        self.gates = {}

    def persist(self):
        self.store.write(self.records)

    def submit(self, identifier, request):
        if identifier in self.records:
            raise ValueError('NO_REPLAY')
        action, params = request['action'], request['params']
        if action not in ('runtime', 'native', 'panel', 'verify'):
            raise ValueError('OPERATION_DENIED')
        Store(self.lab.root / 'protected-requests' / identifier).write(request)
        record = {'id': identifier, 'state': 'queued', 'action': action,
                  'request_digest': request_digest(action, params, self.lab.proof()['storage']), 'result': None}
        self.records[identifier] = record
        self.persist()
        def work():
            record['state'] = 'running'
            self.persist()
            try:
                gate = self.gates.get(action)
                if gate is not None and not gate.wait(10):
                    raise ValueError('SYNTHETIC_JOB_HELD')
                self.lab.backend.state['snapshot'] = self.lab.normalized()
                binding = disk_binding(self.lab.backend.state['snapshot'], 'Media0')
                if action == 'runtime':
                    value = self.lab.backend.call('runtime', {'binding': binding, 'selection': params['selection']})
                    record['result'] = {**value, 'runtime': 'verified', 'autostart': True, 'adopted': True,
                                        'recurring': params['selection']['recurring']}
                    self.lab.runtime = True
                elif action == 'verify':
                    record['result'] = self.lab.proof()
                else:
                    record['result'] = self.lab.backend.call(action, {'binding': binding, **params})
                    if action == 'panel':
                        record['result']['certificate_sha256'] = self.lab.fingerprint
                record['state'] = 'done'
            except Exception:
                record['state'] = 'recovery'
                record['result'] = None
            self.persist()
        thread = threading.Thread(target=work, daemon=True)
        self.threads.append(thread)
        thread.start()
        return {k: record[k] for k in ('id', 'state', 'action', 'request_digest')}

    def status(self, identifier):
        return copy.deepcopy(self.records.get(identifier, {'id': identifier, 'state': 'unknown'}))

    def observe(self):
        return self.lab.proof()

    def complete(self, identifier):
        record = self.records[identifier]
        if record['state'] != 'done' or record['action'] != 'panel':
            raise ValueError('PANEL_HANDOFF_REQUIRED')
        self.lab.files[VOLUME + ':/etc/routerkit-seed/service/complete.json'] = encode(
            {'schema': 1, 'panel_job': identifier, 'handoff': record['result']})
        self.lab.retired = True
        self.lab.files.pop(VOLUME + ':/etc/routerkit-seed/service/enrollment.json', None)
        return {'state': 'complete'}


class NativeLab:
    def __init__(self, root):
        self.root = Path(root)
        self.seed = fixture(self.root / 'release')
        self.backend = Router(self.root / 'simulated-router')
        self.version, self.identification = copy.deepcopy(VERSION), copy.deepcopy(IDENTIFICATION)
        self.media, self.catalog, self.opkg, self.saved = inventory(), components(), {}, {}
        other = copy.deepcopy(self.media['Media0'])
        other.update(serial='SYNTHETIC-USB-TWO', usb={'port': 2, 'version': '3.10'}, size=16 * 1024**3)
        self.media['Media1'] = other
        self.files, self.events, self.mutations = {}, [], []
        self.session = None
        self.challenge, self.realm = 'a' * 32, 'Synthetic native lab'
        self.boot_number, self.uptime = 1, 10000
        self.busy_until = 0
        self.runtime = self.retired = False
        self.drop = None
        self.noop = None
        self.corrupt = False
        self.put = None
        self.token = secrets.token_hex(32)
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'Synthetic native lab')])
        now = datetime.datetime.now(datetime.timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(minutes=1))
            .not_valid_after(now + datetime.timedelta(hours=1))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.IPv4Address('127.0.0.1'))]), critical=False)
            .sign(key, hashes.SHA256()))
        self.cert = cert.public_bytes(serialization.Encoding.PEM)
        self.cert_path, key_path = self.root / 'lab.crt', self.root / 'lab.key'
        self.cert_path.write_bytes(self.cert)
        key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        self.cert_path.chmod(0o600)
        key_path.chmod(0o600)
        self.fingerprint = hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest()
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(self.cert_path, key_path)
        self.jobs = LabJobs(self)
        self.seed_server = None
        self.servers, self.threads = [], []
        self.native_server = self.start_server(self.native_handler(), 0)
        self.panel_server = self.start_server(self.panel_handler(), 8443)
        self.backend.panel_origin = 'https://127.0.0.1:8443'

    def start_server(self, handler_class, port, *, seed_server=False):
        class Server(ThreadingHTTPServer):
            def handle_error(self, *_):
                pass
        server = Server(('127.0.0.1', port), handler_class)
        server.socket = self.context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
        server.timeout = .05
        server.completed = False
        if seed_server:
            def run():
                while not server.completed:
                    server.handle_request()
                server.server_close()
        else:
            run = server.serve_forever
        thread = threading.Thread(target=run, daemon=True)
        self.servers.append(server)
        self.threads.append(thread)
        thread.start()
        return server

    def start_seed(self):
        # Simulate OPKG extraction using the actual checked archive parser.
        payload = self.files[VOLUME + ':/install/routerkit-seed.tar.gz']
        if payload != self.seed.data:
            raise ValueError('SEED_MISMATCH')
        seed.members(payload)
        seed.members(self.files[VOLUME + ':/install/routerkit-binding.tar.gz'])
        self.files[VOLUME + ':/etc/routerkit-seed/service/enrollment.json'] = encode(
            {'token': self.token, 'certificate': self.cert.decode(), 'bind': '127.0.0.1', 'port': 8444})
        config = {'bind': '127.0.0.1', 'port': 8444, 'expires': int(time.time()) + 3600,
                  'token_sha256': hashlib.sha256(self.token.encode()).hexdigest()}
        base = handler(self.jobs, config, time.monotonic() + 3600)
        lab = self
        class SeedHandler(base):
            def execute(self, write):
                if time.monotonic() < lab.busy_until:
                    return self.reply(503, {'result': 'NATIVE_UNAVAILABLE'})
                return super().execute(write)
            def reply(self, status, value):
                fault = 'retire' if self.path.startswith('/v1/complete/') else value.get('action') if isinstance(value, dict) else None
                if self.command == 'POST' and status == 200 and fault == lab.drop:
                    lab.drop = None
                    self.close_connection = True
                    return
                return super().reply(status, value)
        self.seed_server = self.start_server(SeedHandler, 8444, seed_server=True)

    def proof(self):
        return {'schema': 1, 'runtime': 'routerkit' if self.runtime else 'entware', 'running': self.runtime,
            'autostart': self.runtime, 'boot': hashlib.sha256(('synthetic-boot-' + str(self.boot_number)).encode()).hexdigest(),
            'storage': {'device': '/dev/sda2', 'major': 8, 'minor': 2, 'filesystem_id': VOLUME.replace('-', '')}}

    def reboot(self):
        self.boot_number += 1
        self.uptime = 1
        self.session = None
        self.busy_until = time.monotonic() + .05

    def wire(self, *_args, **_kw):
        lab = self
        class Wire(Native):
            def __init__(self):
                self.scheme, self.host, self.port = 'https', '127.0.0.1', lab.native_server.server_port
                self.context = ssl.create_default_context(cafile=str(lab.cert_path))
                self.close()
        return Wire()

    def normalized(self):
        exact = native_schema.target(self.version, self.identification)
        disks = [{'id': d['id'], 'serial': d['serial'], 'port': str(d['port']) if d['port'] else 'internal',
            'bytes': d['bytes'], 'internal': d['bus'] != 'usb', 'system': False,
            'mounted': any(p['state'] == 'MOUNTED' for p in d['partitions']),
            'filesystem': 'ext4' if d['id'] == 'Media0' and d['partitions'] else 'none'} for d in native_schema.media(self.media)]
        return {'target': {'router_id': exact['identity_sha256'], 'model': exact['model'], 'display': exact['title'],
            'build': exact['release'], 'channel': exact['sandbox'], 'arch': exact['arch']}, 'boot': self.proof()['boot'],
            'network': {k: True for k in ('wan', 'route', 'dns', 'lan', 'wifi', 'management')},
            'components': list(native_schema.REQUIRED), 'disks': disks, 'runtime': 'routerkit' if self.runtime else 'absent',
            'opt': {'disk': 'Media0' if self.opkg else None, 'filesystem': 'ext4' if self.opkg else None, 'mount': '/opt' if self.opkg else None}}

    def native_handler(self):
        lab = self
        class NativeHandler(BaseHTTPRequestHandler):
            def setup(self):
                self.request.settimeout(3)
                super().setup()
            def log_message(self, *_):
                pass
            def reply(self, status, value, *, headers=None, raw=False):
                data = value if raw else encode(value)
                self.send_response(status)
                self.send_header('Content-Type', 'application/octet-stream' if raw else 'application/json')
                self.send_header('Content-Length', str(len(data)))
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(data)
            def ready(self):
                if time.monotonic() < lab.busy_until:
                    self.reply(503, {})
                    return False
                if self.path != '/auth' and self.headers.get('Cookie') != lab.session:
                    self.reply(401, {})
                    return False
                return True
            def do_GET(self):
                lab.events.append(('GET', self.path))
                if not self.ready():
                    return
                if self.path == '/auth':
                    return self.reply(401, {}, headers={'X-NDM-Realm': lab.realm, 'X-NDM-Challenge': lab.challenge,
                        'Set-Cookie': 'lab=challenge; Path=/; HttpOnly'})
                values = {'/rci/show/version': lab.version, '/rci/show/identification': lab.identification,
                    '/rci/show/system': {'uptime': lab.uptime}, '/rci/show/media': lab.media,
                    '/rci/show/rc/opkg': lab.opkg, '/rci/show/sc/opkg': lab.saved, '/rci/components/list': lab.catalog,
                    '/rci/show/system/mode': {'active': 'router', 'selected': 'router'},
                    '/rci/show/internet/status': {k: True for k in ('enabled', 'internet', 'reliable', 'gateway-accessible', 'dns-accessible')}}
                interfaces = {}
                for rows in ROLES.values():
                    for row in rows:
                        interfaces[row['id']] = {'id': row['id'], 'interface-name': row['id'], 'type': row['type'],
                            'state': 'up', 'link': 'up', 'summary': {'layer': {k: 'running' for k in ('conf', 'link', 'ctrl', 'ipv4')}}}
                values['/rci/show/interface'] = interfaces
                if self.path == '/ci/startup-config':
                    return self.reply(200, ('known host "Fixture Device" ' + CLIENT + '\nknown host "Other" ' + OTHER + '\n').encode(), raw=True)
                if self.path.startswith('/ci/'):
                    name = self.path[4:]
                    if name not in lab.files:
                        return self.reply(404, {})
                    data = lab.files[name]
                    if lab.corrupt and name.endswith('routerkit-seed.tar.gz'):
                        data += b'corrupt'
                    if lab.drop == 'upload' and name.endswith('routerkit-binding.tar.gz'):
                        lab.drop = None
                        self.close_connection = True
                        return
                    return self.reply(200, data, raw=True)
                return self.reply(200, values[self.path]) if self.path in values else self.reply(404, {})
            def do_POST(self):
                if not self.ready():
                    return
                data = self.rfile.read(int(self.headers['Content-Length']))
                if self.path == '/auth':
                    value = json.loads(data)
                    if value != {'login': USER, 'password': auth_response(USER, SECRET, lab.realm, lab.challenge)}:
                        return self.reply(401, {})
                    lab.session = 'lab=' + secrets.token_hex(16)
                    return self.reply(200, {}, headers={'Set-Cookie': lab.session + '; Path=/; HttpOnly'})
                if self.path == '/fui':
                    message = BytesParser(policy=default).parsebytes(b'Content-Type: ' + self.headers['Content-Type'].encode() + b'\r\n\r\n' + data)
                    parts = list(message.iter_parts())
                    if parts[0].get_payload(decode=True) != b'12345' or lab.put is None:
                        return self.reply(400, {})
                    lab.files[lab.put['filename']] = parts[1].get_payload(decode=True)
                    lab.mutations.append('file-upload')
                    return self.reply(200, {})
                if self.path != '/rci/':
                    return self.reply(404, {})
                value = json.loads(data)
                kind = None
                if 'media' in value:
                    if value != {'media': {'initialize': {'name': 'Media0', 'preset': 'ext4'}}}:
                        return self.reply(400, {})
                    kind = 'format'
                    lab.media['Media0']['partition'] = {
                        'Partition1': {'id': 'Partition1', 'uuid': 'synthetic-swap', 'fstype': 'swap', 'state': 'UNMOUNTED', 'used-by': []},
                        'Partition2': {'id': 'Partition2', 'uuid': VOLUME, 'fstype': 'ext4', 'state': 'MOUNTED', 'used-by': []}}
                elif 'components' in value:
                    if 'install' in value['components']:
                        kind = 'components-queue'
                        for row in value['components']['install']:
                            lab.catalog['component'][row['component']]['queued'] = True
                    else:
                        kind = 'components-commit'
                        for row in lab.catalog['component'].values():
                            row['installed'] = TARGET['release']
                        lab.reboot()
                elif 'put' in value:
                    name = value['put']['filename']
                    if name not in (VOLUME + ':/install/routerkit-seed.tar.gz', VOLUME + ':/install/routerkit-binding.tar.gz'):
                        return self.reply(400, {})
                    lab.put = value['put']
                    return self.reply(200, {'put': {'port': {'port': 12345}}})
                elif 'opkg' in value:
                    kind = 'activate' if 'disk' in value['opkg'] else 'initrc'
                    if lab.noop != kind:
                        lab.opkg.update(value['opkg'])
                        if kind == 'activate':
                            lab.start_seed()
                elif 'system' in value:
                    if 'mount' in value['system']:
                        kind = 'storage-unmount'
                        expected = [{'filesystem': p['uuid'] + ':', 'no': True} for p in lab.media['Media0']['partition'].values() if p['state'] == 'MOUNTED']
                        if value != {'system': {'mount': expected}}:
                            return self.reply(400, {})
                        if lab.noop != kind:
                            for p in lab.media['Media0']['partition'].values():
                                p['state'] = 'UNMOUNTED'
                    elif 'reboot' in value['system']:
                        kind = 'reboot'
                        lab.reboot()
                    else:
                        kind = 'save'
                        lab.saved = copy.deepcopy(lab.opkg)
                if kind:
                    lab.mutations.append(kind)
                if kind is not None and lab.drop == kind:
                    lab.drop = None
                    self.close_connection = True
                    return
                return self.reply(200, {})
        return NativeHandler

    def panel_handler(self):
        lab = self
        class PanelHandler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass
            def do_GET(self):
                if not any(r['action'] == 'panel' and r['state'] == 'done' for r in lab.jobs.records.values()):
                    self.send_error(404)
                    return
                name = {'/': 'index.html', '/app.js': 'app.js', '/style.css': 'style.css'}.get(self.path)
                if not name:
                    return self.send_error(404)
                data = (ROOT / 'assets/panel' / name).read_bytes()
                self.send_response(200)
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        return PanelHandler

    def close(self):
        if self.seed_server:
            self.seed_server.completed = True
        for server in self.servers:
            if server is not self.seed_server:
                server.shutdown()
            server.server_close()
        for thread in self.threads + self.jobs.threads:
            thread.join(5)
