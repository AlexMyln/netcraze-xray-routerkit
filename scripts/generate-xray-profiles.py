#!/usr/bin/env python3
"""
Generate Xray config files for multiple local SOCKS profiles.

Input: JSON file with profile definitions.
Output:
  03_inbounds.json
  04_outbounds.json
  05_routing.json

No external Python dependencies.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from routerkit_xray import build_vless_outbound  # noqa: E402

from routerkit_profile_source import (  # noqa: E402
    NodeRecord,
    ProfileSourceError,
    PROFILES_SCHEMA,
    load_json_payload,
    parse_compatible_nodes,
    validate_outbound,
    validate_env_name,
)
from routerkit_profile_network import (  # noqa: E402
    ProfileNetworkError,
    normalize_https_source_value,
    resolve_https_source,
)
from routerkit_private_io import (  # noqa: E402
    PrivateFileError,
    ensure_private_directory,
    remove_private_file_if_valid,
    write_private_bytes_atomic,
    read_owner_only_text_file,
)


LOCAL_ENDPOINT_MANIFEST = "routerkit-local-endpoints.json"
LOCAL_ENDPOINT_SCHEMA = "routerkit.local-endpoints.v1"
SUPPORTED_LOCAL_PORTS = (1082, 1083, 1084)
MAX_LOCAL_ENDPOINT_MANIFEST_BYTES = 32 * 1024
SAFE_MANIFEST_LABELS = {
    1: "primary",
    2: "fallback-1",
    3: "fallback-2",
}


def eprint(*args: Any) -> None:
    print(*args, file=sys.stderr)


def load_json(path: Path) -> Any:
    return load_json_payload(read_owner_only_text_file(
        path, maximum_bytes=1024 * 1024, description="Profiles input"))


def fetch_url(url: str, user_agent: str = "netcraze-xray-routerkit/0.1") -> str:
    del user_agent  # Retained for compatibility with callers of this helper.
    try:
        return resolve_https_source(normalize_https_source_value(url)).payload
    except ProfileNetworkError:
        raise SystemExit("HTTPS subscription could not be resolved securely.") from None


def select_node(nodes: List[NodeRecord], selector: Dict[str, Any]) -> NodeRecord:
    if (not isinstance(selector, dict) or set(selector) != {"tag"}
            or not isinstance(selector["tag"], str)):
        raise SystemExit("JSON source selection requires an exact identity tag; indexes/fuzzy selectors are unsupported")
    matches = [node for node in nodes if node.name == selector["tag"]]
    if len(matches) != 1:
        raise SystemExit("Selected JSON node is missing or ambiguous")
    return matches[0]


def build_inbounds(profiles: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {
        "inbounds": [
            {
                "tag": f"socks-{p['name']}",
                "listen": "127.0.0.1",
                "port": int(p["port"]),
                "protocol": "socks",
                "settings": {
                    "auth": "noauth",
                    "udp": True
                },
                "sniffing": {
                    "enabled": True,
                    "destOverride": ["http", "tls", "quic"]
                }
            }
            for p in profiles
        ]
    }


def build_outbounds(profiles: List[Dict[str, Any]], nodes: Dict[str, NodeRecord]) -> Dict[str, Any]:
    outbounds = [build_vless_outbound(p, nodes[p["name"]]) for p in profiles]
    outbounds.extend([
        {"tag": "direct", "protocol": "freedom"},
        {"tag": "block", "protocol": "blackhole"},
    ])
    return {"outbounds": outbounds}


def build_routing(profiles: List[Dict[str, Any]]) -> Dict[str, Any]:
    rules = [
        {
            "type": "field",
            "inboundTag": [f"socks-{p['name']}"],
            "outboundTag": f"vless-{p['name']}",
        }
        for p in profiles
    ]
    return {
        "routing": {
            "domainStrategy": "AsIs",
            "rules": rules,
        }
    }


def get_subscription_text(profile: Dict[str, Any]) -> str:
    sources = {"subscription_url", "subscription_url_env", "subscription_file"} & set(profile)
    if len(sources) != 1 or {"vless", "outbound"} & set(profile):
        raise SystemExit("Use one protected JSON source or inline JSON outbound; legacy URI profiles are unsupported")
    if "subscription_url" in sources:
        return fetch_url(profile["subscription_url"])
    if "subscription_url_env" in sources:
        name = profile["subscription_url_env"]
        validate_env_name(name)
        url = os.environ.pop(name, None)
        if not url:
            raise SystemExit("Dedicated source environment variable is not set")
        return fetch_url(url)
    return read_owner_only_text_file(Path(profile["subscription_file"]),
                                    maximum_bytes=1024 * 1024, description="JSON source")


def validate_profile_names(profiles: List[Dict[str, Any]]) -> None:
    seen = set()
    for p in profiles:
        name = p.get("name")
        if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", name):
            raise SystemExit("Invalid RouterKit profile name")
        if name in seen:
            raise SystemExit("Duplicate RouterKit profile name")
        seen.add(name)


def build_local_endpoint_manifest(profiles: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not 1 <= len(profiles) <= 3:
        raise SystemExit("One to three local profiles are required")
    seen_ports = set()
    endpoints = []
    for slot, profile in enumerate(profiles, start=1):
        port = profile.get("port")
        if not isinstance(port, int) or isinstance(port, bool) or port not in SUPPORTED_LOCAL_PORTS:
            raise SystemExit("Profile local SOCKS port is outside the supported scope")
        if port in seen_ports:
            raise SystemExit("Duplicate profile local SOCKS port")
        seen_ports.add(port)
        endpoints.append(
            {
                "slot": slot,
                "label": SAFE_MANIFEST_LABELS[slot],
                "listen": "127.0.0.1",
                "port": port,
                "enabled": True,
                "protocol": "socks5",
            }
        )
    return {"schema": LOCAL_ENDPOINT_SCHEMA, "profiles": endpoints}


def validate_local_endpoint_manifest_text(text: str) -> None:
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        raise PrivateFileError("Local endpoint manifest is not recognized.") from None
    if not isinstance(value, dict) or set(value) != {"schema", "profiles"}:
        raise PrivateFileError("Local endpoint manifest is not recognized.")
    if value.get("schema") != LOCAL_ENDPOINT_SCHEMA:
        raise PrivateFileError("Local endpoint manifest is not recognized.")
    profiles = value.get("profiles")
    if not isinstance(profiles, list) or not 1 <= len(profiles) <= 3:
        raise PrivateFileError("Local endpoint manifest is not recognized.")
    seen_ports = set()
    for expected_slot, profile in enumerate(profiles, start=1):
        if not isinstance(profile, dict) or set(profile) != {
            "slot",
            "label",
            "listen",
            "port",
            "enabled",
            "protocol",
        }:
            raise PrivateFileError("Local endpoint manifest is not recognized.")
        port = profile.get("port")
        if (
            profile.get("slot") != expected_slot
            or profile.get("label") != SAFE_MANIFEST_LABELS[expected_slot]
            or profile.get("listen") not in ("127.0.0.1", "::1")
            or not isinstance(port, int)
            or isinstance(port, bool)
            or port not in SUPPORTED_LOCAL_PORTS
            or port in seen_ports
            or not isinstance(profile.get("enabled"), bool)
            or profile.get("protocol") != "socks5"
        ):
            raise PrivateFileError("Local endpoint manifest is not recognized.")
        seen_ports.add(port)


def write_private_json_atomic(path: Path, value: Dict[str, Any]) -> None:
    encoded = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    try:
        validate_local_endpoint_manifest_text(encoded.decode("utf-8"))
        write_private_bytes_atomic(
            Path(path),
            encoded,
            maximum_bytes=MAX_LOCAL_ENDPOINT_MANIFEST_BYTES,
            description="Local endpoint manifest",
            validate_existing_text=validate_local_endpoint_manifest_text,
        )
    except PrivateFileError as exc:
        raise SystemExit(str(exc)) from None


def retire_stale_local_endpoint_manifest(path: Path) -> None:
    try:
        remove_private_file_if_valid(
            Path(path),
            maximum_bytes=MAX_LOCAL_ENDPOINT_MANIFEST_BYTES,
            description="Local endpoint manifest",
            validate_text=validate_local_endpoint_manifest_text,
        )
    except PrivateFileError as exc:
        raise SystemExit(str(exc)) from None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--profiles", required=True, help="Path to profiles JSON")
    parser.add_argument("--out", required=True, help="Output directory")
    args = parser.parse_args()

    cfg = load_json(Path(args.profiles))
    if not isinstance(cfg, dict) or set(cfg) != {"schema", "profiles"} or cfg["schema"] != PROFILES_SCHEMA:
        raise SystemExit("Expected routerkit.profiles.v2 JSON; re-import installed JSON or a JSON subscription")
    profiles = cfg["profiles"]
    if not isinstance(profiles, list) or any(not isinstance(p, dict) for p in profiles):
        raise SystemExit("Invalid profiles array")
    validate_profile_names(profiles)

    out_dir = Path(args.out)
    try:
        ensure_private_directory(out_dir, description="Generated output directory")
    except PrivateFileError as exc:
        raise SystemExit(str(exc)) from None
    manifest_path = out_dir / LOCAL_ENDPOINT_MANIFEST
    retire_stale_local_endpoint_manifest(manifest_path)

    nodes: Dict[str, NodeRecord] = {}
    source_cache = {}

    # Validate every selected JSON node and local slot before writing fragments.
    manifest = build_local_endpoint_manifest(profiles)
    for profile in profiles:
        if set(profile) - {"name", "port", "outbound", "subscription_url",
                           "subscription_url_env", "subscription_file", "select"}:
            raise SystemExit("Unsupported profile fields; legacy profiles must be re-imported as JSON")
        if "outbound" in profile:
            if set(profile) != {"name", "port", "outbound"}:
                raise SystemExit("Inline outbound conflicts with source/selection options")
            node = validate_outbound(profile["outbound"])
        else:
            sources = {"subscription_url", "subscription_url_env", "subscription_file"} & set(profile)
            if len(sources) != 1:
                raise SystemExit("Use exactly one protected JSON source")
            kind = next(iter(sources))
            if not isinstance(profile[kind], str):
                raise SystemExit("Invalid protected source reference")
            key = (kind, profile[kind])
            if key not in source_cache:
                source_cache[key] = parse_compatible_nodes(get_subscription_text(profile))
            node = select_node(source_cache[key], profile.get("select"))
        nodes[profile["name"]] = node
        eprint("Selected protected JSON profile")

    if len({node.canonical_identity for node in nodes.values()}) != len(profiles):
        raise SystemExit("Selected JSON nodes must be distinct across local slots")

    files = {
        "03_inbounds.json": build_inbounds(profiles),
        "04_outbounds.json": build_outbounds(profiles, nodes),
        "05_routing.json": build_routing(profiles),
    }

    for filename, data in files.items():
        write_private_bytes_atomic(out_dir / filename,
            (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
            maximum_bytes=1024 * 1024, description="Generated JSON fragment",
            validate_existing_text=lambda text: load_json_payload(text))

    write_private_json_atomic(
        manifest_path,
        manifest,
    )

    eprint("Wrote private Xray configs and loopback endpoint manifest")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ProfileSourceError, PrivateFileError, OSError, ValueError, TypeError, KeyError):
        raise SystemExit("JSON generation failed; inspect protected source and profile selection locally") from None
