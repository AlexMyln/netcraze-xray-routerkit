#!/usr/bin/env python3
"""Bounded JSON-only Xray import. No network or URI compatibility path.

Keep supported outbound JSON intact; reject dependencies this importer cannot
carry into RouterKit's loopback/slot/routing ownership boundary.
"""
from __future__ import annotations

import copy
import json
import math
import os
import re
import stat
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

MAX_PAYLOAD_BYTES = 1024 * 1024
MAX_JSON_DEPTH = 32
MAX_NODES = 4096
PROFILES_SCHEMA = "routerkit.profiles.v2"


class ProfileSourceError(Exception):
    """Only fixed, source-independent messages may escape the import boundary."""


class PayloadValidationError(ProfileSourceError):
    pass


class NodeValidationError(ProfileSourceError):
    pass


class SelectionError(ProfileSourceError):
    pass


class OutputExistsError(ProfileSourceError):
    pass


def validate_env_name(name: str) -> None:
    if not isinstance(name, str) or not re.fullmatch(r"ROUTERKIT_[A-Za-z0-9_]+", name):
        raise PayloadValidationError("Use a dedicated ROUTERKIT_* environment variable.")


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise PayloadValidationError("Duplicate JSON object keys are not supported.")
        result[key] = value
    return result


def _invalid_constant(value):
    raise PayloadValidationError("Non-finite JSON numbers are not supported.")


def _depth(value, depth=0):
    if depth > MAX_JSON_DEPTH:
        raise PayloadValidationError("Payload JSON nesting is too deep.")
    if isinstance(value, dict):
        for key, item in value.items():
            _depth(key, depth + 1)
            _depth(item, depth + 1)
    elif isinstance(value, list):
        for item in value:
            _depth(item, depth + 1)
    elif isinstance(value, str):
        value.encode("utf-8")  # reject escaped unpaired surrogates too
    elif isinstance(value, float) and not math.isfinite(value):
        raise PayloadValidationError("Non-finite JSON numbers are not supported.")


def load_json_payload(payload):
    if not isinstance(payload, str):
        raise PayloadValidationError("Payload must be UTF-8 JSON text.")
    try:
        if len(payload.encode("utf-8")) > MAX_PAYLOAD_BYTES:
            raise PayloadValidationError("Payload is too large.")
        value = json.loads(payload, object_pairs_hook=_pairs, parse_constant=_invalid_constant)
        _depth(value)
        return value
    except (ValueError, UnicodeError, RecursionError):
        raise PayloadValidationError("Expected Xray JSON; URI, text and Base64 inputs are not supported.") from None


def _object(value, message):
    if not isinstance(value, dict):
        raise NodeValidationError(message)
    return value


def _text(value, maximum=1024):
    return (isinstance(value, str) and 0 < len(value) <= maximum
            and not any(ord(c) < 32 or 127 <= ord(c) < 160 for c in value))


def _endpoint(value):
    if (not _text(value, 255) or any(c.isspace() for c in value)
            or any(c in value for c in "/?#@")):
        raise NodeValidationError("VLESS endpoint is invalid.")


USER_KEYS = {"id", "encryption", "flow", "level", "email", "seed", "testpre", "testseed"}
STREAM_KEYS = {"network", "security", "tcpSettings", "rawSettings", "xhttpSettings",
               "tlsSettings", "realitySettings", "sockopt"}
# These fields introduce other outbounds, inbound/reverse routing, filesystem
# reads/writes, or native routing outside RouterKit's ownership. Check recursively
# including XHTTP extra/downloadSettings and nested socket options.
DEPENDENCIES = {"dialerProxy", "proxySettings", "reverse", "detour", "interface",
                "mark", "tproxy", "certificateFile", "keyFile", "keyLog",
                "masterKeyLog", "echConfigListFile", "echServerKeysFile"}
