"""Restricted test-only native server, durable jobs and typed client.

Not a representation of any real Netcraze firmware. No real firmware labels,
router credentials, block devices, opkg, network changes or target bypass flags.
"""
import base64
import copy
from dataclasses import replace
import hashlib
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tarfile
import threading

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "desktop"))
from routerkit_installer.core import COMPONENTS, digest, snapshot, disk_binding
from routerkit_installer.errors import InstallError, require
from routerkit_installer.private import Store, encode
import routerkit_netcraze_external as external
import routerkit_netcraze_live as live
from routerkit_netcraze_plan import LocalEndpointManifest, LocalProxyProfile, connection_name, policy_name

USER = "fixture"
SECRET = "fixture-" + "login-only"
EXACT_TARGET = {"router_id": "synthetic-router", "model": "SYNTHETIC-ARM64",
    "display": "synthetic-v1", "build": "synthetic-build-1", "channel": "synthetic", "arch": "aarch64"}
CLIENT = "02:00:00:00:00:01"
OTHER = "02:00:00:00:00:02"
CLIENT_REF = hashlib.sha256(("routerkit-device:" + CLIENT).encode()).hexdigest()[:24]


def initial():
    return {"target": copy.deepcopy(EXACT_TARGET), "boot": "synthetic-boot-1",
        "network": {k: True for k in ("wan", "route", "dns", "lan", "wifi", "management")},
        "components": [], "disks": [{"id": "usb-selected", "serial": "TEST-USB-A", "port": "usb-1",
            "bytes": 8 * 1024**3, "internal": False, "system": False, "mounted": False, "filesystem": "fat"},
            {"id": "usb-other", "serial": "TEST-USB-B", "port": "usb-2", "bytes": 16 * 1024**3,
            "internal": False, "system": False, "mounted": False, "filesystem": "ntfs"}],
        "runtime": "absent", "opt": {"disk": None, "filesystem": None, "mount": None}}


