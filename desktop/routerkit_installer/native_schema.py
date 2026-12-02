"""Bounded facts from the vendor 5.1 CLI and NC-3812 static web client.

These parsers confer no hardware acceptance. No native command string is accepted.
See docs/architecture/native-seed.md for source hashes and the exact limits.
"""
import re

from .errors import require

REQUIRED = ("opkg", "ext", "ext-utils", "proxy")
FIRMWARE = ("model", "title", "release", "firmware_release", "sandbox", "arch")
OPERATIONS = ("snapshot", "checkpoint", "components", "components-commit", "storage-unmount", "initialize-ext4", "seed-upload",
              "opkg-activate", "seed-enroll", "runtime-initrc", "runtime-reboot")


def unconfigured_opkg(value):
    """The same exact empty forms must hold before erase and activation."""
    return value == {} or (isinstance(value, dict) and set(value) == {"disk"}
        and isinstance(value["disk"], dict) and set(value["disk"]) == {"disk", "no"}
        and value["disk"]["disk"] == "" and value["disk"]["no"] is True)


def text(value, code="NATIVE_SCHEMA_UNPROVEN"):
    require(isinstance(value, str) and 0 < len(value) <= 128
            and all(32 <= ord(c) < 127 for c in value), code)
    return value


def target(version, identification):
    from routerkit_seed import sha, encode
    require(isinstance(version, dict) and isinstance(identification, dict)
            and isinstance(version.get("ndm"), dict), "NATIVE_ROUTER_IDENTITY_REQUIRED")
    require(identification.get("hwid") == version.get("hw_id"), "NATIVE_ROUTER_IDENTITY_REQUIRED")
    fields = {k: text(identification.get(k), "NATIVE_ROUTER_IDENTITY_REQUIRED")
              for k in ("serial", "servicetag", "mac", "hwid", "cid")}
    require(fields["serial"] not in ("0", "0000", "unknown"), "NATIVE_ROUTER_IDENTITY_REQUIRED")
    return {"model": text(version.get("hw_id")), "title": text(version.get("title")),
            "release": text(version["ndm"].get("exact")), "firmware_release": text(version.get("release")),
            "sandbox": text(version.get("sandbox")), "arch": text(version.get("arch")),
            "serial": fields["serial"], "identity_sha256": sha(encode(fields))}


def contract(value, exact):
    require(isinstance(value, dict) and set(value) == {"schema", "firmware", "roles"}
            and value["schema"] == "routerkit.native-contract.v1"
            and value["firmware"] == {k: exact[k] for k in FIRMWARE}, "NATIVE_CONTRACT_REQUIRED")
    roles = value["roles"]
    require(isinstance(roles, dict) and set(roles) == {"wan", "lan", "wifi"}, "NATIVE_NETWORK_CONTRACT_REQUIRED")
    names = []
    for role, rows in roles.items():
        require(isinstance(rows, list) and 1 <= len(rows) <= 8, "NATIVE_NETWORK_CONTRACT_REQUIRED")
        for row in rows:
            require(isinstance(row, dict) and set(row) == {"id", "type"}
                    and re.fullmatch(r"[A-Za-z][A-Za-z0-9/._:-]{0,63}", row["id"])
                    and isinstance(row["type"], str) and 0 < len(row["type"]) <= 64, "NATIVE_NETWORK_CONTRACT_REQUIRED")
            names.append(row["id"])
    require(len(names) == len(set(names)), "NATIVE_NETWORK_CONTRACT_REQUIRED")
    return roles


def network(mode, internet, interfaces, roles):
    require(isinstance(mode, dict) and mode.get("active") == mode.get("selected") == "router", "ROUTER_MODE_REQUIRED")
    require(isinstance(internet, dict) and all(internet.get(k) is True for k in
            ("enabled", "internet", "reliable", "gateway-accessible", "dns-accessible")), "ORDINARY_NETWORK_UNHEALTHY")
    require(isinstance(interfaces, dict) and len(interfaces) <= 256, "NATIVE_NETWORK_CONTRACT_REQUIRED")
    for role, rows in roles.items():
        for expected in rows:
            row = interfaces.get(expected["id"], {})
            require(row.get("id") == row.get("interface-name") == expected["id"]
                    and row.get("type") == expected["type"] and row.get("state") == row.get("link") == "up",
                    "ORDINARY_NETWORK_UNHEALTHY")
            layers = row.get("summary", {}).get("layer", {})
            required = ("conf", "link", "ctrl", "ipv4") if role == "wan" else ("conf", "link")
            require(all(layers.get(k) == "running" for k in required), "ORDINARY_NETWORK_UNHEALTHY")
    return {k: True for k in ("wan", "route", "dns", "lan", "wifi", "management")}


