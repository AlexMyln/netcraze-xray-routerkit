"""Bounded local native auth/read adapter. No native write endpoint is enabled.

RCI HTTP schemas are observations, not a blanket firmware contract. The public
build can diagnose the selected address; unknown schemas cannot authorize USB,
component, upload, OPKG or reboot writes. See docs/architecture/desktop-installer.
"""
import hashlib
import http.client
from http.cookies import SimpleCookie
import ipaddress
import json
import re
import ssl
import socket
import threading
import time
from urllib.parse import urlsplit

from .errors import InstallError, require

READS = {"version": "/rci/show/version", "system": "/rci/show/system",
         "media": "/rci/show/media", "components": "/rci/components/list",
         "opkg": "/rci/show/rc/opkg", "startup": "/ci/startup-config",
         "running": "/ci/running-config"}
READS.update({"identification": "/rci/show/identification", "mode": "/rci/show/system/mode",
              "internet": "/rci/show/internet/status", "interfaces": "/rci/show/interface"})
LIMIT = 1024 * 1024
PRIVATE = tuple(ipaddress.ip_network(v) for v in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


def address(value):
    require(isinstance(value, str) and len(value) <= 128, "ROUTER_ADDRESS_INVALID")
    p = urlsplit(value)
    try:
        ip = ipaddress.IPv4Address(p.hostname or "")
        port = p.port or (443 if p.scheme == "https" else 80)
    except ValueError:
        raise InstallError("ROUTER_ADDRESS_INVALID") from None
    require(p.scheme in ("http", "https") and p.path in ("", "/") and not p.query and not p.fragment
            and p.username is None and p.password is None and any(ip in n for n in PRIVATE)
            and 1 <= port <= 65535, "ROUTER_ADDRESS_INVALID")
    return p.scheme, str(ip), port


def auth_response(login, password, realm, challenge):
    require(isinstance(login, str) and 1 <= len(login) <= 64 and not any(ord(x) < 32 for x in login)
            and isinstance(password, str) and 1 <= len(password) <= 256
            and isinstance(realm, str) and 1 <= len(realm) <= 128
            and isinstance(challenge, str) and re.fullmatch(r"[0-9a-fA-F]{32}", challenge), "AUTH_SCHEMA_UNPROVEN")
    inner = hashlib.md5((login + ":" + realm + ":" + password).encode()).hexdigest()
    return hashlib.sha256((challenge + inner).encode()).hexdigest()


class Native:
    """No password persistence, redirects, proxy env, DNS lookup or raw console."""
    def __init__(self, origin, *, allow_local_http=False, certificate=None):
        self.scheme, self.host, self.port = address(origin)
        require(self.scheme == "https" or allow_local_http is True, "LOCAL_HTTP_CONFIRMATION_REQUIRED")
        from .native_tls import Certificate, origin as tls_origin
        if certificate is not None:
            if not isinstance(certificate, Certificate):
                certificate = Certificate.read(origin, certificate)
            require(certificate.origin == tls_origin(origin), 'TLS_ENROLLMENT_ORIGIN_CHANGED')
        self.context = certificate.context() if certificate else ssl.create_default_context()
        self.certificate_sha256 = certificate.sha256 if certificate else None
        self.expected_identity = None
        self.cookie = ""
        self.authenticated = False

    def close(self):
        self.cookie = ""
        self.authenticated = False

    def _wire(self, method, path, value=None):
        require((method, path) in {("GET", "/auth"), ("POST", "/auth")} | {("GET", p) for p in READS.values()}, "NATIVE_OPERATION_DENIED")
        data = json.dumps(value, separators=(",", ":")).encode() if value is not None else None
        return self._exchange(method, path, data, "application/json", LIMIT)

    def _exchange(self, method, path, data, content_type, bound, *, authorization=None):
        # Internal wire only. Product callers are auth/read or the typed adapter;
        # no CLI/GUI API accepts a path, method, command, or native JSON object.
        require(type(bound) is int and 0 < bound <= 64 * LIMIT and (data is None or len(data) <= 65 * LIMIT), "NATIVE_REQUEST_BOUND")
        headers = {"Accept": "application/json", "Connection": "close", "User-Agent": "RouterKit-Installer/0.1"}
        if authorization is not None:
            require(re.fullmatch(r"Bearer [a-f0-9]{64}", authorization), "SEED_AUTH_REQUIRED")
            headers["Authorization"] = authorization
        if self.cookie:
            headers["Cookie"] = self.cookie
        if data is not None:
            headers["Content-Type"] = content_type
        cls = http.client.HTTPSConnection if self.scheme == "https" else http.client.HTTPConnection
        kw = {"context": self.context} if self.scheme == "https" else {}
        connection = cls(self.host, self.port, timeout=8, **kw)
        started = time.monotonic()
        timer = None
        try:
            connection.connect()
            wire = connection.sock
            if self.scheme == 'https' and getattr(self, 'certificate_sha256', None):
                require(hashlib.sha256(wire.getpeercert(binary_form=True)).hexdigest() == self.certificate_sha256,
                        'TLS_ENROLLMENT_CERTIFICATE_CHANGED')
            def expire():
                try:
                    wire.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            timer = threading.Timer(15, expire)
            timer.daemon = True
            timer.start()
            connection.request(method, path, body=data, headers=headers)
            response = connection.getresponse()
            pairs = response.getheaders()
            require(sum(len(k) + len(v) for k, v in pairs) <= 16384, "NATIVE_RESPONSE_BOUND")
            require(not response.getheader("Location") and response.status not in (301, 302, 303, 307, 308), "NATIVE_REDIRECT_DENIED")
            lengths = [v for k, v in pairs if k.lower() == "content-length"]
            require(len(lengths) == 1 and lengths[0].isdigit() and int(lengths[0]) <= bound
                    and response.getheader("Transfer-Encoding") is None
                    and response.getheader("Content-Encoding") in (None, "identity"), "NATIVE_RESPONSE_BOUND")
            body = response.read(bound + 1)
            require(time.monotonic() - started <= 15 and len(body) == int(lengths[0]), "NATIVE_RESPONSE_BOUND")
            cookies = [v for k, v in pairs if k.lower() == "set-cookie"]
            require(len(cookies) <= 4 and sum(map(len, cookies)) <= 4096, "AUTH_SCHEMA_UNPROVEN")
            if cookies:
                jar = SimpleCookie()
                for cookie in cookies:
                    jar.load(cookie)
                require(1 <= len(jar) <= 4 and all(re.fullmatch(r"[A-Za-z0-9_-]{1,128}", k)
                    and re.fullmatch(r"[A-Za-z0-9_.-]{1,512}", v.value) and not v["domain"]
                    for k, v in jar.items()), "AUTH_SCHEMA_UNPROVEN")
                self.cookie = "; ".join(k + "=" + v.value for k, v in jar.items())
            return response.status, {k.lower(): v for k, v in pairs}, body
        except ssl.SSLCertVerificationError:
            raise InstallError('TLS_CERTIFICATE_VERIFICATION_FAILED') from None
        except (OSError, http.client.HTTPException, ValueError):
            raise InstallError("NATIVE_CONNECTION_FAILED") from None
        finally:
            if timer:
                timer.cancel()
            connection.close()

    def login(self, login, password):
        self.close()
        try:
            status, headers, _ = self._wire("GET", "/auth")
            require(status not in (502, 503, 504), "NATIVE_UNAVAILABLE")
            require(status == 401 and self.cookie, "AUTH_SCHEMA_UNPROVEN")
            response = auth_response(login, password, headers.get("x-ndm-realm"), headers.get("x-ndm-challenge"))
            status, _, _ = self._wire("POST", "/auth", {"login": login, "password": response})
            require(status == 200, "AUTH_REJECTED")
            self.authenticated = True
            if getattr(self, 'expected_identity', None):
                require(self.identity()['identity_sha256'] == self.expected_identity, 'TLS_ENROLLMENT_TARGET_CHANGED')
        except BaseException:
            self.close()
            raise

    def read(self, kind):
        require(self.authenticated and kind in READS, "AUTH_REQUIRED")
        status, headers, body = self._wire("GET", READS[kind])
        require(status not in (502, 503, 504), "NATIVE_UNAVAILABLE")
        if status == 401:
            self.close()
            raise InstallError("SESSION_EXPIRED")
        require(status == 200 and headers.get("content-type", "").split(";")[0] == "application/json", "NATIVE_SCHEMA_UNPROVEN")
        try:
            from routerkit_profile_source import load_json_payload, ProfileSourceError
            return load_json_payload(body.decode())
        except (ValueError, UnicodeError, ProfileSourceError):
            raise InstallError("NATIVE_SCHEMA_UNPROVEN") from None

    def identity(self):
        from .native_schema import target
        return target(self.read("version"), self.read("identification"))

    def discover(self):
        # Exact unknown forms remain private. Never relabel a build by prefix.
        version = self.read("version")
        require(isinstance(version, dict), "NATIVE_SCHEMA_UNPROVEN")
        shown = {}
        for field in ("model", "device", "release", "title", "arch", "channel"):
            value = version.get(field)
            if isinstance(value, str) and 0 < len(value) <= 128 and all(ord(c) >= 32 for c in value):
                shown[field] = value
        return {"result": "NATIVE_WRITE_CONTRACT_REQUIRED", "version": shown,
                "blockers": ["EXACT_FIRMWARE_ACCEPTANCE_REQUIRED", "NATIVE_MEDIA_SCHEMA_REQUIRED",
                    "NATIVE_COMPONENT_CONTRACT_REQUIRED", "NATIVE_UPLOAD_OPKG_CONTRACT_REQUIRED",
                    "ENTWARE_SEED_PROVENANCE_REQUIRED", "RELEASE_PROVISIONING_REQUIRED"]}
