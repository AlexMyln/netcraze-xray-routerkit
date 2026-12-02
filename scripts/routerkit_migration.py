"""Read-only export of an installed RouterKit JSON profile set for one-step import.

This is not an updater: it never changes runtime, binary, native policies, direct
rules or schedules. Existing installer remains the owner of apply/rollback.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from routerkit_private_io import PrivateFileError, read_owner_only_text_file
from routerkit_profile_source import (
    PROFILES_SCHEMA, ProfileSourceError, load_json_payload, parse_compatible_nodes,
    write_private_json,
)
from routerkit_runtime_config import RuntimeConfigError, profiles_from_document


def export_installed(inbounds, outbounds):
    profiles = profiles_from_document(inbounds)
    if (set(inbounds) != {"inbounds"} or not isinstance(outbounds, dict)
            or set(outbounds) != {"outbounds"}):
        raise ProfileSourceError("Migration requires the two RouterKit-owned JSON fragments.")
    expected_settings = {"auth": "noauth", "udp": True}
    expected_sniffing = {"enabled": True, "destOverride": ["http", "tls", "quic"]}
    for inbound in inbounds["inbounds"]:
        if (set(inbound) - {"tag", "listen", "port", "protocol", "settings", "sniffing"}
                or inbound.get("settings", expected_settings) != expected_settings
                or inbound.get("sniffing", expected_sniffing) != expected_sniffing):
            raise ProfileSourceError("Custom inbound settings require explicit migration review.")
    nodes = parse_compatible_nodes(json.dumps(outbounds))
    if (len(outbounds["outbounds"]) != len(profiles) + 2
            or {"tag": "direct", "protocol": "freedom"} not in outbounds["outbounds"]
            or {"tag": "block", "protocol": "blackhole"} not in outbounds["outbounds"]):
        raise ProfileSourceError("Migration requires the exact RouterKit builtin outbounds.")
    expected = {"vless-" + p["name"] for p in profiles}
    if {node.name for node in nodes} != expected:
        raise ProfileSourceError("Installed outbounds do not match the exact RouterKit profile set.")
    by_tag = {node.name: node for node in nodes}
    return {"schema": PROFILES_SCHEMA, "profiles": [
        dict(p, outbound=by_tag["vless-" + p["name"]].outbound) for p in profiles]}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Export installed RouterKit JSON; no active writes")
    parser.add_argument("--config-dir", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    try:
        directory = Path(args.config_dir)
        if directory.is_symlink() or not directory.is_dir():
            raise ProfileSourceError("Installed config directory is unsafe.")
        values = [load_json_payload(read_owner_only_text_file(
            directory / name, maximum_bytes=1024 * 1024, description="Installed JSON"))
            for name in ("03_inbounds.json", "04_outbounds.json")]
        write_private_json(Path(args.output), export_installed(*values))
        print("Exported private JSON profiles; local slots and ports preserved. Active state unchanged.")
        return 0
    except (ProfileSourceError, RuntimeConfigError, PrivateFileError, OSError, ValueError, TypeError, KeyError):
        print("Migration export rejected; inspect protected installed JSON locally.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
