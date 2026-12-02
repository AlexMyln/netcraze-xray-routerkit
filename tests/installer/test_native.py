import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import ssl
import threading
import unittest

from .synthetic import USER, SECRET
from routerkit_installer.errors import InstallError
from routerkit_installer.native import Native, address, auth_response
from routerkit_native_identity import registered, NativeIdentityError


class RegisteredIdentityTests(unittest.TestCase):
    def test_invalid_client_identity_returns_the_fixed_inventory_gate(self):
        for mac in ("invalid", "00:00:00:00:00:00", "ff:ff:ff:ff:ff:ff", "01:00:00:00:00:62"):
            with self.subTest(mac=mac), self.assertRaisesRegex(NativeIdentityError, "REGISTERED_INVENTORY_UNPROVEN"):
                registered('known host "Fixture Device" ' + mac)
        self.assertEqual(registered('known host "Fixture Device" 02:00:00:00:00:62'),
                         {"02:00:00:00:00:62": "Fixture Device"})


class NativeTests(unittest.TestCase):
    def setUp(self):
        test = self
        self.events = []
        self.redirect = self.expired = self.oversize = False
        self.challenge = "a" * 32
        self.realm = "Synthetic native auth"
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass
            def reply(self, status, value, headers=None):
                data = json.dumps(value).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(2 * 1024 * 1024 if test.oversize else len(data)))
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(data)
            def do_GET(self):
                test.events.append(("GET", self.path))
                if test.redirect:
                    return self.reply(302, {}, {"Location": "https://example.com/auth"})
                if self.path == "/auth":
                    return self.reply(401, {}, {"X-NDM-Realm": test.realm, "X-NDM-Challenge": test.challenge,
                        "Set-Cookie": "random_session=synthetic; Path=/; HttpOnly; SameSite=Strict"})
                if test.expired:
                    return self.reply(401, {})
                if self.headers.get("Cookie") != "random_session=synthetic":
                    return self.reply(401, {})
                return self.reply(200, {"model": "SYNTHETIC-ARM64", "release": "synthetic-build-1"})
            def do_POST(self):
                test.events.append(("POST", self.path))
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                test.assertNotEqual(body.get("password"), SECRET)
                expected = auth_response(USER, SECRET, test.realm, test.challenge)
                return self.reply(200 if body == {"login": USER, "password": expected} else 401, {})
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.close)
        # Test socket address injection only. Public constructor rejects loopback.
        self.client = Native.__new__(Native)
        self.client.scheme, self.client.host, self.client.port = "http", "127.0.0.1", self.server.server_port
        self.client.context = ssl.create_default_context()
        self.client.close()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)

    def test_challenge_cookie_session_and_read_only_diagnostic(self):
        self.client.login(USER, SECRET)
        value = self.client.discover()
        self.assertEqual(value["result"], "NATIVE_WRITE_CONTRACT_REQUIRED")
        self.assertEqual(self.events, [("GET", "/auth"), ("POST", "/auth"), ("GET", "/rci/show/version")])
        self.assertNotIn(SECRET, repr(vars(self.client)))
        self.assertFalse(hasattr(self.client, "submit"))

    def test_expired_session_does_not_retain_or_retry_password(self):
        self.client.login(USER, SECRET)
        self.expired = True
        with self.assertRaisesRegex(InstallError, "SESSION_EXPIRED"):
            self.client.discover()
        self.assertFalse(self.client.authenticated)
        self.assertEqual(self.client.cookie, "")
        self.assertEqual(self.events.count(("POST", "/auth")), 1)

    def test_redirect_bad_challenge_and_oversized_body_fail_closed(self):
        self.redirect = True
        with self.assertRaisesRegex(InstallError, "NATIVE_REDIRECT_DENIED"):
            self.client.login(USER, SECRET)
        self.redirect = False
        self.challenge = "unknown"
        with self.assertRaisesRegex(InstallError, "AUTH_SCHEMA_UNPROVEN"):
            self.client.login(USER, SECRET)
        self.challenge = "a" * 32
        self.oversize = True
        with self.assertRaisesRegex(InstallError, "NATIVE_RESPONSE_BOUND"):
            self.client.login(USER, SECRET)

    def test_wrong_password_and_operation_allowlist(self):
        with self.assertRaisesRegex(InstallError, "AUTH_REJECTED"):
            self.client.login(USER, "incorrect")
        with self.assertRaisesRegex(InstallError, "NATIVE_OPERATION_DENIED"):
            self.client._wire("POST", "/rci/parse", {"command": "anything"})

    def test_public_address_tls_and_http_confirmation_policy(self):
        for value in ("http://127.0.0.1", "https://example.com", "https://192.168.1.1/auth",
                      "https://" + "admin" + "@" + "192.168.1.1", "https://192.168.1.1?source=x", "https://8.8.8.8"):
            with self.assertRaises(InstallError):
                address(value)
        with self.assertRaisesRegex(InstallError, "LOCAL_HTTP_CONFIRMATION_REQUIRED"):
            Native("http://192.168.1.1")
        client = Native("https://192.168.1.1")
        self.assertEqual(client.context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(client.context.check_hostname)


class ScopedTlsTests(unittest.TestCase):
    def setUp(self):
        from .test_native_install import NativeInstallTests, x509
        if x509 is None:
            self.skipTest('desktop pinned cryptography dependency')
        self.fixture = NativeInstallTests('test_scoped_leaf_pin_is_checked_before_any_auth_or_native_request')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        from pathlib import Path
        from routerkit_installer.native_tls import Certificate, Trust
        self.root = Path(self.fixture.tmp.name)
        self.cert = Certificate.read('https://192.168.1.1', self.root / 'test.crt')
        self.trust = Trust(self.root / 'trust')

    def test_first_review_is_required_and_reuses_only_same_origin_certificate_target(self):
        from routerkit_installer.native_tls import Trust
        from unittest.mock import Mock
        from .test_native_install import VERSION, IDENTIFICATION
        with self.assertRaisesRegex(InstallError, 'TLS_ENROLLMENT_CONFIRMATION_REQUIRED'):
            self.trust.enroll(self.cert, confirmed=False)
        self.assertIsNone(self.trust.load(self.cert.origin))
        self.trust.enroll(self.cert, confirmed=True)
        fresh = Trust(self.root / 'trust')
        self.assertEqual(fresh.load('https://192.168.1.1:443/'), self.cert)
        for endpoint in ('https://192.168.1.2', 'https://192.168.1.1:8443'):
            with self.assertRaisesRegex(InstallError, 'TLS_ENROLLMENT_ORIGIN_CHANGED'):
                fresh.load(endpoint)
        wire = Mock(authenticated=True, scheme='https', host='192.168.1.1', port=443,
                    certificate_sha256=self.cert.sha256)
        wire.read.side_effect = lambda kind: {'version': VERSION, 'identification': IDENTIFICATION}[kind]
        fresh.bind(wire)
        expected = wire.expected_identity
        fresh.bind(wire)
        self.assertEqual(wire.expected_identity, expected)
        wire.read.side_effect = lambda kind: VERSION if kind == 'version' else {**IDENTIFICATION, 'serial': 'SYNTHETIC-OTHER-TARGET'}
        with self.assertRaisesRegex(InstallError, 'TLS_ENROLLMENT_TARGET_CHANGED'):
            fresh.bind(wire)
        self.assertEqual(fresh.store.read()['identity'], expected)
        self.assertEqual(self.fixture.events.count(('POST', '/auth')), 0)

    def test_one_certificate_only_exact_host_and_no_global_root_mutation(self):
        from routerkit_installer.native_tls import Certificate
        data = self.cert.pem.encode()
        for invalid in (data + data, b'-----BEGIN ' + b'PRIVATE KEY-----\n', b'x' * 16385, b'not a certificate'):
            with self.subTest(data=invalid[:20]), self.assertRaises(InstallError):
                Certificate.parse(self.cert.origin, invalid)
        with self.assertRaisesRegex(InstallError, 'TLS_CERTIFICATE_HOST_MISMATCH'):
            Certificate.parse('https://192.168.1.2', data)
        with self.assertRaisesRegex(InstallError, 'TLS_ENROLLMENT_HTTPS_REQUIRED'):
            Certificate.parse('http://192.168.1.1', data)
        context = self.cert.context()
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        native = Native(self.cert.origin, certificate=self.cert)
        self.assertEqual(native.certificate_sha256, self.cert.sha256)
        self.assertFalse(native.authenticated)
        with self.assertRaisesRegex(InstallError, 'TLS_ENROLLMENT_ORIGIN_CHANGED'):
            Native('https://192.168.1.1:8443', certificate=self.cert)

    def test_certificate_file_missing_or_symlink_fails_with_fixed_error(self):
        import os
        from routerkit_installer.native_tls import Certificate
        with self.assertRaisesRegex(InstallError, '^TLS_CERTIFICATE_INVALID$'):
            Certificate.read(self.cert.origin, self.root / 'missing.crt')
        if os.name != 'nt':
            link = self.root / 'link.crt'
            link.symlink_to(self.root / 'test.crt')
            with self.assertRaisesRegex(InstallError, '^TLS_CERTIFICATE_INVALID$'):
                Certificate.read(self.cert.origin, link)

    def test_certificate_rotation_and_expiry_do_not_replace_saved_scope(self):
        import datetime
        from .test_native_install import x509, rsa, hashes, serialization, NameOID
        from routerkit_installer.native_tls import Certificate
        self.trust.enroll(self.cert, confirmed=True)
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'Synthetic rotation')])
        now = datetime.datetime.now(datetime.timezone.utc)
        import ipaddress
        builder = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(hours=2))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address('192.168.1.1'))]), critical=False))
        expired = builder.not_valid_after(now - datetime.timedelta(hours=1)).sign(key, hashes.SHA256())
        with self.assertRaisesRegex(InstallError, 'TLS_CERTIFICATE_EXPIRED'):
            Certificate.parse(self.cert.origin, expired.public_bytes(serialization.Encoding.PEM))
        rotated = builder.not_valid_after(now + datetime.timedelta(hours=1)).sign(key, hashes.SHA256())
        cert = Certificate.parse(self.cert.origin, rotated.public_bytes(serialization.Encoding.PEM))
        with self.assertRaisesRegex(InstallError, 'TLS_ENROLLMENT_CERTIFICATE_CHANGED'):
            self.trust.enroll(cert, confirmed=True)
        self.assertEqual(self.trust.load(self.cert.origin), self.cert)

    def test_reconnect_rechecks_authenticated_identity_and_discards_changed_session(self):
        from unittest.mock import Mock
        wire = Native(self.cert.origin, certificate=self.cert)
        wire.expected_identity = 'a' * 64
        def exchange(method, path, value=None):
            if method == 'GET':
                wire.cookie = 'test=session'
                return 401, {'x-ndm-realm': 'Synthetic', 'x-ndm-challenge': 'a' * 32}, b'{}'
            return 200, {}, b'{}'
        wire._wire = Mock(side_effect=exchange)
        wire.identity = Mock(return_value={'identity_sha256': 'b' * 64})
        with self.assertRaisesRegex(InstallError, 'TLS_ENROLLMENT_TARGET_CHANGED'):
            wire.login(USER, SECRET)
        self.assertFalse(wire.authenticated)
        self.assertEqual(wire.cookie, '')


