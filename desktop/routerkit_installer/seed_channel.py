"""Certificate binding via the authenticated native TLS connection, never TOFU."""
import re
import ssl
import hashlib

from routerkit_seed import load, SeedError
from routerkit_first_install_protocol import public_error
from .errors import require, InstallError
from .native import Native


class SeedChannel:
    def __init__(self, native_api, exact, format_id):
        uuid = native_api._volume(format_id, exact, "seed-enroll")
        parent = native_api.channel
        status, _, data = parent._exchange("GET", "/ci/" + uuid + ":/etc/routerkit-seed/service/enrollment.json",
                                           None, "application/json", 16384)
        require(status != 404, "SEED_NOT_READY")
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
        self.certificate_sha256 = hashlib.sha256(ssl.PEM_cert_to_DER_cert(value['certificate'])).hexdigest()
        self.wire.certificate_sha256 = self.certificate_sha256

    def close(self):
        self.token = None
        self.wire.close()

    def request(self, method, path, request=None):
        from routerkit_seed import encode
        require((method == 'GET' and path == '/v1/observe')
                or method in ('GET', 'POST') and re.fullmatch(r'/v1/jobs/[a-f0-9]{32}', path)
                or method == 'POST' and re.fullmatch(r'/v1/complete/[a-f0-9]{32}', path), 'SEED_JOB_REJECTED')
        require(self.token is not None, "SEED_AUTH_REQUIRED")
        status, headers, data = self.wire._exchange(method, path, encode(request) if request is not None else
            (b"" if method == "POST" else None), "application/json", 1024 * 1024, authorization="Bearer " + self.token)
        require(headers.get("content-type") == "application/json", "SEED_RECEIPT_INVALID")
        try:
            value = load(data)
        except SeedError:
            raise InstallError("SEED_RECEIPT_INVALID") from None
        if status != 200:
            code = value.get("result") if isinstance(value, dict) else None
            raise InstallError(public_error(code))
        return value

    def job(self, identifier, request=None):
        require(isinstance(identifier, str) and re.fullmatch(r"[a-f0-9]{32}", identifier)
                and self.token is not None, "SEED_JOB_REJECTED")
        if request is not None:
            require(isinstance(request, dict) and set(request) == {"action", "params"}
                    and request["action"] in ("runtime", "native", "panel", "verify")
                    and isinstance(request["params"], dict), "SEED_JOB_REJECTED")
        try:
            value = self.request("POST" if request is not None else "GET", "/v1/jobs/" + identifier, request)
            require(isinstance(value, dict) and value.get("id") == identifier
                    and value.get("state") in ("accepted", "queued", "running", "unknown", "recovery", "done"), "SEED_RECEIPT_INVALID")
            return value
        except SeedError:
            raise InstallError("SEED_RECEIPT_INVALID") from None

    def observe(self):
        return self.request("GET", "/v1/observe")

    def complete(self, identifier):
        require(self.token is not None, "SEED_AUTH_REQUIRED")
        require(isinstance(identifier, str) and re.fullmatch(r"[a-f0-9]{32}", identifier), "SEED_JOB_REJECTED")
        require(self.request("POST", "/v1/complete/" + identifier) == {"state": "complete"}, "SEED_HANDOFF_REVIEW_REQUIRED")
        self.close()
