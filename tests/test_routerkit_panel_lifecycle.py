"""Fresh-process generation dispatch/recovery and stable panel lifecycle proofs."""
import contextlib
import copy
import importlib.util
import http.client
import json
import os
from pathlib import Path
import shutil
import shlex
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import routerkit_control as c
import routerkit_update as update
import routerkit_package as package
import routerkit_panel as panel
import routerkit_panel_boot as boot
import tests.test_routerkit_update as tuples
import tests.test_routerkit_panel as fixtures


def wait_updated_job(request, identifier, auth, *, timeout=20, clock=time.monotonic, sleep=time.sleep):
    """Poll this lifecycle receipt under one deadline, checking status before state."""
    deadline = clock() + timeout
    required = {'id', 'state', 'action', 'created'}
    transient = {503: {'result': 'PANEL_RESTARTING'}, 429: {'result': 'REQUEST_RATE_LIMIT'}}
    while clock() < deadline:
        try:
            status, body, _ = request('GET', '/api/jobs/' + identifier, headers=auth)
        except ssl.SSLCertVerificationError:
            raise AssertionError('Lifecycle job poll: TLS_VERIFICATION_FAILED') from None
        except (OSError, http.client.HTTPException):
            sleep(.05)
            continue
        if clock() >= deadline:
            break
        try:
            value = c.decode(body)
        except (c.ControlError, ValueError, UnicodeError, TypeError):
            raise AssertionError('Lifecycle job poll HTTP %s: INVALID_JOB_JSON' % status) from None
        if status in transient and value == transient[status]:
            # Only these exact handoff/rate responses are documented by the
            # owning server. CI did not retain its body; its cause is unknown.
            sleep(.05)
            continue
        result = value.get('result') if isinstance(value, dict) else None
        if isinstance(result, dict):
            result = result.get('result')
        code = panel.safe_code(c.ControlError(result)) if isinstance(result, str) else 'INVALID_JOB_RECEIPT'
        if status != 200:
            # FILE_DRIFT/UNSAFE_FILE/recovery/auth errors must remain failures,
            # not hidden retries. Never include raw body, cookies or request data.
            raise AssertionError('Lifecycle job poll HTTP %s: %s' % (status, code))
        if (not isinstance(value, dict) or not required.issubset(value)
                or value['id'] != identifier or value['action'] != 'update.apply'
                or type(value['created']) is not int):
            raise AssertionError('Lifecycle job poll: INVALID_JOB_RECEIPT')
        if value['state'] in ('queued', 'running') and set(value) == required:
            sleep(.05)
            continue
        if (value['state'] == 'complete' and set(value) == required | {'result'}
                and value['result'] == {'result': 'UPDATED'}):
            return value
        raise AssertionError('Lifecycle job poll terminal receipt: %s' % code)
    raise AssertionError('Lifecycle job poll: DEADLINE_EXCEEDED')


