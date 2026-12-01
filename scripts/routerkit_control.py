#!/usr/bin/env python3
"""Frozen control ABI 1: stdlib-only lock, durable tuple recovery and dispatch.

Never replaced by an update. Candidate packages must carry byte-identical ABI 1.
No candidate imports are used to interpret or restore an interrupted journal.
"""
from __future__ import annotations
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time

ABI = 1
LIMIT = 128 * 1024 * 1024
MAX_FILES = 512
STATE = "var/lib/routerkit/update"
ACTIVE = STATE + "/active.json"
JOURNAL = STATE + "/journal.json"
RELEASES = "lib/routerkit/releases"
_HELD = {}
_DEVICE = None
S23 = b'#!/bin/sh\nexec /opt/bin/python3 -I -B /opt/lib/routerkit/control-v1/routerkit_control.py service "${1:-}"\n'
BOOT = b'#!/bin/sh\nexec /opt/bin/python3 -I -B /opt/lib/routerkit/control-v1/routerkit_control.py boot\n'
CLI = b'#!/bin/sh\nexec /opt/bin/python3 -I -B /opt/lib/routerkit/control-v1/routerkit_control.py cli "$@"\n'

class ControlError(Exception):
    def __init__(self, code="UNPROVEN", exit_code=3):
        super().__init__(code)
        self.code, self.exit_code = code, exit_code

def digest(data):
    return hashlib.sha256(data).hexdigest()

def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()

def decode(data):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ControlError("DUPLICATE_KEY")
            result[key] = value
        return result
    return json.loads(data, object_pairs_hook=pairs)

def safe_relative(name):
    return (isinstance(name, str) and bool(name) and "\\" not in name
            and not any(c.isspace() or ord(c) < 32 for c in name)
            and str(PurePosixPath(name)) == name and not name.startswith("/")
            and all(p not in (".", "..") for p in name.split("/")))

def chain(root, path):
    root, path = Path(root), Path(path)
    if root not in (path, *path.parents):
        raise ControlError("UNSAFE_PATH")
    current = root
    for part in path.relative_to(root).parts[:-1]:
        current /= part
        try:
            meta = current.lstat()
        except FileNotFoundError:
            break
        if not stat.S_ISDIR(meta.st_mode) or meta.st_uid != os.geteuid() or meta.st_mode & 0o022:
            raise ControlError("UNSAFE_DIRECTORY")
    meta = root.lstat()
    if not stat.S_ISDIR(meta.st_mode) or meta.st_uid != os.geteuid() or meta.st_mode & 0o022:
        raise ControlError("UNSAFE_DIRECTORY")

