"""Offline, pinned Entware seed construction. Never executes target files.

The lock authenticates downloaded bytes to reviewed source; it is not a release
authority. A separately provisioned Ed25519 envelope is required for delivery.
No permanent keys, moving feeds, package manager update, SSH or network changes.
"""
from __future__ import annotations
import hashlib
import io
import json
import posixpath
import gzip
from pathlib import Path, PurePosixPath
import re
import tarfile
import urllib.request

MAX_ARCHIVE = 64 * 1024 * 1024
MAX_EXPANDED = 192 * 1024 * 1024
DOMAIN = b"RouterKit offline seed v1\x00"
BOOTSTRAP_PATHS = {name: 'etc/routerkit-seed/' + name for name in ('start', 'install.sh', 'finish.py')}
BOOTSTRAP_PATHS.update({'ndmc': 'bin/ndmc', 'initrc': 'etc/initrc', 'S21routerkit-seed': 'etc/init.d/S21routerkit-seed'})
SERVICE_APPLETS = ('pidof', 'expr', 'sleep', 'logger', 'killall')
OPKG_CONF = b"dest root /\nlists_dir ext /opt/var/opkg-lists\narch all 100\narch aarch64-3.10 150\narch aarch64-3.10_kn 200\n"


class SeedError(Exception):
    pass


def need(condition, code):
    if not condition:
        raise SeedError(code)


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(data):
    def pairs(items):
        d = {}
        for k, v in items:
            need(k not in d, "SEED_DUPLICATE_KEY")
            d[k] = v
        return d
    need(len(data) <= 128 * 1024, "SEED_METADATA_BOUND")
    try:
        return json.loads(data, object_pairs_hook=pairs)
    except (ValueError, UnicodeError):
        raise SeedError("SEED_METADATA_INVALID") from None


def lock_validate(value):
    need(isinstance(value, dict) and value.get("schema") == "routerkit.entware-lock.v1"
         and value.get("target") == "aarch64-k3.10", "SEED_LOCK_INVALID")
    packages = value.get("packages")
    need(isinstance(packages, list) and 1 <= len(packages) <= 128, "SEED_CLOSURE_INVALID")
    by_name = {}
    for p in packages:
        need(isinstance(p, dict) and set(p) == {"name", "version", "architecture", "filename", "url", "sha256", "size", "depends", "provides"}, "SEED_PACKAGE_INVALID")
        need(re.fullmatch(r"[a-z0-9+-]{1,64}", p["name"]) and p["name"] not in by_name
             and p["architecture"] in ("all", "aarch64-3.10", "aarch64-3.10_kn")
             and re.fullmatch(r"[A-Za-z0-9_+.~-]+\.ipk", p["filename"])
             and isinstance(p["version"], str) and 0 < len(p["version"]) <= 80
             and isinstance(p["depends"], list) and isinstance(p["provides"], list), "SEED_PACKAGE_INVALID")
        need(p["url"] in ("https://bin.entware.net/aarch64-k3.10/" + p["filename"],
                           "https://bin.entware.net/aarch64-k3.10/keenetic/" + p["filename"]), "SEED_DESTINATION_DENIED")
        record_validate(p)
        by_name[p["name"]] = p
    providers = value.get("providers")
    need(isinstance(providers, dict) and len(providers) <= 16, "SEED_PROVIDER_INVALID")
    for virtual, name in providers.items():
        need(name in by_name and virtual in by_name[name]["provides"], "SEED_PROVIDER_INVALID")
    seen = set()
    def visit(name):
        name = providers.get(name, name)
        need(name in by_name, "SEED_DEPENDENCY_MISSING")
        if name in seen:
            return
        seen.add(name)
        for dep in by_name[name]["depends"]:
            need(isinstance(dep, str) and re.fullmatch(r"[a-z0-9+-]{1,64}", dep), "SEED_DEPENDENCY_AMBIGUOUS")
            visit(dep)
    need(isinstance(value.get("roots"), list) and value["roots"], "SEED_CLOSURE_INVALID")
    for root in value["roots"]:
        visit(root)
    need(seen == set(by_name), "SEED_CLOSURE_NOT_EXACT")
    need(sum(p["size"] for p in packages) < MAX_ARCHIVE, "SEED_CLOSURE_BOUND")
    installer = value.get("installer", {})
    need(installer.get("url") == "https://bin.entware.net/aarch64-k3.10/installer/aarch64-installer.tar.gz", "SEED_DESTINATION_DENIED")
    record_validate(installer)
    helper = value.get("native_helper", {})
    need(helper.get("path") == "/bin/ndmc" and helper.get("evidence") == "static-firmware-only", "SEED_NATIVE_HELPER_INVALID")
    record_validate(helper)
    support = value.get('service_support')
    if 'cron' in by_name:
        need(isinstance(support, dict) and set(support) == {'package', 'files'}, 'SEED_SERVICE_SUPPORT_REQUIRED')
        package = support['package']
        need(isinstance(package, dict) and set(package) == set(packages[0])
             and package['name'] == 'opt-ndmsv2' and package['architecture'] == 'aarch64-3.10_kn'
             and isinstance(package['version'], str) and re.fullmatch(r'[A-Za-z0-9_+.~-]{1,80}', package['version'])
             and isinstance(package['filename'], str) and re.fullmatch(r'[A-Za-z0-9_+.~-]+\.ipk', package['filename'])
             and package['filename'] == 'opt-ndmsv2_' + package['version'] + '_aarch64-3.10_kn.ipk'
             and package['url'] == 'https://bin.entware.net/aarch64-k3.10/keenetic/' + package['filename']
             and isinstance(package['depends'], list) and isinstance(package['provides'], list), 'SEED_SERVICE_SUPPORT_INVALID')
        record_validate(package)
        files = support['files']
        need(isinstance(files, dict) and set(files) == {'etc/init.d/rc.func'}, 'SEED_SERVICE_SUPPORT_INVALID')
        entry = files['etc/init.d/rc.func']
        need(isinstance(entry, dict) and set(entry) == {'source', 'sha256', 'size', 'mode'}
             and entry['source'] == 'opt/etc/init.d/rc.func' and entry['mode'] == 0o644, 'SEED_SERVICE_SUPPORT_INVALID')
        record_validate(entry)
    else:
        need(support is None, 'SEED_SERVICE_SUPPORT_INVALID')
    return value


