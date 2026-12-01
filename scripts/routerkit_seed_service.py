"""Narrow authenticated first-run channel, separate from the adopted Home panel.

Only a verified runtime capsule may start this service. There is no raw command,
path, RCI, certificate bypass, source dialect or workstation execution mode.
"""
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import ssl
import subprocess
import time
import sys
import threading
import socket

sys.path.insert(0, str(Path(__file__).resolve().parent))

import routerkit_control as c
from routerkit_update import Runtime

BASE = "var/lib/routerkit/first-install"
SERVICE = "etc/routerkit-seed/service"
ID = re.compile(r"[a-f0-9]{32}")


class SeedJobs:
    def __init__(self, root, storage):
        self.root, self.storage = root, storage

    def guard(self):
        Runtime().guard(self.root, self.storage)

    def submit(self, identifier, request):
        self.guard()
        if (not ID.fullmatch(identifier) or not isinstance(request, dict)
                or set(request) != {"action", "params"} or request["action"] not in ("runtime", "native", "panel")
                or not isinstance(request["params"], dict)):
            raise c.ControlError("FIRST_INSTALL_REQUEST_REJECTED", 1)
        value = {**request, "storage": self.storage}
        data = c.encode(value)
        if len(data) > 2 * 1024 * 1024:
            raise c.ControlError("FIRST_INSTALL_REQUEST_BOUND", 1)
        with c.mutation(self.root):
            self.guard()
            directory = self.root / BASE / "requests"
            c.mkdir(self.root, directory)
            path = directory / (identifier + ".json")
            # An accepted request is its durable no-replay claim, even if the
            # worker has not published a running receipt before power loss.
            if c.optional(path) or c.optional(self.root / BASE / (identifier + ".json")):
                raise c.ControlError("FIRST_INSTALL_OUTCOME_QUERY_REQUIRED", 1)
            if len(list(directory.iterdir())) >= 32:
                raise c.ControlError("FIRST_INSTALL_REQUEST_BOUND", 1)
            if any(p.name.endswith(".json") for p in directory.iterdir()):
                raise c.ControlError("FIRST_INSTALL_PENDING_REVIEW_REQUIRED", 1)
            if request["action"] == "runtime":
                accepted = c.decode(c.read(self.root / BASE / "bundle.json")[0])
                repo = self.root / "lib/routerkit/first-install/runtime"
                c.verify_tree(repo, accepted["metadata"]["files"])
                command = [str(self.root / "bin/python3"), "-I", "-B", str(repo / "scripts/routerkit.py")]
            else:
                # Stable dispatch performs recovery before active code imports.
                command = [str(self.root / "bin/routerkit")]
                c.active(self.root)
            c.publish(self.root, path, data)
        # A new session detaches from HTTP, GUI and NDM hook queues. No secret
        # in argv/env/stdout; only an opaque job id reaches the child command.
        try:
            subprocess.Popen(command + ["first-install", "run", "--id", identifier],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                close_fds=True, start_new_session=True, cwd=str(self.root),
                env={"PATH": "/opt/bin:/opt/sbin:/usr/bin:/bin", "HOME": "/opt/root", "LANG": "C"})
        except OSError:
            raise c.ControlError("FIRST_INSTALL_LAUNCH_UNKNOWN", 3) from None
        return {"id": identifier, "state": "accepted"}

    def status(self, identifier):
        if not ID.fullmatch(identifier):
            raise c.ControlError("FIRST_INSTALL_REQUEST_REJECTED", 1)
        self.guard()
        item = c.optional(self.root / BASE / (identifier + ".json"))
        if not item:
            return {"id": identifier, "state": "unknown"}
        value = c.decode(item[0])
        state = value["state"]
        if state == "running":
            owner = value.get("owner")
            try:
                live = (value.get("boot") == c.boot_identity() and isinstance(owner, list) and len(owner) == 4
                        and list(c.epoch(owner[0]) or ()) == owner)
                if live:
                    raw = Path("/proc/%d/stat" % owner[0]).read_text()
                    live = raw[raw.rfind(") ") + 2:].split()[0] not in ("Z", "X")
            except (OSError, c.ControlError):
                live = False
            if not live:
                state = "recovery"
        return {"id": identifier, "state": state, "result": value["result"] if state == "done" else None}

    def complete(self):
        self.guard()
        from routerkit_home import Home
        Home(self.root).gate()
        with c.mutation(self.root):
            done = False
            for p in (self.root / BASE).glob("*.json"):
                if ID.fullmatch(p.stem):
                    value = c.decode(c.read(p)[0])
                    done |= value.get("action") == "panel" and value.get("state") == "done"
            if not done:
                raise c.ControlError("SEED_PANEL_HANDOFF_REQUIRED", 1)
            init = self.root / "etc/init.d/S21routerkit-seed"
            if init.exists():
                c.publish(self.root, init, c.read(init)[0], 0o600)
        return {"state": "complete"}


