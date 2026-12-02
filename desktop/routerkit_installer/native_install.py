"""Exact native seed operations; no console, passthrough, or automatic retries.

The public build has no hardware-accepted capsule. Source/synthetic contracts can
exercise every wire operation without granting real hardware eligibility.
"""
import hashlib
import base64
import re

from routerkit_seed import SeedError, archive, encode, VerifiedSeed
from .errors import InstallError, require
from . import native_schema as schema


class NativeInstall:
    def __init__(self, channel, store, seed):
        require(isinstance(seed, VerifiedSeed), "VERIFIED_SEED_REQUIRED")
        self.channel, self.store, self.seed = channel, store, seed

    def _json(self, method, path, value=None):
        body = encode(value) if value is not None else None
        status, headers, data = self.channel._exchange(method, path, body, "application/json", 1024 * 1024)
        self._status(status)
        require(headers.get("content-type", "").split(";")[0] == "application/json", "NATIVE_SCHEMA_UNPROVEN")
        try:
            from routerkit_seed import load
            value = load(data)
        except SeedError:
            raise InstallError("NATIVE_SCHEMA_UNPROVEN") from None
        def valid(v):
            if isinstance(v, dict):
                require("error" not in v and not (v.get("status") == "error"), "NATIVE_COMMAND_REJECTED")
                for x in v.values():
                    valid(x)
            elif isinstance(v, list):
                for x in v:
                    valid(x)
        valid(value)
        return value

    def _status(self, status):
        if status == 401:
            self.channel.close()
            raise InstallError("SESSION_EXPIRED")
        require(status == 200, "NATIVE_COMMAND_REJECTED")

    def inventory(self):
        return schema.media(self.channel.read("media"))

    def _gate(self, exact, operation):
        require(self.channel.authenticated, "AUTH_REQUIRED")
        require(self.channel.scheme == "https", "SEED_NATIVE_HTTPS_REQUIRED")
        require(isinstance(exact, dict) and exact.get("arch") in ("aarch64", "arm64")
                and isinstance(exact.get("serial"), str) and 8 <= len(exact["serial"]) <= 128
                and exact["serial"] not in ("00000000", "unknown"), "NATIVE_ROUTER_IDENTITY_REQUIRED")
        try:
            self.seed.eligible(exact, operation)
        except SeedError as e:
            raise InstallError(str(e)) from None
        # Exact full version object is bound; build-prefix inference is forbidden.
        require(self.channel.identity() == exact, "TARGET_OR_USB_CHANGED")

    def _claim(self, identifier, operation, args, prestate):
        require(isinstance(identifier, str) and re.fullmatch(r"[0-9a-f]{32}", identifier), "NATIVE_JOB_INVALID")
        journal = self.store.read("native.json") or {"schema": 1, "jobs": {}}
        require(journal.get("schema") == 1 and isinstance(journal.get("jobs"), dict)
                and len(journal["jobs"]) < 32, "NATIVE_JOURNAL_INVALID")
        digest = hashlib.sha256(encode({"operation": operation, "args": args})).hexdigest()
        old = journal["jobs"].get(identifier)
        require(old is None, "NATIVE_OUTCOME_QUERY_REQUIRED")
        require(not any(x["state"] == "pending" for x in journal["jobs"].values()), "NATIVE_PENDING_REVIEW_REQUIRED")
        journal["jobs"][identifier] = {"operation": operation, "digest": digest, "args": args,
                                      "prestate": prestate, "state": "pending", "result": None}
        self.store.write(journal, "native.json")
        return journal

    def checkpoint(self, exact):
        with self.store.locked():
            self._gate(exact, "checkpoint")
            old = self.store.read("checkpoint.json")
            if old is not None:
                require(old.get("target") == exact, "TARGET_OR_USB_CHANGED")
                return {"saved": True}
            status, _, data = self.channel._wire("GET", "/ci/startup-config")
            self._status(status)
            require(0 < len(data) <= 64 * 1024, "STARTUP_CHECKPOINT_BOUND")
            self.store.write({"target": exact, "sha256": hashlib.sha256(data).hexdigest(),
                              "saved": base64.b64encode(data).decode()}, "checkpoint.json")
            return {"saved": True}

    def _checkpoint_required(self, exact):
        old = self.store.read("checkpoint.json")
        require(isinstance(old, dict) and old.get("target") == exact, "STARTUP_CHECKPOINT_REQUIRED")

    def _done(self, journal, identifier, result):
        journal["jobs"][identifier].update(state="done", result=result)
        self.store.write(journal, "native.json")
        return result

    def storage_plan(self, exact, disk_id, *, pending=False):
        self._gate(exact, 'initialize-ext4')
        require(schema.unconfigured_opkg(self.channel.read('opkg')), 'EXISTING_INSTALLATION_HANDOFF')
        plan = schema.storage_plan(self.inventory(), disk_id, pending=pending)
        if any(p['state'] == 'MOUNTED' for p in plan['partitions']):
            self._gate(exact, 'storage-unmount')
        return {**plan, 'target': exact}

    def unmount(self, identifier, exact, plan):
        with self.store.locked():
            self._gate(exact, 'storage-unmount')
            self._checkpoint_required(exact)
            require(self.storage_plan(exact, plan['disk']['id']) == plan, 'CONFIRMED_USB_PLAN_CHANGED')
            mounted = [p['uuid'] + ':' for p in plan['partitions'] if p['state'] == 'MOUNTED']
            require(mounted, 'NATIVE_UNMOUNT_NOT_REQUIRED')
            self._claim(identifier, 'storage-unmount', {'target': exact, 'plan': plan}, plan)
            self._json('POST', '/rci/', {'system': {'mount': [{'filesystem': u, 'no': True} for u in mounted]}})
        return self.unmount_status(identifier)

    def unmount_status(self, identifier):
        with self.store.locked():
            journal = self.store.read('native.json')
            job = journal['jobs'].get(identifier) if journal else None
            require(job is not None and job['operation'] == 'storage-unmount', 'OPERATION_OUTCOME_UNKNOWN')
            self._gate(job['args']['target'], 'storage-unmount')
            plan = job['args']['plan']
            current = self.storage_plan(job['args']['target'], plan['disk']['id'], pending=True)
            if any(p['state'] == 'UNMOUNTING' for p in current['partitions']):
                require(schema.unmounted_plan(current) == schema.unmounted_plan(plan), 'CONFIRMED_USB_PLAN_CHANGED')
                raise InstallError('OPERATION_STILL_RUNNING')
            # An unchanged, partial or remounted result never authorizes replay.
            if current != schema.unmounted_plan(plan):
                require(current == plan, 'CONFIRMED_USB_PLAN_CHANGED')
                raise InstallError('OPERATION_OUTCOME_UNKNOWN')
            result = {'unmounted': True, 'plan': current}
            if job['state'] == 'done':
                require(result == job['result'], 'CONFIRMED_USB_PLAN_CHANGED')
                return result
            return self._done(journal, identifier, result)

    def initialize(self, identifier, exact, disk_id, confirmed_identity, *, storage_plan=None, unmount_id=None):
        with self.store.locked():
            self._gate(exact, "initialize-ext4")
            self._checkpoint_required(exact)
            old = self.store.read("native.json")
            require(old is None or identifier not in old["jobs"], "NATIVE_OUTCOME_QUERY_REQUIRED")
            disk = schema.external(self.inventory(), disk_id)
            require(schema.identity(disk) == confirmed_identity, "STORAGE_CONFIRMATION_REQUIRED")
            if storage_plan is not None:
                if any(p['state'] == 'MOUNTED' for p in storage_plan['partitions']):
                    unmounted = old['jobs'].get(unmount_id) if old else None
                    require(unmounted is not None and unmounted['operation'] == 'storage-unmount'
                            and unmounted['state'] == 'done' and unmounted['args'] == {'target': exact, 'plan': storage_plan}
                            and unmounted['result'] == {'unmounted': True, 'plan': schema.unmounted_plan(storage_plan)},
                            'NATIVE_UNMOUNT_RECEIPT_REQUIRED')
                require(self.storage_plan(exact, disk_id) == schema.unmounted_plan(storage_plan), 'CONFIRMED_USB_PLAN_CHANGED')
            require(not any(p["state"] != "UNMOUNTED" or p["used_by"] for p in disk["partitions"]), "MOUNTED_STORAGE_HANDOFF")
            require(schema.unconfigured_opkg(self.channel.read("opkg")), "EXISTING_INSTALLATION_HANDOFF")
            self._claim(identifier, "initialize-ext4", {"target": exact, "disk": confirmed_identity}, disk)
            # Default is NTFS on USB: an explicit ext4 preset is mandatory.
            self._json("POST", "/rci/", {"media": {"initialize": {"name": disk_id, "preset": "ext4"}}})
        return self.format_status(identifier)

    def format_status(self, identifier):
        with self.store.locked():
            journal = self.store.read("native.json")
            require(isinstance(journal, dict) and identifier in journal["jobs"], "NATIVE_OPERATION_UNKNOWN")
            job = journal["jobs"][identifier]
            require(job["operation"] == "initialize-ext4", "NATIVE_JOB_INVALID")
            self._gate(job["args"]["target"], "initialize-ext4")
            inventory = self.inventory()
            disk = schema.external(inventory, job["args"]["disk"]["id"])
            require(schema.identity(disk) == job["args"]["disk"], "TARGET_OR_USB_CHANGED")
            if job["state"] == "done":
                require(schema.initialized(disk, job["prestate"]) == job["result"]["volume"], "OPT_STORAGE_CHANGED")
                return job["result"]
            # If it is unchanged, submission cannot be inferred; never replay.
            if disk == job["prestate"]:
                raise InstallError("OPERATION_OUTCOME_UNKNOWN")
            uuid = schema.initialized(disk, job["prestate"])
            return self._done(journal, identifier, {"volume": uuid, "disk": schema.identity(disk)})

    def _volume(self, format_id, exact, operation):
        self._gate(exact, operation)
        journal = self.store.read("native.json")
        require(isinstance(journal, dict), "NATIVE_FORMAT_RECEIPT_REQUIRED")
        f = journal["jobs"].get(format_id)
        require(f is not None and f["operation"] == "initialize-ext4" and f["state"] == "done"
                and f["args"]["target"] == exact, "NATIVE_FORMAT_RECEIPT_REQUIRED")
        activated = any(j["operation"] == "opkg-activate" and j["state"] == "done"
                        and j["args"] == {"target": exact, "format_id": format_id} for j in journal["jobs"].values())
        owned = f["result"]["volume"] if activated else None
        disk = schema.external(self.inventory(), f["args"]["disk"]["id"], owned)
        uuid = schema.initialized(disk, f["prestate"], owned)
        require(uuid == f["result"]["volume"], "OPT_STORAGE_CHANGED")
        if activated:
            opkg = self.channel.read('opkg')
            require(opkg.get('disk') == {'disk': uuid + ':/'}
                    and opkg.get('initrc', {}).get('path') in ('/opt/etc/routerkit-seed/start', '/opt/etc/initrc'), 'OPT_STORAGE_CHANGED')
        return uuid

    def upload_status(self, identifier):
        with self.store.locked():
            journal = self.store.read('native.json')
            job = journal['jobs'].get(identifier) if journal else None
            require(job is not None and job['operation'] == 'seed-upload', 'OPERATION_OUTCOME_UNKNOWN')
            uuid = self._volume(job['args']['format_id'], job['args']['target'], 'seed-upload')
            self._verify_upload_files(uuid)
            return self._done(journal, identifier, {'sha256': hashlib.sha256(self.seed.data).hexdigest(), 'volume': uuid})

    def _verify_upload_files(self, uuid):
        binding = archive({'etc/routerkit-seed/volume': ('file', uuid.encode() + b'\n', None, 0o600),
                           'etc/routerkit-seed/bind': ('file', self.channel.host.encode() + b'\n', None, 0o600)})
        for name, expected in (('routerkit-seed.tar.gz', self.seed.data), ('routerkit-binding.tar.gz', binding)):
            status, _, data = self.channel._exchange('GET', '/ci/' + uuid + ':/install/' + name, None, 'application/octet-stream', 64 * 1024 * 1024)
            require(status != 404, 'OPERATION_OUTCOME_UNKNOWN')
            self._status(status)
            require(data == expected, 'NATIVE_UPLOAD_CORRUPT')

    def upload_seed(self, identifier, exact, format_id):
        with self.store.locked():
            uuid = self._volume(format_id, exact, "seed-upload")
            journal = self._claim(identifier, "seed-upload", {"target": exact, "format_id": format_id}, {"sha256": hashlib.sha256(self.seed.data).hexdigest()})
            self._json("POST", "/rci/", {"mkdir": {"directory": uuid + ":/install/"}})
            self._upload(uuid, "routerkit-seed.tar.gz", self.seed.data)
            binding = archive({"etc/routerkit-seed/volume": ("file", uuid.encode() + b"\n", None, 0o600),
                               "etc/routerkit-seed/bind": ("file", self.channel.host.encode() + b"\n", None, 0o600)})
            self._upload(uuid, "routerkit-binding.tar.gz", binding)
            return self._done(journal, identifier, {"sha256": hashlib.sha256(self.seed.data).hexdigest(), "volume": uuid})

    def _upload(self, uuid, name, payload):
        require(name in ("routerkit-seed.tar.gz", "routerkit-binding.tar.gz"), "NATIVE_OPERATION_DENIED")
        filename = uuid + ":/install/" + name
        reply = self._json("POST", "/rci/", {"put": {"filename": filename, "size": len(payload)}})
        port = reply.get("put", {}).get("port", {}).get("port")
        require(type(port) is int and 1 <= port <= 65535, "NATIVE_UPLOAD_SCHEMA_REQUIRED")
        boundary = "RouterKitSeedBoundary"
        require(("\r\n--" + boundary).encode() not in payload, "SEED_MULTIPART_COLLISION")
        data = (f'--{boundary}\r\nContent-Disposition: form-data; name="port"\r\n\r\n{port}\r\n'
                f'--{boundary}\r\nContent-Disposition: form-data; name="Filedata"; filename="{name}"\r\nContent-Type: application/octet-stream\r\n\r\n').encode() + payload + f"\r\n--{boundary}--\r\n".encode()
        status, _, _ = self.channel._exchange("POST", "/fui", data, "multipart/form-data; boundary=" + boundary, 1024 * 1024)
        self._status(status)
        status, _, data = self.channel._exchange("GET", "/ci/" + filename, None, "application/octet-stream", 64 * 1024 * 1024)
        self._status(status)
        require(len(data) == len(payload) and hashlib.sha256(data).digest() == hashlib.sha256(payload).digest(), "NATIVE_UPLOAD_CORRUPT")

    def component_plan(self, exact):
        self._gate(exact, "components")
        return schema.component_plan(self.channel.read("components"), exact["release"], exact["sandbox"])

    def queue_components(self, identifier, exact):
        with self.store.locked():
            plan = self.component_plan(exact)
            self._checkpoint_required(exact)
            if not plan["missing"]:
                return {"changed": False, "reboot": False}
            journal = self._claim(identifier, "components", {"target": exact}, plan)
            self._json("POST", "/rci/", {"components": {"install": [{"component": n} for n in plan["missing"]]}})
            after = self.channel.read("components")
            # Queuing can silently fail; validate every requested flag, preserving all installed entries.
            entries = after.get("component", {})
            require(after.get("firmware", {}).get("version") == exact["release"]
                    and after.get("firmware", {}).get("sandbox") == exact["sandbox"]
                    and all(entries.get(n, {}).get("queued") is True for n in plan["missing"])
                    and all(entries.get(n, {}).get("installed") == exact["release"] for n in plan["preserve"])
                    and {n for n, v in entries.items() if v.get("queued")} <= set(plan["missing"]) | set(plan["preserve"]), "COMPONENT_QUEUE_READBACK_FAILED")
            # Commit/reboot requires a separate explicit stage, never an implicit firmware update.
            return self._done(journal, identifier, {"changed": True, "commit_required": True, "plan": plan})

    def queue_status(self, identifier):
        with self.store.locked():
            journal = self.store.read('native.json')
            job = journal['jobs'].get(identifier) if journal else None
            require(job is not None and job['operation'] == 'components', 'OPERATION_OUTCOME_UNKNOWN')
            exact, plan = job['args']['target'], job['prestate']
            self._gate(exact, 'components')
            catalog = self.channel.read('components')
            require(catalog.get('firmware', {}).get('version') == exact['release']
                    and catalog.get('firmware', {}).get('sandbox') == exact['sandbox'], 'COMPONENT_FIRMWARE_CHANGE_FORBIDDEN')
            entries = catalog.get('component', {})
            require({n for n, v in entries.items() if v.get('queued')} == set(plan['missing']) | set(plan['preserve'])
                    and all(entries.get(n, {}).get('installed') == exact['release'] for n in plan['preserve']), 'COMPONENT_QUEUE_READBACK_FAILED')
            return self._done(journal, identifier, {'changed': True, 'commit_required': True, 'plan': plan})

    def activate(self, identifier, exact, format_id, upload_id):
        with self.store.locked():
            uuid = self._volume(format_id, exact, "opkg-activate")
            self._checkpoint_required(exact)
            old = self.store.read("native.json")["jobs"].get(upload_id)
            require(old is not None and old["operation"] == "seed-upload" and old["state"] == "done"
                    and old["args"] == {"target": exact, "format_id": format_id}, "NATIVE_UPLOAD_RECEIPT_REQUIRED")
            # An old upload receipt cannot authorize changed bytes after reconnect.
            self._verify_upload_files(uuid)
            require(schema.unconfigured_opkg(self.channel.read("opkg")), "EXISTING_INSTALLATION_HANDOFF")
            journal = self._claim(identifier, "opkg-activate", {"target": exact, "format_id": format_id}, {})
            desired = {"disk": {"disk": uuid + ":/"}, "initrc": {"path": "/opt/etc/routerkit-seed/start"}}
            self._json("POST", "/rci/", {"opkg": desired})
            require(self.channel.read("opkg") == desired, "OPKG_READBACK_FAILED")
            # Persistence follows exact readback only. It is not seed health.
            self._json("POST", "/rci/", {"system": {"configuration": {"save": {}}}})
            saved = self._json("GET", "/rci/show/sc/opkg")
            require(saved == desired, "OPKG_SAVE_UNPROVEN")
            return self._done(journal, identifier, {"configured": True, "volume": uuid,
                              "runtime": "SEED_TARGET_READINESS_REQUIRED"})

    def activation_status(self, identifier):
        """Resolve an uncertain activation only when running AND saved match."""
        with self.store.locked():
            journal = self.store.read("native.json")
            require(isinstance(journal, dict) and identifier in journal["jobs"], "NATIVE_OPERATION_UNKNOWN")
            job = journal["jobs"][identifier]
            require(job["operation"] == "opkg-activate", "NATIVE_JOB_INVALID")
            exact, format_id = job["args"]["target"], job["args"]["format_id"]
            self._gate(exact, "opkg-activate")
            formatted = journal["jobs"][format_id]
            uuid = formatted["result"]["volume"]
            disk = schema.external(self.inventory(), formatted["args"]["disk"]["id"], uuid)
            require(schema.initialized(disk, formatted["prestate"], uuid) == uuid, "OPT_STORAGE_CHANGED")
            desired = {"disk": {"disk": uuid + ":/"}, "initrc": {"path": "/opt/etc/routerkit-seed/start"}}
            require(self.channel.read("opkg") == desired and self._json("GET", "/rci/show/sc/opkg") == desired,
                    "OPERATION_OUTCOME_UNKNOWN")
            return self._done(journal, identifier, {"configured": True, "volume": uuid, "runtime": "SEED_TARGET_READINESS_REQUIRED"})

    def commit_components(self, identifier, exact, queue_id):
        with self.store.locked():
            self._gate(exact, "components-commit")
            self._checkpoint_required(exact)
            journal = self.store.read("native.json")
            queued = journal["jobs"].get(queue_id) if journal else None
            require(queued and queued["operation"] == "components" and queued["state"] == "done"
                    and queued["args"] == {"target": exact}, "COMPONENT_QUEUE_RECEIPT_REQUIRED")
            plan = queued["result"]["plan"]
            catalog = self.channel.read("components")
            require(catalog.get("firmware") == {"version": exact["release"], "sandbox": exact["sandbox"]}
                    and {n for n, v in catalog.get("component", {}).items() if v.get("queued")}
                        == set(plan["missing"]) | set(plan["preserve"]), "COMPONENT_QUEUE_READBACK_FAILED")
            uptime = self.channel.read("system").get("uptime")
            require(type(uptime) is int and uptime > 0, "REBOOT_IDENTITY_UNPROVEN")
            self._claim(identifier, "components-commit", {"target": exact, "queue_id": queue_id}, {"uptime": uptime})
            # Result is intentionally uncertain across reboot; no retry on HTTP failure.
            self._json("POST", "/rci/", {"components": {"commit": {}}})
            return {"state": "reconnect-required"}

    def component_status(self, identifier):
        with self.store.locked():
            journal = self.store.read("native.json")
            require(isinstance(journal, dict) and identifier in journal["jobs"], "NATIVE_OPERATION_UNKNOWN")
            job = journal["jobs"][identifier]
            require(job["operation"] == "components-commit", "NATIVE_JOB_INVALID")
            exact = job["args"]["target"]
            self._gate(exact, "components-commit")
            plan = self.component_plan(exact)
            uptime = self.channel.read("system").get("uptime")
            require(not plan["missing"] and type(uptime) is int and 0 < uptime < job["prestate"]["uptime"],
                    "COMPONENT_REBOOT_PROOF_REQUIRED")
            return self._done(journal, identifier, {"installed": list(schema.REQUIRED), "reboot_observed": True,
                              "network": "ORDINARY_NETWORK_RECOVERY_PROOF_REQUIRED"})

    def normal_initrc(self, identifier, exact, format_id, seed_channel, runtime_id):
        from .seed_channel import SeedChannel
        with self.store.locked():
            uuid = self._volume(format_id, exact, "runtime-initrc")
            require(isinstance(seed_channel, SeedChannel) and seed_channel.binding == {"target": exact, "volume": uuid},
                    "AUTHENTICATED_SEED_CHANNEL_REQUIRED")
            result = seed_channel.job(runtime_id)
            require(result.get("state") == "done" and result.get("result", {}).get("runtime") == "verified"
                    and result["result"].get("adopted") is True and result["result"].get("autostart") is True,
                    "HEALTHY_RUNTIME_ADOPTION_REQUIRED")
            before = {"disk": {"disk": uuid + ":/"}, "initrc": {"path": "/opt/etc/routerkit-seed/start"}}
            require(self.channel.read("opkg") == before, "OPKG_READBACK_FAILED")
            journal = self._claim(identifier, "normal-initrc", {"target": exact, "format_id": format_id,
                                  "runtime_id": runtime_id}, before)
            self._json("POST", "/rci/", {"opkg": {"initrc": {"path": "/opt/etc/initrc"}}})
            desired = {**before, "initrc": {"path": "/opt/etc/initrc"}}
            require(self.channel.read("opkg") == desired, "OPKG_READBACK_FAILED")
            self._json("POST", "/rci/", {"system": {"configuration": {"save": {}}}})
            require(self._json("GET", "/rci/show/sc/opkg") == desired, "OPKG_SAVE_UNPROVEN")
            return self._done(journal, identifier, {"normal_initrc": True, "volume": uuid})

    def initrc_status(self, identifier):
        with self.store.locked():
            journal = self.store.read('native.json')
            job = journal['jobs'].get(identifier) if journal else None
            require(job is not None and job['operation'] == 'normal-initrc', 'OPERATION_OUTCOME_UNKNOWN')
            exact = job['args']['target']
            uuid = self._volume(job['args']['format_id'], exact, 'runtime-initrc')
            desired = {'disk': {'disk': uuid + ':/'}, 'initrc': {'path': '/opt/etc/initrc'}}
            require(self.channel.read('opkg') == desired and self._json('GET', '/rci/show/sc/opkg') == desired, 'OPERATION_OUTCOME_UNKNOWN')
            return self._done(journal, identifier, {'normal_initrc': True, 'volume': uuid})

    def reboot(self, identifier, exact, initrc_id, *, previous_boot=None):
        with self.store.locked():
            self._gate(exact, "runtime-reboot")
            journal = self.store.read("native.json")
            previous = journal["jobs"].get(initrc_id) if journal else None
            require(previous and previous["operation"] == "normal-initrc" and previous["state"] == "done"
                    and previous["args"]["target"] == exact, "VERIFIED_INITRC_HANDOFF_REQUIRED")
            uptime = self.channel.read("system").get("uptime")
            require(type(uptime) is int and uptime > 0, "REBOOT_IDENTITY_UNPROVEN")
            self._claim(identifier, "runtime-reboot", {"target": exact, "initrc_id": initrc_id}, {"uptime": uptime, 'boot': previous_boot})
            self._json("POST", "/rci/", {"system": {"reboot": {}}})
            # Only the eventual complete native/network snapshot owner may
            # resolve this pending stage; never call reboot again on reconnect.
            return {"state": "ORDINARY_NETWORK_RECOVERY_PROOF_REQUIRED"}

    def reboot_status(self, identifier, proof):
        with self.store.locked():
            journal = self.store.read('native.json')
            job = journal['jobs'].get(identifier) if journal else None
            require(job is not None and job['operation'] == 'runtime-reboot', 'OPERATION_OUTCOME_UNKNOWN')
            self._gate(job['args']['target'], 'runtime-reboot')
            init = journal['jobs'][job['args']['initrc_id']]
            uuid = self._volume(init['args']['format_id'], job['args']['target'], 'runtime-reboot')
            require(isinstance(job['prestate'].get('boot'), str) and proof.get('boot') != job['prestate']['boot']
                    and proof.get('runtime') == 'routerkit' and proof.get('running') is True and proof.get('autostart') is True
                    and proof.get('storage', {}).get('filesystem_id') == uuid.replace('-', '').lower(), 'REBOOT_IDENTITY_UNPROVEN')
            return self._done(journal, identifier, {'boot': proof['boot'], 'reboot_observed': True})