def artifact_records(lock):
    """Install closure plus separately pinned, never-installed support source."""
    lock_validate(lock)
    return [lock['installer'], *lock['packages'], *([lock['service_support']['package']] if 'service_support' in lock else [])]


def support_files(lock, data):
    support = lock['service_support']
    extracted = ipk(data, support['package'])
    result = {}
    for destination, record in support['files'].items():
        entry = extracted.get(record['source'])
        need(entry is not None and entry[0] == 'file' and entry[3] == record['mode'], 'SEED_SERVICE_SUPPORT_INVALID')
        checked(entry[1], record)
        result[destination] = entry
    return result


def service_closure(lock, files):
    """Verify the real pinned service's unconditional file/command dependencies."""
    if not any(p['name'] == 'cron' for p in lock['packages']):
        return
    service = files.get('opt/etc/init.d/S10cron')
    need(service is not None and service[0] == 'file' and sha(service[1]) == lock['cron_init_sha256'], 'SEED_CRON_PIN_MISMATCH')
    sources = re.findall(rb'^\s*\.\s+(/opt/[^\s;]+)\s*$', service[1], re.M)
    need(sources == [b'/opt/etc/init.d/rc.func'], 'SEED_SERVICE_SCHEMA_CHANGED')
    for source in sources:
        entry = files.get(source.decode().lstrip('/'))
        need(entry is not None and entry[0] == 'file' and entry[1], 'SEED_SERVICE_DEPENDENCY_MISSING')
        record = lock['service_support']['files'][source.decode()[len('/opt/'):]]
        checked(entry[1], record)
        need(entry[3] == record['mode'], 'SEED_SERVICE_SUPPORT_INVALID')
    for name in SERVICE_APPLETS:
        entry = files.get('opt/bin/' + name)
        need(entry is not None and entry[0] == 'link' and entry[2] == 'busybox', 'SEED_SERVICE_COMMAND_MISSING')
    need(files.get('opt/etc/opkg.conf', (None, b''))[1] == OPKG_CONF, 'SEED_OPKG_CONFIG_INVALID')


