"""Narrow first-install target worker; no native HTTP or cold-start guesswork.

The authenticated seed/transport must be provisioned separately. This module
does not install Entware from an unsigned moving URL, expose an unauthenticated
panel, or add a public target/lock bypass. Frozen control-v1 is unchanged.
"""
from __future__ import annotations
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path

from routerkit_profile_source import parse_compatible_nodes, select_nodes, build_profiles_document
from routerkit_profile_network import normalize_https_source_value, resolve_https_source
from routerkit_first_install_protocol import request_digest as job_digest


def module(name):
    spec = importlib.util.spec_from_file_location("routerkit_first_" + name.replace("-", "_"), Path(__file__).with_name(name + ".py"))
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def compile_selection(value):
    """Pure common generation, usable in a desktop/test worker without /opt."""
    from routerkit_profile_source import ProfileSourceError
    if (not isinstance(value, dict) or set(value) != {"kind", "source", "payload", "payload_sha256", "choices", "profiles", "recurring"}
            or value["kind"] not in ("json", "https") or type(value["recurring"]) is not bool
            or not isinstance(value["payload"], str) or not isinstance(value["choices"], list)
            or not 1 <= len(value["choices"]) <= 3):
        raise ProfileSourceError("First-install source request is invalid.")
    payload = (resolve_https_source(normalize_https_source_value(value["source"])).payload
               if value["kind"] == "https" else value["source"])
    if (payload != value["payload"] or hashlib.sha256(payload.encode()).hexdigest() != value["payload_sha256"]
            or value["recurring"] and value["kind"] != "https"):
        raise ProfileSourceError("Source changed; repeat explicit selection.")
    nodes = parse_compatible_nodes(payload)
    selected = select_nodes(nodes, value["choices"][0], value["choices"][1:])
    profiles = build_profiles_document(selected)
    if profiles != value["profiles"]:
        raise ProfileSourceError("Selection does not match common source semantics.")
    generator = module("generate-xray-profiles")
    selected_nodes = (selected.primary,) + selected.fallbacks
    by_name = {p["name"]: node for p, node in zip(profiles["profiles"], selected_nodes)}
    generator.validate_profile_names(profiles["profiles"])
    return {"03_inbounds.json": generator.build_inbounds(profiles["profiles"]),
            "04_outbounds.json": generator.build_outbounds(profiles["profiles"], by_name),
            "05_routing.json": generator.build_routing(profiles["profiles"]),
            "routerkit-local-endpoints.json": generator.build_local_endpoint_manifest(profiles["profiles"])}