_DEPENDENCY_FOLDS = {key.casefold() for key in DEPENDENCIES}
# Xray's JSON decoder matches structural fields without regard to case. Fields
# interpreted by this importer must retain their canonical spelling so another
# spelling cannot bypass dispatch/validation or override a checked credential.
_IMPORT_FIELD_SPELLINGS = {key.casefold(): key for key in USER_KEYS | STREAM_KEYS | {
    "tag", "protocol", "settings", "mux", "vnext", "address", "port", "users",
    "extra", "downloadSettings", "headers", "publicKey", "password", "shortId", "serverName",
}}


def _dependencies(value):
    if isinstance(value, dict):
        seen = set()
        for key, item in value.items():
            if not isinstance(key, str):
                raise NodeValidationError("Structural JSON keys must be strings.")
            folded = key.casefold()
            if folded in seen:
                raise NodeValidationError("Case-equivalent structural JSON keys are ambiguous.")
            seen.add(folded)
            if folded in _DEPENDENCY_FOLDS:
                raise NodeValidationError("Outbound has an unsupported proxy, routing or file dependency.")
            if key != _IMPORT_FIELD_SPELLINGS.get(folded, key):
                raise NodeValidationError("Noncanonical structural JSON keys are not supported.")
            if key == "headers":
                if not isinstance(item, dict) or any(not isinstance(k, str) or not isinstance(v, str)
                                                     for k, v in item.items()):
                    raise NodeValidationError("HTTP headers must be a string map.")
                continue  # header names are data, not native socket/proxy fields
            _dependencies(item)
    elif isinstance(value, list):
        for item in value:
            _dependencies(item)


def flat_settings(outbound):
    """Canonical comparison only. Generation always preserves the original JSON."""
    settings = copy.deepcopy(outbound["settings"])
    if "vnext" in settings:
        server = settings["vnext"][0]
        return dict(server["users"][0], address=server["address"], port=server["port"])
    return settings


def _comparison_reality_aliases(stream):
    """Normalize Reality credentials on the comparison copy, never headers."""
    reality = stream.get("realitySettings", {})
    if "password" in reality:
        reality["publicKey"] = reality.pop("password")
    xhttp = stream.get("xhttpSettings", {})
    for layer in (xhttp, xhttp.get("extra", {})):
        if "downloadSettings" in layer:
            _comparison_reality_aliases(layer["downloadSettings"])


def _comparison_value(outbound, *, ignore_port=False):
    result = copy.deepcopy(outbound)
    result.pop("tag", None)
    result["settings"] = flat_settings(result)
    settings = result["settings"]
    settings["id"] = str(uuid.UUID(settings["id"]))
    settings["address"] = settings["address"].lower()
    if ignore_port:
        settings.pop("port", None)
    stream = result.get("streamSettings", {})
    if stream.get("network") == "raw":
        stream["network"] = "tcp"
    if "rawSettings" in stream:
        stream["tcpSettings"] = stream.pop("rawSettings")
    _comparison_reality_aliases(stream)
    return result


def comparable_outbound(outbound, *, ignore_port=False):
    return _comparison_value(validate_outbound(outbound).outbound, ignore_port=ignore_port)


@dataclass(frozen=True, repr=False)
class NodeRecord:
    name: str = field(repr=False)
    _outbound: dict = field(repr=False)

    def __repr__(self):
        return "NodeRecord(<protected JSON>)"

    @property
    def outbound(self):
        return copy.deepcopy(self._outbound)

    @property
    def port(self):
        return flat_settings(self._outbound)["port"]

    @property
    def network(self):
        network = self._outbound.get("streamSettings", {}).get("network", "tcp")
        return "tcp" if network == "raw" else network

    @property
    def security(self):
        return self._outbound.get("streamSettings", {}).get("security", "none")

    @property
    def flow(self):
        return flat_settings(self._outbound).get("flow", "")

    @property
    def canonical_identity(self):
        return json.dumps(_comparison_value(self._outbound), sort_keys=True,
                          ensure_ascii=True, separators=(",", ":"))


