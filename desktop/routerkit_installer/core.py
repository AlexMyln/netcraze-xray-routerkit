"""One conservative stage machine, with write-ahead receipts and typed transport.

An unknown outcome is never replayed. A fresh process asks the target's durable
operation receipt, verifies readback, then advances. Local receipts confer no
hardware compatibility, package authority, or permission to bypass target gates.
"""
import hashlib
import re
import secrets
import threading

from .errors import InstallError, require
from .private import encode
from .native_schema import REQUIRED as COMPONENTS

STAGES = ("checkpoint", "components", "format", "upload", "activate",
          "runtime", "reboot", "native", "panel")
BINDING = ("router_id", "model", "display", "build", "channel", "arch")
DISK = ("id", "serial", "port", "bytes")


def digest(value):
    return hashlib.sha256(encode(value)).hexdigest()


def snapshot(value):
    require(isinstance(value, dict) and set(value) == {"target", "boot", "network", "components", "disks", "runtime", "opt"}, "DISCOVERY_SCHEMA_UNPROVEN")
    target = value["target"]
    require(isinstance(target, dict) and set(target) == set(BINDING)
            and all(isinstance(x, str) and 0 < len(x) <= 128 and all(ord(c) >= 32 for c in x) for x in target.values()), "TARGET_IDENTITY_UNPROVEN")
    require(target["arch"] in ("aarch64", "arm64"), "TARGET_ARM64_REQUIRED")
    require(isinstance(value["network"], dict) and set(value["network"]) == {"wan", "route", "dns", "lan", "wifi", "management"}
            and all(v is True for v in value["network"].values()), "ORDINARY_NETWORK_UNHEALTHY")
    require(isinstance(value["boot"], str) and 0 < len(value["boot"]) <= 128, "BOOT_IDENTITY_UNPROVEN")
    require(isinstance(value["components"], list) and len(value["components"]) <= 256
            and all(isinstance(x, str) and re.fullmatch(r"[a-z0-9-]{1,64}", x) for x in value["components"]), "COMPONENT_SCHEMA_UNPROVEN")
    require(value["runtime"] in ("absent", "routerkit", "entware", "unknown"), "RUNTIME_STATE_UNPROVEN")
    require(isinstance(value["opt"], dict) and set(value["opt"]) == {"disk", "filesystem", "mount"}, "OPT_STATE_UNPROVEN")
    require(isinstance(value["disks"], list) and 0 < len(value["disks"]) <= 16, "USB_INVENTORY_UNPROVEN")
    ids = set()
    for disk in value["disks"]:
        require(isinstance(disk, dict) and set(disk) == set(DISK) | {"internal", "system", "mounted", "filesystem"}, "USB_INVENTORY_UNPROVEN")
        require(all(isinstance(disk[k], str) and 0 < len(disk[k]) <= 128 and all(ord(c) >= 32 for c in disk[k]) for k in ("id", "serial", "port"))
                and type(disk["bytes"]) is int and 0 < disk["bytes"] <= 16 * 1024**4
                and all(type(disk[k]) is bool for k in ("internal", "system", "mounted"))
                and disk["filesystem"] in ("none", "fat", "ntfs", "ext4", "other"), "USB_IDENTITY_UNPROVEN")
        require(disk["id"] not in ids and disk["serial"] not in ("unknown", "", "0"), "USB_IDENTITY_AMBIGUOUS")
        ids.add(disk["id"])
    require(len({(d["serial"], d["port"]) for d in value["disks"]}) == len(ids), "USB_IDENTITY_AMBIGUOUS")
    return value


def disk_binding(value, disk_id):
    disks = [d for d in value["disks"] if d["id"] == disk_id]
    require(len(disks) == 1, "SELECTED_USB_MISSING")
    disk = disks[0]
    require(not disk["internal"] and not disk["system"], "EXTERNAL_USB_REQUIRED")
    return {**value["target"], "usb": {k: disk[k] for k in DISK}}


