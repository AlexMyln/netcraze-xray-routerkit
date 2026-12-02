"""Strict, secret-safe RouterKit SOCKS profile discovery shared by runtime users."""
from __future__ import annotations

import json
import re
from pathlib import Path

from routerkit_private_io import PrivateFileError, read_owner_only_text_file

PORTS = (1082, 1083, 1084)


class RuntimeConfigError(Exception):
    pass


def profiles_from_document(value):
    inbounds = value.get("inbounds") if isinstance(value, dict) else None
    if not isinstance(inbounds, list) or not 1 <= len(inbounds) <= 3:
        raise RuntimeConfigError("Expected one to three RouterKit SOCKS profiles.")
    profiles = []
    for inbound in inbounds:
        if not isinstance(inbound, dict):
            raise RuntimeConfigError("Unsupported RouterKit profile.")
        tag, port = inbound.get("tag"), inbound.get("port")
        if (inbound.get("listen") != "127.0.0.1" or inbound.get("protocol") != "socks"
                or not isinstance(tag, str) or not re.fullmatch(r"socks-[a-z0-9][a-z0-9_-]{0,63}", tag)
                or type(port) is not int or port not in PORTS):
            raise RuntimeConfigError("Unsupported or non-loopback RouterKit profile.")
        profiles.append({"name": tag[6:], "port": port})
    if len({p["name"] for p in profiles}) != len(profiles) or len({p["port"] for p in profiles}) != len(profiles):
        raise RuntimeConfigError("Duplicate RouterKit SOCKS profile.")
    return profiles


def configured_ports(confdir: Path):
    try:
        value = json.loads(read_owner_only_text_file(
            Path(confdir) / "03_inbounds.json", maximum_bytes=2 * 1024 * 1024,
            description="RouterKit inbound configuration"))
        return tuple(p["port"] for p in profiles_from_document(value))
    except (PrivateFileError, OSError, ValueError):
        raise RuntimeConfigError("RouterKit inbound configuration could not be read safely.") from None
