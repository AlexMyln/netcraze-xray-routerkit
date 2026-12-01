"""Authenticated bounded release envelope; no target-code execution on inspect."""
from __future__ import annotations
import argparse
import ast
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
import time
from urllib.parse import urlsplit

from routerkit_control import ControlError, digest, encode, decode, read, safe_relative, verify_tree, ABI
from routerkit_artifact_network import download_pinned_archive

REPOSITORY = "AlexMyln/netcraze-xray-routerkit"
SCHEMA = "routerkit.release.v1"
TRUST_SCHEMA = "routerkit.update-trust.v1"
MAX_PACKAGE = 16 * 1024 * 1024
MAX_FILE = 4 * 1024 * 1024
MAX_ENTRIES = 256
# DER SubjectPublicKeyInfo, RFC 8410 Ed25519 AlgorithmIdentifier + 32-byte key.
ED25519_SPKI = bytes.fromhex("302a300506032b6570032100")
REQUIRED = {"scripts/routerkit.py", "scripts/routerkit_control.py", "scripts/routerkit_update.py",
            "scripts/routerkit_subscription.py", "scripts/routerkit_subscription_check.py",
            "scripts/routerkit_update_candidate.py", "templates/S23xray-direct", "manifests/xray-artifacts.json"}

PANEL_FILES = {"scripts/routerkit_home.py", "scripts/routerkit_home_native.py",
               "scripts/routerkit_panel.py", "scripts/routerkit_panel_boot.py",
               "assets/panel/index.html", "assets/panel/app.js", "assets/panel/style.css"}

def fail(code):
    raise ControlError(code, 1)

def release_url(url, *, channel=False):
    if not isinstance(url, str):
        fail("URL_POLICY")
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or parsed.netloc != "github.com" or parsed.query or parsed.fragment
            or not re.fullmatch(r"/" + REPOSITORY + r"/releases/download/[A-Za-z0-9._-]+/[A-Za-z0-9._-]+", parsed.path)
            or "/latest/" in parsed.path.lower()):
        fail("URL_POLICY")
    return url

def load_trust(path):
    data, mode = read(path, 16384)
    if mode & 0o077:
        fail("TRUST_PERMISSIONS")
    value = decode(data)
    if (not isinstance(value, dict) or set(value) != {"schema", "public_key_der", "fingerprint", "metadata_url", "minimum_sequence"}
            or value["schema"] != TRUST_SCHEMA or type(value["minimum_sequence"]) is not int or value["minimum_sequence"] < 1):
        fail("TRUST_INVALID")
    try:
        key = bytes.fromhex(value["public_key_der"])
    except (ValueError, TypeError):
        fail("TRUST_INVALID")
    if len(key) != 44 or not key.startswith(ED25519_SPKI) or digest(key) != value["fingerprint"]:
        fail("TRUST_INVALID")
    release_url(value["metadata_url"], channel=True)
    return value

def verify_signature(metadata, signature, trust, openssl):
    if len(signature) != 64:
        fail("SIGNATURE_INVALID")
    with tempfile.TemporaryDirectory(prefix="routerkit-signature-") as temporary:
        base = Path(temporary)
        for name, data in (("metadata", metadata), ("signature", signature), ("public.der", bytes.fromhex(trust["public_key_der"]))):
            path = base / name
            path.write_bytes(data)
            path.chmod(0o600)
        env = {"PATH": "/opt/bin:/usr/bin:/bin", "HOME": temporary, "OPENSSL_CONF": "/dev/null"}
        try:
            result = subprocess.run([str(openssl), "pkeyutl", "-verify", "-pubin", "-keyform", "DER",
                "-inkey", str(base / "public.der"), "-rawin", "-in", str(base / "metadata"),
                "-sigfile", str(base / "signature")], stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15, env=env)
        except (OSError, subprocess.TimeoutExpired):
            fail("SIGNATURE_VERIFIER_UNAVAILABLE")
        if result.returncode:
            fail("SIGNATURE_INVALID")

