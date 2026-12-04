"""Small HTTPS panel, persistent detached jobs, and a strict common CLI allowlist."""
from __future__ import annotations
import argparse
import contextlib
import fcntl
import getpass
import hashlib
import hmac
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, HTTPServer
import http.client
import http.cookies
import io
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import signal
import socket
from socketserver import ThreadingMixIn
import ssl
import stat
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit

import routerkit_control as c
from routerkit_home import Home, MAX_BODY, validate_request, private_json, put, profile_bindings

CONFIG = 'etc/routerkit/panel/config.json'
DIRECTORY = 'var/lib/routerkit/panel'
JOBS = DIRECTORY + '/jobs'
COOKIE = '__Host-routerkit'
SESSION_TTL = 3600
MAX_JOBS = 32
_RECEIPTS_HELD = set()
ID = re.compile(r'^[0-9a-f]{32}$')
ENV = {'PATH': '/opt/sbin:/opt/bin:/usr/sbin:/usr/bin:/sbin:/bin', 'HOME': '/opt', 'PYTHONDONTWRITEBYTECODE': '1'}
INIT = b'#!/bin/sh\nexec /opt/bin/python3 -I -B /opt/lib/routerkit/panel-v1/routerkit_panel_boot.py "${1:-}"\n'


def fail(code, status=400):
    error = c.ControlError(code, 1)
    error.http_status = status
    raise error


def safe_code(exc):
    code = exc.code if isinstance(exc, c.ControlError) else 'OPERATION_FAILED'
    return code if isinstance(code, str) and re.fullmatch(r'[A-Z][A-Z0-9_]{0,63}', code) else 'OPERATION_FAILED'


def password_record(password, salt=None):
    if not isinstance(password, str) or not 12 <= len(password) <= 256:
        fail('PASSWORD_LENGTH_12_256')
    salt = secrets.token_bytes(32) if salt is None else salt
    return {'algorithm': 'pbkdf2-sha256', 'iterations': 600000, 'salt': salt.hex(),
            'hash': hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 600000).hex()}


def check_password(password, record):
    if not isinstance(password, str) or len(password) > 256:
        return False
    value = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(record['salt']), 600000).hex()
    return hmac.compare_digest(value, record['hash'])


def load_config(root):
    value = private_json(root, CONFIG)
    if (not isinstance(value, dict) or set(value) != {'schema', 'bind', 'port', 'origin', 'password', 'access'} or value['schema'] != 1
            or value['access'] not in ('home', 'remote-handoff') or type(value['port']) is not int or not 1024 <= value['port'] <= 65535):
        fail('PANEL_SETUP_REQUIRED')
    address = ipaddress.ip_address(value['bind'])
    if address.version != 4 or not (address.is_loopback or address in ipaddress.ip_network('10.0.0.0/8') or address in ipaddress.ip_network('172.16.0.0/12') or address in ipaddress.ip_network('192.168.0.0/16')):
        fail('PRIVATE_BIND_REQUIRED')
    if value['origin'] != 'https://%s:%d' % (address, value['port']):
        fail('PANEL_ORIGIN_INVALID')
    pw = value['password']
    if (not isinstance(pw, dict) or set(pw) != {'algorithm', 'iterations', 'salt', 'hash'} or pw['algorithm'] != 'pbkdf2-sha256'
            or pw['iterations'] != 600000 or any(not isinstance(pw[k], str) or not re.fullmatch('[0-9a-f]{64}', pw[k]) for k in ('salt', 'hash'))):
        fail('PANEL_AUTH_INVALID')
    return value