class Router:
    def __init__(self, root):
        self.root = Path(root)
        self.store = Store(self.root)
        self.state_path = self.root / "state.data"
        self.mutex = threading.Lock()
        self.session = None
        self.noop = None
        self.disconnect_after = None
        self.panel_origin = "http://127.0.0.1:1"
        if self.state_path.exists():
            self.state = json.loads(self.state_path.read_text())
        else:
            self.state = {"snapshot": initial(), "operations": {}, "calls": [], "native": None, "checkpoint": None}
            self.persist()
        data = b"reviewed synthetic public payload\n"
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as archive:
            info = tarfile.TarInfo("public-worker.txt")
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
        self.bundle = buffer.getvalue()
        self.bundle_hash = hashlib.sha256(self.bundle).hexdigest()

    def persist(self):
        # Store's durable writer is used, including Windows DACL/fsync behavior.
        self.store.write(self.state, "checkpoint.json")
        self.state_path.write_bytes(encode(self.state))
        self.state_path.chmod(0o600)

    def eligible(self, value):
        require(value["target"] == EXACT_TARGET, "EXACT_FIRMWARE_ACCEPTANCE_REQUIRED")

    def call(self, stage, args):
        value = snapshot(self.state["snapshot"])
        require(disk_binding(value, args["binding"]["usb"]["id"]) == args["binding"], "TARGET_OR_USB_CHANGED")
        if stage == "checkpoint":
            self.state["checkpoint"] = {"schema": "synthetic.startup.v1", "snapshot": copy.deepcopy(value)}
            return {"saved_checkpoint": True}
        if stage == "components":
            require(args["required"] == list(COMPONENTS), "COMPONENT_REQUEST_INVALID")
            if self.noop != stage:
                value["components"] = list(COMPONENTS)
            return {"components": list(value["components"])}
        if stage == "reboot":
            value["boot"] = "synthetic-boot-2"
            return {"boot": value["boot"]}
        if stage == "format":
            require(value["runtime"] == "absent" and value["opt"]["mount"] is None, "EXISTING_INSTALLATION_HANDOFF")
            disk = next(d for d in value["disks"] if d["id"] == args["binding"]["usb"]["id"])
            require(not disk["internal"] and not disk["system"] and not disk["mounted"], "EXTERNAL_USB_REQUIRED")
            disk["filesystem"] = "ext4"
            return {"disk": disk["id"], "filesystem": "ext4"}
        if stage == "upload":
            require(hashlib.sha256(self.bundle).hexdigest() == self.bundle_hash, "UPLOAD_HASH_MISMATCH")
            with tarfile.open(fileobj=io.BytesIO(self.bundle), mode="r:") as archive:
                members = list(archive)
                require(len(members) == 1 and members[0].name == "public-worker.txt" and members[0].isreg(), "UNSAFE_ARCHIVE")
                data = archive.extractfile(members[0]).read()
            path = self.root / "public-worker.txt"
            path.write_bytes(data)
            return {"sha256": self.bundle_hash, "uploaded": True}
        if stage == "activate":
            value["opt"] = {"disk": args["binding"]["usb"]["id"], "filesystem": "ext4", "mount": "/opt"}
            return copy.deepcopy(value["opt"])
        if stage == "runtime":
            require(value["opt"] == {"disk": args["binding"]["usb"]["id"], "filesystem": "ext4", "mount": "/opt"}, "OPT_STORAGE_CHANGED")
            result = subprocess.run([sys.executable, str(Path(__file__).with_name("target_worker.py")), str(self.root / "target-generated")],
                input=encode(args["selection"]), capture_output=True, timeout=30)
            require(result.returncode == 0, "SYNTHETIC_WORKER_FAILED")
            response = json.loads(result.stdout)
            value["runtime"] = "routerkit"
            return response
        if stage == "native":
            documents = json.loads((self.root / "target-generated/routerkit-local-endpoints.json").read_text())
            manifest = LocalEndpointManifest(tuple(LocalProxyProfile(p["slot"], p["label"], p["listen"], p["port"], p["enabled"]) for p in documents["profiles"]))
            # Exercise the real planner, apply exactly its synthetic delta and
            # verify running/saved states. Never infer policies in the desktop.
            state = live.LiveState((), (), ((OTHER, "Policy15"),), ("ip hotspot default-policy permit",))
            packets = []
            for device in args["devices"]:
                require(device == {"device": CLIENT_REF, "slot": 1, "confirm": True, "normal_path": "current"}, "SELECTED_DEVICE_REQUIRED")
                packet = external.build_external_transaction(manifest, state, device_mac=CLIENT, profile_slot=1, allow_move=True)
                external.verify_external_transaction(packet, manifest, state, phase="pre")
                proxies = list(state.proxies)
                policies = list(state.policies)
                for binding in packet["bindings"]:
                    if binding["proxy_action"] == "create":
                        profile = next(p for p in manifest.profiles if p.slot == binding["slot"])
                        proxies.append(live.ProxyState(binding["proxy_id"], connection_name(profile), "socks5", "127.0.0.1", binding["endpoint"]["port"], True, False))
                    if binding["policy_action"] == "create":
                        profile = next(p for p in manifest.profiles if p.slot == binding["slot"])
                        policies.append(live.PolicyState(binding["policy_id"], policy_name(profile), (binding["proxy_id"],)))
                target_policy = packet["assignment"]["target_policy"]
                state = replace(state, proxies=tuple(proxies), policies=tuple(policies), assignments=((CLIENT, target_policy), (OTHER, "Policy15")))
                external.verify_external_transaction(packet, manifest, state, phase="running")
                external.verify_external_transaction(packet, manifest, state, phase="saved")
                packets.append(packet)
            self.state["native"] = {"packets": packets, "other": "Policy15", "default": list(state.default_guard)}
            return {"selected_count": len(args["devices"]), "default_changed": False, "saved_verified": True}
        if stage == "panel":
            require(len(args["password"]) >= 12 and value["runtime"] == "routerkit", "PANEL_GATE_REQUIRED")
            return {"result": "SYNTHETIC_PANEL", "origin": self.panel_origin, "certificate_sha256": hashlib.sha256(b"synthetic-certificate").hexdigest()}
        raise InstallError("OPERATION_DENIED")

    def submit(self, identifier, request):
        with self.mutex:
            old = self.state["operations"].get(identifier)
            request_digest = digest(request)
            if old:
                require(old["request_digest"] == request_digest, "REQUEST_CONFLICT")
                return old
            stage = request["stage"]
            require(stage in ("checkpoint", "components", "reboot", "format", "upload", "activate", "runtime", "native", "panel"), "OPERATION_DENIED")
            record = {"id": identifier, "stage": stage, "request_digest": request_digest, "state": "running", "result": None}
            self.state["operations"][identifier] = record
            self.state["calls"].append(stage)
            self.persist()  # Claim before mutation; a crash never authorizes replay.
            try:
                record["result"] = self.call(stage, request["args"])
                record["state"] = "done"
            except InstallError as error:
                record.update(state="review", result={"code": error.code})
            self.persist()
            return record