class JobPollTests(unittest.TestCase):
    identifier = 'd' * 32

    def receipt(self, state='complete', **changes):
        value = {'id': self.identifier, 'state': state, 'action': 'update.apply', 'created': 1}
        if state == 'complete':
            value['result'] = {'result': 'UPDATED'}
        return c.encode(dict(value, **changes))

    def poll(self, responses, timeout=20):
        self.elapsed, self.calls = 0, 0
        def sleep(delay):
            self.elapsed += delay
        def request(method, path, headers):
            self.assertEqual((method, path, headers), ('GET', '/api/jobs/' + self.identifier, {'synthetic': 'auth'}))
            self.calls += 1
            status, body = responses()
            return status, body, {}
        return wait_updated_job(request, self.identifier, {'synthetic': 'auth'}, timeout=timeout,
                                clock=lambda: self.elapsed, sleep=sleep)

    def test_exact_transients_and_pending_receipts_reach_verified_completion(self):
        responses = iter([(503, c.encode({'result': 'PANEL_RESTARTING'})),
                          (429, c.encode({'result': 'REQUEST_RATE_LIMIT'})),
                          (200, self.receipt('queued')), (200, self.receipt('running')),
                          (200, self.receipt())])
        result = self.poll(lambda: next(responses))
        self.assertEqual(result['result'], {'result': 'UPDATED'})
        self.assertEqual(self.calls, 5)
        self.assertAlmostEqual(self.elapsed, .2)

    def test_transients_share_one_deadline_and_cannot_pass(self):
        with self.assertRaisesRegex(AssertionError, 'DEADLINE_EXCEEDED'):
            self.poll(lambda: (503, c.encode({'result': 'PANEL_RESTARTING'})), .2)
        self.assertEqual(self.calls, 4)
        self.assertAlmostEqual(self.elapsed, .2)

    def test_complete_response_after_deadline_cannot_pass(self):
        def delayed_response():
            self.elapsed += .3
            return 200, self.receipt()
        with self.assertRaisesRegex(AssertionError, 'DEADLINE_EXCEEDED'):
            self.poll(delayed_response, .2)
        self.assertEqual(self.calls, 1)

    def test_unexpected_errors_fail_fast_with_fixed_code_and_no_false_pass(self):
        for status, code in [(401, 'AUTH_REQUIRED'), (403, 'CSRF_REJECTED'), (409, 'BUSY'),
                             (400, 'FILE_DRIFT'), (400, 'UNSAFE_FILE'), (503, 'RECOVERY_REQUIRED'),
                             (503, 'BINARY_DRIFT'), (429, 'LOGIN_RATE_LIMIT')]:
            with self.subTest(status=status, code=code):
                with self.assertRaisesRegex(AssertionError, 'HTTP %s: %s' % (status, code)):
                    self.poll(lambda: (status, c.encode({'result': code})))
                self.assertEqual((self.calls, self.elapsed), (1, 0))
        for status, body in [(500, self.receipt()), (429, self.receipt()), (503, self.receipt()),
                             (503, c.encode({'result': 'PANEL_RESTARTING', 'state': 'complete'}))]:
            with self.subTest(status=status):
                with self.assertRaisesRegex(AssertionError, 'HTTP %s:' % status):
                    self.poll(lambda: (status, body))
                self.assertEqual((self.calls, self.elapsed), (1, 0))

    def test_bad_success_shape_and_terminal_failure_fail_fast(self):
        values = [b'not JSON', b'[]', c.encode({'result': 'PANEL_RESTARTING'}),
                  c.encode({'state': 'complete'}), self.receipt(id='a' * 32),
                  self.receipt(action='health'), self.receipt(created=True),
                  self.receipt('failed', result={'result': 'INTERRUPTED_REVIEW_REQUIRED'}),
                  self.receipt('running', result={'result': 'UPDATED'}),
                  self.receipt(result={'result': 'HEALTH_FAILED'}), self.receipt('unknown')]
        for body in values:
            with self.subTest(body=body[:30]):
                with self.assertRaises(AssertionError):
                    self.poll(lambda: (200, body))
                self.assertEqual((self.calls, self.elapsed), (1, 0))

    def test_duplicate_json_keys_are_not_a_success_receipt(self):
        body = self.receipt().replace(b'"state":"complete"', b'"state":"running","state":"complete"')
        with self.assertRaisesRegex(AssertionError, 'INVALID_JOB_JSON'):
            self.poll(lambda: (200, body))
        self.assertEqual(self.calls, 1)

    def test_error_after_transient_does_not_wait_for_deadline(self):
        responses = iter([(503, c.encode({'result': 'PANEL_RESTARTING'})),
                          (401, c.encode({'result': 'AUTH_REQUIRED'}))])
        with self.assertRaisesRegex(AssertionError, 'AUTH_REQUIRED'):
            self.poll(lambda: next(responses))
        self.assertEqual(self.calls, 2)
        self.assertAlmostEqual(self.elapsed, .05)

    def test_tls_verification_error_is_not_transport_retry(self):
        def response():
            raise ssl.SSLCertVerificationError('synthetic certificate failure')
        with self.assertRaisesRegex(AssertionError, 'TLS_VERIFICATION_FAILED'):
            self.poll(response)
        self.assertEqual((self.calls, self.elapsed), (1, 0))

