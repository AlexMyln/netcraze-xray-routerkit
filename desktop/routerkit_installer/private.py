"""Private durable local receipts, not router passwords or VPN payloads.

POSIX: owner-only/no-follow/flock/fsync. Windows: protected owner/SYSTEM DACL,
exclusive byte lock and write-through replacement. No secrets in subprocesses.
"""
import contextlib
import json
import os
from pathlib import Path
import stat
import tempfile

from .errors import InstallError, require

MAX_RECEIPT = 128 * 1024


def encode(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def decode(data):
    require(len(data) <= MAX_RECEIPT, "RECEIPT_BOUND")
    def pairs(items):
        value = {}
        for key, item in items:
            require(key not in value, "DUPLICATE_KEY")
            value[key] = item
        return value
    try:
        return json.loads(data, object_pairs_hook=pairs)
    except (ValueError, UnicodeError, RecursionError):
        raise InstallError("RECEIPT_INVALID") from None


def protect(path):
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        api = ctypes.WinDLL("advapi32", use_last_error=True)
        convert = api.ConvertStringSecurityDescriptorToSecurityDescriptorW
        convert.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p)
        convert.restype = wintypes.BOOL
        apply = api.SetFileSecurityW
        apply.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_void_p)
        apply.restype = wintypes.BOOL
        descriptor = ctypes.c_void_p()
        require(convert("D:P(A;OICI;FA;;;OW)(A;OICI;FA;;;SY)", 1, ctypes.byref(descriptor), None), "PRIVATE_ACL_REQUIRED")
        try:
            require(apply(str(path), 0x80000004, descriptor), "PRIVATE_ACL_REQUIRED")
        finally:
            free = ctypes.WinDLL("kernel32").LocalFree
            free.argtypes = (ctypes.c_void_p,)
            free(descriptor)
    else:
        path.chmod(0o700 if path.is_dir() else 0o600)


def metadata(path, directory=False):
    m = path.lstat()
    require(not stat.S_ISLNK(m.st_mode) and not getattr(m, "st_file_attributes", 0) & 0x400, "PRIVATE_PATH_REQUIRED")
    require(stat.S_ISDIR(m.st_mode) if directory else stat.S_ISREG(m.st_mode) and m.st_nlink == 1, "PRIVATE_PATH_REQUIRED")
    if os.name == "posix":
        require(m.st_uid == os.geteuid() and stat.S_IMODE(m.st_mode) == (0o700 if directory else 0o600), "PRIVATE_PERMISSIONS_REQUIRED")
    return m


def sync_directory(path):
    if os.name == "posix":
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


class Store:
    def __init__(self, directory):
        self.directory = Path(directory).absolute()
        # Never repair permissive existing POSIX state or follow reparse points.
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        metadata(self.directory, True)
        if os.name == "nt":
            protect(self.directory)

    def path(self, name):
        require(name in ("receipt.json", "checkpoint.json", "native.json", "lock"), "PRIVATE_PATH_REQUIRED")
        metadata(self.directory, True)
        return self.directory / name

    def read(self, name="receipt.json"):
        path = self.path(name)
        try:
            m = metadata(path)
        except FileNotFoundError:
            return None
        require(m.st_size <= MAX_RECEIPT, "RECEIPT_BOUND")
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0))
        try:
            opened = os.fstat(fd)
            require((m.st_ino, m.st_dev) == (opened.st_ino, opened.st_dev), "PRIVATE_PATH_DRIFT")
            data = os.read(fd, MAX_RECEIPT + 1)
            after = metadata(path)
            require((m.st_ino, m.st_size, m.st_mtime_ns) == (after.st_ino, after.st_size, after.st_mtime_ns), "PRIVATE_PATH_DRIFT")
            return decode(data)
        finally:
            os.close(fd)

    def write(self, value, name="receipt.json"):
        data = encode(value)
        require(len(data) <= MAX_RECEIPT, "RECEIPT_BOUND")
        target = self.path(name)
        if target.exists() or target.is_symlink():
            metadata(target)
        fd, temporary = tempfile.mkstemp(prefix=".rk-", dir=self.directory)
        tmp = Path(temporary)
        try:
            protect(tmp)
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            if os.name == "nt":
                import ctypes
                move = ctypes.WinDLL("kernel32", use_last_error=True).MoveFileExW
                move.argtypes = (ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32)
                require(move(str(tmp), str(target), 0x1 | 0x8), "RECEIPT_DURABILITY_UNPROVEN")
            else:
                os.replace(tmp, target)
                sync_directory(self.directory)
        finally:
            if tmp.exists():
                tmp.unlink()

    @contextlib.contextmanager
    def locked(self):
        path = self.path("lock")
        if path.exists() or path.is_symlink():
            metadata(path)
        fd = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
        try:
            protect(path)
            if os.name == "nt":
                import msvcrt
                if os.fstat(fd).st_size == 0:
                    os.write(fd, b"0")
                    os.fsync(fd)
                os.lseek(fd, 0, 0)
                try:
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                except OSError:
                    raise InstallError("INSTALLER_BUSY") from None
            else:
                import fcntl
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    raise InstallError("INSTALLER_BUSY") from None
            yield
        finally:
            os.close(fd)