class IssuedLeafTlsTests(unittest.TestCase):
    """Real product TLS over loopback; no product test transport switch."""
    def setUp(self):
        import datetime
        from pathlib import Path
        import tempfile
        from .test_native_install import x509
        if x509 is None:
            self.skipTest('desktop pinned cryptography dependency')
        from .test_native_install import rsa, hashes, serialization, NameOID
        self.x509, self.rsa, self.hashes, self.serialization, self.NameOID = x509, rsa, hashes, serialization, NameOID
        self.now = datetime.datetime.now(datetime.timezone.utc)
        self.tmp = tempfile.TemporaryDirectory(prefix='routerkit-issued-leaf-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.events = []
        self.issuer_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'Synthetic issuer')])
        self.ca = (x509.CertificateBuilder().subject_name(self.issuer).issuer_name(self.issuer)
            .public_key(self.issuer_key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(self.now - datetime.timedelta(days=1))
            .not_valid_after(self.now + datetime.timedelta(days=1))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .sign(self.issuer_key, hashes.SHA256()))

    def leaf(self, *, host='192.168.1.1', expired=False):
        import datetime
        import ipaddress
        x509 = self.x509
        key = self.rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(self.NameOID.COMMON_NAME, 'Synthetic issued leaf')])
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(self.issuer).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(self.now - datetime.timedelta(hours=2))
            .not_valid_after(self.now + datetime.timedelta(hours=-1 if expired else 1))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(host))]), critical=False)
            .sign(self.issuer_key, self.hashes.SHA256()))
        return cert, key

    def server(self, cert, key):
        from routerkit_installer.native_tls import Certificate
        path = self.root / ('server-' + str(cert.serial_number))
        cert_path, key_path = path.with_suffix('.crt'), path.with_suffix('.key')
        cert_path.write_bytes(cert.public_bytes(self.serialization.Encoding.PEM))
        key_path.write_bytes(key.private_bytes(self.serialization.Encoding.PEM, self.serialization.PrivateFormat.PKCS8,
                                             self.serialization.NoEncryption()))
        key_path.chmod(0o600)
        test = self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass
            def reply(self, status, value, headers=None):
                body = json.dumps(value).encode()
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)
            def do_GET(self):
                test.events.append(('GET', self.path))
                if self.path == '/auth':
                    return self.reply(401, {}, {'X-NDM-Realm': 'Synthetic issuer', 'X-NDM-Challenge': 'a' * 32,
                        'Set-Cookie': 'synthetic=session; Path=/; HttpOnly'})
                self.reply(200, {'model': 'SYNTHETIC-ISSUED-LEAF'})
            def do_POST(self):
                test.events.append(('POST', self.path))
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                expected = auth_response(USER, SECRET, 'Synthetic issuer', 'a' * 32)
                test.assertEqual(body, {'login': USER, 'password': expected})
                self.reply(200, {})
        class Server(ThreadingHTTPServer):
            def handle_error(self, *_):
                pass  # Expected failed client handshakes contain no HTTP request.
        server = Server(('127.0.0.1', 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert_path, key_path)  # Only the issued leaf, no issuer chain.
        server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        def close():
            server.shutdown()
            server.server_close()
            thread.join(5)
        self.addCleanup(close)
        return server

    def native_login(self, server, wire):
        import socket
        from unittest.mock import patch
        connect = socket.create_connection
        def loopback_only(destination, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, source_address=None):
            self.assertEqual(destination, ('192.168.1.1', server.server_port))
            return connect(('127.0.0.1', server.server_port), timeout, source_address)
        # Only the TCP dial is redirected in this test; product origin, SNI/IP
        # validation, TLS context, authentication and leaf pin stay unchanged.
        with patch('socket.create_connection', side_effect=loopback_only):
            wire.login(USER, SECRET)

    def certificate(self, cert, server, host='192.168.1.1'):
        from routerkit_installer.native_tls import Certificate
        return Certificate.parse('https://' + host + ':' + str(server.server_port),
                                 cert.public_bytes(self.serialization.Encoding.PEM))

    def test_ca_issued_leaf_only_anchor_authenticates_with_normal_tls(self):
        cert, key = self.leaf()
        self.assertNotEqual(cert.issuer, cert.subject)
        server = self.server(cert, key)
        selected = self.certificate(cert, server)
        wire = Native(selected.origin, certificate=selected)
        self.assertEqual(wire.context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(wire.context.check_hostname)
        self.assertEqual(wire.context.cert_store_stats()['x509'], 1)
        self.assertEqual(wire.context.get_ca_certs(), [])
        self.native_login(server, wire)
        self.assertTrue(wire.authenticated)
        self.assertEqual(self.events, [('GET', '/auth'), ('POST', '/auth')])
        self.assertEqual(wire.certificate_sha256, selected.sha256)

    def test_wrong_issued_leaf_and_valid_ca_chain_never_send_auth(self):
        selected_cert, _ = self.leaf()
        other_cert, other_key = self.leaf()
        server = self.server(other_cert, other_key)
        selected = self.certificate(selected_cert, server)
        for add_issuer in (False, True):
            wire = Native(selected.origin, certificate=selected)
            if add_issuer:
                # Even a TLS-valid sibling under a trusted issuer must fail the
                # exact leaf pin before any HTTP/auth. No system trust changes.
                wire.context.load_verify_locations(cadata=self.ca.public_bytes(self.serialization.Encoding.PEM).decode())
            code = 'TLS_ENROLLMENT_CERTIFICATE_CHANGED' if add_issuer else 'TLS_CERTIFICATE_VERIFICATION_FAILED'
            with self.subTest(issuer=add_issuer), self.assertRaisesRegex(InstallError, code):
                self.native_login(server, wire)
            self.assertFalse(wire.authenticated)
            self.assertEqual(self.events, [])

    def test_leaf_anchor_keeps_real_hostname_validation(self):
        import socket
        cert, key = self.leaf(host='192.168.1.2')
        server = self.server(cert, key)
        selected = self.certificate(cert, server, host='192.168.1.2')
        with socket.create_connection(('127.0.0.1', server.server_port), timeout=3) as tcp:
            with self.assertRaises(ssl.SSLCertVerificationError) as error:
                selected.context().wrap_socket(tcp, server_hostname='192.168.1.1')
        self.assertEqual(error.exception.verify_code, 64)  # OpenSSL IP address mismatch.
        self.assertEqual(self.events, [])

    def test_expired_leaf_fails_precheck_and_real_openssl_handshake(self):
        import datetime
        import socket
        from unittest.mock import patch
        cert, key = self.leaf(expired=True)
        server = self.server(cert, key)
        with self.assertRaisesRegex(InstallError, 'TLS_CERTIFICATE_EXPIRED'):
            self.certificate(cert, server)
        # Model a context created while valid. OpenSSL still uses the real clock
        # and must reject this expired anchor at the later TLS handshake.
        with patch('routerkit_installer.native_tls.datetime') as clock:
            clock.now.return_value = self.now - datetime.timedelta(minutes=90)
            context = self.certificate(cert, server).context()
        with socket.create_connection(('127.0.0.1', server.server_port), timeout=3) as tcp:
            with self.assertRaises(ssl.SSLCertVerificationError) as error:
                context.wrap_socket(tcp, server_hostname='192.168.1.1')
        self.assertEqual(error.exception.verify_code, 10)  # OpenSSL expired certificate.
        self.assertEqual(self.events, [])



if __name__ == "__main__":
    unittest.main()