class SetupTests(fixtures.PrivateRoot):
    def test_first_setup_uses_hidden_separate_password_tls_and_own_autostart(self):
        c.mkdir(self.root, self.root / 'bin')
        c.mkdir(self.root, self.root / 'etc/init.d')
        (self.root / 'bin/openssl').symlink_to(shutil.which('openssl'))
        calls = []
        real_run = c.run
        def run(command, timeout=60):
            calls.append(command)
            if command[-1] != 'start':
                return real_run(command, timeout)
        with patch.object(panel.Home, 'gate'), patch.object(panel.Home, 'profiles'), patch.object(panel, 'listener_ready', return_value=True), patch.object(c, 'run', side_effect=run):
            result = panel.setup(self.root, '127.0.0.1', 8443, 'home', fixtures.PASSWORD)
        config = panel.load_config(self.root)
        self.assertEqual(config['origin'], 'https://127.0.0.1:8443')
        self.assertEqual(result['result'], 'TLS_TRUST_REQUIRED')
        self.assertEqual(result['remote_access'], 'DISABLED')
        self.assertNotIn(fixtures.PASSWORD, json.dumps(config))
        self.assertEqual((self.root / 'etc/init.d/S80routerkit-panel').stat().st_mode & 0o777, 0o755)
        self.assertEqual(c.read(self.root / 'lib/routerkit/panel-v1/routerkit_panel_boot.py')[0], (SCRIPTS / 'routerkit_panel_boot.py').read_bytes())
        self.assertFalse((self.root / 'etc/init.d/S23xray-direct').exists())
        self.assertFalse(any('password' in str(arg) for command in calls for arg in command))
        with patch.object(panel.Home, "gate"):
            self.error("PANEL_ALREADY_CONFIGURED", lambda: panel.setup(self.root, "127.0.0.1", 8443, "home", fixtures.PASSWORD))
    def test_invalid_public_bind_rejected_before_openssl_or_service(self):
        with patch.object(panel.Home, 'gate'), patch.object(panel.Home, 'profiles'), patch.object(c, 'run') as run:
            self.error('PRIVATE_BIND_REQUIRED', lambda: panel.setup(self.root, '203.0.113.1', 8443, 'home', fixtures.PASSWORD))
        run.assert_not_called()
        self.assertFalse((self.root / panel.CONFIG).exists())
    def test_bootstrap_imports_only_frozen_control_and_recovers_before_active(self):
        events = []
        class Frozen:
            def require_target(self, *args):
                return {'device': 'synthetic'}
            @contextlib.contextmanager
            def locked(self, root):
                events.append('lock'); yield
            def recover(self, root): events.append('recover')
            def active(self, root):
                events.append('active'); return {'release': 'generation', 'storage': {'device': 'synthetic'}}, self
        self.assertEqual(boot.accepted(Frozen()), 'generation')
        self.assertEqual(events, ['lock', 'recover', 'active'])
        source = (SCRIPTS / 'routerkit_panel_boot.py').read_text()
        self.assertNotIn('import routerkit_panel', source)
        self.assertIn("start_new_session=True", source)
    def test_panel_package_compatibility_keeps_old_adoption_and_frozen_boot(self):
        update.panel_compatibility(self.root, {}, self.root)  # old #62 without panel
        self.put(panel.CONFIG, {})
        self.error('PANEL_PACKAGE_HANDOFF', lambda: update.panel_compatibility(self.root, {}, self.root))
        required = {'scripts/routerkit_home.py', 'scripts/routerkit_home_native.py', 'scripts/routerkit_panel.py', 'scripts/routerkit_panel_boot.py', 'assets/panel/index.html', 'assets/panel/app.js', 'assets/panel/style.css'}
        for name in required:
            self.put('candidate/' + name, b'synthetic')
        self.put('lib/routerkit/panel-v1/routerkit_panel_boot.py', b'accepted stable bootstrap')
        self.error('PANEL_BOOT_ABI_HANDOFF', lambda: update.panel_compatibility(self.root, {name: {'sha256': c.digest(b'synthetic'), 'size': len(b'synthetic'), 'mode': 0o600} for name in required}, self.root / 'candidate'))
    def test_old_package_without_panel_is_allowed_but_incomplete_panel_is_not(self):
        self.assertTrue(package.PANEL_FILES.issuperset({'assets/panel/app.js', 'scripts/routerkit_panel.py'}))
        # Validation happens before candidate imports; use the existing synthetic
        # signed-envelope fixture metadata and add a partial panel record.
        with tempfile.TemporaryDirectory(prefix='routerkit-panel-package-') as temporary:
            value = package.build(SCRIPTS.parent, Path(temporary), version='1.0.0', sequence=1,
                expires=int(time.time())+1000, source_commit='a'*40,
                package_url='https://github.com/AlexMyln/netcraze-xray-routerkit/releases/download/synthetic/routerkit.tar')
            old = copy.deepcopy(value)
            for name in package.PANEL_FILES:
                old['files'].pop(name)
            package.validate_metadata(c.encode(old))
            value['files'].pop('assets/panel/style.css')
            self.error('PANEL_FILES_INCOMPLETE', lambda: package.validate_metadata(c.encode(value)))

    def test_web_asset_allowlist_is_exact(self):
        for name in ('assets/panel/index.html', 'assets/panel/app.js', 'assets/panel/style.css'):
            self.assertTrue(package.allowed_content(name))
        for name in ('assets/panel/private.json', 'assets/panel/../app.js', 'assets/panel/nested/app.js', 'assets/panel/config.secret', '/assets/panel/app.js'):
            self.assertFalse(package.allowed_content(name))

