"""Build only on the requested Windows/Linux OS. No release signing authority.

Tracked allowlisted public source is the only data payload. Test code, private
receipts, generated VPN configs, keys, untracked copies and Git history are not
inputs. The result is a portable preview, not a provisioned installation seed.
"""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import check_public_data as guard


def digest(data):
    return hashlib.sha256(data).hexdigest()


def source_commit(root=ROOT):
    """Only committed tracked bytes may be labelled with the HEAD commit."""
    status = subprocess.run(["git", "--no-replace-objects", "diff", "--quiet", "HEAD", "--"], cwd=root,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if status.returncode:
        raise RuntimeError("COMMITTED_SOURCE_REQUIRED")
    return subprocess.check_output(["git", "--no-replace-objects", "rev-parse", "HEAD"], cwd=root).decode().strip()


def allowed(name):
    return (bool(re.fullmatch(r"scripts/[A-Za-z0-9_-]+\.(py|sh)", name))
        or name in ("templates/S23xray-direct", "manifests/xray-artifacts.json", "manifests/entware-seed.json")
        or bool(re.fullmatch(r"routing/services/[a-z0-9_-]+\.json", name))
        or name in ("assets/panel/index.html", "assets/panel/app.js", "assets/panel/style.css"))


def committed_files(names, commit):
    """Canonical Git blobs, never checkout filters or line-ending conversion."""
    names = list(names)
    if len(names) != len(set(names)) or any(not n or '\n' in n or '\r' in n for n in names):
        raise RuntimeError('COMMITTED_SOURCE_REQUIRED')
    raw = subprocess.check_output(['git', '--no-replace-objects', 'cat-file', '--batch'], cwd=ROOT,
        input=''.join(commit + ':' + name + '\n' for name in names).encode())
    result, offset = {}, 0
    for name in names:
        end = raw.find(b'\n', offset)
        fields = raw[offset:end].split()
        if end < offset or len(fields) != 3 or fields[1] != b'blob' or not fields[2].isdigit():
            raise RuntimeError('COMMITTED_SOURCE_REQUIRED')
        size = int(fields[2])
        if size > 16 * 1024 * 1024 or end + size + 1 >= len(raw) or raw[end + size + 1:end + size + 2] != b'\n':
            raise RuntimeError('COMMITTED_SOURCE_REQUIRED')
        result[name] = raw[end + 1:end + size + 1]
        offset = end + size + 2
    if offset != len(raw):
        raise RuntimeError('COMMITTED_SOURCE_REQUIRED')
    return result


def payload(destination):
    names = subprocess.check_output(["git", "--no-replace-objects", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    records = {}
    public = sorted(n for n in names if allowed(n))
    canonical = committed_files(public, source_commit(ROOT))
    for name in public:
        data = canonical[name]
        if list(guard.content_findings(data)) or guard.forbidden_path(name):
            raise RuntimeError("PUBLIC_PAYLOAD_REJECTED")
        path = destination / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        records[name] = {"sha256": digest(data), "size": len(data)}
    required = {"scripts/routerkit_first_install.py", "scripts/routerkit_control.py", "scripts/routerkit.py", "manifests/xray-artifacts.json"}
    if not required.issubset(records):
        raise RuntimeError("TRACKED_PAYLOAD_INCOMPLETE")
    return records


def audit(directory):
    """Check public data files and archive TOCs before uploading CI artifacts."""
    files = sorted(p for p in directory.rglob("*") if p.is_file())
    manifest_path = directory / '_internal/install-bundle.json'
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_bytes())
        if manifest.get('production_provisioned') is False and (directory / '_internal/provisioning').exists():
            raise RuntimeError('ARTIFACT_UNPROVISIONED_AUTHORITY_REJECTED')
        from routerkit_seed import BOOTSTRAP_PATHS
        records = manifest.get('seed_bootstrap', {})
        if set(records) != set(BOOTSTRAP_PATHS):
            raise RuntimeError('ARTIFACT_BOOTSTRAP_PIN_REQUIRED')
        for name, record in records.items():
            path = directory / '_internal/seed-bootstrap' / name
            if path.is_symlink() or not path.is_file():
                raise RuntimeError('ARTIFACT_BOOTSTRAP_CHANGED')
            data = path.read_bytes()
            if record != {'sha256': digest(data), 'size': len(data)} or list(guard.content_findings(data)):
                raise RuntimeError('ARTIFACT_BOOTSTRAP_CHANGED')
    for path in files:
        name = path.relative_to(directory).as_posix()
        lower = name.lower()
        if any(part in {".git", "tests", "generated", "receipts", "__pycache__"} for part in path.parts) or " 2." in name:
            raise RuntimeError("ARTIFACT_CONTENT_REJECTED")
        if path.suffix.lower() in (".key", ".pem", ".p12", ".pfx", ".cfg") or "startup-config" in lower or "receipt.json" in lower:
            raise RuntimeError("ARTIFACT_PRIVATE_CONTENT_REJECTED")
        if "/public-runtime/" in "/" + name:
            relative = name.split("public-runtime/", 1)[1]
            if not allowed(relative) or list(guard.content_findings(path.read_bytes())):
                raise RuntimeError("ARTIFACT_PUBLIC_PAYLOAD_REJECTED")
    # PyInstaller binary/PKG/PYZ contain libraries, not just loose data files.
    from PyInstaller.archive.readers import CArchiveReader, ZlibArchiveReader
    executable = directory / ("RouterKit-Installer.exe" if os.name == "nt" else "RouterKit-Installer")
    archive = CArchiveReader(str(executable))
    for name in archive.toc:
        if name.startswith(("tests.", "installer_preview", "installer.synthetic")):
            raise RuntimeError("ARTIFACT_TEST_MODULE_REJECTED")
    pyz_names = [name for name, record in archive.toc.items() if record[-1] == "z"]
    if len(pyz_names) != 1:
        raise RuntimeError("ARTIFACT_PYTHON_ARCHIVE_REQUIRED")
    embedded = archive.open_embedded_archive(pyz_names[0])
    if any(name.startswith(("tests", "unittest", "PySide6.QtTest")) for name in embedded.toc):
        raise RuntimeError("ARTIFACT_TEST_MODULE_REJECTED")
    return {p.relative_to(directory).as_posix(): {"size": p.stat().st_size, "sha256": digest(p.read_bytes())} for p in files}


def provision_data(base, supplied, authority_path, installer):
    """Release-build input boundary; empty/synthetic acceptance cannot embed keys."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('install_bundle_provision', ROOT / 'desktop/packaging/provision.py')
    tooling = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tooling)
    config = tooling.authority(tooling.seed.load(tooling.file_read(authority_path, 16384)))
    value, report = tooling.verify(supplied, base, config, installer=installer)
    tooling.require(report['install_eligible'], 'EXACT_FIRMWARE_ACCEPTANCE_REQUIRED')
    # Fixed verified data only. No whole-directory copy of a caller's files.
    for name, bound in (('seed-authority.json', 16384), ('bundle/seed.json', 128 * 1024),
                        ('bundle/seed.sig', 64), ('bundle/seed.tar.gz', tooling.seed.MAX_ARCHIVE)):
        data = tooling.read(supplied, 'provisioning/' + name, bound)
        target = base / 'provisioning' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    copied = tooling.load_bundle(release_root=base, expected_authority=config)
    tooling.require(copied.metadata == value.metadata and copied.data == value.data, 'PROVISION_INPUT_CHANGED')
    manifest = tooling.seed.load((base / 'install-bundle.json').read_bytes())
    metadata = value.metadata
    manifest.update(production_provisioned=True, native_write_contract=metadata['native_contract'],
                    entware_seed=metadata['archive'], hardware_acceptance=metadata['acceptance'],
                    release_authority={'seed_key_id': metadata['key_id'], 'runtime_fingerprint': config['runtime_fingerprint']},
                    signed_package=tooling.seed.load(tooling.seed.members(value.data)['etc/routerkit-seed/capsule/release.json'][1])['package'])
    (base / 'install-bundle.json').write_bytes(tooling.seed.encode(manifest))
    tooling.load_bundle(release_root=base, expected_authority=config)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    parser.add_argument('--provisioned-data', type=Path, help='Verified app data assembled offline; no keys are generated')
    parser.add_argument('--authority', type=Path, help='Independent public pins, required with provisioned data')
    parser.add_argument('--installer', type=Path, help='Original locked installer for offline reconstruction')
    args = parser.parse_args()
    if any((args.provisioned_data, args.authority, args.installer)) and not all((args.provisioned_data, args.authority, args.installer)):
        parser.error('provisioned data, independent public authority and locked installer are required together')
    if platform.system() not in ("Windows", "Linux") or platform.machine().lower() not in ("amd64", "x86_64") or sys.version_info[:2] != (3, 12):
        raise SystemExit("WINDOWS_LINUX_X64_CPYTHON312_BUILD_REQUIRED")
    output = Path(args.output).resolve()
    if output.exists() and any(output.iterdir()):
        raise SystemExit("EMPTY_OUTPUT_REQUIRED")
    commit = source_commit()
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="routerkit-app-build-") as temporary:
        base = Path(temporary)
        public = base / "public-runtime"
        records = payload(public)
        bootstrap = {}
        from routerkit_seed import BOOTSTRAP_PATHS
        for name in BOOTSTRAP_PATHS:
            data = committed_files(['desktop/seed/' + name], commit)['desktop/seed/' + name]
            destination = base / 'seed-bootstrap' / name
            destination.parent.mkdir(exist_ok=True)
            destination.write_bytes(data)
            bootstrap[name] = {'sha256': digest(data), 'size': len(data)}
        manifest = {"schema": "routerkit.install-bundle.v1", "app_version": "0.1.0-preview", "source_commit": commit,
            "platform": platform.system().lower() + "-x64", "python": platform.python_version(),
            "target": "linux-arm64", "source_format": "json", "production_provisioned": False,
            "native_write_contract": None, "entware_seed": None, "release_authority": None,
            "signed_package": None, "hardware_acceptance": [], "public_runtime": records,
            "xray_manifest_sha256": records["manifests/xray-artifacts.json"]["sha256"],
            "dependency_lock_sha256": digest(committed_files(["desktop/requirements.lock"], commit)["desktop/requirements.lock"]), "seed_bootstrap": bootstrap}
        (base / "install-bundle.json").write_text(json.dumps(manifest, indent=2) + "\n")
        if args.provisioned_data:
            provision_data(base, args.provisioned_data, args.authority, args.installer)
        if source_commit() != commit:
            raise RuntimeError("BUILD_SOURCE_CHANGED")
        command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--windowed",
            "--name", "RouterKit-Installer", "--distpath", str(output), "--workpath", str(base / "build"), "--specpath", str(base),
            "--paths", str(ROOT / "desktop"), "--paths", str(ROOT / "scripts"),
            "--add-data", str(public) + os.pathsep + "public-runtime",
            "--add-data", str(base / "install-bundle.json") + os.pathsep + ".",
            "--add-data", str(base / "seed-bootstrap") + os.pathsep + "seed-bootstrap",
            "--add-data", str(ROOT / "LICENSE") + os.pathsep + ".",
            "--exclude-module", "unittest", "--exclude-module", "PySide6.QtTest", str(ROOT / "desktop/main.py")]
        if args.provisioned_data:
            command[-1:-1] = ['--add-data', str(base / 'provisioning') + os.pathsep + 'provisioning']
        subprocess.run(command, check=True)
        if source_commit() != commit:
            raise RuntimeError("BUILD_SOURCE_CHANGED")
    directory = output / "RouterKit-Installer"
    # Preserve dependency notices alongside shared Qt libraries (LGPL/commercial).
    licenses = directory / "licenses"
    licenses.mkdir()
    for source in (ROOT / "desktop/licenses").iterdir():
        if source.is_file() and source.suffix == ".txt":
            shutil.copyfile(source, licenses / source.name)
    for name in ("PySide6-Essentials", "shiboken6", "pyinstaller", "altgraph", "packaging", "pyinstaller-hooks-contrib", "cryptography", "cffi", "pycparser"):
        dist = importlib.metadata.distribution(name)
        for entry in dist.files or []:
            if "license" in str(entry).lower() or "copying" in str(entry).lower():
                source = Path(dist.locate_file(entry))
                if source.is_file():
                    shutil.copyfile(source, licenses / (name + "-" + entry.name))
    # CPython's own license printer reads the matching installed license text.
    import builtins
    builtins.license._Printer__setup()
    (licenses / "CPython.txt").write_text("\n".join(builtins.license._Printer__lines) + "\n")
    shutil.copyfile(ROOT / "desktop/THIRD_PARTY.md", directory / "THIRD_PARTY.md")
    files = audit(directory)
    (output / "artifact-manifest.json").write_text(json.dumps({"schema": "routerkit.desktop-artifact.v1", "source_commit": commit,
        "files": files, "authenticode_signed": False, "antivirus_verdict": None}, indent=2) + "\n")
    print("INSTALLER_BUILT_AND_CONTENTS_VERIFIED" if args.provisioned_data else "PUBLIC_PREVIEW_BUILT_AND_CONTENTS_VERIFIED")


if __name__ == "__main__":
    main()
