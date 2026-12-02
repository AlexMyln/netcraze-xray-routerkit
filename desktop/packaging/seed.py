"""Build an unsigned offline seed candidate; never signs or executes ARM files."""
import argparse
import concurrent.futures
import json
import os
from pathlib import Path
import sys
import subprocess

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import routerkit_seed as seed


def source_commit(root=ROOT):
    """A seed must not claim HEAD provenance for uncommitted tracked input."""
    status = subprocess.run(["git", "--no-replace-objects", "diff", "--quiet", "HEAD", "--"], cwd=root,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    seed.need(status.returncode == 0, "COMMITTED_SOURCE_REQUIRED")
    return subprocess.check_output(["git", "--no-replace-objects", "rev-parse", "HEAD"], cwd=root).decode().strip()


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


def public_runtime():
    import routerkit_package_schema as package_schema
    names = subprocess.check_output(["git", "--no-replace-objects", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    # Exactly the standard runtime tree. The Entware lock is already carried at
    # etc/routerkit-seed/lock.json, outside the independently signed capsule.
    return committed_files([n for n in names if package_schema.allowed_content(n)], source_commit(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--runtime-capsule", type=Path, help="Separately provisioned standard signed package; no authority is created")
    args = parser.parse_args()
    os.umask(0o077)
    commit = source_commit()
    args.cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    args.output.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock_data = committed_files(["manifests/entware-seed.json"], commit)["manifests/entware-seed.json"]
    lock = seed.lock_validate(seed.load(lock_data))
    def obtain(record):
        path = args.cache / record["sha256"]
        data = seed.checked(path.read_bytes(), record) if path.exists() else seed.download(record)
        if not path.exists():
            with path.open("xb") as f:
                f.write(data)
        return record["sha256"], data
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        data = dict(pool.map(obtain, seed.artifact_records(lock)))
    scripts = {n: committed_files(["desktop/seed/" + n], commit)["desktop/seed/" + n] for n in seed.BOOTSTRAP_PATHS}
    public = public_runtime()
    capsule = None
    if args.runtime_capsule:
        import routerkit_package as package
        trust = package.load_trust(args.runtime_capsule / "trust.json")
        metadata = package.obtain(trust, metadata_file=args.runtime_capsule / "release.json",
                                  signature_file=args.runtime_capsule / "release.sig")
        seed.need(metadata["source_commit"] == commit, "SEED_RUNTIME_SOURCE_MISMATCH")
        seed.checked((args.runtime_capsule / "routerkit.tar").read_bytes(), metadata["package"])
        capsule = {n: (args.runtime_capsule / n).read_bytes() for n in ("release.json", "release.sig", "routerkit.tar", "trust.json")}
    result = seed.build(lock, data, scripts, public, capsule, commit)
    seed.need(source_commit() == commit, "BUILD_SOURCE_CHANGED")
    (args.output / "seed.tar.gz").write_bytes(result)
    # Facts only: this candidate cannot authorize real delivery/formatting.
    report = {"schema": "routerkit.seed-build.v1", "production_provisioned": False,
              "signed": False, "hardware_accepted": False, "runtime_capsule": capsule is not None, "packages": len(lock["packages"]),
              "archive_sha256": seed.sha(result), "size": len(result), "lock_sha256": seed.sha(seed.encode(lock))}
    (args.output / "seed-build.json").write_bytes(seed.encode(report))
    print(json.dumps(report))


if __name__ == "__main__":
    main()