def validate_closure(lock, files):
    """Seed-relative entries to checked IPKs and the final /opt service view.

    Shared by build, offline reconstruction and GUI pre-confirmation checks.
    The support IPK is provenance only; its unrelated files/hooks are not merged.
    """
    lock_validate(lock)
    artifacts = {}
    installed = {'opt/' + name: entry for name, entry in files.items()}
    for record in lock['packages']:
        entry = files.get('lib/routerkit-seed/packages/' + record['filename'])
        need(entry is not None and entry[0] == 'file', 'SEED_CLOSURE_INCOMPLETE')
        installed.update(ipk(entry[1], record))
        artifacts[record['sha256']] = entry[1]
    if 'service_support' in lock:
        package = lock['service_support']['package']
        entry = files.get('lib/routerkit-seed/support/' + package['filename'])
        need(entry is not None and entry[0] == 'file', 'SEED_SERVICE_SUPPORT_REQUIRED')
        for name, expected in support_files(lock, entry[1]).items():
            need(files.get(name) == expected, 'SEED_SERVICE_DEPENDENCY_MISSING')
        artifacts[package['sha256']] = entry[1]
    service_closure(lock, installed)
    return artifacts


def record_validate(p):
    need(isinstance(p.get("sha256"), str) and re.fullmatch(r"[a-f0-9]{64}", p["sha256"])
         and type(p.get("size")) is int and 0 < p["size"] < MAX_ARCHIVE, "SEED_PIN_INVALID")


def checked(data, record):
    need(len(data) == record["size"] and sha(data) == record["sha256"], "SEED_HASH_MISMATCH")
    return data


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kw):
        raise SeedError("SEED_REDIRECT_DENIED")


def download(record):
    # Numeric host/DNS destination policy remains the existing runtime owner's
    # responsibility. This build-only fetch is restricted to one public vendor.
    record_validate(record)
    need(record["url"].startswith("https://bin.entware.net/aarch64-k3.10/"), "SEED_DESTINATION_DENIED")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(record["url"], timeout=25) as response:
            need(response.status == 200 and response.headers.get("Content-Encoding") in (None, "identity"), "SEED_DOWNLOAD_REJECTED")
            return checked(response.read(record["size"] + 1), record)
    except (OSError, ValueError):
        raise SeedError("SEED_DOWNLOAD_FAILED") from None


def members(data, *, opt_links=False):
    """Inspect before extraction. Normalize only the official leading './'."""
    need(len(data) <= MAX_ARCHIVE, "SEED_ARCHIVE_BOUND")
    result = {}
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            total = 0
            for m in tar:
                name = m.name
                while name.startswith("./"):
                    name = name[2:]
                if name in ("", ".") and m.isdir():
                    continue
                p = PurePosixPath(name)
                need(not p.is_absolute() and p.as_posix() == name.rstrip("/")
                     and all(x not in (".", "..", "") for x in p.parts)
                     and "\\" not in name and len(name) <= 240 and all(32 <= ord(c) < 127 for c in name)
                     and name.rstrip("/") not in result, "SEED_UNSAFE_ARCHIVE")
                need(m.isdir() or m.isfile() or m.issym(), "SEED_UNSAFE_ARCHIVE")
                need(not m.mode & 0o7000 and 0 <= m.size <= MAX_ARCHIVE, "SEED_UNSAFE_ARCHIVE")
                total += m.size
                need(total <= MAX_EXPANDED and len(result) < 10000, "SEED_ARCHIVE_BOUND")
                target = m.linkname if m.issym() else None
                if target is not None:
                    if opt_links and target.startswith("/opt/") and name.startswith("opt/"):
                        target = posixpath.relpath(target[1:], str(p.parent))
                    # Absolute /opt links in vendor IPKs are not followed here.
                    q = PurePosixPath(target)
                    resolved = posixpath.normpath(posixpath.join(str(p.parent), target))
                    need(not q.is_absolute() and resolved not in ("..", ".") and not resolved.startswith("../")
                         and "\\" not in target and all(32 <= ord(c) < 127 for c in target), "SEED_UNSAFE_LINK")
                content = tar.extractfile(m).read() if m.isfile() else b""
                result[name.rstrip("/")] = ("dir" if m.isdir() else "link" if m.issym() else "file", content, target, m.mode)
    except (tarfile.TarError, OSError):
        raise SeedError("SEED_ARCHIVE_INVALID") from None
    # No file may be extracted through another member's symlink.
    for name in result:
        need(all(result.get(str(p), ("dir",))[0] == "dir" for p in PurePosixPath(name).parents if str(p) != "."), "SEED_UNSAFE_LINK")
    return result


