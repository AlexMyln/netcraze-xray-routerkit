"""Preserve Linux executable modes inside the Actions artifact ZIP wrapper.

Actions file upload normalizes permissions. An inner tar.gz keeps the verified
portable tree launchable after graphical extraction, without a chmod command.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import tarfile


def archive(source, destination):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if destination == source or source in destination.parents:
        raise RuntimeError("SEPARATE_ARTIFACT_OUTPUT_REQUIRED")
    app = source / "RouterKit-Installer"
    manifest_file = source / "artifact-manifest.json"
    manifest = json.loads(manifest_file.read_bytes())
    records = manifest["files"]
    actual = {p.relative_to(app).as_posix() for p in app.rglob("*") if p.is_file() or p.is_symlink()}
    if set(records) != actual or len(records) > 4096 or sum(r["size"] for r in records.values()) > 1024**3:
        raise RuntimeError("ARTIFACT_MANIFEST_MISMATCH")
    for name, record in records.items():
        relative = PurePosixPath(name)
        if relative.is_absolute() or any(p in ("..", ".") for p in relative.parts) or str(relative) != name:
            raise RuntimeError("ARTIFACT_PATH_REJECTED")
        path = app / name
        if app.resolve() not in path.resolve(strict=True).parents:
            raise RuntimeError("ARTIFACT_LINK_REJECTED")
        data = path.read_bytes()
        if len(data) != record["size"] or hashlib.sha256(data).hexdigest() != record["sha256"]:
            raise RuntimeError("ARTIFACT_CONTENT_CHANGED")
    destination.mkdir(parents=True, exist_ok=True)
    output = destination / "RouterKit-Installer-Linux-x64-preview.tar.gz"
    if output.exists():
        raise RuntimeError("EMPTY_ARTIFACT_OUTPUT_REQUIRED")
    def public_info(info):
        info.uid = info.gid = info.mtime = 0
        info.uname = info.gname = ""
        return info
    parents = set()
    for name in records:
        parents.update(p for p in (app / name).parents if p == app or app in p.parents)
    with tarfile.open(output, "w:gz", format=tarfile.PAX_FORMAT, dereference=False) as tar:
        for path in sorted(parents, key=lambda p: (len(p.parts), str(p))):
            tar.add(path, arcname=path.relative_to(source).as_posix(), recursive=False, filter=public_info)
        for name in sorted(records):
            tar.add(app / name, arcname="RouterKit-Installer/" + name, recursive=False, filter=public_info)
        tar.add(manifest_file, arcname="artifact-manifest.json", recursive=False, filter=public_info)
    shutil.copyfile(manifest_file, destination / "artifact-manifest.json")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Package the already inspected Linux portable tree, preserving modes")
    parser.add_argument("--source", required=True)
    parser.add_argument("--destination", required=True)
    args = parser.parse_args()
    archive(args.source, args.destination)
    print("VERIFIED_LINUX_MODES_PRESERVED")