def validate_metadata(data, *, now=None, minimum=1):
    value = decode(data)
    if (not isinstance(value, dict) or set(value) != {"schema", "repository", "version", "sequence", "expires", "source_commit", "compatibility", "package", "files", "xray", "worker_bundle"}
            or value["schema"] != SCHEMA or value["repository"] != REPOSITORY
            or not isinstance(value["version"], str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value["version"])
            or type(value["sequence"]) is not int or value["sequence"] < minimum
            or type(value["expires"]) is not int or value["expires"] <= (int(time.time()) if now is None else now)
            or not isinstance(value["source_commit"], str) or not re.fullmatch(r"[0-9a-f]{40}", value["source_commit"])):
        fail("METADATA_INVALID_OR_EXPIRED")
    if not isinstance(value["compatibility"], dict) or any(type(value["compatibility"].get(k)) is not int for k in ("control_abi", "config_schema")) or value["compatibility"] != {"control_abi": ABI, "architecture": "linux-arm64", "config_schema": 1, "source_format": "json"}:
        fail("COMPATIBILITY_HANDOFF")
    package = value["package"]
    if (not isinstance(package, dict) or set(package) != {"url", "sha256", "size"}
            or not isinstance(package["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", package["sha256"])
            or type(package["size"]) is not int or not 1 <= package["size"] <= MAX_PACKAGE):
        fail("PACKAGE_RECORD_INVALID")
    release_url(package["url"])
    files = value["files"]
    if not isinstance(files, dict) or not REQUIRED.issubset(files) or not len(files) <= MAX_ENTRIES:
        fail("FILES_INVALID")
    if PANEL_FILES.intersection(files) and not PANEL_FILES.issubset(files):
        fail("PANEL_FILES_INCOMPLETE")
    bundle = value["worker_bundle"]
    if (not isinstance(bundle, list) or not 1 <= len(bundle) <= 32 or len(bundle) != len(set(bundle))
            or any(not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]+\.py", name) or "scripts/" + name not in files for name in bundle)
            or "routerkit-subscription.py" not in bundle):
        fail("WORKER_BUNDLE_INVALID")
    total = 0
    for name, record in files.items():
        if (not allowed_content(name) or not isinstance(record, dict) or set(record) != {"sha256", "size", "mode"}
                or not isinstance(record["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", record["sha256"])
                or type(record["size"]) is not int or not 0 < record["size"] <= MAX_FILE or type(record["mode"]) is not int or record["mode"] != 0o600):
            fail("FILES_INVALID")
        total += record["size"]
    if total > MAX_PACKAGE:
        fail("FILES_BOUND")
    # Reuse the strict repository-owned Xray artifact schema, without importing
    # anything from the untrusted candidate tree.
    import importlib.util
    spec = importlib.util.spec_from_file_location("routerkit_pinned_schema", Path(__file__).with_name("routerkit-bootstrap.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        module.validate_manifest(value["xray"])
    except module.BootstrapError:
        fail("XRAY_PIN_INVALID")
    return value

def allowed_content(name):
    if not safe_relative(name):
        return False
    return (bool(re.fullmatch(r"scripts/[A-Za-z0-9_-]+\.(py|sh)", name))
            or name in ("templates/S23xray-direct", "manifests/xray-artifacts.json")
            or bool(re.fullmatch(r"routing/services/[a-z0-9_-]+\.json", name))
            or name in ("assets/panel/index.html", "assets/panel/app.js", "assets/panel/style.css"))

def unpack(archive, value, destination):
    data, _ = read(archive, MAX_PACKAGE)
    if len(data) != value["package"]["size"] or digest(data) != value["package"]["sha256"]:
        fail("PACKAGE_HASH_INVALID")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
        seen = set()
        last_end = 0
        for index, member in enumerate(tar):
            if (index >= MAX_ENTRIES or member.name in seen or member.name not in value["files"]
                    or member.type not in (tarfile.REGTYPE, tarfile.AREGTYPE) or member.sparse is not None or member.pax_headers
                    or not allowed_content(member.name) or member.size != value["files"][member.name]["size"]):
                fail("ARCHIVE_INVALID")
            canonical = tarfile.TarInfo(member.name)
            canonical.size, canonical.mode = member.size, 0o600
            if member.offset_data != member.offset + 512 or canonical.tobuf(format=tarfile.USTAR_FORMAT) != data[member.offset:member.offset_data]:
                fail("ARCHIVE_HEADER_INVALID")
            last_end = member.offset_data + (member.size + 511) // 512 * 512
            if any(data[member.offset_data + member.size:last_end]):
                fail("ARCHIVE_PADDING_INVALID")
            seen.add(member.name)
            blob = tar.extractfile(member).read(MAX_FILE + 1)
            if digest(blob) != value["files"][member.name]["sha256"]:
                fail("MEMBER_HASH_INVALID")
            path = destination / member.name
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(blob)
            path.chmod(0o600)
        if any(data[last_end:]):
            fail("ARCHIVE_TRAILING_DATA")
        if seen != set(value["files"]):
            fail("ARCHIVE_INCOMPLETE")
    verify_tree(destination, value["files"])
    if decode(read(destination / "manifests/xray-artifacts.json")[0]) != value["xray"]:
        fail("XRAY_PIN_MISMATCH")
    if read(destination / "scripts/routerkit-subscription.py")[0] != Path(__file__).with_name("routerkit-subscription.py").read_bytes():
        fail("WORKER_ENTRYPOINT_ABI_HANDOFF")
    if read(destination / "scripts/routerkit_control.py")[0] != Path(__file__).with_name("routerkit_control.py").read_bytes():
        fail("CONTROL_ABI_HANDOFF")
    return destination

def obtain(trust, *, metadata_file=None, signature_file=None, minimum=1, openssl=None):
    openssl = openssl or shutil.which("openssl")
    if not openssl:
        fail("SIGNATURE_VERIFIER_UNAVAILABLE")
    with tempfile.TemporaryDirectory(prefix="routerkit-metadata-") as temporary:
        base = Path(temporary)
        if metadata_file:
            if not signature_file:
                fail("SIGNATURE_REQUIRED")
            data, _ = read(metadata_file, MAX_FILE)
            sig, _ = read(signature_file, 64)
        else:
            for suffix, bound in (("", MAX_FILE), (".sig", 64)):
                path = base / ("metadata" + suffix)
                url = trust["metadata_url"] + suffix
                download_pinned_archive(url, path, expected_url=url, max_archive_bytes=bound)
            data, _ = read(base / "metadata", MAX_FILE)
            sig, _ = read(base / "metadata.sig", 64)
        verify_signature(data, sig, trust, openssl)
        return validate_metadata(data, minimum=max(minimum, trust["minimum_sequence"]))

def build(source, output, *, version, sequence, expires, source_commit, package_url):
    """Unsigned reproducible public payload; signing authority stays external."""
    import check_public_data as guard
    source, output = Path(source), Path(output)
    names = sorted([p.relative_to(source).as_posix() for folder in ("scripts", "templates", "manifests", "routing/services", "assets/panel")
                    for p in ((source / folder).iterdir() if (source / folder).is_dir() else ()) if allowed_content(p.relative_to(source).as_posix())])
    files, contents = {}, {}
    for name in names:
        data, _ = read(source / name, MAX_FILE)
        if list(guard.content_findings(data)) or guard.forbidden_path(name):
            fail("PUBLIC_CONTENT_REJECTED")
        files[name] = {"sha256": digest(data), "size": len(data), "mode": 0o600}
        contents[name] = data
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    archive = output / "routerkit.tar"
    with tarfile.open(str(archive), "w", format=tarfile.USTAR_FORMAT) as tar:
        for name, data in contents.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode, info.uid, info.gid, info.mtime = len(data), 0o600, 0, 0, 0
            tar.addfile(info, io.BytesIO(data))
    archive.chmod(0o600)
    data = archive.read_bytes()
    tree = ast.parse(contents["scripts/routerkit_subscription.py"])
    declarations = [node.value for node in tree.body if isinstance(node, ast.Assign)
                    and any(isinstance(t, ast.Name) and t.id == "BUNDLE" for t in node.targets)]
    if len(declarations) != 1:
        fail("WORKER_BUNDLE_INVALID")
    bundle = list(ast.literal_eval(declarations[0]))
    value = {"schema": SCHEMA, "repository": REPOSITORY, "version": version, "sequence": sequence,
        "expires": expires, "source_commit": source_commit,
        "compatibility": {"control_abi": ABI, "architecture": "linux-arm64", "config_schema": 1, "source_format": "json"},
        "package": {"url": package_url, "sha256": digest(data), "size": len(data)}, "files": files, "worker_bundle": bundle,
        "xray": decode(contents["manifests/xray-artifacts.json"])}
    validate_metadata(encode(value))
    (output / "release.json").write_bytes(encode(value))
    (output / "release.json").chmod(0o600)
    return value

def main(argv=None):
    parser = argparse.ArgumentParser(description="Build unsigned RouterKit package; no release authority is created")
    parser.add_argument("--output", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--sequence", required=True, type=int)
    parser.add_argument("--expires", required=True, type=int)
    parser.add_argument("--package-url", required=True)
    args = parser.parse_args(argv)
    source = Path(__file__).resolve().parents[1]
    try:
        result = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=str(source), capture_output=True, check=True)
        if result.stdout:
            fail("CLEAN_SOURCE_REQUIRED")
        output = Path(args.output).resolve()
        if output == source or source in output.parents or output.exists() and any(output.iterdir()):
            fail("PRIVATE_EMPTY_OUTPUT_REQUIRED")
        import check_public_data as guard
        findings, _, _ = guard.scan(source)
        if findings:
            fail("PUBLIC_CONTENT_REJECTED")
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(source), capture_output=True, check=True).stdout.decode().strip()
        build(source, Path(args.output), version=args.version, sequence=args.sequence, expires=args.expires, source_commit=commit, package_url=args.package_url)
        print("UNSIGNED_PACKAGE_BUILT")
        return 0
    except (ControlError, OSError, ValueError, subprocess.SubprocessError):
        print("PACKAGE_BUILD_REJECTED")
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
