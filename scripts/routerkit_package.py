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
import routerkit_package_schema as schema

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
    try:
        return schema.release_url(url, channel=channel)
    except schema.PackageSchemaError as error:
        fail(str(error))

def load_trust(path):
    data, mode = read(path, 16384)
    if mode & 0o077:
        fail("TRUST_PERMISSIONS")
    try:
        return schema.validate_trust(data)
    except schema.PackageSchemaError as error:
        fail(str(error))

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
    import importlib.util
    spec = importlib.util.spec_from_file_location("routerkit_pinned_schema", Path(__file__).with_name("routerkit-bootstrap.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    def validate_xray(value):
        try:
            module.validate_manifest(value)
        except module.BootstrapError:
            raise ValueError from None
    try:
        return schema.validate_metadata(data, validate_xray=validate_xray, now=now, minimum=minimum)
    except schema.PackageSchemaError as error:
        fail(str(error))

def allowed_content(name):
    return schema.allowed_content(name)


def verify_panel_closure(files, generation):
    """Preserve complete panel-v1; require remote helper only for its importers.

    Parse authenticated source bytes without executing candidate code. Legacy
    complete panel-v1 owners have no remote import and retain rollback support.
    New owners cannot omit their dependency, even if it is absent from metadata.
    The common metadata schema still rejects a partial base panel payload.
    """
    remote = 'scripts/routerkit_panel_remote.py'
    if not (PANEL_FILES | {remote}).intersection(files):
        return
    if not PANEL_FILES.issubset(files):
        fail('PANEL_FILES_INCOMPLETE')
    for name in ('scripts/routerkit_home.py', 'scripts/routerkit_panel.py'):
        data, _ = read(Path(generation) / name, MAX_FILE)
        if digest(data) != files[name]['sha256'] or len(data) != files[name]['size']:
            fail('PANEL_FILES_INCOMPLETE')
        try:
            tree = ast.parse(data)
        except (SyntaxError, ValueError):
            fail('PANEL_FILES_INCOMPLETE')
        needs_remote = any((isinstance(node, ast.ImportFrom) and node.module == 'routerkit_panel_remote')
                           or (isinstance(node, ast.Import) and any(alias.name == 'routerkit_panel_remote' for alias in node.names))
                           for node in ast.walk(tree))
        if needs_remote and remote not in files:
            fail('PANEL_FILES_INCOMPLETE')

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
    verify_panel_closure(value["files"], destination)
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
    verify_panel_closure(files, source)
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