class Auth:
    def __init__(self, root, password, clock=time.time):
        self.root, self.password, self.clock = root, password, clock
        self.lock = threading.RLock()
        self.attempts = {}

    def sessions(self):
        value = private_json(self.root, DIRECTORY + '/sessions.json', {})
        if not isinstance(value, dict) or len(value) > 16:
            fail('SESSION_STATE_INVALID', 503)
        now = self.clock()
        return {key: val for key, val in value.items() if isinstance(val, dict) and set(val) == {'csrf', 'expires'} and type(val['expires']) is int and val['expires'] > now}

    def save(self, sessions):
        put(self.root, DIRECTORY + '/sessions.json', sessions)

    def login(self, password, peer):
        with self.lock:
            now = self.clock()
            self.attempts = {key: vals for key, values in self.attempts.items() if (vals := [v for v in values if v > now - 60])}
            if len(self.attempts) >= 256 or len(self.attempts.get(peer, [])) >= 5 or sum(map(len, self.attempts.values())) >= 30:
                fail('LOGIN_RATE_LIMIT', 429)
            self.attempts.setdefault(peer, []).append(now)
            if not check_password(password, self.password):
                fail('LOGIN_FAILED', 401)
            sessions = self.sessions()
            if len(sessions) >= 16:
                sessions.pop(min(sessions, key=lambda k: sessions[k]['expires']))
            token, csrf = secrets.token_hex(32), secrets.token_hex(32)
            sessions[c.digest(token.encode())] = {'csrf': csrf, 'expires': int(now + SESSION_TTL)}
            self.save(sessions)
            return token, csrf

    def session(self, cookie):
        if not isinstance(cookie, str) or len(cookie) > 1024:
            fail('AUTH_REQUIRED', 401)
        cookies = SimpleCookie()
        try:
            cookies.load(cookie)
            token = cookies[COOKIE].value
        except (KeyError, http.cookies.CookieError):
            fail('AUTH_REQUIRED', 401)
        if not re.fullmatch(r'[0-9a-f]{64}', token):
            fail('AUTH_REQUIRED', 401)
        key = c.digest(token.encode())
        with self.lock:
            value = self.sessions().get(key)
        if not value:
            fail('AUTH_REQUIRED', 401)
        return key, value['csrf']

    def logout(self, key):
        with self.lock:
            sessions = self.sessions()
            sessions.pop(key, None)
            self.save(sessions)