class RemoteClosureTests(fixtures.PrivateRoot):
    def test_legacy_panel_apply_update_and_rollback_keeps_full_v1_compatible(self):
        pipeline = tuples.PipelineTests(); pipeline.setUp(); self.addCleanup(pipeline.doCleanups)
        root = pipeline.root
        # Real immutable pre-remote owner bytes, with the existing full panel-v1
        # assets/dependencies, rather than a fake declaration that omits imports.
        for name in ('scripts/routerkit_home.py', 'scripts/routerkit_panel.py'):
            data = subprocess.check_output(['git', 'show', '3837d65de7eb8eae50480d1642aed6aa502a9f55:' + name], cwd=SCRIPTS.parent)
            (pipeline.repo / name).write_bytes(data)
        (pipeline.repo / 'scripts/routerkit_panel_remote.py').unlink()
        self.assertEqual(pipeline.adopt(), 'UPDATED')
        accepted, old_tree = c.active(root)
        self.assertNotIn('scripts/routerkit_panel_remote.py', accepted['files'])
        pipeline.fixture.put(panel.CONFIG, c.encode({'synthetic': 'existing panel-v1 state'}))
        pipeline.fixture.put('lib/routerkit/panel-v1/routerkit_panel_boot.py', (SCRIPTS / 'routerkit_panel_boot.py').read_bytes())
        update.panel_compatibility(root, accepted['files'], old_tree)  # old apply/reuse
        before = update.snapshot(root)
        meta, staged, archive = pipeline.candidate()
        self.assertEqual(update.apply(root, meta, staged, archive=archive, runtime=pipeline.runtime), 'UPDATED')
        self.assertIn('scripts/routerkit_panel_remote.py', c.active(root)[0]['files'])
        with pipeline.fixture.recovery_adapter():
            self.assertEqual(update.rollback(root, pipeline.runtime), 'ROLLED_BACK')
        self.assertEqual(c.active(root)[0], accepted)
        self.assertEqual(update.snapshot(root), before)
        self.assertFalse((root / c.JOURNAL).exists())
    def test_new_generation_missing_remote_dependency_is_rejected_before_cutover(self):
        pipeline = tuples.PipelineTests(); pipeline.setUp(); self.addCleanup(pipeline.doCleanups)
        self.assertEqual(pipeline.adopt(), 'UPDATED')
        root = pipeline.root
        pipeline.fixture.put(panel.CONFIG, c.encode({'synthetic': 'installed panel'}))
        pipeline.fixture.put('lib/routerkit/panel-v1/routerkit_panel_boot.py', (SCRIPTS / 'routerkit_panel_boot.py').read_bytes())
        meta, staged, archive = pipeline.candidate()
        meta['files'].pop('scripts/routerkit_panel_remote.py')
        (staged / 'scripts/routerkit_panel_remote.py').unlink()
        c.verify_tree(staged, meta['files'])  # manifest consistency alone is insufficient
        before = update.snapshot(root)
        self.error('PANEL_FILES_INCOMPLETE', lambda: package.verify_panel_closure(meta['files'], staged))
        self.error('PANEL_PACKAGE_HANDOFF', lambda: update.apply(root, meta, staged, archive=archive, runtime=pipeline.runtime))
        self.assertEqual(update.snapshot(root), before)
        self.assertFalse((root / c.JOURNAL).exists())
    def test_partial_base_and_invalid_or_drifted_importer_are_not_legacy(self):
        required = set(package.PANEL_FILES)
        for name in required:
            self.put('candidate/' + name, b'# complete synthetic base owner\n')
        files = {name: {'sha256': c.digest(b'# complete synthetic base owner\n'), 'size': len(b'# complete synthetic base owner\n'), 'mode': 0o600} for name in required}
        candidate = self.root / 'candidate'
        package.verify_panel_closure(files, candidate)
        self.error('PANEL_FILES_INCOMPLETE', lambda: package.verify_panel_closure({k:v for k,v in files.items() if k != 'assets/panel/app.js'}, candidate))
        for data in (b'from routerkit_panel_remote import status\n', b'import routerkit_panel_remote as remote\n', b'from broken syntax'):
            self.put('candidate/scripts/routerkit_home.py', data)
            current = dict(files, **{'scripts/routerkit_home.py': {'sha256': c.digest(data), 'size': len(data), 'mode': 0o600}})
            self.error('PANEL_FILES_INCOMPLETE', lambda: package.verify_panel_closure(current, candidate))
        self.error('PANEL_FILES_INCOMPLETE', lambda: package.verify_panel_closure(files, candidate))