def ipk(data, record):
    checked(data, record)
    outer = members(data)
    need(set(outer) == {"debian-binary", "control.tar.gz", "data.tar.gz"}
         and outer["debian-binary"][1] == b"2.0\n", "SEED_IPK_INVALID")
    control = members(outer["control.tar.gz"][1])
    try:
        fields = dict(line.split(": ", 1) for line in control["control"][1].decode().splitlines()
                      if ": " in line and not line.startswith(" "))
    except (KeyError, UnicodeError, ValueError):
        raise SeedError("SEED_IPK_INVALID") from None
    need(fields.get("Package") == record["name"] and fields.get("Version") == record["version"]
         and fields.get("Architecture") == record["architecture"]
         and [d.strip() for d in fields.get("Depends", "").split(",") if d.strip()] == record["depends"], "SEED_IPK_IDENTITY_MISMATCH")
    files = members(outer["data.tar.gz"][1], opt_links=True)
    need(all(n == "opt" or n.startswith("opt/") for n in files), "SEED_IPK_DESTINATION_DENIED")
    return files


def archive(files):
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name, (kind, data, target, mode) in sorted(files.items()):
            m = tarfile.TarInfo(name)
            m.mode = mode
            if kind == "link":
                m.type, m.linkname = tarfile.SYMTYPE, target
            elif kind == "dir":
                m.type = tarfile.DIRTYPE
            else:
                m.size = len(data)
            tar.addfile(m, io.BytesIO(data) if kind == "file" else None)
    return gzip.compress(output.getvalue(), mtime=0)


def build(lock, artifacts, scripts, public_runtime=None, runtime_capsule=None, source_commit=None):
    """artifacts maps pinned SHA256 to bytes; returns an unsigned seed candidate."""
    lock_validate(lock)
    initial = members(checked(artifacts[lock["installer"]["sha256"]], lock["installer"]))
    files = {}
    for name, entry in initial.items():
        if name in ("bin/busybox", "bin/opkg") or name.startswith("lib/") and "/" not in name[4:]:
            kind, data, target, mode = entry
            # Busybox links outside lib are supplied narrowly below.
            if kind == "link":
                need(target in initial or "lib/" + target in initial, "SEED_BOOT_LIBRARY_MISSING")
            files[name] = (kind, data, target, 0o755 if kind == "dir" or mode & 0o111 else 0o644)
    for name in ("bin/busybox", "bin/opkg", "lib/ld-2.27.so"):
        need(name in files and files[name][1][:4] == b"\x7fELF"
             and files[name][1][18:20] == b"\xb7\x00", "SEED_ARM64_REQUIRED")
    files["bin/sh"] = ("link", b"", "busybox", 0o777)
    for name in SERVICE_APPLETS if 'service_support' in lock else ():
        need(initial.get('bin/' + name, (None, b'', None))[:3] == ('link', b'', 'busybox'), 'SEED_SERVICE_COMMAND_MISSING')
        files['bin/' + name] = ('link', b'', 'busybox', 0o777)
    # NO vendor bin/install, doinstall, HTTP opkg.conf, passwd or SSH keys.
    for p in lock["packages"]:
        data = checked(artifacts[p["sha256"]], p)
        files["lib/routerkit-seed/packages/" + p["filename"]] = ("file", data, None, 0o600)
    if 'service_support' in lock:
        package = lock['service_support']['package']
        data = checked(artifacts[package['sha256']], package)
        files.update(support_files(lock, data))
        # This IPK is provenance input only, outside the install glob. Its boot,
        # account, profile and other payloads are never installed or extracted.
        files['lib/routerkit-seed/support/' + package['filename']] = ('file', data, None, 0o600)
    for name in ("start", "install.sh", "finish.py"):
        files["etc/routerkit-seed/" + name] = ("file", scripts[name], None, 0o700)
    files["bin/ndmc"] = ("file", scripts["ndmc"], None, 0o700)
    files["etc/initrc"] = ("file", scripts["initrc"], None, 0o700)
    files["etc/init.d/S21routerkit-seed"] = ("file", scripts["S21routerkit-seed"], None, 0o600)
    files["etc/routerkit-seed/lock.json"] = ("file", encode(lock), None, 0o600)
    checks = "".join(p["sha256"] + "  " + p["filename"] + "\n" for p in lock["packages"])
    files["etc/routerkit-seed/packages.sha256"] = ("file", checks.encode(), None, 0o600)
    files["etc/routerkit-seed/opkg.conf"] = ("file", OPKG_CONF, None, 0o600)
    files['etc/opkg.conf'] = ('file', OPKG_CONF, None, 0o600)
    files["etc/profile"] = ("file", b"# RouterKit seed: no network or service startup\n", None, 0o600)
    if public_runtime is not None:
        need(source_commit is not None and re.fullmatch(r"[a-f0-9]{40}", source_commit), "SEED_SOURCE_PIN_REQUIRED")
        for name, data in public_runtime.items():
            need(re.fullmatch(r"scripts/[A-Za-z0-9_-]+\.(py|sh)", name)
                 or name.startswith(("templates/", "manifests/", "routing/services/", "assets/panel/")), "SEED_RUNTIME_PATH_REJECTED")
            need(".." not in PurePosixPath(name).parts and " 2." not in name, "SEED_RUNTIME_PATH_REJECTED")
            files["lib/routerkit-seed/runtime/" + name] = ("file", data, None, 0o600)
        files["etc/routerkit-seed/source-commit"] = ("file", source_commit.encode(), None, 0o600)
    if runtime_capsule is not None:
        need(public_runtime is not None and set(runtime_capsule) == {"release.json", "release.sig", "routerkit.tar", "trust.json"}, "SEED_RUNTIME_CAPSULE_INVALID")
        for name, data in runtime_capsule.items():
            need(len(data) <= MAX_ARCHIVE, "SEED_ARCHIVE_BOUND")
            files["etc/routerkit-seed/capsule/" + name] = ("file", data, None, 0o600)
    validate_closure(lock, files)
    result = archive(files)
    need(len(result) <= MAX_ARCHIVE, "SEED_ARCHIVE_BOUND")
    return result