def read(path, maximum=LIMIT):
    path = Path(path)
    fd = os.open(str(path), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        m = os.fstat(fd)
        if not stat.S_ISREG(m.st_mode) or m.st_nlink != 1 or m.st_uid != os.geteuid() or m.st_mode & 0o022 or m.st_size > maximum:
            raise ControlError("UNSAFE_FILE")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            data = stream.read(maximum + 1)
        a = path.lstat()
        if len(data) > maximum or (m.st_dev, m.st_ino, m.st_size, m.st_mtime_ns, m.st_ctime_ns) != (a.st_dev, a.st_ino, a.st_size, a.st_mtime_ns, a.st_ctime_ns):
            raise ControlError("FILE_DRIFT")
        return data, stat.S_IMODE(m.st_mode)
    finally:
        os.close(fd)

def sync(path):
    fd = os.open(str(path), os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)

def mkdir(root, path):
    root, path = Path(root), Path(path)
    guard_mount(root)
    for part in path.relative_to(root).parts:
        root /= part
        try:
            root.mkdir(mode=0o700)
            sync(root.parent)
        except FileExistsError:
            pass
        m = root.lstat()
        if not stat.S_ISDIR(m.st_mode) or m.st_uid != os.geteuid() or m.st_mode & 0o022:
            raise ControlError("UNSAFE_DIRECTORY")

def publish(root, path, data, mode=0o600):
    guard_mount(root)
    path = Path(path)
    chain(root, path)
    fd, tmp = tempfile.mkstemp(prefix=".rk-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
        os.replace(tmp, str(path))
        sync(path.parent)
    finally:
        if os.path.lexists(tmp):
            os.unlink(tmp)

def remove(root, path):
    guard_mount(root)
    chain(root, path)
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    sync(path.parent)

def optional(path):
    try:
        return read(path)
    except FileNotFoundError:
        return None

@contextlib.contextmanager
def locked(root):
    """Same-process nesting only. No environment/CLI lock bypass or inherited FD."""
    root = Path(root)
    key = (os.getpid(), threading.get_ident(), str(root))
    if key in _HELD:
        yield
        return
    directory = root / "var/lib/routerkit/subscription"
    mkdir(root, directory)
    path = directory / "lock"  # also excludes pre-updater subscription workers
    chain(root, path)
    fd = os.open(str(path), os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        meta = os.fstat(fd)
        if not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1 or meta.st_uid != os.geteuid() or stat.S_IMODE(meta.st_mode) != 0o600:
            raise ControlError("UNSAFE_LOCK")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ControlError("BUSY", 1) from None
        _HELD[key] = fd
        yield
    finally:
        _HELD.pop(key, None)
        os.close(fd)

@contextlib.contextmanager
def mutation(root):
    nested = (os.getpid(), threading.get_ident(), str(root)) in _HELD
    with locked(root):
        if not nested and os.path.lexists(Path(root) / JOURNAL):
            raise ControlError("RECOVERY_REQUIRED")
        yield

def guard_mount(root):
    m = root.lstat()
    if not stat.S_ISDIR(m.st_mode) or m.st_uid != os.geteuid() or m.st_mode & 0o022:
        raise ControlError("UNSAFE_DIRECTORY")
    if str(root) == "/opt":
        if _DEVICE is None:
            require_target(root)
        if root.stat().st_dev != _DEVICE:
            raise ControlError("STORAGE_LOST")


def require_target(root, device=None):
    global _DEVICE
    if str(root) != "/opt" or platform.system() != "Linux" or platform.machine().lower() not in ("aarch64", "arm64") or os.geteuid() != 0:
        raise ControlError("TARGET_ROOT_ARM64_REQUIRED", 1)
    rows = [line.split() for line in Path("/proc/mounts").read_text().splitlines()]
    rows = [r for r in rows if len(r) >= 4 and r[1] == "/opt"]
    if len(rows) != 1 or rows[0][2] != "ext4" or "rw" not in rows[0][3].split(",") or not re.fullmatch(r"/dev/sd[a-z]+[1-9][0-9]*", rows[0][0]):
        raise ControlError("EXTERNAL_EXT4_REQUIRED", 1)
    if device is not None and rows[0][0] != device:
        raise ControlError("STORAGE_IDENTITY_MISMATCH", 1)
    dev = Path(rows[0][0]).stat()
    if not stat.S_ISBLK(dev.st_mode) or Path(root).stat().st_dev != dev.st_rdev:
        raise ControlError("STORAGE_IDENTITY_MISMATCH", 1)
    # Resolve the physical block device through sysfs, not a model/name guess.
    block = (Path("/sys/class/block") / Path(rows[0][0]).name).resolve(strict=True)
    if not any(re.fullmatch(r"usb[0-9]+", p) for p in block.parts):
        raise ControlError("USB_STORAGE_REQUIRED", 1)
    chain(root, Path(root) / "sbin/xray")
    with Path(rows[0][0]).open("rb") as block_file:
        block_file.seek(1024)
        superblock = block_file.read(1024)
    if len(superblock) != 1024 or superblock[56:58] != bytes.fromhex("53ef") or not any(superblock[104:120]):
        raise ControlError("STORAGE_IDENTITY_MISMATCH", 1)
    _DEVICE = dev.st_rdev
    return {"device": rows[0][0], "major": os.major(dev.st_rdev), "minor": os.minor(dev.st_rdev), "filesystem_id": superblock[104:120].hex()}

def epoch(pid):
    try:
        data = Path("/proc/%d/stat" % pid).read_text()
        start = data[data.rfind(") ") + 2:].split()[19]
        m = Path("/proc/%d/exe" % pid).stat()
        return (pid, start, m.st_dev, m.st_ino)
    except FileNotFoundError:
        return None

def run(command, timeout=60):
    env = {"PATH": "/opt/sbin:/opt/bin:/usr/sbin:/usr/bin:/sbin:/bin", "HOME": "/opt"}
    child = None
    try:
        child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, env=env, start_new_session=True)
        result = child.wait(timeout=timeout)
        if result:
            error = ControlError("HELPER_FAILED", 1)
            error.helper_returncode = result
            raise error
    except BaseException as error:
        if child is not None:
            # A helper may still be spawning Xray. Reap its entire process group
            # before rollback scans/restores any executable or configuration.
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                raise ControlError("HELPER_CLEANUP_UNPROVEN") from None
        if isinstance(error, ControlError):
            raise
        if isinstance(error, (OSError, subprocess.TimeoutExpired)):
            raise ControlError("HELPER_FAILED", 1) from None
        raise

def boot_identity():
    if platform.system() != "Linux":
        return None  # internal host tests; public mutation requires Linux
    return digest(Path("/proc/sys/kernel/random/boot_id").read_bytes())


def process_group_members(group):
    members = []
    for count, entry in enumerate(Path("/proc").iterdir()):
        if count >= 16384:
            raise ControlError("PROCESS_BOUND")
        if not entry.name.isdigit():
            continue
        try:
            raw = (entry / "stat").read_text()
            fields = raw[raw.rfind(") ") + 2:].split()
            if len(fields) < 20:
                raise ControlError("PROCESS_IDENTITY")
            if fields[0] != "Z" and int(fields[2]) == group:
                members.append(int(entry.name))
        except FileNotFoundError:
            continue
    return members


def stop_launchers(root, value):
    paths = set()
    for record in value["entries"][ACTIVE].values():
        if record:
            accepted = decode(read(root / STATE / "tuple" / record["sha256"])[0])
            release = accepted["release"]
            if not re.fullmatch(r"[0-9a-f]{64}", release):
                raise ControlError("JOURNAL_INVALID")
            paths.add(str(root / RELEASES / release / "templates/S23xray-direct"))
    for count, entry in enumerate(Path("/proc").iterdir()):
        if count >= 16384:
            raise ControlError("PROCESS_BOUND")
        if not entry.name.isdigit():
            continue
        try:
            cmd = (entry / "cmdline").read_bytes().rstrip(b"\0").split(b"\0")
            if len(cmd) != 3 or cmd[0] not in (b"sh", b"/bin/sh") or cmd[1] not in {p.encode() for p in paths} or cmd[2] not in (b"start", b"restart", b"stop"):
                continue
            identity = epoch(int(entry.name))
            if identity is None:
                continue
            expected = Path("/bin/sh").stat()
            if identity[2:] != (expected.st_dev, expected.st_ino) or os.getpgid(identity[0]) != identity[0]:
                raise ControlError("LAUNCHER_IDENTITY_UNPROVEN")
            if epoch(identity[0]) == identity:
                os.killpg(identity[0], signal.SIGKILL)
            deadline = time.monotonic() + 5
            while process_group_members(identity[0]) and time.monotonic() < deadline:
                time.sleep(0.05)
            if process_group_members(identity[0]):
                raise ControlError("LAUNCHER_EXIT_UNPROVEN")
        except (FileNotFoundError, ProcessLookupError):
            continue


def clear_launcher_lock(root, value):
    directory = root / "var/run/xray-direct.lock"
    try:
        meta = directory.lstat()
    except FileNotFoundError:
        return
    chain(root, directory / "owner")
    if not stat.S_ISDIR(meta.st_mode) or meta.st_uid != os.geteuid() or meta.st_mode & 0o077:
        raise ControlError("LAUNCHER_LOCK_UNPROVEN")
    entries = list(directory.iterdir())
    if len(entries) > 4:
        raise ControlError("LAUNCHER_LOCK_UNPROVEN")
    for item in entries:
        if item.name != "owner" and not re.fullmatch(r"(?:owner|xray-direct\.pid)\.[0-9]+", item.name):
            raise ControlError("LAUNCHER_LOCK_UNPROVEN")
        data, mode = read(item, 128)
        if mode != 0o600:
            raise ControlError("LAUNCHER_LOCK_UNPROVEN")
        if item.name == "owner" and value["boot_epoch"] == boot_identity():
            fields = data.split()
            if len(fields) != 2 or not all(f.isdigit() for f in fields):
                raise ControlError("LAUNCHER_LOCK_UNPROVEN")
            current = epoch(int(fields[0]))
            if current is not None and current[1] == fields[1].decode():
                raise ControlError("LAUNCHER_OWNER_ALIVE")
    for item in entries:
        remove(root, item)
    directory.rmdir()
    sync(directory.parent)


def stop(root, hashes):
    """Find orphan starts too; signal only exact epochs of accepted executables."""
    pending = load_journal(root) if os.path.lexists(root / JOURNAL) else None
    if pending:
        stop_launchers(root, pending)
    wanted = [str(root / "sbin/xray"), "run", "-confdir", str(root / "etc/xray/configs")]
    found = []
    for count, entry in enumerate(Path("/proc").iterdir()):
        if count >= 16384:
            raise ControlError("PROCESS_BOUND")
        if not entry.name.isdigit():
            continue
        try:
            cmd = (entry / "cmdline").read_bytes()
            if cmd.rstrip(b"\0").split(b"\0") != [s.encode() for s in wanted]:
                continue
            before = epoch(int(entry.name))
            # /proc/exe intentionally follows the kernel's executable reference.
            with (entry / "exe").open("rb") as stream:
                data = stream.read(LIMIT + 1)
            if len(data) > LIMIT or digest(data) not in hashes or before is None or epoch(int(entry.name)) != before:
                raise ControlError("PROCESS_IDENTITY")
            found.append(before)
        except (FileNotFoundError, ProcessLookupError):
            continue
    for identity in found:
        if epoch(identity[0]) == identity:
            os.kill(identity[0], signal.SIGTERM)
    deadline = time.monotonic() + 12
    for identity in found:
        while epoch(identity[0]) == identity and time.monotonic() < deadline:
            time.sleep(0.05)
        if epoch(identity[0]) == identity:
            os.kill(identity[0], signal.SIGKILL)
    deadline = time.monotonic() + 5
    for identity in found:
        while epoch(identity[0]) == identity and time.monotonic() < deadline:
            time.sleep(0.05)
        if epoch(identity[0]) == identity:
            raise ControlError("STOP_UNPROVEN")
    # Rescan at the next caller check; raw launchers are excluded by global lock.
    remove(root, root / "var/run/xray-direct.pid")
    if pending:
        clear_launcher_lock(root, pending)
    return found

def active(root):
    value = decode(read(root / ACTIVE, 1024 * 1024)[0])
    if (not isinstance(value, dict) or set(value) != {"schema", "release", "files", "sequence", "version", "storage", "provenance", "binary_sha256"}
            or type(value["schema"]) is not int or value["schema"] != 1
            or not isinstance(value["release"], str) or not re.fullmatch(r"[0-9a-f]{64}", value["release"])
            or type(value["sequence"]) is not int or not 0 <= value["sequence"] < 2**63
            or not isinstance(value["version"], str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value["version"])
            or not isinstance(value["binary_sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", value["binary_sha256"])
            or not isinstance(value["storage"], dict) or set(value["storage"]) != {"device", "major", "minor", "filesystem_id"}
            or not isinstance(value["provenance"], dict) or set(value["provenance"]) != {"source_commit", "package_sha256", "xray_version", "xray_archive_sha256"}):
        raise ControlError("ACTIVE_INVALID")
    if digest(read(root / "sbin/xray")[0]) != value["binary_sha256"]:
        raise ControlError("BINARY_DRIFT")
    generation = root / RELEASES / value["release"]
    verify_tree(generation, value["files"])
    return value, generation

def verify_tree(directory, files):
    if not isinstance(files, dict) or not 1 <= len(files) <= MAX_FILES:
        raise ControlError("TREE_INVALID")
    actual = set()
    for count, path in enumerate(directory.rglob("*")):
        if count >= MAX_FILES * 4:
            raise ControlError("TREE_BOUND")
        if path.is_symlink():
            raise ControlError("TREE_INVALID")
        if path.is_dir():
            continue
        name = path.relative_to(directory).as_posix()
        actual.add(name)
    if actual != set(files):
        raise ControlError("TREE_DRIFT")
    for name, record in files.items():
        if not safe_relative(name) or not isinstance(record, dict) or set(record) != {"sha256", "size", "mode"}:
            raise ControlError("TREE_INVALID")
        chain(directory, directory / name)
        data, mode = read(directory / name, 4 * 1024 * 1024)
        if digest(data) != record["sha256"] or len(data) != record["size"] or mode != record["mode"]:
            raise ControlError("TREE_DRIFT")

def raw_init(root, generation, action):
    if active(root)[1] != generation:
        raise ControlError("GENERATION_DRIFT")
    run(["/bin/sh", str(generation / "templates/S23xray-direct"), action])

def verify(root, generation, traffic=True):
    if active(root)[1] != generation:
        raise ControlError("GENERATION_DRIFT")
    run([str(root / "bin/python3"), "-I", "-B", str(generation / "scripts/routerkit_update_candidate.py"),
         "health" if traffic else "runtime", str(root)], 150)

def writable_name(name):
    return (name in (ACTIVE, "sbin/xray", "etc/init.d/S23xray-direct", "etc/init.d/S24xray",
                     "etc/cron.d/routerkit-subscription", "etc/routerkit/subscription/source.json",
                     "etc/routerkit/routing-overrides.json", "etc/routerkit/routerkit-local-endpoints.json", "etc/routerkit/update-trust.json")
            or name.startswith("etc/xray/configs/") and len(PurePosixPath(name).parts) == 4
            or name.startswith("lib/routerkit/subscription/") and len(PurePosixPath(name).parts) == 4)

def checkpoint(root, before, after, *, was_running):
    """All blobs durable before write-ahead journal, no active writes here."""
    directory = root / STATE / "tuple"
    if directory.exists():
        raise ControlError("CHECKPOINT_OCCUPIED")
    mkdir(root, directory)
    value = {"schema": 1, "phase": "prepared", "was_running": was_running, "boot_epoch": boot_identity(), "entries": {}}
    for name in sorted(set(before) | set(after)):
        if not writable_name(name) or not safe_relative(name):
            raise ControlError("JOURNAL_PATH")
        entry = {}
        for side, mapping in (("before", before), ("after", after)):
            item = mapping.get(name)
            if item is None:
                entry[side] = None
                continue
            data, mode = item
            h = digest(data)
            blob = directory / h
            if not blob.exists():
                publish(root, blob, data)
            entry[side] = {"sha256": h, "mode": mode}
        value["entries"][name] = entry
    publish(root, root / JOURNAL, encode(value))
    return value

def load_journal(root):
    return validate_journal(root, decode(read(root / JOURNAL, 1024 * 1024)[0]))


def validate_journal(root, value):
    if (set(value) != {"schema", "phase", "was_running", "entries", "boot_epoch"} or value["schema"] != 1
            or value["phase"] not in ("prepared", "mutating", "committed")
            or type(value["was_running"]) is not bool or value["boot_epoch"] is not None and (not isinstance(value["boot_epoch"], str) or not re.fullmatch(r"[0-9a-f]{64}", value["boot_epoch"]))
            or not isinstance(value["entries"], dict)
            or not 1 <= len(value["entries"]) <= MAX_FILES):
        raise ControlError("JOURNAL_INVALID")
    if not {ACTIVE, "sbin/xray", "etc/init.d/S23xray-direct"}.issubset(value["entries"]):
        raise ControlError("JOURNAL_INVALID")
    for name, entry in value["entries"].items():
        if not writable_name(name) or not safe_relative(name) or not isinstance(entry, dict) or set(entry) != {"before", "after"}:
            raise ControlError("JOURNAL_INVALID")
        for record in entry.values():
            if record is None:
                continue
            if (not isinstance(record, dict) or set(record) != {"sha256", "mode"}
                    or not isinstance(record["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", record["sha256"])
                    or type(record["mode"]) is not int or record["mode"] not in (0o600, 0o644, 0o700, 0o755)):
                raise ControlError("JOURNAL_INVALID")
            if digest(read(root / STATE / "tuple" / record["sha256"])[0]) != record["sha256"]:
                raise ControlError("CHECKPOINT_CORRUPT")
    return value

def validate_current(root, value):
    for name, entry in value["entries"].items():
        chain(root, root / name)
        current = optional(root / name)
        acceptable = [(None if r is None else (r["sha256"], r["mode"])) for r in entry.values()]
        # Quiescence has only these extra states; never accept arbitrary content.
        if name == "etc/cron.d/routerkit-subscription":
            acceptable.append(None)
        if name in ("etc/init.d/S23xray-direct", "etc/init.d/S24xray"):
            acceptable += [(r["sha256"], r["mode"] & ~0o111) for r in entry.values() if r]
        observed = None if current is None else (digest(current[0]), current[1])
        if observed not in acceptable:
            raise ControlError("TUPLE_DRIFT")

def write_side(root, value, side, *, schedules=True, only_schedules=False):
    for name, entry in sorted(value["entries"].items(), key=lambda item: (item[0] == ACTIVE, item[0])):
        if only_schedules and name not in ("etc/init.d/S23xray-direct", "etc/init.d/S24xray", "etc/cron.d/routerkit-subscription"):
            continue
        if not schedules and name == "etc/cron.d/routerkit-subscription":
            continue
        record = entry[side]
        if record is None:
            remove(root, root / name)
        else:
            mode = record["mode"]
            if not schedules and name in ("etc/init.d/S23xray-direct", "etc/init.d/S24xray"):
                mode &= ~0o111
            publish(root, root / name, read(root / STATE / "tuple" / record["sha256"])[0], mode)

def quiesce(root, value):
    name = "etc/cron.d/routerkit-subscription"
    if name in value["entries"]:
        remove(root, root / name)
    for name in ("etc/init.d/S23xray-direct", "etc/init.d/S24xray"):
        item = optional(root / name)
        if item:
            publish(root, root / name, item[0], item[1] & ~0o111)

def recover(root, *, boot=False):
    if not os.path.lexists(root / JOURNAL):
        return False
    value = load_journal(root)
    validate_current(root, value)  # no mutations before complete hash/drift proof
    if str(root) == "/opt":
        record = value["entries"][ACTIVE]["before"]
        storage = decode(read(root / STATE / "tuple" / record["sha256"])[0])["storage"]
        if require_target(root, storage["device"]) != storage:
            raise ControlError("STORAGE_IDENTITY_MISMATCH")
    quiesce(root, value)
    hashes = {r["sha256"] for r in value["entries"]["sbin/xray"].values() if r}
    stop(root, hashes)
    side = "after" if value["phase"] == "committed" else "before"
    write_side(root, value, side, schedules=False)
    accepted, generation = active(root)  # verify coherent recovered code before imports
    if not boot and value["was_running"]:
        raw_init(root, generation, "start")
        verify(root, generation, traffic=False)
    write_side(root, value, side, schedules=True, only_schedules=True)
    if not boot:
        run([str(root / "bin/python3"), "-I", "-B", str(generation / "scripts/routerkit_update_candidate.py"), "schedule", str(root)], 30)
    # Verify byte-for-byte including modes; fsync all restored data before retiring.
    for name, entry in value["entries"].items():
        item, record = optional(root / name), entry[side]
        if (None if item is None else (digest(item[0]), item[1])) != (None if record is None else (record["sha256"], record["mode"])):
            raise ControlError("RESTORE_UNPROVEN")
    publish(root, root / STATE / "previous.json", encode(value))
    remove(root, root / JOURNAL)
    return True

def raw_service_path(root, default):
    """Nested library helpers run the reviewed raw launcher under their lock."""
    item = optional(root / "etc/init.d/S23xray-direct")
    if item and item[0] == S23:
        key = (os.getpid(), threading.get_ident(), str(root))
        if key not in _HELD:
            raise ControlError("MUTATION_LOCK_REQUIRED")
        return active(root)[1] / "templates/S23xray-direct"
    return default

def dispatch(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    root = Path("/opt")
    if not argv:
        raise ControlError("COMMAND_REQUIRED", 2)
    mode = argv.pop(0)
    # CLI check/plan/status remain read-only and safe even on workstations.
    if mode == "cli" and argv[:1] == ["update"] and argv[1:2] in (["check"], ["plan"], ["status"]):
        if os.path.lexists(root / JOURNAL):
            if argv[1] == "status":
                print('{"schema":"routerkit.update-status.v1","result":"RECOVERY_REQUIRED","stage":"recovery"}')
                return 0
            raise ControlError("RECOVERY_REQUIRED")
        accepted, generation = active(root)
    else:
        require_target(root)
        with locked(root):
            recover(root, boot=mode == "boot")
            accepted, generation = active(root)
            if require_target(root, accepted["storage"]["device"]) != accepted["storage"]:
                raise ControlError("STORAGE_IDENTITY_MISMATCH")
            if mode == "boot":
                return 0
            if mode == "service":
                if len(argv) != 1 or argv[0] not in ("start", "stop", "restart", "status"):
                    raise ControlError("SERVICE_ACTION", 2)
                raw_init(root, generation, argv[0])
                return 0
    if mode != "cli":
        raise ControlError("COMMAND_INVALID", 2)
    # Read-only dispatch releases no mutation lock into child processes. Every
    # owning writer acquires it itself and refuses an outstanding journal.
    env = {"PATH": "/opt/sbin:/opt/bin:/usr/sbin:/usr/bin:/sbin:/bin", "HOME": "/opt", "PYTHONDONTWRITEBYTECODE": "1"}
    env.update({k: v for k, v in os.environ.items() if k.startswith("ROUTERKIT_")})
    # The public worker wrapper re-enters this recovery guard. Terminate a
    # guarded subscription dispatch at its implementation, never at routerkit.py
    # (which delegates to that same public wrapper).
    entry = "routerkit.py"
    if argv[:1] == ["subscription"]:
        entry = "routerkit_subscription.py"
        argv = argv[1:]
    os.execve(str(root / "bin/python3"), [str(root / "bin/python3"), "-I", "-B", str(generation / "scripts" / entry)] + argv, env)

def main():
    try:
        return dispatch()
    except ControlError as exc:
        print(json.dumps({"schema": "routerkit.update-status.v1", "result": exc.code}), file=sys.stderr)
        return exc.exit_code
    except (OSError, ValueError, TypeError, KeyError):
        print('{"schema":"routerkit.update-status.v1","result":"UNPROVEN"}', file=sys.stderr)
        return 3

if __name__ == "__main__":
    sys.modules["routerkit_control"] = sys.modules[__name__]
    raise SystemExit(main())
