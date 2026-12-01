"""Only fixed codes cross the desktop diagnostic boundary."""
import re


class InstallError(Exception):
    def __init__(self, code):
        if not isinstance(code, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{1,79}", code):
            code = "INSTALLER_FAILED"
        self.code = code
        super().__init__(code)


def require(condition, code):
    if not condition:
        raise InstallError(code)