def verify(metadata, signature, data, trust, *, source_commit, lock_sha256):
    """Purpose-separated Ed25519, explicit out-of-band raw public key only."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from cryptography.exceptions import InvalidSignature
    need(len(metadata) <= 128 * 1024 and len(signature) == 64 and isinstance(trust, dict) and trust, "SEED_AUTHORITY_REQUIRED")
    value = load(metadata)
    base = {"schema", "key_id", "source_commit", "target", "archive", "lock_sha256", "files", "acceptance"}
    need(isinstance(value, dict) and (value.get("schema") == "routerkit.seed.v1" and set(value) == base
         or value.get("schema") == "routerkit.seed.v2" and set(value) == base | {"native_contract"})
         and value["target"] == "linux-arm64"
         and value["source_commit"] == source_commit and re.fullmatch(r"[a-f0-9]{40}", source_commit), "SEED_MANIFEST_INVALID")
    key = trust.get(value["key_id"])
    need(isinstance(key, bytes) and len(key) == 32, "SEED_AUTHORITY_REQUIRED")
    try:
        Ed25519PublicKey.from_public_bytes(key).verify(signature, DOMAIN + metadata)
    except (InvalidSignature, ValueError):
        raise SeedError("SEED_SIGNATURE_INVALID") from None
    record_validate(value["archive"])
    checked(data, value["archive"])
    files = members(data)
    observed = {n: {"kind": k, "sha256": sha(d), "target": t, "mode": m} for n, (k, d, t, m) in files.items()}
    need(observed == value["files"], "SEED_CONTENT_MISMATCH")
    lock_data = files.get("etc/routerkit-seed/lock.json", (None, b""))[1]
    need(sha(lock_data) == value["lock_sha256"] == lock_sha256, "SEED_LOCK_MISMATCH")
    lock_validate(load(lock_data))
    need(isinstance(value["acceptance"], list) and len(value["acceptance"]) <= 64, "SEED_ACCEPTANCE_INVALID")
    return VerifiedSeed(value, data)


class VerifiedSeed:
    evidence = "source"
    def __init__(self, metadata, data):
        self.metadata, self.data = metadata, data

    def eligible(self, exact_target, operation):
        if self.metadata.get("schema") == "routerkit.seed.v2":
            fields = ("model", "title", "release", "firmware_release", "sandbox", "arch")
            need(isinstance(exact_target, dict) and all(k in exact_target for k in fields), "SEED_TARGET_INVALID")
            exact_target = {k: exact_target[k] for k in fields}
        need({"target": exact_target, "operation": operation, "evidence": "hardware"} in self.metadata["acceptance"], "EXACT_FIRMWARE_ACCEPTANCE_REQUIRED")