class GenerationTests(unittest.TestCase):
    def setUp(self):
        self.fixture = tuples.TupleTests(); self.fixture.setUp(); self.addCleanup(self.fixture.doCleanups)
        self.root = self.fixture.root
        self.original = c.active(self.root)[0]
        self.a = self.stage('A', 1)
        self.b = self.stage('B', 2)
        self.fixture.put(c.ACTIVE, c.encode(self.a))
        self.before = update.snapshot(self.root)
        self.after = dict(self.before)
        self.after[c.ACTIVE] = (c.encode(self.b), 0o600)
        c.mkdir(self.root, self.root / 'bin')
        (self.root / 'bin/python3').symlink_to(sys.executable)
    def stage(self, marker, sequence):
        with tempfile.TemporaryDirectory(prefix='routerkit-generation-') as temporary:
            source = Path(temporary)
            data = ('import json\nprint(json.dumps({"generation":%r}))\n' % marker).encode()
            (source / 'scripts').mkdir(); (source / 'scripts/routerkit.py').write_bytes(data); (source / 'scripts/routerkit.py').chmod(0o600)
            files = {'scripts/routerkit.py': {'sha256': c.digest(data), 'size': len(data), 'mode': 0o600}}
            identity, path = update.stage_generation(self.root, source, files)
        return dict(self.original, files=files, release=identity, version='1.0.' + str(sequence), sequence=sequence)
    def fresh_dispatch(self):
        # Tests inject a temporary target only in this private runner; production
        # frozen ABI and root/USB gates have byte-identical source.
        code = '''import sys\nfrom pathlib import Path\nsys.path.insert(0,sys.argv[1])\nimport routerkit_control as c\nroot=Path(sys.argv[2]);P=Path\nc.Path=lambda value:P(value) if str(value)!="/opt" else root\nc.require_target=lambda *a,**k:c.decode(c.read(root/c.ACTIVE)[0])["storage"]\nc.dispatch(["cli","panel","status"])\n'''
        result = subprocess.run([sys.executable, '-I', '-B', '-c', code, str(SCRIPTS), str(self.root)], capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)
    def test_fresh_dispatch_uses_new_generation_after_commit(self):
        self.assertEqual(self.fresh_dispatch()['generation'], 'A')
        self.assertEqual(update.execute(self.root, self.before, self.after, self.root / c.RELEASES / self.b['release'], self.fixture.runtime), 'UPDATED')
        self.assertEqual(self.fresh_dispatch()['generation'], 'B')
    def test_before_commit_recovery_happens_before_next_import(self):
        journal = c.checkpoint(self.root, self.before, self.after, was_running=False)
        journal['phase'] = 'mutating'; c.publish(self.root, self.root / c.JOURNAL, c.encode(journal))
        c.write_side(self.root, journal, 'after', schedules=False)
        with self.fixture.recovery_adapter():
            c.recover(self.root, boot=True)
        self.assertEqual(self.fresh_dispatch()['generation'], 'A')
    def test_committed_recovery_goes_forward_then_fresh_import(self):
        journal = c.checkpoint(self.root, self.before, self.after, was_running=False)
        journal['phase'] = 'committed'; c.publish(self.root, self.root / c.JOURNAL, c.encode(journal))
        with self.fixture.recovery_adapter():
            c.recover(self.root, boot=True)
        self.assertEqual(self.fresh_dispatch()['generation'], 'B')
    def test_explicit_rollback_switches_back_to_old_generation_fresh_process(self):
        update.execute(self.root, self.before, self.after, self.root / c.RELEASES / self.b['release'], self.fixture.runtime)
        with self.fixture.recovery_adapter():
            self.assertEqual(update.rollback(self.root, self.fixture.runtime), 'ROLLED_BACK')
        self.assertEqual(self.fresh_dispatch()['generation'], 'A')