class TargetWorker:
    """Runs only in an authenticated, provisioned target job's main process.

    A running receipt after process death is a recovery handoff, never a retry.
    Existing package/source journals are handled by their owners, not this file.
    """
    def __init__(self):
        self.root = Path("/opt")

    def accept_bundle(self, *, storage, trust_file, metadata, signature, archive, expected_source):
        import routerkit_control as c
        import routerkit_package as package
        from routerkit_update import Runtime
        Runtime().guard(self.root, storage)
        trust = package.load_trust(trust_file)
        value = package.obtain(trust, metadata_file=metadata, signature_file=signature, openssl=self.root / "bin/openssl")
        if value["source_commit"] != expected_source:
            raise c.ControlError("INSTALL_SOURCE_PIN_MISMATCH", 1)
        directory = self.root / "lib/routerkit/first-install/runtime"
        with c.mutation(self.root):
            Runtime().guard(self.root, storage)
            if directory.exists():
                raise c.ControlError("FIRST_INSTALL_BUNDLE_REVIEW_REQUIRED", 1)
            c.mkdir(self.root, directory)
            package.unpack(archive, value, directory)
            c.mkdir(self.root, self.root / "var/lib/routerkit/first-install")
            c.publish(self.root, self.root / "var/lib/routerkit/first-install/bundle.json", c.encode({"metadata": value, "storage": storage}))
        return value

    def execute(self, identifier, action, params, *, storage):
        import re
        import routerkit_control as c
        from routerkit_update import Runtime
        if (not isinstance(identifier, str) or not re.fullmatch(r"[0-9a-f]{32}", identifier)
                or action not in ("runtime", "native", "panel", "verify") or not isinstance(params, dict)):
            raise c.ControlError("FIRST_INSTALL_REQUEST_REJECTED", 1)
        Runtime().guard(self.root, storage)
        with c.mutation(self.root):
            Runtime().guard(self.root, storage)
            if action == "runtime":
                accepted = c.decode(c.read(self.root / "var/lib/routerkit/first-install/bundle.json")[0])
                if accepted["storage"] != storage:
                    raise c.ControlError("STORAGE_IDENTITY_MISMATCH", 1)
                repo = self.root / "lib/routerkit/first-install/runtime"
                c.verify_tree(repo, accepted["metadata"]["files"])
                if Path(__file__).resolve().parents[1] != repo:
                    raise c.ControlError("VERIFIED_INSTALL_GENERATION_REQUIRED", 1)
            else:
                _, repo = c.active(self.root)
                if Path(__file__).resolve().parents[1] != repo:
                    raise c.ControlError("ACTIVE_GENERATION_REQUIRED", 1)
            c.mkdir(self.root, self.root / "var/lib/routerkit/first-install")
            path = self.root / ("var/lib/routerkit/first-install/" + identifier + ".json")
            request_digest = job_digest(action, params, storage)
            old = c.optional(path)
            if old:
                receipt = c.decode(old[0])
                if receipt.get("request_digest") != request_digest:
                    raise c.ControlError("FIRST_INSTALL_REQUEST_CONFLICT", 1)
                if receipt.get("state") != "done":
                    raise c.ControlError("FIRST_INSTALL_RECOVERY_REQUIRED")
                return receipt["result"]
            if action == "runtime" and (self.root / c.ACTIVE).exists():
                raise c.ControlError("EXISTING_RUNTIME_HANDOFF", 1)
            if len(list(path.parent.glob("*.json"))) > 32:
                raise c.ControlError("FIRST_INSTALL_RECEIPT_BOUND", 1)
            for other in path.parent.glob("*.json"):
                if other.name == "bundle.json":
                    continue
                if c.decode(c.read(other)[0]).get("state") == "running":
                    raise c.ControlError("FIRST_INSTALL_RECOVERY_REQUIRED")
            receipt = {"schema": 1, "request_digest": request_digest, "state": "running", "result": None,
                       "owner": list(c.epoch(os.getpid()) or ()), "boot": c.boot_identity(), "action": action}
            c.publish(self.root, path, c.encode(receipt))
        # Claim is durable across short locks. Each owner takes the common lock.
        # Panel setup must release it before starting its guarded supervisor.
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            if action == "runtime":
                with c.mutation(self.root):
                    result = self.runtime(params, storage=storage, repo=repo)
            elif action == "native":
                result = self.native(params)
            elif action == "verify":
                if params:
                    raise c.ControlError("FIRST_INSTALL_REQUEST_REJECTED", 1)
                Runtime().verify(self.root, repo)
                result = self.proof()
            else:
                from routerkit_panel import setup
                if set(params) != {"bind", "password"}:
                    raise c.ControlError("FIRST_INSTALL_REQUEST_REJECTED", 1)
                result = setup(self.root, params["bind"], 8443, "home", params["password"])
        with c.mutation(self.root):
            Runtime().guard(self.root, storage)
            receipt.update(state="done", result=result)
            c.publish(self.root, path, c.encode(receipt))
            return result

    def proof(self):
        """Fresh accepted-generation read; traffic verification is a detached job."""
        import routerkit_control as c
        from routerkit_update import Runtime
        from routerkit_home import Home
        from routerkit_autostart import AutostartPaths, verify_runtime
        storage = Runtime().guard(self.root)
        home = Home(self.root)
        home.gate()
        state = verify_runtime(AutostartPaths(self.root))
        autostart = bool((self.root / 'etc/init.d/S23xray-direct').stat().st_mode & 0o111)
        if not state.ok or not autostart:
            raise c.ControlError("FIRST_INSTALL_RUNTIME_RECOVERY_REQUIRED", 1)
        return {"schema": 1, "runtime": "routerkit", "running": True, "autostart": True,
                "storage": storage, "boot": c.boot_identity()}

    def retire(self, identifier):
        import routerkit_control as c
        self.proof()
        with c.mutation(self.root):
            receipt = c.decode(c.read(self.root / ('var/lib/routerkit/first-install/' + identifier + '.json'))[0])
            if receipt.get('action') != 'panel' or receipt.get('state') != 'done':
                raise c.ControlError('SEED_PANEL_HANDOFF_REQUIRED', 1)
            init = self.root / 'etc/init.d/S21routerkit-seed'
            if init.exists():
                c.publish(self.root, init, c.read(init)[0], 0o600)
            result = {"schema": 1, "panel_job": identifier, "handoff": receipt['result']}
            c.publish(self.root, self.root / 'etc/routerkit-seed/service/complete.json', c.encode(result))
            return result

    def runtime(self, params, *, storage, repo):
        import routerkit_control as c
        from routerkit_bootstrap_apply import apply_bootstrap_transaction
        from routerkit_install import install
        from routerkit_healthcheck import healthcheck
        from routerkit_autostart import enable_autostart, AutostartPaths
        import routerkit_subscription as subscription
        from routerkit_update import adopt, Runtime
        if set(params) != {"selection"}:
            raise c.ControlError("FIRST_INSTALL_REQUEST_REJECTED", 1)
        Runtime().guard(self.root, storage)
        documents = compile_selection(params["selection"])
        generated = self.root / "var/lib/routerkit/first-install/generated"
        c.mkdir(self.root, generated)
        for name, document in documents.items():
            c.publish(self.root, generated / name, c.encode(document))
        plan = module("routerkit-plan").build_plan(generated, self.root, strict=True)
        if plan["errors"]:
            raise c.ControlError("FIRST_INSTALL_STRICT_PLAN_FAILED", 1)
        manifest = module("routerkit-bootstrap").load_manifest(repo / "manifests/xray-artifacts.json")
        apply_bootstrap_transaction(manifest, target_root=self.root)
        Runtime().guard(self.root, storage)
        c.run(["/bin/sh", str(repo / "scripts/preflight.sh")], 90)
        c.run(["/bin/sh", str(repo / "scripts/backup.sh")], 90)
        install(repo, self.root, generated)
        if healthcheck(self.root):
            raise c.ControlError("FIRST_INSTALL_HEALTH_FAILED", 1)
        result = enable_autostart(AutostartPaths(self.root), emit_init_output=False)
        if not result.runtime_verified:
            raise c.ControlError("FIRST_INSTALL_AUTOSTART_UNPROVEN", 1)
        # Preserve exact HTTPS bindings even if recurring cron was not opted in.
        source = params["selection"]
        if source["kind"] == "https":
            subscription.configure(self.root, source["source"], selection=documents["04_outbounds.json"])
        adopt(self.root, repo, device=storage["device"])
        resume = self.root / "etc/init.d/S21routerkit-seed"
        if resume.exists():
            # Reviewed seed boot hook is enabled only after healthy adoption.
            expected = (b'#!/opt/bin/sh\ncase "${1-}" in\n'
                b'    start) exec /opt/etc/routerkit-seed/start start ;;\n'
                b'    stop) exit 0 ;;\n    *) exit 1 ;;\nesac\n')
            if c.read(resume)[0] != expected:
                raise c.ControlError("SEED_INIT_CONFLICT", 1)
            c.publish(self.root, resume, expected, 0o700)
        # A copied worker is refreshed only via its explicit owning enable path.
        if source["recurring"]:
            seed_lock = c.optional(self.root / "etc/routerkit-seed/lock.json")
            if seed_lock:
                pin = c.decode(seed_lock[0])["cron_init_sha256"]
                cron = self.root / "etc/init.d/S10cron"
                data = c.read(cron)[0]
                if c.digest(data) != pin:
                    raise c.ControlError("SEED_CRON_PIN_MISMATCH", 1)
                c.publish(self.root, cron, data, 0o755)
            _, active = c.active(self.root)
            subscription.enable(self.root, active / "scripts")
        return {"runtime": "verified", "autostart": True, "adopted": True, "recurring": source["recurring"]}

    def native(self, params):
        import routerkit_control as c
        from routerkit_home import Home
        if set(params) != {"devices"} or not isinstance(params["devices"], list) or len(params["devices"]) > 32:
            raise c.ControlError("FIRST_INSTALL_REQUEST_REJECTED", 1)
        home = Home(self.root)
        result = []
        for device in params["devices"]:
            # Common action validates opaque device ref, slot and confirmation,
            # checkpoints/readback/save; no new native semantic implementation.
            result.append(home.execute({"action": "device.assign", "params": device}))
        return {"selected_count": len(result), "default_changed": False}