def uptime(value):
    if type(value) is int:
        require(0 <= value < 2**40, "REBOOT_IDENTITY_UNPROVEN")
        return value
    m = re.fullmatch(r"(?:(\d{1,7}) days?, )?(\d{2}):(\d{2}):(\d{2})", value if isinstance(value, str) else "")
    require(m is not None and int(m[2]) < 24 and int(m[3]) < 60 and int(m[4]) < 60, "REBOOT_IDENTITY_UNPROVEN")
    return int(m[1] or 0) * 86400 + int(m[2]) * 3600 + int(m[3]) * 60 + int(m[4])


def media(value):
    require(isinstance(value, dict) and 0 < len(value) <= 16, "NATIVE_MEDIA_SCHEMA_REQUIRED")
    result = []
    for key, v in value.items():
        require(isinstance(v, dict) and re.fullmatch(r"[A-Za-z][A-Za-z0-9]{0,31}", key), "NATIVE_MEDIA_SCHEMA_REQUIRED")
        require(type(v.get("removable")) is bool and type(v.get("ejectable")) is bool
                and v.get("bus") in ("usb", "mtd", "pcie"), "NATIVE_MEDIA_SCHEMA_REQUIRED")
        parts = v.get("partition", {})
        require(isinstance(parts, dict) and len(parts) <= 16, "NATIVE_MEDIA_SCHEMA_REQUIRED")
        partitions = []
        for part_id, p in parts.items():
            require(isinstance(p, dict) and re.fullmatch(r"Partition[0-9]{1,3}", part_id)
                    and p.get("id") == part_id and isinstance(p.get("used-by", []), list)
                    and len(p.get("used-by", [])) <= 32, "NATIVE_MEDIA_SCHEMA_REQUIRED")
            partitions.append({"id": part_id, "uuid": text(p.get("uuid")),
                "fstype": text(p.get("fstype")), "state": text(p.get("state")),
                "used_by": [text(x) for x in p.get("used-by", [])]})
        size = v.get("size")
        require(type(size) is int and 0 < size <= 16 * 1024**4, "NATIVE_MEDIA_SCHEMA_REQUIRED")
        usb = v.get("usb", {})
        require(isinstance(usb, dict), "NATIVE_MEDIA_SCHEMA_REQUIRED")
        port = usb.get("port")
        if v["bus"] == "usb":
            require(type(port) is int and 1 <= port <= 16, "NATIVE_USB_IDENTITY_REQUIRED")
        supported = v.get("initialize-supported", [])
        require(isinstance(supported, list) and len(supported) <= 8
                and all(isinstance(x, str) for x in supported), "NATIVE_MEDIA_SCHEMA_REQUIRED")
        result.append({"id": key, "serial": text(v.get("serial")), "bus": v["bus"],
            "bytes": size, "port": port, "removable": v["removable"], "ejectable": v["ejectable"],
            "state": text(v.get("state")), "initialize_supported": supported, "partitions": partitions})
    return result


def external(inventory, identifier, owned_volume=None):
    found = [x for x in inventory if x["id"] == identifier]
    require(len(found) == 1, "SELECTED_USB_MISSING")
    d = found[0]
    require(d["bus"] == "usb" and d["removable"] and d["ejectable"]
            and d["state"] == "ACTIVE" and d["serial"] not in ("0", "0000", "unknown")
            and d["bytes"] >= 1024**3 and "ext4" in d["initialize_supported"], "EXTERNAL_USB_REQUIRED")
    require(sum(x["serial"] == d["serial"] and x["port"] == d["port"] for x in inventory) == 1, "USB_IDENTITY_AMBIGUOUS")
    require(not any("opkg" in p["used_by"] and (owned_volume is None or p["uuid"] != owned_volume)
                    for x in inventory for p in x["partitions"]), "EXISTING_INSTALLATION_HANDOFF")
    return d


def identity(disk):
    return {k: disk[k] for k in ("id", "serial", "port", "bytes", "bus", "removable", "ejectable")}


