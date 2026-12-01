"""Read-only reconnect; mutation requests are never replayed here."""
import time

from .errors import require, InstallError
from .native_schema import uptime

TRANSIENT = {"NATIVE_CONNECTION_FAILED", "NATIVE_UNAVAILABLE", "SESSION_EXPIRED", "AUTH_REQUIRED"}


class Session:
    def __init__(self, wire, login, password, *, timeout=45, interval=1):
        self.wire, self._login, self._password = wire, login, password
        self.exact = None
        self.timeout, self.interval = timeout, interval
        self.cancel = None
        self.progress = lambda: None

    @property
    def host(self):
        return self.wire.host

    @property
    def scheme(self):
        return self.wire.scheme

    @property
    def authenticated(self):
        return self.wire.authenticated

    def close(self):
        self.wire.close()

    def dispose(self):
        self.close()
        self._login = self._password = None

    def pause(self):
        self.progress()
        if self.cancel is not None:
            require(not self.cancel.wait(self.interval), "CANCELLED_AT_SAFE_BOUNDARY")
        else:
            time.sleep(self.interval)

    def ensure(self):
        if not self.authenticated:
            require(self._password is not None, "NATIVE_REAUTHENTICATION_REQUIRED")
            self.wire.login(self._login, self._password)
            actual = self.wire.identity()
            require(self.exact is None or actual == self.exact, "TARGET_OR_USB_CHANGED")

    def retry_read(self, read):
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                self.ensure()
                return read()
            except InstallError as error:
                if error.code not in TRANSIENT or time.monotonic() >= deadline:
                    raise
                self.close()
                self.pause()

    def identity(self):
        value = self.retry_read(self.wire.identity)
        require(self.exact is None or value == self.exact, "TARGET_OR_USB_CHANGED")
        return value

    def read(self, kind):
        def read():
            result = self.wire.read(kind)
            if kind == "system":
                require(isinstance(result, dict), "REBOOT_IDENTITY_UNPROVEN")
                return {**result, "uptime": uptime(result.get("uptime"))}
            return result
        return self.retry_read(read)

    def _wire(self, method, path, value=None):
        if method == 'GET':
            return self.retry_read(lambda: self.wire._wire(method, path, value))
        self.ensure()
        return self.wire._wire(method, path, value)

    def _exchange(self, method, path, data, content_type, bound, **kw):
        def read():
            result = self.wire._exchange(method, path, data, content_type, bound, **kw)
            if result[0] == 401:
                raise InstallError("SESSION_EXPIRED")
            if result[0] in (502, 503, 504):
                raise InstallError("NATIVE_UNAVAILABLE")
            return result
        if method == "GET":
            return self.retry_read(read)
        self.ensure()
        return self.wire._exchange(method, path, data, content_type, bound, **kw)
