"""Lossless generation from a validated independent JSON VLESS outbound."""
from __future__ import annotations
from routerkit_profile_source import NodeRecord, validate_outbound


def build_vless_outbound(profile: dict, node: NodeRecord) -> dict:
    result = validate_outbound(node.outbound).outbound
    result["tag"] = "vless-" + profile["name"]
    return result
