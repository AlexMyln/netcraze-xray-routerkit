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


def allowed(name):
    return (bool(re.fullmatch(r"scripts/[A-Za-z0-9_-]+\.(py|sh)", name))
        or name in ("templates/S23xray-direct", "manifests/xray-artifacts.json", "manifests/entware-seed.json")
        or bool(re.fullmatch(r"routing/services/[a-z0-9_-]+\.json", name))
        or name in ("assets/panel/index.html", "assets/panel/app.js", "assets/panel/style.css"))


def payload(destination):
    names = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    records = {}
    for name in sorted(n for n in names if allowed(n)):
        data = (ROOT / name).read_bytes()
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    if platform.system() not in ("Windows", "Linux") or platform.machine().lower() not in ("amd64", "x86_64") or sys.version_info[:2] != (3, 12):
        raise SystemExit("WINDOWS_LINUX_X64_CPYTHON312_BUILD_REQUIRED")
    output = Path(args.output).resolve()
    if output.exists() and any(output.iterdir()):
        raise SystemExit("EMPTY_OUTPUT_REQUIRED")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip()
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="routerkit-app-build-") as temporary:
        base = Path(temporary)
        public = base / "public-runtime"
        records = payload(public)
        manifest = {"schema": "routerkit.install-bundle.v1", "app_version": "0.1.0-preview", "source_commit": commit,
            "platform": platform.system().lower() + "-x64", "python": platform.python_version(),
            "target": "linux-arm64", "source_format": "json", "production_provisioned": False,
            "native_write_contract": None, "entware_seed": None, "release_authority": None,
            "signed_package": None, "hardware_acceptance": [], "public_runtime": records,
            "xray_manifest_sha256": records["manifests/xray-artifacts.json"]["sha256"],
            "dependency_lock_sha256": digest((ROOT / "desktop/requirements.lock").read_bytes())}
        (base / "install-bundle.json").write_text(json.dumps(manifest, indent=2) + "\n")
        command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--windowed",
            "--name", "RouterKit-Installer", "--distpath", str(output), "--workpath", str(base / "build"), "--specpath", str(base),
            "--paths", str(ROOT / "desktop"), "--paths", str(ROOT / "scripts"),
            "--add-data", str(public) + os.pathsep + "public-runtime",
            "--add-data", str(base / "install-bundle.json") + os.pathsep + ".",
            "--add-data", str(ROOT / "LICENSE") + os.pathsep + ".",
            "--exclude-module", "unittest", "--exclude-module", "PySide6.QtTest", str(ROOT / "desktop/main.py")]
        subprocess.run(command, check=True)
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
    print("PUBLIC_PREVIEW_BUILT_AND_CONTENTS_VERIFIED")


if __name__ == "__main__":
    main()