def storage_plan(inventory, identifier, *, pending=False):
    """Only unused, stable external partitions; a plan is not write authority."""
    disk = external(inventory, identifier)
    parts = disk['partitions']
    require(all(not p['used_by'] and p['state'] in (('MOUNTED', 'UNMOUNTED', 'UNMOUNTING') if pending else ('MOUNTED', 'UNMOUNTED'))
                and p['fstype'] in ('ntfs', 'fat', 'vfat', 'exfat', 'ext4', 'swap')
                and re.fullmatch(r'[A-Za-z0-9-]{1,64}', p['uuid'])
                and (p['fstype'] != 'swap' or p['state'] == 'UNMOUNTED') for p in parts), 'MOUNTED_STORAGE_HANDOFF')
    # system.mount addresses a UUID globally. Never touch an ambiguous volume.
    uuids = [p['uuid'] for p in parts]
    require(len(set(uuids)) == len(uuids) and all(sum(p['uuid'] == uuid for d in inventory
            for p in d['partitions']) == 1 for uuid in uuids), 'USB_IDENTITY_AMBIGUOUS')
    return {'schema': 'routerkit.usb-plan.v1', 'disk': identity(disk),
            'partitions': sorted(parts, key=lambda p: p['id']), 'preset': 'ext4',
            'erase_all_data': True}


def unmounted_plan(plan):
    return {**plan, 'partitions': [{**p, 'state': 'UNMOUNTED'} for p in plan['partitions']]}


def initialized(disk, previous, owned_volume=None):
    require(identity(disk) == identity(previous), "TARGET_OR_USB_CHANGED")
    parts = disk["partitions"]
    require(len(parts) == 2 and {p["fstype"] for p in parts} == {"swap", "ext4"}
            and all(not p["used_by"] or p["uuid"] == owned_volume and p["used_by"] == ["opkg"]
                    for p in parts), "NATIVE_FORMAT_READBACK_REQUIRED")
    ext = next(p for p in parts if p["fstype"] == "ext4")
    require(ext["state"] == "MOUNTED" and ext["uuid"] not in {p["uuid"] for p in previous["partitions"]}
            and re.fullmatch(r"[a-fA-F0-9-]{8,64}", ext["uuid"]), "NATIVE_FORMAT_READBACK_REQUIRED")
    return ext["uuid"]


def component_plan(value, current_build, current_channel):
    require(isinstance(value, dict) and isinstance(value.get("firmware"), dict)
            and isinstance(value.get("local"), dict) and isinstance(value.get("component"), dict), "NATIVE_COMPONENT_CONTRACT_REQUIRED")
    # The catalog is also an OS update selector. Never commit a newer firmware.
    require(value["firmware"].get("version") == current_build
            and value["firmware"].get("sandbox") == current_channel
            and value["local"].get("sandbox") == current_channel, "COMPONENT_FIRMWARE_CHANGE_FORBIDDEN")
    entries = value["component"]
    require(len(entries) <= 512 and all(isinstance(v, dict) for v in entries.values()), "NATIVE_COMPONENT_CONTRACT_REQUIRED")
    require(all(name in entries for name in REQUIRED), "REQUIRED_COMPONENT_UNAVAILABLE")
    require(all(isinstance(v.get("installed", ""), str) and type(v.get("queued")) is bool for v in entries.values())
            and all(v["queued"] == bool(v.get("installed", "")) for v in entries.values()), "COMPONENT_QUEUE_REVIEW_REQUIRED")
    require(all(not v.get("installed") or v["installed"] == current_build for v in entries.values()), "COMPONENT_VERSION_REVIEW_REQUIRED")
    selected = {name for name, v in entries.items() if v.get("installed")} | set(REQUIRED)
    pending = list(selected)
    while pending:
        name = pending.pop()
        require(name in entries, "REQUIRED_COMPONENT_UNAVAILABLE")
        for dep in filter(None, entries[name].get("depend", "").split(",")):
            require(re.fullmatch(r"[a-z0-9-]{1,64}", dep) and dep in entries, "COMPONENT_DEPENDENCY_UNPROVEN")
            if dep not in selected:
                selected.add(dep)
                pending.append(dep)
    for name in selected:
        conflicts = entries[name].get("conflict", "").split(",")
        require(not selected.intersection(conflicts), "COMPONENT_CONFLICT_HANDOFF")
    return {"missing": [name for name in REQUIRED if not entries[name].get("installed")]
                       + sorted(selected - set(REQUIRED) - {n for n, v in entries.items() if v.get("installed")}),
            "preserve": sorted(name for name, v in entries.items() if v.get("installed"))}
