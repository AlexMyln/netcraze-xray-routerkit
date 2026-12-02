"""Out-of-band certificate enrollment, scoped to one native HTTPS origin.

No network certificate discovery, TOFU, system roots, or hostname bypass. Public
certificate bytes are kept in the private receipt store; credentials are not.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import ipaddress
import os
import stat
from pathlib import Path
import re
import ssl

from .errors import InstallError, require
from .private import Store


def origin(value):
    from .native import address
    scheme, host, port = address(value)
    require(scheme == 'https', 'TLS_ENROLLMENT_HTTPS_REQUIRED')
    return 'https://' + host + (':' + str(port) if port != 443 else '')


@dataclass(frozen=True)
class Certificate:
    origin: str
    pem: str
    sha256: str
    expires: str

    @classmethod
    def parse(cls, endpoint, data):
        from cryptography import x509
        from cryptography.hazmat.primitives.serialization import Encoding
        endpoint = origin(endpoint)
        require(isinstance(data, bytes) and 0 < len(data) <= 16384, 'TLS_CERTIFICATE_INVALID')
        try:
            if data.startswith(b'-----BEGIN CERTIFICATE-----'):
                require(re.fullmatch(rb'-----BEGIN CERTIFICATE-----\s+[A-Za-z0-9+/=\r\n]+-----END CERTIFICATE-----\s*', data), 'TLS_CERTIFICATE_INVALID')
                cert = x509.load_pem_x509_certificate(data)
            else:
                cert = x509.load_der_x509_certificate(data)
                require(cert.public_bytes(Encoding.DER) == data, 'TLS_CERTIFICATE_INVALID')
            now = datetime.now(timezone.utc)
            require(cert.not_valid_before_utc <= now < cert.not_valid_after_utc, 'TLS_CERTIFICATE_EXPIRED')
            from .native import address
            host = ipaddress.ip_address(address(endpoint)[1])
            names = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
            require(host in names.get_values_for_type(x509.IPAddress), 'TLS_CERTIFICATE_HOST_MISMATCH')
            der = cert.public_bytes(Encoding.DER)
            return cls(endpoint, cert.public_bytes(Encoding.PEM).decode('ascii'),
                       hashlib.sha256(der).hexdigest(), cert.not_valid_after_utc.isoformat())
        except (ValueError, TypeError, x509.ExtensionNotFound, x509.DuplicateExtension):
            raise InstallError('TLS_CERTIFICATE_INVALID') from None

    @classmethod
    def read(cls, endpoint, path):
        path = Path(path)
        try:
            before = path.lstat()
            require(stat.S_ISREG(before.st_mode) and not getattr(before, 'st_file_attributes', 0) & 0x400
                    and before.st_size <= 16384, 'TLS_CERTIFICATE_INVALID')
            fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0))
            with os.fdopen(fd, 'rb') as stream:
                opened = os.fstat(stream.fileno())
                require((opened.st_ino, opened.st_dev) == (before.st_ino, before.st_dev), 'TLS_CERTIFICATE_INVALID')
                data = stream.read(16385)
                after = path.lstat()
                require((before.st_ino, before.st_size, before.st_mtime_ns) ==
                        (after.st_ino, after.st_size, after.st_mtime_ns), 'TLS_CERTIFICATE_INVALID')
            return cls.parse(endpoint, data)
        except OSError:
            raise InstallError('TLS_CERTIFICATE_INVALID') from None

    def context(self):
        # Recheck time and origin binding on each fresh connection/process.
        checked = self.parse(self.origin, self.pem.encode())
        require(checked == self, 'TLS_CERTIFICATE_INVALID')
        context = ssl.create_default_context(cadata=self.pem)
        # Explicit OOB trust anchors this exact leaf even when its issuer is not
        # imported. Native also requires its peer SHA before any HTTP/auth bytes.
        context.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
        return context


class Trust:
    def __init__(self, directory):
        self.store = Store(directory)

    def load(self, endpoint):
        endpoint = origin(endpoint)
        value = self.store.read()
        if value is None:
            return None
        require(isinstance(value, dict) and set(value) == {'schema', 'origin', 'certificate', 'sha256', 'identity'}
                and value['schema'] == 'routerkit.native-tls.v1'
                and isinstance(value['certificate'], str) and isinstance(value['sha256'], str)
                and (value['identity'] is None or isinstance(value['identity'], str)
                     and re.fullmatch(r'[a-f0-9]{64}', value['identity'])), 'TLS_ENROLLMENT_INVALID')
        require(value['origin'] == endpoint, 'TLS_ENROLLMENT_ORIGIN_CHANGED')
        cert = Certificate.parse(endpoint, value['certificate'].encode())
        require(cert.sha256 == value['sha256'], 'TLS_ENROLLMENT_INVALID')
        return cert

    def enroll(self, certificate, *, confirmed):
        require(confirmed is True and isinstance(certificate, Certificate), 'TLS_ENROLLMENT_CONFIRMATION_REQUIRED')
        with self.store.locked():
            old = self.load(certificate.origin)
            require(old is None or old == certificate, 'TLS_ENROLLMENT_CERTIFICATE_CHANGED')
            if old is None:
                certificate.context()
                self.store.write({'schema': 'routerkit.native-tls.v1', 'origin': certificate.origin,
                    'certificate': certificate.pem, 'sha256': certificate.sha256, 'identity': None})
        return certificate

    def bind(self, native):
        """Only authenticated exact identity can bind/consume a saved enrollment."""
        from .native_schema import target
        require(native.authenticated and native.scheme == 'https', 'AUTH_REQUIRED')
        endpoint = 'https://' + native.host + (':' + str(native.port) if native.port != 443 else '')
        with self.store.locked():
            cert = self.load(endpoint)
            require(cert is not None and getattr(native, 'certificate_sha256', None) == cert.sha256, 'TLS_ENROLLMENT_INVALID')
            value = self.store.read()
            exact = target(native.read('version'), native.read('identification'))
            require(value['identity'] is None or value['identity'] == exact['identity_sha256'], 'TLS_ENROLLMENT_TARGET_CHANGED')
            value['identity'] = exact['identity_sha256']
            self.store.write(value)
            native.expected_identity = value['identity']
