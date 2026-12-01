"""Thin common JSON/HTTPS source adapter; no desktop import dialect."""
import hashlib
import secrets

from routerkit_profile_source import (parse_compatible_nodes, safe_node_summary,
    select_nodes, build_profiles_document, ProfileSourceError)
from routerkit_profile_network import (normalize_https_source_value,
    resolve_https_source, ProfileNetworkError)
from .errors import InstallError, require


class Source:
    def __init__(self):
        self.clear()

    def clear(self):
        self.kind = self.value = self.payload = self.candidate_id = None
        self.nodes = []

    def inspect(self, kind, value):
        self.clear()
        require(kind in ("json", "https") and isinstance(value, str) and 0 < len(value.encode()) <= 1024 * 1024, "SOURCE_INVALID")
        try:
            if kind == "https":
                value = normalize_https_source_value(value)
                payload = resolve_https_source(value).payload
            else:
                payload = value
            nodes = parse_compatible_nodes(payload)
        except (ProfileSourceError, ProfileNetworkError, ValueError):
            raise InstallError("SOURCE_INVALID") from None
        self.kind, self.value, self.payload, self.nodes = kind, value, payload, nodes
        self.candidate_id = secrets.token_hex(16)
        return {"candidate_id": self.candidate_id,
                "nodes": [safe_node_summary(n, i + 1) for i, n in enumerate(nodes)]}

    def selected(self, candidate_id, choices, *, recurring=False):
        require(candidate_id == self.candidate_id and self.candidate_id is not None, "SOURCE_CANDIDATE_CHANGED")
        require(isinstance(choices, list) and 1 <= len(choices) <= 3, "SOURCE_SELECTION_REQUIRED")
        require(not recurring or self.kind == "https", "STATIC_SOURCE_CANNOT_REFRESH")
        try:
            selected = select_nodes(self.nodes, choices[0], choices[1:])
        except ProfileSourceError:
            raise InstallError("SOURCE_SELECTION_REQUIRED") from None
        # This value goes only into the protected target request, never a receipt.
        return {"kind": self.kind, "source": self.value, "payload": self.payload,
                "payload_sha256": hashlib.sha256(self.payload.encode()).hexdigest(),
                "choices": choices, "profiles": build_profiles_document(selected), "recurring": recurring}
