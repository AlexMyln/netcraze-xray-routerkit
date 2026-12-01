"""Certificate binding via the authenticated native TLS connection, never TOFU."""
import re
import ssl

from routerkit_seed import load, SeedError
from .errors import require, InstallError
from .native import Native


class SeedChannel:
    def __init__(self, native_api, exact, format_id):
        uuid = native_api._volume(format_id, exact, "seed-enroll")
        parent = native_api.channel
        status, _, data = parent._exchange("GET", "/ci/" + uuid + ":/etc/routerkit-seed/service/enrollment.json",
                                           None, "application/json", 16384)
        native_api._status(status)
        try:
            value = load(data)
            require(isinstance(value, dict) and set(value) == {"bind", "port", "token", "certificate"}
                    and value["bind"] == parent.host and value["port"] == 8444
                    and re.fullmatch(r"[a-f0-9]{64}", value["token"]), "SEED_ENROLLMENT_REJECTED")
            context = ssl.create_default_context(cadata=value["certificate"])
        except (SeedError, ValueError, ssl.SSLError, TypeError):
            raise InstallError("SEED_ENROLLMENT_REJECTED") from None
        self.wire = Native.__new__(Native)
        self.wire.scheme, self.wire.host, self.wire.port = "https", parent.host, 8444
        self.wire.context = context
        self.wire.cookie, self.wire.authenticated = "", True
        self.token = value["token"]
        self.binding = {"target": exact, "volume": uuid}

    def close(self):
        self.token = None
        self.wire.close()

    def job(self, identifier, request=None):
        from routerkit_seed import encode
        require(isinstance(identifier, str) and re.fullmatch(r"[a-f0-9]{32}", identifier)
                and self.token is not None, "SEED_JOB_REJECTED")
        if request is not None:
            require(isinstance(request, dict) and set(request) == {"action", "params"}
                    and request["action"] in ("runtime", "native", "panel")
                    and isinstance(request["params"], dict), "SEED_JOB_REJECTED")
        try:
            status, headers, data = self.wire._exchange("POST" if request is not None else "GET",
                "/v1/jobs/" + identifier, encode(request) if request is not None else None,
                "application/json", 1024 * 1024, authorization="Bearer " + self.token)
            require(status == 200 and headers.get("content-type") == "application/json", "SEED_JOB_REVIEW_REQUIRED")
            value = load(data)
            require(isinstance(value, dict) and value.get("id") == identifier
                    and value.get("state") in ("accepted", "running", "unknown", "recovery", "done"), "SEED_RECEIPT_INVALID")
            return value
        except SeedError:
            raise InstallError("SEED_RECEIPT_INVALID") from None

    def complete(self):
        require(self.token is not None, "SEED_AUTH_REQUIRED")
        status, _, data = self.wire._exchange("POST", "/v1/complete", b"", "application/json", 16384,
                                            authorization="Bearer " + self.token)
        require(status == 200 and load(data) == {"state": "complete"}, "SEED_HANDOFF_REVIEW_REQUIRED")
        self.close()