def main(argv=None):
    """Fixed private request spool. Never a command/path/RCI console."""
    import argparse
    import re
    import routerkit_control as c
    from routerkit_update import Runtime
    parser = argparse.ArgumentParser(description="Provisioned target first-install jobs; no cold-start transport is implied")
    parser.add_argument("mode", choices=("run", "status", "proof", "retire"))
    parser.add_argument("--id", help="Opaque job id; input remains in the private target spool")
    args = parser.parse_args(argv)
    try:
        if args.mode != 'proof' and (not isinstance(args.id, str) or not re.fullmatch(r"[0-9a-f]{32}", args.id)):
            raise c.ControlError("FIRST_INSTALL_REQUEST_REJECTED", 1)
        worker = TargetWorker()
        Runtime().guard(worker.root)
        if args.mode == 'proof':
            print(json.dumps(worker.proof()))
            return 0
        if args.mode == 'retire':
            print(json.dumps(worker.retire(args.id)))
            return 0
        if args.mode == "status":
            from routerkit_seed_service import SeedJobs
            storage = Runtime().guard(worker.root)
            value = SeedJobs(worker.root, storage).status(args.id)
            print(json.dumps({"schema": 1, **value}))
            return 0
        path = worker.root / ("var/lib/routerkit/first-install/requests/" + args.id + ".json")
        data, mode = c.read(path, 2 * 1024 * 1024)
        value = c.decode(data)
        if mode & 0o077 or not isinstance(value, dict) or set(value) != {"action", "params", "storage"}:
            raise c.ControlError("FIRST_INSTALL_REQUEST_REJECTED", 1)
        worker.execute(args.id, value["action"], value["params"], storage=value["storage"])
        with c.mutation(worker.root):
            c.remove(worker.root, path)
        print(json.dumps({"schema": 1, "state": "done", "id": args.id}))
        return 0
    except c.ControlError as error:
        print(json.dumps({"schema": 1, "result": error.code}))
        return error.exit_code
    except Exception:
        print('{"schema":1,"result":"FIRST_INSTALL_RECOVERY_REQUIRED"}')
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