def provision(root, *, bind, storage):
    """Called by the trusted seed after standard signed package acceptance."""
    Runtime().guard(root, storage)
    try:
        ip = ipaddress.IPv4Address(bind)
    except ValueError:
        raise c.ControlError("SEED_BIND_INVALID", 1) from None
    if not any(ip in ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
        raise c.ControlError("SEED_BIND_INVALID", 1)
    with c.mutation(root):
        accepted = c.decode(c.read(root / BASE / "bundle.json")[0])
        if accepted["storage"] != storage:
            raise c.ControlError("STORAGE_IDENTITY_MISMATCH", 1)
        c.verify_tree(root / "lib/routerkit/first-install/runtime", accepted["metadata"]["files"])
        directory = root / SERVICE
        c.mkdir(root, directory)
        if c.optional(directory / "config.json"):
            raise c.ControlError("SEED_SERVICE_RESUME_REQUIRED", 1)
        # Target-only TLS identity, never a release authority. Key/token files
        # are created inside an owner-only directory, not an uploaded archive.
        token = secrets.token_hex(32)
        c.run([str(root / "bin/openssl"), "req", "-x509", "-newkey", "rsa:3072", "-sha256", "-nodes", "-days", "2",
               "-subj", "/CN=RouterKit First Install", "-addext", "subjectAltName=IP:" + bind,
               "-keyout", str(directory / "server.key"), "-out", str(directory / "server.crt")], 60)
        for name in ("server.key", "server.crt"):
            (directory / name).chmod(0o600)
        c.publish(root, directory / "enrollment.json", c.encode({"token": token,
                  "certificate": c.read(directory / "server.crt")[0].decode(), "bind": bind, "port": 8444}))
        created = int(time.time())
        config = {"bind": bind, "port": 8444, "storage": storage, "created": created, "expires": created + 3600,
                  "token_sha256": hashlib.sha256(token.encode()).hexdigest()}
        c.publish(root, directory / "config.json", c.encode(config))
    return {"result": "AUTHENTICATED_NATIVE_ENROLLMENT_REQUIRED"}


def serve(root=Path("/opt")):
    # No normal admin panel is started, and no Home/adoption gate is weakened.
    config = c.decode(c.read(root / SERVICE / "config.json")[0])
    if not config["created"] <= time.time() <= config["expires"] <= config["created"] + 3600:
        raise c.ControlError("SEED_ENROLLMENT_EXPIRED", 1)
    deadline = time.monotonic() + min(3600, config["expires"] - time.time())
    jobs = SeedJobs(root, config["storage"])
    jobs.guard()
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
            from routerkit_panel import HeaderReader
            original = self.rfile
            self.rfile = HeaderReader(original)
            try:
                return super().parse_request()
            finally:
                self.rfile = original
        def reply(self, status, value):
            data = c.encode(value)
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
                if self.path == "/v1/complete" and write and self.headers.get_all("Content-Length") == ["0"]:
                    result = jobs.complete()
                    self.reply(200, result)
                    self.server.completed = True
                    return
                if not match:
                    return self.reply(404, {"result": "SEED_OPERATION_DENIED"})
                if write:
                    lengths = self.headers.get_all("Content-Length", [])
                    if len(lengths) != 1 or not lengths[0].isdigit() or not 0 < int(lengths[0]) <= 2 * 1024 * 1024:
                        return self.reply(400, {"result": "SEED_REQUEST_BOUND"})
                    if self.headers.get("Content-Type") != "application/json":
                        return self.reply(400, {"result": "SEED_REQUEST_REJECTED"})
                    from routerkit_profile_source import load_json_payload
                    value = load_json_payload(self.rfile.read(int(lengths[0])).decode())
                    result = jobs.submit(match[1], value)
                else:
                    result = jobs.status(match[1])
                return self.reply(200, result)
            except Exception:
                return self.reply(409, {"result": "FIRST_INSTALL_RECOVERY_REQUIRED"})
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(str(root / SERVICE / "server.crt"), str(root / SERVICE / "server.key"))
    server = HTTPServer((config["bind"], 8444), Handler)
    server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
    server.timeout = 1
    server.completed = False
    try:
        while time.time() <= config["expires"] and time.monotonic() <= deadline and not server.completed:
            server.handle_request()
    finally:
        server.server_close()
        # Never leave an enrollment capability after timeout/panel handoff.
        with c.mutation(root):
            c.remove(root, root / SERVICE / "enrollment.json")


if __name__ == "__main__":
    serve()