def validate_stream(stream, *, download=False):
    _object(stream, "Stream settings must be an object.")
    if set(stream) - (STREAM_KEYS | ({"address", "port"} if download else set())):
        raise NodeValidationError("Unsupported stream settings or dependencies.")
    network, security = stream.get("network", "tcp"), stream.get("security", "none")
    if network not in ("tcp", "raw", "xhttp") or security not in ("none", "tls", "reality"):
        raise NodeValidationError("Supported transports are TCP/raw and XHTTP with none, TLS or Reality.")
    for key in STREAM_KEYS - {"network", "security"}:
        if key in stream:
            _object(stream[key], "Transport and security settings must be objects.")
    if ("tcpSettings" in stream and "rawSettings" in stream
            or network == "xhttp" and ({"tcpSettings", "rawSettings"} & set(stream))
            or network != "xhttp" and "xhttpSettings" in stream
            or security != "tls" and "tlsSettings" in stream
            or security != "reality" and "realitySettings" in stream):
        raise NodeValidationError("Conflicting transport or security settings.")
    if security == "reality":
        reality = stream.get("realitySettings", {})
        # New Xray calls the public credential password; retain either spelling,
        # but never permit precedence to hide two different credentials.
        key = reality.get("password", reality.get("publicKey", ""))
        if ("password" in reality and "publicKey" in reality or
                not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", key)
                or not isinstance(reality.get("shortId", ""), str)
                or not re.fullmatch(r"(?:[0-9a-fA-F]{2}){0,8}", reality.get("shortId", ""))):
            raise NodeValidationError("Reality credential is invalid or ambiguous.")
    if download:
        if "address" in stream:
            _endpoint(stream["address"])
        if "port" in stream and (type(stream["port"]) is not int or not 1 <= stream["port"] <= 65535):
            raise NodeValidationError("XHTTP download port is invalid.")
    xhttp = stream.get("xhttpSettings", {})
    layers = [xhttp]
    if "extra" in xhttp:
        layers.append(_object(xhttp["extra"], "XHTTP extra must be an object."))
    for layer in layers:
        if "downloadSettings" in layer:
            validate_stream(layer["downloadSettings"], download=True)


def validate_outbound(value, *, identity=None):
    _object(value, "VLESS outbound must be a JSON object.")
    if (set(value) - {"tag", "protocol", "settings", "streamSettings", "mux"}
            or value.get("protocol") != "vless"):
        raise NodeValidationError("Unsupported outbound fields or protocol.")
    if not _text(value.get("tag")):
        raise NodeValidationError("Each VLESS outbound needs an explicit nonempty tag.")
    settings = _object(value.get("settings"), "VLESS settings must be an object.")
    if "vnext" in settings:
        servers = settings["vnext"]
        if (set(settings) != {"vnext"} or not isinstance(servers, list) or len(servers) != 1
                or not isinstance(servers[0], dict) or set(servers[0]) != {"address", "port", "users"}
                or not isinstance(servers[0]["users"], list) or len(servers[0]["users"]) != 1):
            raise NodeValidationError("Use one VLESS vnext server/user; mixed flat settings are ambiguous.")
        server = servers[0]
        user = _object(server["users"][0], "VLESS user must be an object.")
        if set(user) - USER_KEYS:
            raise NodeValidationError("Unsupported VLESS user fields or dependencies.")
        address, port = server["address"], server["port"]
    else:
        if set(settings) - (USER_KEYS | {"address", "port"}):
            raise NodeValidationError("Unsupported flat VLESS settings or dependencies.")
        user = settings
        address, port = settings.get("address"), settings.get("port")
    _endpoint(address)
    if type(port) is not int or not 1 <= port <= 65535:
        raise NodeValidationError("VLESS server port is invalid.")
    try:
        uuid.UUID(user.get("id", ""))
    except (ValueError, AttributeError, TypeError):
        raise NodeValidationError("VLESS user identifier must be a UUID.") from None
    if not _text(user.get("encryption"), 4096) or user.get("flow", "") not in ("", "xtls-rprx-vision"):
        raise NodeValidationError("VLESS encryption or flow is invalid.")
    for key in ("level", "testpre"):
        if key in user and (type(user[key]) is not int or not 0 <= user[key] <= 0xffffffff):
            raise NodeValidationError("VLESS numeric user setting is invalid.")
    if "testseed" in user and (not isinstance(user["testseed"], list) or
            any(type(i) is not int or not 0 <= i <= 0xffffffff for i in user["testseed"])):
        raise NodeValidationError("VLESS test seed is invalid.")
    for key in ("email", "seed"):
        if key in user and not isinstance(user[key], str):
            raise NodeValidationError("VLESS user metadata is invalid.")
    validate_stream(value.get("streamSettings", {}))
    network = value.get("streamSettings", {}).get("network", "tcp")
    security = value.get("streamSettings", {}).get("security", "none")
    if user.get("flow") and (network == "xhttp" or security not in {"tls", "reality"}):
        raise NodeValidationError("Vision flow requires TCP/raw with TLS or Reality.")
    if "mux" in value:
        _object(value["mux"], "Mux settings must be an object.")
    _dependencies(value)
    name = identity if identity is not None else value["tag"]
    if not _text(name):
        raise NodeValidationError("JSON node identity is invalid.")
    return NodeRecord(name, copy.deepcopy(value))