class Server:
    def __init__(self, root):
        self.router = Router(root)
        router = self.router
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass
            def reply(self, status, value):
                data = encode(value)
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            def do_POST(self):
                length = self.headers.get("Content-Length", "")
                if not length.isdigit() or int(length) > 2 * 1024 * 1024:
                    return self.reply(400, {"code": "BOUND"})
                body = json.loads(self.rfile.read(int(length)))
                if self.path == "/fixture/login":
                    if body != {"login": USER, "password": SECRET}:
                        return self.reply(401, {"code": "AUTH_REJECTED"})
                    router.session = secrets.token_hex(16)
                    return self.reply(200, {"session": router.session})
                if not router.session or self.headers.get("Authorization") != router.session:
                    return self.reply(401, {"code": "SESSION_EXPIRED"})
                try:
                    if self.path == "/fixture/snapshot":
                        result = router.state["snapshot"]
                    elif self.path == "/fixture/submit":
                        result = router.submit(body["id"], body["request"])
                        if router.disconnect_after == body["request"]["stage"]:
                            self.close_connection = True
                            return
                    elif self.path == "/fixture/status":
                        result = router.state["operations"].get(body["id"])
                    elif self.path == "/fixture/checkpoint":
                        result = router.state["checkpoint"]
                    else:
                        raise InstallError("OPERATION_DENIED")
                    return self.reply(200, result)
                except InstallError as error:
                    return self.reply(400, {"code": error.code})
            def do_GET(self):
                names = {"/": "index.html", "/app.js": "app.js", "/style.css": "style.css"}
                if self.path not in names:
                    return self.reply(404, {})
                data = (ROOT / "assets/panel" / names[self.path]).read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html" if self.path == "/" else "text/plain")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.http.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.http.server_port
        self.router.panel_origin = "http://127.0.0.1:" + str(self.port)

    def close(self):
        self.http.shutdown()
        self.http.server_close()
        self.thread.join(5)


class Transport:
    evidence = "synthetic"
    def __init__(self, server, *args, **kwargs):
        self.server = server
        self.session = None

    def close(self):
        self.session = None

    def call(self, path, body):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.port, timeout=35)
        try:
            connection.request("POST", "/fixture/" + path, body=encode(body), headers={"Content-Type": "application/json", "Authorization": self.session or ""})
            response = connection.getresponse()
            value = json.loads(response.read(2 * 1024 * 1024))
            require(response.status == 200, value.get("code", "TRANSPORT_FAILED") if isinstance(value, dict) else "TRANSPORT_FAILED")
            return value
        except (OSError, http.client.HTTPException):
            raise InstallError("CONNECTION_LOST") from None
        finally:
            connection.close()

    def login(self, login, password):
        self.session = self.call("login", {"login": login, "password": password})["session"]

    def eligible(self, value):
        self.server.router.eligible(value)

    def snapshot(self):
        return self.call("snapshot", {})

    def submit(self, identifier, request):
        return self.call("submit", {"id": identifier, "request": request})

    def operation(self, identifier):
        return self.call("status", {"id": identifier})

    def checkpoint(self, identifier):
        return self.call("checkpoint", {"id": identifier})

    def devices(self):
        return [{"id": CLIENT_REF, "label": "Тестовый ноутбук"}]

    def verify(self, stage, result, binding):
        value = snapshot(self.snapshot())
        require(disk_binding(value, binding["usb"]["id"]) == binding, "TARGET_OR_USB_CHANGED")
        if stage == "components":
            require(all(c in value["components"] for c in COMPONENTS), "COMPONENT_READBACK_MISMATCH")
        if stage == "reboot":
            require(value["boot"] == "synthetic-boot-2", "REBOOT_UNPROVEN")
        if stage == "format":
            require(next(d for d in value["disks"] if d["id"] == binding["usb"]["id"])["filesystem"] == "ext4", "FORMAT_READBACK_MISMATCH")
        if stage in ("activate", "runtime", "native", "panel"):
            require(value["opt"] == {"disk": binding["usb"]["id"], "filesystem": "ext4", "mount": "/opt"}, "OPT_STORAGE_CHANGED")
        if stage == "runtime":
            require(value["runtime"] == "routerkit" and result["strict_plan"] is True, "RUNTIME_UNPROVEN")
