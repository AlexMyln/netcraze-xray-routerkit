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


if __name__ == "__main__":
    unittest.main()