class Jobs:
    """Submission is idempotent; job lifetime and receipt outlive HTTP and server."""
    def __init__(self, root, launch=None):
        self.root = Path(root)
        self.launch = launch or self.spawn

    def spawn(self, job_id):
        subprocess.Popen([str(self.root / 'bin/routerkit'), 'panel', 'job', job_id], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=ENV, start_new_session=True, close_fds=True)

    @contextlib.contextmanager
    def receipts(self):
        """Short cross-process receipt I/O lock, independent of the mutator.

        Lock the existing directory, so a GET creates no lock/state file. All
        receipt reads, replacements and retention share this stable inode.
        Acquire the common mutator first when both are needed; never hold this
        lock through execution or worker launch. Same-thread nesting is local.
        """
        key = (os.getpid(), threading.get_ident(), str(self.root))
        if key in _RECEIPTS_HELD:
            yield
            return
        directory = self.root / JOBS
        c.chain(self.root, directory / 'receipt')
        try:
            fd = os.open(str(directory), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        except FileNotFoundError:
            fail('JOB_NOT_FOUND', 404)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            before = os.fstat(fd)
            try:
                current = directory.lstat()
            except FileNotFoundError:
                fail('UNSAFE_DIRECTORY')
            if (not stat.S_ISDIR(before.st_mode) or before.st_uid != os.geteuid() or before.st_mode & 0o022
                    or (before.st_dev, before.st_ino, before.st_mode, before.st_uid)
                    != (current.st_dev, current.st_ino, current.st_mode, current.st_uid)):
                fail('UNSAFE_DIRECTORY')
            _RECEIPTS_HELD.add(key)
            try:
                yield
            finally:
                _RECEIPTS_HELD.remove(key)
        finally:
            os.close(fd)

    def read(self, job_id):
        if not isinstance(job_id, str) or not ID.fullmatch(job_id):
            fail('JOB_ID_INVALID')
        with self.receipts():
            item = private_json(self.root, JOBS + '/' + job_id + '.json')
            if item is None:
                fail('JOB_NOT_FOUND', 404)
            return {k: item[k] for k in ('id', 'state', 'action', 'created', 'result') if k in item}

    def submit(self, body):
        if not isinstance(body, dict) or set(body) != {'request_id', 'action', 'params'} or not isinstance(body['request_id'], str) or not ID.fullmatch(body['request_id']):
            fail('REQUEST_REJECTED')
        request = {'action': body['action'], 'params': body['params']}
        validate_request(request)
        identifier = body['request_id']
        fingerprint = c.digest(c.encode(request))
        with c.mutation(self.root):
            c.mkdir(self.root, self.root / JOBS)
            with self.receipts():
                self.reconcile_locked()
                directory = self.root / JOBS
                existing = private_json(self.root, JOBS + '/' + identifier + '.json')
                if existing:
                    if existing['fingerprint'] != fingerprint:
                        fail('IDEMPOTENCY_CONFLICT', 409)
                    return self.read(identifier)
                rows = list(directory.iterdir())
                if len(rows) > MAX_JOBS * 2:
                    fail('JOB_STATE_UNPROVEN', 503)
                records = []
                for row in rows:
                    if row.name.endswith('.json') and ID.fullmatch(row.stem):
                        value = private_json(self.root, JOBS + '/' + row.name)
                        records.append((row, value))
                        if value['state'] in ('queued', 'running'):
                            fail('BUSY', 409)
                # Bounded retention, removing only exact recognized completed jobs.
                while len(records) >= MAX_JOBS:
                    row, old = min(records, key=lambda pair: pair[1]['created'])
                    c.remove(self.root, row)
                    request_path = directory / (row.stem + '.request')
                    if request_path.exists():
                        c.remove(self.root, request_path)
                    records.remove((row, old))
                put(self.root, JOBS + '/' + identifier + '.request', request)
                put(self.root, JOBS + '/' + identifier + '.json', {'id': identifier, 'state': 'queued', 'action': request['action'],
                    'created': int(time.time()), 'fingerprint': fingerprint})
        # Launch after dropping the shared flock: frozen dispatch is itself a
        # nonblocking lock owner. A fast child must not race its parent lock.
        try:
            self.launch(identifier)
        except (OSError, ValueError):
            with c.mutation(self.root):
                self.finish(identifier, {'result': 'JOB_LAUNCH_FAILED'}, failed=True)
            fail('JOB_LAUNCH_FAILED', 503)
        return self.read(identifier)

    def finish(self, job_id, result, *, failed=False):
        with self.receipts():
            path = JOBS + '/' + job_id + '.json'
            item = private_json(self.root, path)
            item.update(state='failed' if failed else 'complete', result=result)
            item.pop('pid', None)
            put(self.root, path, item)
            request = self.root / JOBS / (job_id + '.request')
            if request.exists():
                c.remove(self.root, request)

    def poll(self, job_id):
        # A dead worker must reach a terminal receipt even while the live daemon
        # rejects active state reads pending explicit source recovery. A busy
        # live writer remains pollable; never replay or recover an active job.
        try:
            self.reconcile()
        except c.ControlError as exc:
            if exc.code != 'BUSY':
                raise
        return self.read(job_id)

    def reconcile(self):
        """Never retry a mutation after unknown completion or power loss."""
        with c.mutation(self.root):
            if (self.root / JOBS).exists():
                with self.receipts():
                    self.reconcile_locked()

    def reconcile_locked(self):
        # Caller holds common mutation + receipt locks, in that order.
        directory = self.root / JOBS
        rows = list(directory.iterdir())
        if len(rows) > MAX_JOBS * 2:
            fail('JOB_STATE_UNPROVEN', 503)
        for row in rows:
            if not row.name.endswith('.json') or not ID.fullmatch(row.stem):
                continue
            item = private_json(self.root, JOBS + '/' + row.name)
            if item['state'] not in ('queued', 'running'):
                continue
            epoch = item.get('pid')
            if epoch and c.epoch(epoch[0]) == tuple(epoch):
                continue
            # A just-spawned guarded worker can still be waiting at dispatch.
            if item['state'] == 'queued' and time.time() - item['created'] < 30:
                continue
            result = 'INTERRUPTED_REVIEW_REQUIRED'
            if item['action'].startswith('update.'):
                active = c.active(self.root)[0]
                before = item.get('generation')
                if before and before != active['release']:
                    result = 'GENERATION_CHANGED_REVIEW_REQUIRED'
            self.finish(row.stem, {'result': result}, failed=True)

    def run(self, identifier, home):
        if not ID.fullmatch(identifier):
            fail('JOB_ID_INVALID')
        with c.mutation(self.root), self.receipts():
            item = private_json(self.root, JOBS + '/' + identifier + '.json')
            if not item or item['state'] != 'queued':
                fail('JOB_ALREADY_CLAIMED', 409)
            request = private_json(self.root, JOBS + '/' + identifier + '.request')
            validate_request(request)
            if c.digest(c.encode(request)) != item['fingerprint']:
                fail('JOB_REQUEST_DRIFT')
            item.update(state='running', pid=list(c.epoch(os.getpid())), generation=c.active(self.root)[0]['release'])
            put(self.root, JOBS + '/' + identifier + '.json', item)
        # execute acquires the writer lock itself. No parent lock/child deadlock.
        try:
            result = home.execute(request)
            self.finish(identifier, result, failed=result.get('result') in ('HEALTH_FAILED',))
        except BaseException as exc:
            self.finish(identifier, {'result': safe_code(exc)}, failed=True)
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise


from routerkit_http_bounds import HeaderReader


class GenerationGuard:
    """Pin one fully verified tree; subsequent HTTP checks only stat its files.

    Metadata is captured before the owning full integrity check under the writer
    lock and compared afterwards. ctime catches content writes even if mtime is
    restored; directory metadata catches added/removed tree entries. Privileged
    actions still run the full owning check under their own mutation lock.
    """
    def __init__(self, home):
        self.root = home.root
        with c.mutation(self.root):
            self.paths = [self.root / c.ACTIVE, self.root / 'sbin/xray', home.repo]
            for count, path in enumerate(home.repo.rglob('*')):
                if count >= c.MAX_FILES * 4:
                    fail('TREE_BOUND', 503)
                self.paths.append(path)
            # Parent identity/mode changes are unsafe, but unrelated mutable
            # state can legitimately change their directory timestamps.
            self.parents = set()
            for path in self.paths:
                self.parents.update(p for p in path.parents if p == self.root or self.root in p.parents)
            self.before = self.metadata()
            home.gate_locked()
            self.check()

    def metadata(self):
        def stamp(path, parent=False):
            m = path.lstat()
            identity = (m.st_dev, m.st_ino, m.st_mode, m.st_uid, m.st_gid)
            return identity if parent else identity + (m.st_nlink, m.st_size, m.st_mtime_ns, m.st_ctime_ns)
        return ([stamp(p) for p in self.paths], {p: stamp(p, True) for p in self.parents})

    def check(self):
        if os.path.lexists(self.root / c.JOURNAL):
            fail('RECOVERY_REQUIRED', 503)
        try:
            c.guard_mount(self.root)
            if self.metadata() == self.before:
                return
        except (OSError, c.ControlError):
            pass
        fail('PANEL_RESTARTING', 503)


class PanelServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 8
    def __init__(self, config, home, jobs, *, tls_context):
        self.config, self.home, self.jobs = config, home, jobs
        self.generation = GenerationGuard(home)
        self.auth = Auth(home.root, config['password'])
        self.slots = threading.BoundedSemaphore(8)
        self.rate_lock = threading.Lock()
        self.rate = []
        super().__init__((config['bind'], config['port']), Handler)
        self.socket = tls_context.wrap_socket(self.socket, server_side=True, do_handshake_on_connect=False)

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        def expire():
            try:
                request.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        deadline = threading.Timer(15, expire)
        deadline.daemon = True
        deadline.start()
        try:
            request.settimeout(8)
            request.do_handshake()
            super().process_request_thread(request, address)
        except (OSError, ssl.SSLError):
            self.shutdown_request(request)
        finally:
            deadline.cancel()
            self.slots.release()

    def handle_error(self, request, address):
        pass  # Never print request data, passwords, sources or helper stderr.

    def throttle(self):
        with self.rate_lock:
            now = time.monotonic()
            self.rate = [v for v in self.rate if v > now - 60]
            if len(self.rate) >= 240:
                fail('REQUEST_RATE_LIMIT', 429)
            self.rate.append(now)


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'
    server_version = 'RouterKit'
    sys_version = ''
    def log_message(self, *args):
        pass
    def send_error(self, code, message=None, explain=None):
        self.reply(code, {'result': 'HTTP_REJECTED'})
    def parse_request(self):
        stream = self.rfile
        self.rfile = HeaderReader(stream)
        try:
            return super().parse_request()
        finally:
            self.rfile = stream
    def reply(self, status, value, *, content_type='application/json; charset=utf-8', cookie=None):
        data = c.encode(value) if not isinstance(value, bytes) else value
        self.send_response(status)
        for key, val in {
            'Content-Type': content_type, 'Content-Length': str(len(data)), 'Cache-Control': 'no-store',
            'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer', 'X-Frame-Options': 'DENY',
            'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'",
            'Strict-Transport-Security': 'max-age=31536000', 'Connection': 'close',
        }.items():
            self.send_header(key, val)
        if cookie:
            self.send_header('Set-Cookie', cookie)
        self.end_headers()
        self.wfile.write(data)
    def body(self):
        lengths = self.headers.get_all('Content-Length') or []
        if self.headers.get('Transfer-Encoding') or len(lengths) != 1 or not re.fullmatch(r'[0-9]{1,8}', lengths[0]):
            fail('BODY_LENGTH_REQUIRED', 411)
        length = int(lengths[0])
        if not 1 <= length <= MAX_BODY:
            fail('BODY_TOO_LARGE', 413)
        if self.headers.get('Content-Type') != 'application/json':
            fail('JSON_REQUIRED', 415)
        data = self.rfile.read(length)
        if len(data) != length:
            fail('BODY_INCOMPLETE')
        try:
            return c.decode(data)
        except (ValueError, UnicodeError, c.ControlError):
            fail('JSON_INVALID')
    def handle_api(self, method):
        self.server.throttle()
        origin = self.server.config['origin']
        hosts = self.headers.get_all('Host') or []
        if hosts != [urlsplit(origin).netloc]:
            fail('HOST_REJECTED', 403)
        origins = self.headers.get_all('Origin') or []
        if origins not in ([], [origin]) or (method == 'POST' and origins != [origin]):
            fail('ORIGIN_REJECTED', 403)
        if self.headers.get('Sec-Fetch-Site') not in (None, 'same-origin', 'none'):
            fail('CROSS_SITE_REJECTED', 403)
        if '?' in self.path or '%' in self.path or '\\' in self.path or len(self.path) > 128:
            fail('PATH_REJECTED', 404)
        if method == 'GET' and self.path in ('/', '/app.js', '/style.css'):
            self.server.generation.check()
            name = {'/': 'index.html', '/app.js': 'app.js', '/style.css': 'style.css'}[self.path]
            types = {'index.html': 'text/html; charset=utf-8', 'app.js': 'text/javascript; charset=utf-8', 'style.css': 'text/css; charset=utf-8'}
            data, _ = c.read(Path(__file__).resolve().parents[1] / 'assets/panel' / name, 256 * 1024)
            self.reply(200, data, content_type=types[name])
            return
        if method == 'POST' and self.path == '/api/login':
            self.server.generation.check()
            body = self.body()
            if not isinstance(body, dict) or set(body) != {'password'}:
                fail('REQUEST_REJECTED')
            token, csrf = self.server.auth.login(body['password'], self.client_address[0])
            self.reply(200, {'csrf': csrf}, cookie=COOKIE + '=' + token + '; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=' + str(SESSION_TTL))
            return
        key, csrf = self.server.auth.session(self.headers.get('Cookie'))
        if method == 'POST':
            tokens = self.headers.get_all('X-CSRF-Token') or []
            if len(tokens) != 1 or not hmac.compare_digest(tokens[0], csrf):
                fail('CSRF_REJECTED', 403)
        self.server.generation.check()
        if method == 'GET' and self.path == '/api/session':
            self.reply(200, {'csrf': csrf})
        elif method == 'POST' and self.path == '/api/logout':
            if self.body() != {}:
                fail('REQUEST_REJECTED')
            self.server.auth.logout(key)
            self.reply(200, {'result': 'LOGGED_OUT'}, cookie=COOKIE + '=; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=0')
        elif method == 'GET' and self.path == '/api/state':
            # Snapshot uses the same gate; serving itself holds no writer flock.
            with c.mutation(self.server.home.root):
                self.server.home.gate_locked()
                self.server.jobs.reconcile()
                from routerkit_mutation import require_source_consistent
                require_source_consistent(self.server.home.root)
                value = self.server.home.snapshot()
            self.reply(200, value)
        elif method == 'GET' and self.path.startswith('/api/jobs/'):
            self.reply(200, self.server.jobs.poll(self.path[len('/api/jobs/') :]))
        elif method == 'POST' and self.path == '/api/jobs':
            self.reply(202, self.server.jobs.submit(self.body()))
        else:
            fail('ENDPOINT_NOT_FOUND', 404)
    def dispatch_request(self, method):
        try:
            self.handle_api(method)
        except (BrokenPipeError, ConnectionResetError, socket.timeout):
            pass
        except BaseException as exc:
            try:
                self.reply(getattr(exc, 'http_status', 409 if safe_code(exc) == 'BUSY' else 400), {'result': safe_code(exc)})
            except (OSError, ValueError):
                pass
    def do_GET(self):
        self.dispatch_request('GET')
    def do_POST(self):
        self.dispatch_request('POST')
    def do_HEAD(self):
        self.reply(405, {'result': 'METHOD_REJECTED'})
    do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_TRACE = do_CONNECT = do_HEAD


def tls(root):
    directory = root / 'etc/routerkit/panel'
    for name in ('server.crt', 'server.key'):
        data, mode = c.read(directory / name, 65536)
        if mode & 0o077 or not data:
            fail('TLS_PRIVATE_FILE_REQUIRED')
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(str(directory / 'server.crt'), str(directory / 'server.key'))
    return context


def listener_ready(root, config):
    """Local HTTPS identity proof, trusting only the installed panel certificate."""
    connection = None
    try:
        context = ssl.create_default_context(cafile=str(root / 'etc/routerkit/panel/server.crt'))
        connection = http.client.HTTPSConnection(config['bind'], config['port'], context=context, timeout=1)
        connection.request('GET', '/', headers={'Host': urlsplit(config['origin']).netloc})
        response = connection.getresponse()
        return response.status == 200 and b'RouterKit' in response.read(65536)
    except (OSError, ssl.SSLError, http.client.HTTPException, ValueError):
        return False
    finally:
        if connection:
            connection.close()


def access_handoff(access, root=None):
    from routerkit_panel_remote import status, handoff, BLOCKERS
    if root is not None:
        return status(root, access)
    if access == 'home':
        return {'result': 'DISABLED', 'configured': False}
    return handoff(blockers=('REMOTE_REQUEST_REQUIRED',) + BLOCKERS)


def setup(root, bind, port, access, password, endpoint_manifest_file=None):
    home = Home(root)
    home.gate()
    with c.mutation(root):
        if (root / CONFIG).exists():
            fail('PANEL_ALREADY_CONFIGURED')
        if endpoint_manifest_file is not None:
            from routerkit_netcraze_plan import load_local_endpoint_manifest
            from routerkit_runtime_config import profiles_from_document
            endpoints = load_local_endpoint_manifest(Path(endpoint_manifest_file))
            profiles = profiles_from_document(private_json(root, 'etc/xray/configs/03_inbounds.json'))
            profile_bindings(endpoints, profiles)
            destination = root / 'etc/routerkit/routerkit-local-endpoints.json'
            old = c.optional(destination)
            data = c.read(Path(endpoint_manifest_file), 32768)[0]
            if old and load_local_endpoint_manifest(destination) != endpoints:
                fail('ENDPOINT_MANIFEST_CONFLICT')
            c.mkdir(root, destination.parent)
            if not old:
                c.publish(root, destination, data)
        home.profiles()  # explicit accepted slot/port bindings, before TLS writes
        config = {'schema': 1, 'bind': bind, 'port': port, 'origin': 'https://%s:%d' % (bind, port),
                  'password': password_record(password), 'access': access}
        directory = root / 'etc/routerkit/panel'
        c.mkdir(root, directory)
        # Validate address before a subprocess or writing the durable config.
        put(root, CONFIG, config)
        try:
            load_config(root)
            # Standard OpenSSL TLS, separate private panel identity. No router
            # password, cloud enrollment, secret-bearing URL or default password.
            c.run([str(root / 'bin/openssl'), 'req', '-x509', '-newkey', 'rsa:3072', '-sha256', '-nodes', '-days', '825',
                   '-subj', '/CN=RouterKit', '-addext', 'subjectAltName=IP:' + bind,
                   '-keyout', str(directory / 'server.key'), '-out', str(directory / 'server.crt')], 60)
            for name in ('server.key', 'server.crt'):
                (directory / name).chmod(0o600)
                c.sync(directory)
            tls(root)
            stable = root / 'lib/routerkit/panel-v1/routerkit_panel_boot.py'
            data = Path(__file__).with_name('routerkit_panel_boot.py').read_bytes()
            old = c.optional(stable)
            if old and old[0] != data:
                fail('PANEL_BOOT_ABI_HANDOFF')
            c.mkdir(root, stable.parent)
            c.publish(root, stable, data)
            init = root / 'etc/init.d/S80routerkit-panel'
            old = c.optional(init)
            if old and old[0] != INIT:
                fail('PANEL_INIT_CONFLICT')
            c.publish(root, init, INIT, 0o644)
            c.mkdir(root, root / DIRECTORY)
        except BaseException:
            # Partial private TLS files may be retained for explicit recovery;
            # config never presents an incomplete setup as usable.
            c.remove(root, root / CONFIG)
            raise
    c.run([str(root / 'bin/python3'), '-I', '-B', str(stable), 'start'], 15)
    for attempt in range(20):
        if listener_ready(root, config):
            break
        time.sleep(0.25)
    else:
        c.run([str(root / 'bin/python3'), '-I', '-B', str(stable), 'stop'], 15)
        fail('PANEL_LISTENER_UNPROVEN')
    with c.mutation(root):
        c.publish(root, init, INIT, 0o755)
    fingerprint = hashlib.sha256(ssl.PEM_cert_to_DER_cert(c.read(directory / 'server.crt')[0].decode())).hexdigest()
    return {'result': 'TLS_TRUST_REQUIRED', 'origin': config['origin'], 'certificate_sha256': fingerprint,
            'remote_access': access_handoff(access)['result'], 'access_handoff': access_handoff(access)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='mode', required=True)
    install = sub.add_parser('setup', help='Target-only HTTPS first setup; hidden new panel password, no cloud/WAN writes')
    install.add_argument('--bind', required=True, help='Exact home RFC1918 IPv4 address')
    install.add_argument('--port', type=int, default=8443)
    install.add_argument('--access', choices=('home', 'remote-handoff'), default='home')
    install.add_argument('--yes', action='store_true')
    install.add_argument('--endpoint-manifest-file', help='Protected accepted endpoint manifest when not already installed; never infer slot order')
    sub.add_parser('serve', help='Private supervisor entry; HTTPS only')
    job = sub.add_parser('job', help='Private durable worker entry')
    job.add_argument('id')
    action = sub.add_parser('action', help='Same operation allowlist as UI; owner-only JSON request input')
    action.add_argument('--request-file', required=True)
    sub.add_parser('status', help='Safe status and access handoff')
    sub.add_parser('disable', help='Stop panel and disable its autostart; VPN is unchanged')
    args = parser.parse_args(argv)
    root, home = Path('/opt'), Home()
    try:
        home.gate()
        if args.mode == 'setup':
            if not args.yes:
                fail('CONFIRMATION_REQUIRED')
            password = getpass.getpass('Новый пароль панели (12–256 символов): ')
            if getpass.getpass('Повторите пароль: ') != password:
                fail('PASSWORD_MISMATCH')
            result = setup(root, args.bind, args.port, args.access, password, args.endpoint_manifest_file)
        elif args.mode == 'job':
            Jobs(root).run(args.id, home)
            return 0
        elif args.mode == 'action':
            data, mode = c.read(Path(args.request_file), MAX_BODY)
            if mode & 0o077:
                fail('PRIVATE_REQUEST_REQUIRED')
            result = home.execute(c.decode(data))
        elif args.mode == 'serve':
            with c.mutation(root):
                home.recover_source()
                Jobs(root).reconcile()
                config = load_config(root)
                server = PanelServer(config, home, Jobs(root), tls_context=tls(root))
            server.serve_forever(poll_interval=0.5)
            return 0
        elif args.mode == 'disable':
            c.run([str(root / 'bin/python3'), '-I', '-B', str(root / 'lib/routerkit/panel-v1/routerkit_panel_boot.py'), 'stop'], 15)
            with c.mutation(root):
                c.publish(root, root / 'etc/init.d/S80routerkit-panel', INIT, 0o644)
            result = {'result': 'PANEL_DISABLED'}
        else:
            config = load_config(root)
            access = access_handoff(config['access'], root)
            result = {'result': 'CONFIGURED', 'origin': config['origin'], 'access': config['access'], 'remote_access': access['result'], 'access_handoff': access}
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except BaseException as exc:
        print(json.dumps({'result': safe_code(exc)}))
        return 1

if __name__ == '__main__':
    raise SystemExit(main())
