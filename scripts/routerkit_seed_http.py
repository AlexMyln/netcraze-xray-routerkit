"""Portable first-run HTTP protocol handler; target privileges remain in SeedJobs.

The same TLS/auth/body/allowlist handler is exercised by synthetic servers.
"""
import re
import threading
import socket
import time
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler
from routerkit_first_install_protocol import encode

def handler(jobs, config, deadline):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def log_message(self, *_):
            pass
        def handle_one_request(self):
            self.connection.settimeout(8)
            def expire():
                try:
                    self.connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            timer = threading.Timer(15, expire)
            timer.daemon = True
            timer.start()
            try:
                super().handle_one_request()
            finally:
                timer.cancel()
        def parse_request(self):
            from routerkit_http_bounds import HeaderReader
            original = self.rfile
            self.rfile = HeaderReader(original)
            try:
                return super().parse_request()
            finally:
                self.rfile = original
        def reply(self, status, value):
            data = encode(value)
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(data)
            self.close_connection = True
        def do_GET(self):
            self.execute(False)
        def do_POST(self):
            self.execute(True)
        def execute(self, write):
            try:
                if (time.time() > config["expires"] or time.monotonic() > deadline
                        or self.headers.get_all("Host") != [config["bind"] + ":8444"]
                        or self.headers.get("Origin") is not None or self.headers.get("Transfer-Encoding") is not None
                        or self.headers.get("Content-Encoding") is not None):
                    return self.reply(403, {"result": "SEED_REQUEST_REJECTED"})
                auth = self.headers.get_all("Authorization", [])
                if len(auth) != 1 or not re.fullmatch(r"Bearer [a-f0-9]{64}", auth[0]) or not hmac.compare_digest(
                        hashlib.sha256(auth[0][7:].encode()).hexdigest(), config["token_sha256"]):
                    return self.reply(401, {"result": "SEED_AUTH_REQUIRED"})
                match = re.fullmatch(r"/v1/jobs/([a-f0-9]{32})", self.path)
                retirement = re.fullmatch(r"/v1/complete/([a-f0-9]{32})", self.path)
                if retirement and write and self.headers.get_all("Content-Length") == ["0"]:
                    result = jobs.complete(retirement[1])
                    self.reply(200, result)
                    self.server.completed = True
                    return
                if self.path == "/v1/observe" and not write:
                    return self.reply(200, jobs.observe())
                if not match:
                    return self.reply(404, {"result": "SEED_OPERATION_DENIED"})
                if write:
                    lengths = self.headers.get_all("Content-Length", [])
                    if len(lengths) != 1 or not lengths[0].isdigit() or not 0 < int(lengths[0]) <= 2 * 1024 * 1024:
                        return self.reply(400, {"result": "SEED_REQUEST_BOUND"})
                    if self.headers.get_all("Content-Type") != ["application/json"]:
                        return self.reply(400, {"result": "SEED_REQUEST_REJECTED"})
                    from routerkit_profile_source import load_json_payload
                    value = load_json_payload(self.rfile.read(int(lengths[0])).decode())
                    result = jobs.submit(match[1], value)
                else:
                    result = jobs.status(match[1])
                return self.reply(200, result)
            except Exception as error:
                code = getattr(error, "code", "FIRST_INSTALL_RECOVERY_REQUIRED")
                if not isinstance(code, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{1,79}", code):
                    code = "FIRST_INSTALL_RECOVERY_REQUIRED"
                return self.reply(409, {"result": code})
    return Handler
