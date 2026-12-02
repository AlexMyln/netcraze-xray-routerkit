"""Synthetic TLS, private state and fake native adapters; no router access."""
import contextlib
import copy
import http.client
import io
import json
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import signal
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import routerkit_control as c
import routerkit_home as home
import routerkit_panel as panel
import routerkit_home_native as native
import routerkit_netcraze_live as live
import routerkit_netcraze_external as external
from tests.json_sources import outbound
from tests.test_routerkit_netcraze_external import brownfield_state, render_state, manifest_three

PASSWORD = 'synthetic panel test password'
MAC = '02:00:00:00:00:01'
OTHER = '02:00:00:00:00:02'
REPO = SCRIPTS.parent

class PrivateRoot(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='routerkit-panel-test-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
    def put(self, name, value, mode=0o600):
        path = self.root / name
        c.mkdir(self.root, path.parent)
        c.publish(self.root, path, value if isinstance(value, bytes) else c.encode(value), mode)
        return path
    def error(self, code, call):
        with self.assertRaises(c.ControlError) as caught:
            call()
        self.assertEqual(caught.exception.code, code)

class RequestTests(PrivateRoot):
    def test_exact_allowlist_and_no_command_path_or_unselected_device(self):
        for request in ({'action': 'shell', 'params': {}}, {'action': 'vpn.start', 'params': {'path': '/tmp/x'}},
                        {'action': 'device.assign', 'params': {'device': MAC, 'slot': 1, 'confirm': True}},
                        {'action': 'update.apply', 'params': {'confirm': 1}},
                        {'action': 'source.apply', 'params': {'candidate_id': 'a' * 32, 'selection': [{'slot': True, 'choice': 1}], 'confirm': True, 'enroll': False}},
                        {'action': 'source.apply', 'params': {'selection': [{'slot': 1, 'choice': 1}], 'confirm': True, 'enroll': False}},
                        {'action': 'source.apply', 'params': {'candidate_id': '../source', 'selection': [{'slot': 1, 'choice': 1}], 'confirm': True, 'enroll': False}},
                        {'action': 'source.inspect', 'params': {'kind': 'uri', 'source': 'removed'}}):
            self.error('REQUEST_REJECTED', lambda: home.validate_request(request))
    def test_confirmation_is_required_by_shared_cli_layer(self):
        self.error('CONFIRMATION_REQUIRED', lambda: home.validate_request({'action': 'vpn.stop', 'params': {'confirm': False}}))
    def test_safe_errors_never_forward_exception_text(self):
        self.assertEqual(panel.safe_code(ValueError('protected payload')), 'OPERATION_FAILED')
        self.assertEqual(panel.safe_code(c.ControlError('https://private.example/secret')), 'OPERATION_FAILED')
    def test_target_gate_refuses_workstation_before_active_import(self):
        with patch.object(c, 'active') as active:
            self.error('TARGET_ROOT_ARM64_REQUIRED', lambda: home.Home(self.root).gate())
            active.assert_not_called()
    def test_private_symlink_hardlink_and_public_modes_rejected(self):
        self.put('private.json', {})
        os.link(self.root / 'private.json', self.root / 'alias.json')
        self.error('UNSAFE_FILE', lambda: home.private_json(self.root, 'private.json'))
        (self.root / 'alias.json').unlink()
        (self.root / 'private.json').chmod(0o644)
        self.error('PRIVATE_STATE_REQUIRED', lambda: home.private_json(self.root, 'private.json'))

class AuthTests(PrivateRoot):
    @classmethod
    def setUpClass(cls):
        cls.password = panel.password_record(PASSWORD)
    def auth(self, now=None):
        return panel.Auth(self.root, self.password, clock=(lambda: now[0]) if now else time.time)
    def test_hash_random_salt_and_password_limits(self):
        other = panel.password_record(PASSWORD)
        self.assertNotEqual(other['salt'], self.password['salt'])
        self.assertNotIn(PASSWORD, json.dumps(other))
        self.assertTrue(panel.check_password(PASSWORD, other))
        self.assertFalse(panel.check_password('wrong', other))
        self.error('PASSWORD_LENGTH_12_256', lambda: panel.password_record('short'))
    def test_login_persistent_session_logout_and_expiry(self):
        now = [10000]
        auth = self.auth(now)
        token, csrf = auth.login(PASSWORD, 'peer')
        key, actual = self.auth(now).session(panel.COOKIE + '=' + token)
        self.assertEqual(csrf, actual)
        self.assertNotIn(token, (self.root / panel.DIRECTORY / 'sessions.json').read_text())
        now[0] += panel.SESSION_TTL + 1
        self.error('AUTH_REQUIRED', lambda: auth.session(panel.COOKIE + '=' + token))
        now[0] = 10000
        auth.logout(key)
        self.error('AUTH_REQUIRED', lambda: auth.session(panel.COOKIE + '=' + token))
    def test_login_throttle_is_bounded(self):
        auth = self.auth()
        with patch.object(panel, 'check_password', return_value=False):
            for i in range(5):
                self.error('LOGIN_FAILED', lambda: auth.login('bad', 'peer'))
            self.error('LOGIN_RATE_LIMIT', lambda: auth.login(PASSWORD, 'peer'))
    def test_session_limit(self):
        auth = self.auth()
        with patch.object(panel, 'check_password', return_value=True):
            for i in range(18):
                auth.login(PASSWORD, str(i))
        self.assertEqual(len(auth.sessions()), 16)

class JobTests(PrivateRoot):
    def request(self, action='health'):
        return {'request_id': 'a' * 32, 'action': action, 'params': {}}
    def test_launch_happens_after_common_lock_is_released(self):
        def launch(identifier):
            result = subprocess.run([sys.executable, '-c', 'import sys;from pathlib import Path;sys.path.insert(0,sys.argv[1]);import routerkit_control as c\nwith c.mutation(Path(sys.argv[2])): pass', str(SCRIPTS), str(self.root)], capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
        jobs = panel.Jobs(self.root, launch)
        self.assertEqual(jobs.submit(self.request())['state'], 'queued')
    def test_idempotency_and_conflicting_parallel_mutations(self):
        launches = []
        jobs = panel.Jobs(self.root, launches.append)
        first = jobs.submit(self.request())
        self.assertEqual(jobs.submit(self.request()), first)
        self.assertEqual(launches, ['a' * 32])
        conflicting = self.request('vpn.start')
        self.error('IDEMPOTENCY_CONFLICT', lambda: jobs.submit(conflicting))
        different = self.request(); different['request_id'] = 'b' * 32
        self.error('BUSY', lambda: jobs.submit(different))
    def test_completed_job_has_no_protected_request_or_payload(self):
        jobs = panel.Jobs(self.root, lambda _: None)
        request = {'request_id': 'a' * 32, 'action': 'source.inspect', 'params': {'kind': 'json', 'source': 'protected synthetic input'}}
        jobs.submit(request)
        jobs.finish('a' * 32, {'result': 'SELECTION_REQUIRED'})
        self.assertNotIn('protected', json.dumps(jobs.read('a' * 32)))
        self.assertFalse((self.root / panel.JOBS / ('a' * 32 + '.request')).exists())
    def test_worker_runs_in_fresh_process_after_submission_disconnect(self):
        worker = self.root / 'worker.py'
        worker.write_text('''import sys,time\nfrom pathlib import Path\nsys.path.insert(0,sys.argv[1])\nimport routerkit_panel as p\nimport routerkit_control as c\nroot=Path(sys.argv[2])\nc.active=lambda r: ({"release":"new"},Path(sys.argv[1]).parent)\nc.epoch=lambda pid:(pid,"1",1,1)\nclass H:\n def execute(self,request):\n  with c.mutation(root):\n   time.sleep(0.3)\n   return {"result":"HEALTHY"}\np.Jobs(root).run(sys.argv[3],H())\n''')
        children = []
        def launch(identifier):
            children.append(subprocess.Popen([sys.executable, str(worker), str(SCRIPTS), str(self.root), identifier], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True))
        jobs = panel.Jobs(self.root, launch)
        jobs.submit(self.request())
        self.assertEqual(children[0].wait(10), 0)
        result = panel.Jobs(self.root).read('a' * 32)
        self.assertEqual(result['state'], 'complete')
        self.assertEqual(result['result']['result'], 'HEALTHY')
    def test_interrupted_job_is_never_reapplied(self):
        jobs = panel.Jobs(self.root, lambda _: None)
        jobs.submit(self.request())
        path = panel.JOBS + '/' + 'a' * 32 + '.json'
        value = home.private_json(self.root, path); value['created'] = 1
        home.put(self.root, path, value)
        jobs.reconcile()
        self.assertEqual(jobs.read('a' * 32)['result']['result'], 'INTERRUPTED_REVIEW_REQUIRED')
    def test_common_writer_exclusion_in_another_process(self):
        with c.mutation(self.root):
            result = subprocess.run([sys.executable, '-c', 'import sys;from pathlib import Path;sys.path.insert(0,sys.argv[1]);import routerkit_control as c\nwith c.mutation(Path(sys.argv[2])): pass', str(SCRIPTS), str(self.root)], capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'BUSY', result.stderr)
    def test_path_and_large_state_bounds(self):
        jobs = panel.Jobs(self.root, lambda _: None)
        self.error('JOB_ID_INVALID', lambda: jobs.read('../source'))
        self.error('JOB_ID_INVALID', lambda: jobs.read('a' * 64))

class FakeHome:
    def __init__(self, root):
        self.root = root
        self.repo = root / 'generation'
    def gate_locked(self):
        record, path = c.active(self.root)
        if path != self.repo:
            raise c.ControlError('ACTIVE_GENERATION_REQUIRED')
        return record, path
    def snapshot(self):
        return {'schema': 'synthetic', 'devices': [], 'running': True}

class HttpTests(PrivateRoot):
    @classmethod
    def setUpClass(cls):
        cls.crypto = tempfile.TemporaryDirectory(prefix='routerkit-panel-tls-')
        base = Path(cls.crypto.name)
        cls.key, cls.cert = base / 'key.pem', base / 'cert.pem'
        subprocess.run([shutil.which('openssl'), 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1', '-subj', '/CN=localhost', '-addext', 'subjectAltName=IP:127.0.0.1', '-keyout', str(cls.key), '-out', str(cls.cert)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        cls.password = panel.password_record(PASSWORD)
    @classmethod
    def tearDownClass(cls):
        cls.crypto.cleanup()
    def setUp(self):
        super().setUp()
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(str(self.cert), str(self.key))
        self.config = {'bind': '127.0.0.1', 'port': 0, 'origin': '', 'password': self.password}
        backend = FakeHome(self.root)
        self.put('sbin/xray', b'synthetic executable')
        self.put(c.ACTIVE, {'release': 'synthetic'})
        self.put('generation/entry.py', b'# synthetic generation')
        self.active_mock = patch.object(c, 'active', return_value=({'release': 'synthetic'}, backend.repo))
        self.active = self.active_mock.start(); self.addCleanup(self.active_mock.stop)
        self.server = panel.PanelServer(self.config, backend, panel.Jobs(self.root, lambda _: None), tls_context=context)
        self.port = self.server.server_address[1]
        self.origin = self.config['origin'] = 'https://127.0.0.1:' + str(self.port)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True); self.thread.start()
        self.addCleanup(self.close_server)
        self.client_context = ssl.create_default_context(cafile=str(self.cert))
    def close_server(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join(3)
    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPSConnection('127.0.0.1', self.port, context=self.client_context, timeout=10)
        values = {'Origin': self.origin}
        if body is not None:
            values['Content-Type'] = 'application/json'
            body = json.dumps(body) if not isinstance(body, bytes) else body
        values.update(headers or {})
        connection.request(method, path, body, values)
        response = connection.getresponse(); data = response.read(); status = response.status; result_headers = dict(response.getheaders()); connection.close()
        return status, data, result_headers
    def login(self):
        status, data, headers = self.request('POST', '/api/login', {'password': PASSWORD})
        self.assertEqual(status, 200, data)
        self.cookie = headers['Set-Cookie'].split(';')[0]
        self.csrf = json.loads(data)['csrf']
    def test_https_identity_static_csp_and_no_permissive_cors(self):
        status, data, headers = self.request('GET', '/')
        self.assertEqual(status, 200)
        self.assertIn('RouterKit'.encode(), data)
        self.assertIn("frame-ancestors 'none'", headers['Content-Security-Policy'])
        self.assertNotIn('Access-Control-Allow-Origin', headers)
        self.assertEqual(headers['Cache-Control'], 'no-store')
        for name in ('/app.js', '/style.css'):
            self.assertEqual(self.request('GET', name)[0], 200)
    def test_unauthorized_inventory_and_job_read_rejected(self):
        for path in ('/api/state', '/api/jobs/' + 'a' * 32):
            status, data, _ = self.request('GET', path)
            self.assertEqual(status, 401, data)
            self.assertNotIn(b'devices', data)
    def test_login_cookie_csrf_logout_and_session_survives_server_auth_reload(self):
        self.login()
        status, data, headers = self.request('GET', '/api/session', headers={'Cookie': self.cookie})
        self.assertEqual(status, 200)
        self.server.auth = panel.Auth(self.root, self.password)
        self.assertEqual(self.request('GET', '/api/state', headers={'Cookie': self.cookie})[0], 200)
        status, data, headers = self.request('POST', '/api/logout', {}, {'Cookie': self.cookie, 'X-CSRF-Token': self.csrf})
        self.assertEqual(status, 200)
        self.assertIn('Secure', headers['Set-Cookie']); self.assertIn('HttpOnly', headers['Set-Cookie']); self.assertIn('SameSite=Strict', headers['Set-Cookie'])
        self.assertEqual(self.request('GET', '/api/session', headers={'Cookie': self.cookie})[0], 401)
    def test_origin_host_csrf_method_and_path_are_fail_closed(self):
        self.login()
        base = {'Cookie': self.cookie, 'X-CSRF-Token': self.csrf}
        for extra, expected in (({'Origin': 'https://evil.example'}, 403), ({'Host': 'evil.example'}, 403), ({'X-CSRF-Token': 'wrong'}, 403), ({'Sec-Fetch-Site': 'cross-site'}, 403)):
            status, _, _ = self.request('POST', '/api/jobs', {'request_id': 'a' * 32, 'action': 'health', 'params': {}}, {**base, **extra})
            self.assertEqual(status, expected)
        for path in ('/api/state?secret=value', '/%2e%2e/file', '/../../etc/config'):
            self.assertEqual(self.request('GET', path, headers=base)[0], 404)
        self.assertEqual(self.request('OPTIONS', '/api/jobs')[0], 405)
    def test_login_requires_exact_origin_and_json_no_default_password(self):
        self.assertEqual(self.request('POST', '/api/login', {'password': PASSWORD}, {'Origin': 'null'})[0], 403)
        self.assertEqual(self.request('POST', '/api/login', b'password=anything', {'Content-Type': 'application/x-www-form-urlencoded'})[0], 415)
        self.assertEqual(self.request('POST', '/api/login', {'password': 'admin'})[0], 401)
    def test_json_duplicates_content_length_and_secret_safe_errors(self):
        self.assertEqual(self.request('POST', '/api/login', b'{"password":"hidden","password":"again"}')[0], 400)
        status, data, _ = self.request('POST', '/api/login', {'password': {'protected': 'synthetic'}})
        self.assertEqual(status, 401)
        self.assertNotIn(b'protected', data)
        self.assertEqual(self.request('POST', '/api/login', b'{}', {'Content-Length': str(home.MAX_BODY + 1)})[0], 413)
    def test_job_disconnect_idempotency_and_status(self):
        self.login()
        request = {'request_id': 'a' * 32, 'action': 'health', 'params': {}}
        headers = {'Cookie': self.cookie, 'X-CSRF-Token': self.csrf}
        self.assertEqual(self.request('POST', '/api/jobs', request, headers)[0], 202)
        self.server.jobs.finish('a' * 32, {'result': 'HEALTHY'})
        status, data, _ = self.request('POST', '/api/jobs', request, headers)
        self.assertEqual(status, 202); self.assertEqual(json.loads(data)['state'], 'complete')
    def test_remote_intent_does_not_enroll_external_host_or_delegate_identity(self):
        from tests.test_routerkit_panel_remote import PARAMS
        import routerkit_panel_remote as remote
        with patch.object(remote, 'binding', return_value=('a' * 64, {}, 'b' * 64)):
            remote.prepare(self.root, PARAMS)
        for forwarded in ({'X-Forwarded-User': 'admin'}, {'Remote-User': 'admin'}, {'X-Forwarded-Host': 'panel.router.example', 'X-Forwarded-Proto': 'https'}):
            self.assertEqual(self.request('GET', '/api/state', headers=forwarded)[0], 401)
        self.assertEqual(self.request('POST', '/api/login', {'password': PASSWORD}, {'Host': 'panel.router.example', 'Origin': 'https://panel.router.example'})[0], 403)
        self.assertEqual(self.request('POST', '/api/login', {'password': PASSWORD}, {'Origin': 'https://panel.router.example'})[0], 403)
        self.login()  # LAN survives the optional handoff.
    def test_duplicate_origin_is_rejected_before_login(self):
        connection = http.client.HTTPSConnection('127.0.0.1', self.port, context=self.client_context, timeout=10)
        body = json.dumps({'password': PASSWORD})
        connection.putrequest('POST', '/api/login')
        for key, value in [('Origin', self.origin), ('Origin', 'https://evil.example'), ('Content-Type', 'application/json'), ('Content-Length', str(len(body)))]:
            connection.putheader(key, value)
        connection.endheaders(body.encode())
        response = connection.getresponse()
        self.assertEqual(response.status, 403)
        response.read(); connection.close()
    def test_pending_recovery_and_new_generation_never_serve_old_imports(self):
        self.put(c.JOURNAL, {'untrusted': 'pending'})
        self.assertEqual(self.request('GET', '/')[0], 503)
        (self.root / c.JOURNAL).unlink()
        self.put(c.ACTIVE, {'release': 'new-generation'})
        self.assertEqual(self.request('GET', '/')[0], 503)
    def test_cheap_rejections_assets_login_and_poll_never_rehash_binary(self):
        self.active.reset_mock()
        self.assertEqual(self.request('GET', '/', headers={'Host': 'evil.example'})[0], 403)
        self.assertEqual(self.request('POST', '/api/login', {}, {'Origin': 'https://evil.example'})[0], 403)
        self.assertEqual(self.request('GET', '/api/state')[0], 401)
        self.server.rate = [time.monotonic()] * 240
        self.assertEqual(self.request('GET', '/')[0], 429)
        self.server.rate = []
        for path in ('/', '/app.js', '/style.css'):
            self.assertEqual(self.request('GET', path)[0], 200)
        self.login()
        self.assertEqual(self.request('GET', '/api/session', headers={'Cookie': self.cookie})[0], 200)
        self.active.assert_not_called()
        self.assertEqual(self.request('GET', '/api/state', headers={'Cookie': self.cookie})[0], 200)
        self.active.assert_called_once_with(self.root)
    def test_metadata_guard_rejects_binary_write_even_with_restored_mtime(self):
        path = self.root / 'sbin/xray'
        old = path.stat()
        path.write_bytes(b'synthetic executable changed')
        os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns))
        self.active.reset_mock()
        self.assertEqual(self.request('GET', '/')[0], 503)
        self.active.assert_not_called()
    def test_metadata_guard_rejects_added_generation_file(self):
        self.put('generation/added.py', b'# unexpected')
        self.assertEqual(self.request('GET', '/')[0], 503)
    def test_killed_source_worker_with_live_daemon_has_terminal_receipt_and_explicit_recovery(self):
        from tests.test_routerkit_home import SourceTests
        import routerkit_subscription as subscription
        fixture = SourceTests('test_profile_slots_follow_manifest_not_inbound_array_order')
        fixture.setUp(); self.addCleanup(fixture.doCleanups)
        for path in fixture.root.rglob('*'):
            if path.is_file():
                data, mode = c.read(path); self.put(str(path.relative_to(fixture.root)), data, mode)
        backend = home.Home(self.root)
        backend.repo = self.server.home.repo
        backend.gate = backend.gate_locked = lambda: None  # relocated hardware fixture
        backend.snapshot = lambda: {'schema': 'synthetic', 'running': True}
        self.server.home = backend
        candidate = backend.inspect_source({'kind': 'json', 'source': json.dumps(fixture.nodes)})
        before = c.read(self.root / 'etc/xray/configs/04_outbounds.json')
        processes = []
        def launch(identifier):
            processes.append(subprocess.Popen([sys.executable, '-I', '-B', str(Path(__file__).with_name('panel_lifecycle_runner.py')), str(self.root), 'source-worker', identifier], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        self.server.jobs.launch = launch
        def cleanup():
            for process in processes:
                if process.poll() is None: process.kill()
                process.wait(5)
        self.addCleanup(cleanup)
        self.login()
        headers = {'Cookie': self.cookie, 'X-CSRF-Token': self.csrf}
        request = {'request_id': 'e' * 32, 'action': 'source.apply', 'params': {'candidate_id': candidate['candidate_id'], 'selection': [{'slot': 1, 'choice': 2}, {'slot': 2, 'choice': 1}], 'confirm': True, 'enroll': False}}
        self.assertEqual(self.request('POST', '/api/jobs', request, headers)[0], 202)
        deadline = time.monotonic() + 5
        while not (self.root / 'test-worker-waiting.json').exists() and time.monotonic() < deadline: time.sleep(.02)
        self.assertTrue((self.root / 'var/lib/routerkit/panel/source-pending.json').exists())
        self.assertNotEqual(c.read(self.root / 'etc/xray/configs/04_outbounds.json'), before)
        os.kill(processes[0].pid, signal.SIGKILL); processes[0].wait(5)
        workers = []
        self.server.jobs.launch = lambda identifier: (workers.append(threading.Thread(target=self.server.jobs.run, args=(identifier, backend))), workers[-1].start())
        with patch.object(c, 'epoch', side_effect=lambda pid: None if pid == processes[0].pid else (pid, 'synthetic', 1, 1)), patch.object(subscription, 'xray_test'), patch.object(subscription, 'restart') as restart, patch.object(subscription, 'verify'):
            status, body, _ = self.request('GET', '/api/jobs/' + 'e' * 32, headers=headers)
            self.assertEqual(status, 200); self.assertEqual(json.loads(body)['result']['result'], 'INTERRUPTED_REVIEW_REQUIRED')
            status, body, _ = self.request('GET', '/api/state', headers=headers)
            self.assertEqual(json.loads(body)['result'], 'SOURCE_RECOVERY_REQUIRED')
            restart.assert_not_called()
            recovery = {'request_id': 'f' * 32, 'action': 'source.recover', 'params': {'confirm': True}}
            self.assertEqual(self.request('POST', '/api/jobs', recovery, headers)[0], 202)
            for worker in workers: worker.join(5); self.assertFalse(worker.is_alive())
            status, body, _ = self.request('GET', '/api/jobs/' + 'f' * 32, headers=headers)
            self.assertEqual(json.loads(body)['result']['result'], 'SOURCE_RECOVERED')
            restart.assert_called_once_with(self.root)
        self.assertEqual(c.read(self.root / 'etc/xray/configs/04_outbounds.json'), before)
        self.assertFalse((self.root / 'var/lib/routerkit/panel/source-pending.json').exists())
        self.assertEqual(self.request('GET', '/api/state', headers=headers)[0], 200)
        self.assertTrue(self.thread.is_alive())
    def test_failed_precommit_staging_siblings_do_not_invalidate_active_daemon(self):
        # Sibling release/candidate publication changes parent directory nlink,
        # but leaves accepted active/tree/binary untouched after precommit failure.
        self.put('candidate-example/staged.py', b'# unpublished candidate')
        self.put('sibling-generation/entry.py', b'# retired unaccepted release')
        self.assertEqual(self.request('GET', '/')[0], 200)
        self.login()
        self.assertEqual(self.request('GET', '/api/session', headers={'Cookie': self.cookie})[0], 200)
    def test_global_http_rate_limit_and_header_limit(self):
        self.server.rate = [time.monotonic()] * 240
        self.assertEqual(self.request('GET', '/')[0], 429)
        self.server.rate = []
        self.assertEqual(self.request('GET', '/', headers={'X-Too-Large': 'a' * 17000})[0], 431)
    def test_parallel_assets_do_not_compete_for_writer_flock(self):
        from concurrent.futures import ThreadPoolExecutor
        # Read-only page/asset requests remain available during an unrelated
        # runtime writer; only mutations and state snapshots require its flock.
        with c.mutation(self.root), ThreadPoolExecutor(max_workers=3) as executor:
            results = list(executor.map(lambda path: self.request('GET', path)[0], ('/', '/app.js', '/style.css')))
        self.assertEqual(results, [200, 200, 200])

    def test_no_plain_http_listener(self):
        client = socket.create_connection(('127.0.0.1', self.port), timeout=3)
        client.sendall(b'GET /api/state HTTP/1.0\r\n\r\n')
        try:
            self.assertNotIn(b'200 OK', client.recv(4096))
        except (ConnectionResetError, OSError):
            pass
        client.close()