def _config_nodes(value):
    _object(value, "Each JSON subscription entry must be a config or outbound object.")
    if "protocol" in value:
        return [validate_outbound(value)]
    if set(value) - {"outbounds", "remarks", "inbounds", "dns", "routing", "log"}:
        raise PayloadValidationError("Unsupported full-config sections; export independent VLESS outbounds.")
    # These are not silently discarded. RouterKit owns inbounds/routing and this
    # importer deliberately does not import a DNS/outbound dependency graph.
    if value.get("inbounds") not in (None, []) or value.get("routing") not in (None, {}):
        raise PayloadValidationError("Source inbounds/routing are outside the import boundary; export outbounds only.")
    if value.get("dns") not in (None, {}):
        raise PayloadValidationError("Source DNS dependencies are unsupported; export independent outbounds.")
    if "log" in value and value["log"] not in ({}, {"loglevel": "warning"}, {"loglevel": "none"}):
        raise PayloadValidationError("Source logging settings are outside the import boundary.")
    outbounds = value.get("outbounds")
    if not isinstance(outbounds, list) or not outbounds or len(outbounds) > MAX_NODES + 2:
        raise PayloadValidationError("Expected a bounded nonempty outbounds array.")
    tags = set()
    for outbound in outbounds:
        _object(outbound, "Outbound must be an object.")
        tag = outbound.get("tag")
        if not _text(tag) or tag in tags:
            raise SelectionError("Outbound tags are missing or duplicated.")
        tags.add(tag)
    nodes = []
    for outbound in outbounds:
        if outbound in ({"tag": "direct", "protocol": "freedom"},
                        {"tag": "block", "protocol": "blackhole"}):
            continue  # exact RouterKit builtins are regenerated locally
        nodes.append(validate_outbound(outbound))
    if "remarks" in value:
        if len(nodes) != 1 or not _text(value["remarks"]):
            raise SelectionError("Config remarks identity requires exactly one VLESS outbound.")
        nodes = [validate_outbound(nodes[0].outbound, identity=value["remarks"])]
    return nodes


def parse_compatible_nodes(payload: str) -> list[NodeRecord]:
    value = load_json_payload(payload)
    entries = value if isinstance(value, list) else [value]
    if not 1 <= len(entries) <= MAX_NODES:
        raise PayloadValidationError("JSON subscription has an invalid entry count.")
    nodes = []
    for entry in entries:
        nodes.extend(_config_nodes(entry))
        if len(nodes) > MAX_NODES:
            raise PayloadValidationError("JSON subscription has too many nodes.")
    if not nodes:
        raise NodeValidationError("JSON source has no independent VLESS outbounds.")
    if len({n.name for n in nodes}) != len(nodes) or len({n.canonical_identity for n in nodes}) != len(nodes):
        raise SelectionError("JSON node identity is duplicated or ambiguous.")
    return nodes


