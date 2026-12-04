"""Narrow authenticated first-run channel, separate from the adopted Home panel.

Only a verified runtime capsule may start this service. There is no raw command,
path, RCI, certificate bypass, source dialect or workstation execution mode.
"""
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn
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
from routerkit_first_install_protocol import request_digest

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
                or set(request) != {"action", "params"} or request["action"] not in ("runtime", "native", "panel", "verify")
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
            if len(list(directory.iterdir())) >= 64:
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
            child = subprocess.Popen(command + ["first-install", "run", "--id", identifier],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                close_fds=True, start_new_session=True, cwd=str(self.root),
                env={"PATH": "/opt/bin:/opt/sbin:/usr/bin:/bin", "HOME": "/opt/root", "LANG": "C"})
        except OSError:
            raise c.ControlError("FIRST_INSTALL_LAUNCH_UNKNOWN", 3) from None
        owner = list(c.epoch(child.pid) or ()) if type(child.pid) is int else []
        # Sidecar process evidence touches no runtime tuple. Never wait for a
        # writer lock already acquired by the detached child.
        c.publish(self.root, directory / (identifier + '.owner'), c.encode({"owner": owner, "boot": c.boot_identity()}))
        return {"id": identifier, "state": "accepted", "action": request['action'],
                "request_digest": request_digest(request['action'], request['params'], self.storage)}

    def status(self, identifier):
        if not ID.fullmatch(identifier):
            raise c.ControlError("FIRST_INSTALL_REQUEST_REJECTED", 1)
        self.guard()
        item = c.optional(self.root / BASE / (identifier + ".json"))
        if not item:
            request = c.optional(self.root / BASE / 'requests' / (identifier + '.json'))
            owner = c.optional(self.root / BASE / 'requests' / (identifier + '.owner'))
            if request and owner:
                claim = c.decode(owner[0])
                pid = claim.get('owner', [])
                if len(pid) == 4 and claim.get('boot') == c.boot_identity() and list(c.epoch(pid[0]) or ()) == pid:
                    value = c.decode(request[0])
                    return {"id": identifier, "state": "queued", "action": value['action'],
                            "request_digest": request_digest(value['action'], value['params'], self.storage)}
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
        return {"id": identifier, "state": state, "result": value["result"] if state == "done" else None,
                "action": value.get('action'), "request_digest": value.get('request_digest')}

    def fresh(self, *args):
        self.guard()
        from routerkit_bootstrap_apply import run_bounded_process
        result = run_bounded_process([str(self.root / 'bin/routerkit'), 'first-install', *args], timeout=12,
            cwd=self.root, env={"PATH": "/opt/bin:/opt/sbin:/usr/bin:/bin", "HOME": "/opt", "LANG": "C"}, maximum_output=65536)
        if result.returncode:
            raise c.ControlError('FIRST_INSTALL_PROOF_REQUIRED', 1)
        return c.decode(result.stdout)

    def observe(self):
        self.guard()
        if not (self.root / c.ACTIVE).exists():
            return {"schema": 1, "runtime": "entware", "running": False, "autostart": False,
                    "storage": self.storage, "boot": c.boot_identity()}
        return self.fresh('proof')

    def complete(self, identifier):
        if not ID.fullmatch(identifier):
            raise c.ControlError('FIRST_INSTALL_REQUEST_REJECTED', 1)
        result = self.fresh('retire', '--id', identifier)
        if result.get('panel_job') != identifier:
            raise c.ControlError('SEED_PANEL_HANDOFF_REQUIRED', 1)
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


from routerkit_seed_http import handler


class SeedServer(ThreadingMixIn, HTTPServer):
    """Bound connection work without letting an idle peer own enrollment."""
    request_queue_size = 8

    def __init__(self, address, handler):
        self.connections = {}
        self.connection_lock = threading.Lock()
        self.closing = False
        self.completed = False
        super().__init__(address, handler)

    def process_request(self, request, address):
        with self.connection_lock:
            # Leave capacity for other LAN peers; one source cannot occupy
            # the complete global bound with idle unauthenticated sockets.
            accepted = (not self.closing and len(self.connections) < 8
                        and sum(peer == address[0] for peer in self.connections.values()) < 3)
            if accepted:
                self.connections[request] = address[0]
        if not accepted:
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            with self.connection_lock:
                self.connections.pop(request, None)
            # ThreadingMixIn records the worker before Thread.start(). Reap
            # an unstarted worker even when no later accept will do so.
            self._threads.reap()
            raise

    def process_request_thread(self, request, address):
        # The handler's existing 8s socket/15s absolute bounds also cover the
        # lazy TLS handshake. At most eight workers and timers can exist.
        try:
            super().process_request_thread(request, address)
        finally:
            with self.connection_lock:
                self.connections.pop(request, None)

    def handle_error(self, request, address):
        pass  # Never print request data, enrollment tokens or helper stderr.

    def server_close(self):
        with self.connection_lock:
            self.closing = True
            connections = list(self.connections)
        for request in connections:
            try:
                request.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        # Join the finite workers before removing enrollment capability.
        super().server_close()


def serve(root=Path("/opt")):
    # No normal admin panel is started, and no Home/adoption gate is weakened.
    config = c.decode(c.read(root / SERVICE / "config.json")[0])
    if not config["created"] <= time.time() <= config["expires"] <= config["created"] + 3600:
        raise c.ControlError("SEED_ENROLLMENT_EXPIRED", 1)
    deadline = time.monotonic() + min(3600, config["expires"] - time.time())
    jobs = SeedJobs(root, config["storage"])
    jobs.guard()
    Handler = handler(jobs, config, deadline)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(str(root / SERVICE / "server.crt"), str(root / SERVICE / "server.key"))
    server = SeedServer((config["bind"], 8444), Handler)
    server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
    server.timeout = 1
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