class ServingGenerationTests(fixtures.PrivateRoot):
    def test_real_supervisor_https_child_and_detached_update_survive_generation_handoff(self):
        import routerkit_home as home
        self.root = self.root.resolve()
        runner = Path(__file__).with_name('panel_lifecycle_runner.py')
        # Actual package code/assets, with distinct synthetic page markers.
        records = []
        for marker, sequence in (('A', 1), ('B', 2)):
            with tempfile.TemporaryDirectory(prefix='routerkit-serving-generation-') as temporary:
                source = Path(temporary)
                files = {}
                for folder in ('scripts', 'templates', 'manifests', 'routing', 'assets/panel'):
                    for original in sorted((SCRIPTS.parent / folder).iterdir()):
                        name = original.relative_to(SCRIPTS.parent).as_posix()
                        if not package.allowed_content(name): continue
                        data = original.read_bytes()
                        if name == 'assets/panel/index.html': data += ('\n<!-- synthetic generation %s -->\n' % marker).encode()
                        destination = source / name; destination.parent.mkdir(parents=True, exist_ok=True)
                        destination.write_bytes(data); destination.chmod(0o600)
                        files[name] = {'sha256': c.digest(data), 'size': len(data), 'mode': 0o600}
                release, generation = update.stage_generation(self.root, source, files)
            records.append({'schema': 1, 'release': release, 'files': files, 'sequence': sequence, 'version': '1.0.%d' % sequence,
                            'storage': {'device': '/dev/synthetic', 'major': 8, 'minor': 1, 'filesystem_id': '01' * 16},
                            'provenance': {'source_commit': 'a' * 40, 'package_sha256': 'b' * 64, 'xray_version': 'v1.0.0', 'xray_archive_sha256': 'c' * 64},
                            'binary_sha256': c.digest(b'synthetic accepted binary')})
        self.put(c.ACTIVE, records[0]); self.put('test-next-active.json', records[1])
        self.put('sbin/xray', b'synthetic accepted binary', 0o755)
        self.put('etc/init.d/S23xray-direct', c.S23, 0o644)
        self.put('etc/xray/configs/03_inbounds.json', {'inbounds': []})
        self.put('etc/xray/configs/04_outbounds.json', {'outbounds': []})
        self.put('etc/xray/configs/05_routing.json', {'routing': {}})
        c.mkdir(self.root, self.root / 'var/run')
        for name in update.snapshot(self.root):
            c.mkdir(self.root, (self.root / name).parent)
        launcher = '#!/bin/sh\nexec %s -I -B %s %s "$@"\n' % tuple(shlex.quote(str(p)) for p in (sys.executable, runner, self.root))
        self.put('bin/routerkit', launcher.encode(), 0o755)
        with socket.socket() as reservation:
            reservation.bind(('127.0.0.1', 0)); port = reservation.getsockname()[1]
        directory = self.root / 'etc/routerkit/panel'; c.mkdir(self.root, directory)
        subprocess.run([shutil.which('openssl'), 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1', '-subj', '/CN=localhost', '-addext', 'subjectAltName=IP:127.0.0.1', '-keyout', str(directory / 'server.key'), '-out', str(directory / 'server.crt')], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for path in directory.iterdir(): path.chmod(0o600)
        origin = 'https://127.0.0.1:%d' % port
        self.put(panel.CONFIG, {'schema': 1, 'bind': '127.0.0.1', 'port': port, 'origin': origin, 'password': panel.password_record(fixtures.PASSWORD), 'access': 'home'})
        context = ssl.create_default_context(cafile=str(directory / 'server.crt'))
        def request(method, path, body=None, headers=None):
            connection = http.client.HTTPSConnection('127.0.0.1', port, context=context, timeout=1)
            try:
                values = {'Origin': origin, **(headers or {})}
                if body is not None: values['Content-Type'] = 'application/json'
                connection.request(method, path, json.dumps(body) if body is not None else None, values)
                response = connection.getresponse()
                return response.status, response.read(), dict(response.getheaders())
            finally: connection.close()
        def until(check, timeout=20):
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                try:
                    value = check()
                    if value: return value
                except (OSError, http.client.HTTPException, ValueError): pass
                time.sleep(.05)
            log = self.root / 'test-child.log'
            diagnostic = log.read_text() if log.exists() else ''
            # Only fixed failure codes, never raw helper output or private paths.
            import re
            codes = re.findall(r'\b[A-Z][A-Z_]{5,60}\b', diagnostic)
            self.fail('Real supervisor/HTTPS generation handoff timed out: ' + ','.join(codes[-5:]))
        supervisor = subprocess.Popen([sys.executable, '-I', '-B', str(runner), str(self.root), 'supervise'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        def stop():
            self.put('test-finish-job', b'finish')
            supervisor.terminate()
            try: supervisor.wait(12)
            except subprocess.TimeoutExpired: supervisor.kill(); supervisor.wait(5)
        self.addCleanup(stop)
        until(lambda: request('GET', '/')[0] == 200)
        status, body, headers = request('POST', '/api/login', {'password': fixtures.PASSWORD})
        self.assertEqual(status, 200)
        cookie, csrf = headers['Set-Cookie'].split(';')[0], json.loads(body)['csrf']
        auth = {'Cookie': cookie, 'X-CSRF-Token': csrf}
        old = json.loads(request('GET', '/api/state', headers=auth)[1])
        self.assertEqual(old['generation'], records[0]['release'])
        identifier = 'd' * 32
        status, _, _ = request('POST', '/api/jobs', {'request_id': identifier, 'action': 'update.apply', 'params': {'confirm': True}}, auth)
        self.assertEqual(status, 202)  # request/connection ends while job runs
        until(lambda: (self.root / 'test-worker-waiting.json').exists())
        self.assertEqual(c.active(self.root)[0]['release'], records[1]['release'])
        def new_state():
            status, body, _ = request('GET', '/api/state', headers=auth)
            value = json.loads(body)
            return value if status == 200 and value.get('generation') == records[1]['release'] else None
        new = until(new_state)
        self.assertNotEqual(old['pid'], new['pid'])
        with self.assertRaises(ProcessLookupError): os.kill(old['pid'], 0)
        self.assertIn(b'synthetic generation B', request('GET', '/')[1])
        self.assertEqual(request('GET', '/api/session', headers=auth)[0], 200)
        status, body, _ = request('GET', '/api/jobs/' + identifier, headers=auth)
        self.assertEqual(status, 200); self.assertEqual(json.loads(body)['state'], 'running')
        worker = home.private_json(self.root, 'test-worker-waiting.json')['pid']
        self.assertNotIn(worker, (old['pid'], new['pid'], supervisor.pid))
        self.put('test-finish-job', b'finish')
        result = wait_updated_job(request, identifier, auth)
        self.assertEqual(result['result'], {'result': 'UPDATED'})
        self.assertFalse((self.root / panel.JOBS / (identifier + '.request')).exists())

if __name__ == '__main__':
    unittest.main()