@dataclass(frozen=True, repr=False)
class SelectedNodes:
    primary: NodeRecord = field(repr=False)
    fallbacks: tuple[NodeRecord, ...] = field(default=(), repr=False)

    def __repr__(self):
        return "SelectedNodes(<protected JSON>)"


def safe_node_summary(node: NodeRecord, index: int) -> dict[str, object]:
    return {"index": index, "label": "Node %d" % index, "port": node.port,
            "security": node.security, "network": node.network, "flow": node.flow or "none"}


def select_nodes(
    nodes: Sequence[NodeRecord],
    primary_index: int,
    fallback_indexes: Sequence[int] = (),
) -> SelectedNodes:
    """Select nodes using the CLI's 1-based indices."""

    fallbacks = tuple(fallback_indexes)
    if len(fallbacks) > 2:
        raise SelectionError("At most two fallback nodes may be selected.")
    indexes = (primary_index,) + fallbacks
    if any(isinstance(index, bool) or not isinstance(index, int) for index in indexes):
        raise SelectionError("Node indexes must be integers.")
    if len(set(indexes)) != len(indexes):
        raise SelectionError("Node selections must use distinct indexes.")
    if any(index < 1 or index > len(nodes) for index in indexes):
        raise SelectionError("A selected node index is out of range.")
    return SelectedNodes(
        primary=nodes[primary_index - 1],
        fallbacks=tuple(nodes[index - 1] for index in fallbacks),
    )


def build_profiles_document(selection: SelectedNodes) -> dict[str, object]:
    nodes = (selection.primary,) + selection.fallbacks
    names = ("primary", "fallback-1", "fallback-2")
    return {"schema": PROFILES_SCHEMA, "profiles": [
        {"name": names[i], "port": 1082 + i, "outbound": node.outbound}
        for i, node in enumerate(nodes)]}


def _inspect_output_destination(destination: Path) -> Optional[os.stat_result]:
    try:
        metadata = destination.lstat()
    except FileNotFoundError:
        return None
    except OSError:
        raise ProfileSourceError("Could not inspect the private output path.") from None
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
        raise ProfileSourceError("Private output path must be a regular, non-symlink file.")
    return metadata


def write_private_json(
    path: Path,
    data: Mapping[str, object],
    *,
    overwrite: bool = False,
) -> None:
    """Publish private JSON with mode 0600 and no secret-bearing backup."""

    destination = Path(path)
    existing = _inspect_output_destination(destination)
    if existing is not None and not overwrite:
        raise OutputExistsError("Output file already exists; use --force to replace it.")
    if not destination.parent.exists() or not destination.parent.is_dir():
        raise ProfileSourceError("Output directory does not exist.")

    fd = -1
    temporary_path: Optional[Path] = None
    try:
        fd, name = tempfile.mkstemp(prefix=f".{destination.name}.", dir=destination.parent)
        temporary_path = Path(name)
        if os.name == "posix":
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            fd = -1
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())

        if overwrite:
            _inspect_output_destination(destination)
            os.replace(temporary_path, destination)
            temporary_path = None
        else:
            link = getattr(os, "link", None)
            if not callable(link):
                raise ProfileSourceError(
                    "Atomic no-overwrite publication is not supported on this platform."
                )
            try:
                link(temporary_path, destination)
            except FileExistsError:
                raise OutputExistsError(
                    "Output file already exists; use --force to replace it."
                ) from None
            temporary_path.unlink()
            temporary_path = None
    except (OutputExistsError, ProfileSourceError):
        raise
    except OSError:
        raise ProfileSourceError("Could not write the private profiles file.") from None
    finally:
        if fd >= 0:
            os.close(fd)
        if temporary_path is not None:
            try:
                temporary_path.unlink()
            except FileNotFoundError:
                pass