class Installer:
    def __init__(self, transport, store):
        self.transport, self.store = transport, store
        self.cancel = threading.Event()

    def discover(self):
        value = snapshot(self.transport.snapshot())
        if value["runtime"] != "absent" or value["opt"]["mount"] is not None:
            raise InstallError("EXISTING_INSTALLATION_HANDOFF")
        self.transport.eligible(value)  # Exact tuple + capability + provenance, not version >= X.
        return value

    def storage_plan(self, discovered, disk_id):
        binding = disk_binding(discovered, disk_id)
        if hasattr(self.transport, 'storage_plan'):
            return self.transport.storage_plan(discovered, binding)
        require(not next(d for d in discovered['disks'] if d['id'] == disk_id)['mounted'], 'MOUNTED_STORAGE_HANDOFF')
        return None

    def confirm(self, discovered, disk_id, *, erase, components_reboot, storage_plan=None):
        require(erase is True and components_reboot is True, "STORAGE_CONFIRMATION_REQUIRED")
        with self.store.locked():
            require(self.store.read() is None, "EXISTING_RECEIPT_RESUME_REQUIRED")
            current = self.discover()
            binding = disk_binding(discovered, disk_id)
            require(disk_binding(current, disk_id) == binding and current == discovered, "TARGET_CHANGED_BEFORE_CONFIRMATION")
            disk = next(d for d in current["disks"] if d["id"] == disk_id)
            require(not disk['mounted'] or storage_plan is not None, 'STORAGE_CONFIRMATION_REQUIRED')
            current_plan = self.storage_plan(current, disk_id)
            require(storage_plan is None or storage_plan == current_plan, 'CONFIRMED_USB_PLAN_CHANGED')
            require(not disk['mounted'] or current_plan is not None, 'MOUNTED_STORAGE_HANDOFF')
            receipt = {"schema": "routerkit.desktop-install.v1", "binding": binding,
                "confirmation": digest(binding if current_plan is None else {"binding": binding, "storage_plan": current_plan}), "storage_plan": current_plan, "boot_before": current["boot"],
                "completed": [], "pending": None, "cancelled": False, "handoff": None, "scope": None}
            self.store.write(receipt)
            return receipt

    def receipt(self):
        r = self.store.read()
        if isinstance(r, dict) and 'storage_plan' not in r:
            r['storage_plan'] = None
        require(isinstance(r, dict) and set(r) == {"storage_plan", "schema", "binding", "confirmation", "boot_before", "completed", "pending", "cancelled", "handoff", "scope"}
                and r["schema"] == "routerkit.desktop-install.v1" and type(r["cancelled"]) is bool
                and isinstance(r["completed"], list) and r["completed"] == list(STAGES[:len(r["completed"])])
                and r["confirmation"] == digest(r["binding"] if r["storage_plan"] is None else {"binding": r["binding"], "storage_plan": r["storage_plan"]}), "RECEIPT_INVALID")
        if r["pending"] is not None:
            p = r["pending"]
            require(isinstance(p, dict) and set(p) == {"stage", "id", "request_digest"}
                and len(r["completed"]) < len(STAGES) and p["stage"] == STAGES[len(r["completed"])]
                and isinstance(p["id"], str) and re.fullmatch(r"[0-9a-f]{32}", p["id"])
                and isinstance(p["request_digest"], str) and re.fullmatch(r"[0-9a-f]{64}", p["request_digest"]), "RECEIPT_INVALID")
        scope = r["scope"]
        if scope is not None:
            require(isinstance(scope, dict) and set(scope) == {"selection_digest", "devices", "recurring"}
                and isinstance(scope["selection_digest"], str) and re.fullmatch(r"[0-9a-f]{64}", scope["selection_digest"])
                and isinstance(scope["devices"], list) and len(scope["devices"]) <= 32
                and type(scope["recurring"]) is bool, "RECEIPT_INVALID")
        return r

    def guard(self, receipt):
        value = snapshot(self.transport.snapshot())
        if "checkpoint" in receipt["completed"]:
            require(self.store.read("checkpoint.json") is not None, "STARTUP_CHECKPOINT_MISSING")
        expected = receipt["binding"]
        require(disk_binding(value, expected["usb"]["id"]) == expected, "TARGET_OR_USB_CHANGED")
        self.transport.eligible(value)
        completed = receipt["completed"]
        pending = receipt["pending"]["stage"] if receipt["pending"] else None
        require(value["runtime"] == "absent" or "runtime" in completed or pending == "runtime"
                or value["runtime"] == "entware" and ("activate" in completed or pending == "activate"), "UNEXPECTED_EXISTING_RUNTIME")
        if value["opt"]["mount"] is not None:
            require(("activate" in completed or pending == "activate")
                and value["opt"] == {"disk": expected["usb"]["id"], "filesystem": "ext4", "mount": "/opt"}, "OPT_STORAGE_CHANGED")
        if "format" not in completed and pending != "format":
            require(value["opt"]["mount"] is None, "EXISTING_INSTALLATION_HANDOFF")
        return value

    def apply(self, selection=None, *, devices=None, panel_password=None, progress=lambda stage: None):
        """Blocking core; GUI uses a worker thread. Cancel stops at a safe boundary."""
        with self.store.locked():
            r = self.receipt()
            if hasattr(self.transport, "configure_wait"):
                self.transport.configure_wait(self.cancel, progress)
            # Freeze the operator's semantic scope before the first target write.
            # Raw source/password are intentionally absent from local receipts.
            if r["scope"] is None:
                require(selection is not None and isinstance(devices, list) and len(devices) <= 32, "SOURCE_REENTRY_REQUIRED")
                r["scope"] = {"selection_digest": digest(selection), "devices": devices, "recurring": selection["recurring"]}
                self.store.write(r)
            else:
                require(selection is None or digest(selection) == r["scope"]["selection_digest"], "CONFIRMED_SOURCE_SCOPE_CHANGED")
                require(devices is None or devices == r["scope"]["devices"], "CONFIRMED_DEVICE_SCOPE_CHANGED")
            devices = r["scope"]["devices"]
            for stage in STAGES[len(r["completed"]):]:
                if self.cancel.is_set():
                    r["cancelled"] = True
                    self.store.write(r)
                    raise InstallError("CANCELLED_AT_SAFE_BOUNDARY")
                progress(stage)
                current = self.guard(r)
                if self.cancel.is_set():
                    r['cancelled'] = True
                    self.store.write(r)
                    raise InstallError('CANCELLED_AT_SAFE_BOUNDARY')
                if r["pending"]:
                    # Receipt/status calls never rerun a mutation. A missing receipt
                    # after an uncertain submit requires review, even if no-op seems likely.
                    if hasattr(self.transport, 'resume'):
                        result = self.transport.resume(r['pending']['id'], selection=selection, panel_password=panel_password)
                    else:
                        result = self.transport.operation(r["pending"]["id"])
                    require(result is not None, "OPERATION_OUTCOME_UNKNOWN")
                else:
                    args = {"binding": r["binding"]}
                    if stage == 'format' and r['storage_plan'] is not None:
                        args['storage_plan'] = r['storage_plan']
                    if stage == "components":
                        args["required"] = list(COMPONENTS)
                    elif stage == "reboot":
                        args["previous_boot"] = current["boot"]
                    elif stage == "runtime":
                        require(selection is not None, "SOURCE_REENTRY_REQUIRED")
                        args["selection"] = selection
                    elif stage == "native":
                        require(isinstance(devices, list) and len(devices) <= 32, "DEVICE_SCOPE_REQUIRED")
                        args["devices"] = devices
                    elif stage == "panel":
                        require(isinstance(panel_password, str) and 12 <= len(panel_password) <= 256, "PANEL_PASSWORD_REQUIRED")
                        args["password"] = panel_password
                    request = {"stage": stage, "args": args}
                    r["pending"] = {"stage": stage, "id": secrets.token_hex(16), "request_digest": digest(request)}
                    r["cancelled"] = False
                    self.store.write(r)
                    result = self.transport.submit(r["pending"]["id"], request)
                require(isinstance(result, dict) and set(result) == {"id", "stage", "request_digest", "state", "result"}
                        and result["id"] == r["pending"]["id"] and result["stage"] == stage
                        and result["request_digest"] == r["pending"]["request_digest"], "OPERATION_RECEIPT_MISMATCH")
                if result["state"] == "running":
                    raise InstallError("OPERATION_STILL_RUNNING")
                require(result["state"] == "done", "TARGET_OPERATION_REVIEW_REQUIRED")
                self.transport.verify(stage, result["result"], r["binding"])
                if stage == "checkpoint":
                    checkpoint = self.transport.checkpoint(result["id"])
                    self.store.write(checkpoint, "checkpoint.json")
                if stage == "panel":
                    r["handoff"] = result["result"]
                r["completed"].append(stage)
                r["pending"] = None
                self.store.write(r)
            progress("complete")
            return self.finalize(r)

    def finalize(self, receipt=None):
        r = receipt or self.receipt()
        require(r["completed"] == list(STAGES), "INSTALLATION_NOT_COMPLETE")
        if hasattr(self.transport, "finish"):
            self.transport.finish(r["handoff"])
        return self.safe_report(r)

    def safe_report(self, receipt=None):
        r = receipt or self.receipt()
        return {"schema": "routerkit.desktop-report.v1", "completed": r["completed"],
                "result": "SYNTHETIC_COMPLETE" if self.transport.evidence == "synthetic" and r["completed"] == list(STAGES)
                          else "HARDWARE_ACCEPTANCE_REQUIRED", "hardware_accepted": False,
                "pending": r["pending"]["stage"] if r["pending"] else None,
                "default_changed": False}
