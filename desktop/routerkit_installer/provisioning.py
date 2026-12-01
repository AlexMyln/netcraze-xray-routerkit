"""Fixed seed files, trust from the application/out-of-band release provisioning.

The selected directory supplies no keys. Source/CI ships no authority and fails
closed. Tests inject a private release root, never a public preview CLI switch.
"""
import json
from pathlib import Path
import sys
import io
import tarfile

from routerkit_seed import verify, sha, encode, load, SeedError, MAX_ARCHIVE
from .errors import require, InstallError


def read(path, bound):
    require(not path.is_symlink() and path.is_file() and path.stat().st_size <= bound, "INSTALL_BUNDLE_INVALID")
    with path.open("rb") as stream:
        data = stream.read(bound + 1)
    require(len(data) <= bound, "INSTALL_BUNDLE_INVALID")
    return data


def application_root():
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))


def load_bundle(directory=None, *, release_root=None, expected_authority=None):
    root = Path(release_root) if release_root is not None else application_root()
    authority = root / "provisioning/seed-authority.json"
    require(authority.is_file(), "RELEASE_PROVISIONING_REQUIRED")
    try:
        config = load(read(authority, 16384))
        require(expected_authority is None or config == expected_authority, 'INSTALL_AUTHORITY_MISMATCH')
        require(isinstance(config, dict) and set(config) == {"schema", "source_commit", "lock_sha256", "keys", "runtime_fingerprint"}
                and config["schema"] == "routerkit.seed-authority.v1" and isinstance(config["keys"], dict), "INSTALL_AUTHORITY_INVALID")
        app = load(read(root / "install-bundle.json", 128 * 1024))
        require(config["source_commit"] == app["source_commit"], "INSTALL_SOURCE_PIN_MISMATCH")
        public = root / "public-runtime"
        lock = load(read(public / "manifests/entware-seed.json", 128 * 1024))
        require(sha(encode(lock)) == config["lock_sha256"], "INSTALL_LOCK_PIN_MISMATCH")
        trust = {k: bytes.fromhex(v) for k, v in config["keys"].items()}
        base = Path(directory) if directory is not None else root / "provisioning/bundle"
        seed = verify(read(base / "seed.json", 128 * 1024), read(base / "seed.sig", 64),
                      read(base / "seed.tar.gz", MAX_ARCHIVE), trust,
                      source_commit=config["source_commit"], lock_sha256=config["lock_sha256"])
        require(seed.metadata["schema"] == "routerkit.seed.v2", "INSTALL_NATIVE_CONTRACT_REQUIRED")
        validate_payload(seed, config, public)
        return seed
    except (SeedError, ValueError, TypeError, KeyError, OSError):
        raise InstallError("INSTALL_BUNDLE_VERIFICATION_FAILED") from None


def validate_payload(seed, config, public):
    """Before confirmation/format: complete seed closure and standard runtime owner."""
    from routerkit_seed import members, ipk, checked, BOOTSTRAP_PATHS
    import routerkit_package_schema as package
    from cryptography.hazmat.primitives.serialization import load_der_public_key
    from cryptography.exceptions import InvalidSignature
    files = members(seed.data)
    app = load(read(public.parent / 'install-bundle.json', 128 * 1024))
    bootstrap = app.get('seed_bootstrap')
    require(isinstance(bootstrap, dict) and set(bootstrap) == set(BOOTSTRAP_PATHS), 'INSTALL_SEED_BOOTSTRAP_PIN_REQUIRED')
    for name, target in BOOTSTRAP_PATHS.items():
        data = read(public.parent / 'seed-bootstrap' / name, package.MAX_FILE)
        require(bootstrap[name] == {'sha256': sha(data), 'size': len(data)}
                and target in files and files[target][0] == 'file' and files[target][1] == data,
                'INSTALL_SEED_BOOTSTRAP_CHANGED')
    required = {"bin/busybox", "bin/opkg", "bin/sh", "bin/ndmc", "lib/ld-2.27.so", "etc/initrc",
        "etc/init.d/S21routerkit-seed", "etc/routerkit-seed/start", "etc/routerkit-seed/install.sh",
        "etc/routerkit-seed/finish.py", "lib/routerkit-seed/runtime/scripts/routerkit_seed_service.py"}
    require(required.issubset(files), "INSTALL_SEED_INCOMPLETE")
    for name in ('bin/busybox', 'bin/opkg', 'lib/ld-2.27.so'):
        kind, data, _, mode = files[name]
        require(kind == 'file' and data[:4] == b'\x7fELF' and data[18:20] == b'\xb7\x00'
                and mode & 0o111 and not mode & 0o022, 'INSTALL_SEED_BOOTSTRAP_INVALID')
    lock = load(files["etc/routerkit-seed/lock.json"][1])
    for record in lock["packages"]:
        name = "lib/routerkit-seed/packages/" + record["filename"]
        require(name in files, "INSTALL_SEED_INCOMPLETE")
        ipk(files[name][1], record)
    base = "etc/routerkit-seed/capsule/"
    require(all(base + n in files for n in ("trust.json", "release.json", "release.sig", "routerkit.tar")), "INSTALL_RUNTIME_CAPSULE_REQUIRED")
    try:
        trust = package.validate_trust(files[base + "trust.json"][1])
        require(trust["fingerprint"] == config["runtime_fingerprint"], "INSTALL_RUNTIME_AUTHORITY_MISMATCH")
        data = files[base + "release.json"][1]
        load_der_public_key(bytes.fromhex(trust["public_key_der"])).verify(files[base + "release.sig"][1], data)
        pin = load(read(public / "manifests/xray-artifacts.json", 16384))
        def validate_xray(value):
            if value != pin:
                raise ValueError
        metadata = package.validate_metadata(data, validate_xray=validate_xray, minimum=trust["minimum_sequence"])
        require(metadata["source_commit"] == config["source_commit"], "INSTALL_SOURCE_PIN_MISMATCH")
        archive = checked(files[base + "routerkit.tar"][1], metadata["package"])
        observed = {}
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tar:
            for member in tar:
                require(member.isfile() and member.name not in observed and package.allowed_content(member.name)
                        and member.mode == 0o600 and member.uid == member.gid == 0
                        and 0 < member.size <= package.MAX_FILE, "INSTALL_RUNTIME_ARCHIVE_REJECTED")
                content = tar.extractfile(member).read()
                observed[member.name] = {"sha256": sha(content), "size": len(content), "mode": member.mode}
        require(observed == metadata["files"], "INSTALL_RUNTIME_CONTENT_MISMATCH")
        control = sha(read(public / "scripts/routerkit_control.py", package.MAX_FILE))
        require(observed["scripts/routerkit_control.py"]["sha256"] == control, "INSTALL_CONTROL_ABI_MISMATCH")
        needed = {"scripts/" + n for n in ("routerkit_first_install.py", "routerkit_seed_service.py",
                  "routerkit_first_install_protocol.py", "routerkit_package_schema.py", "routerkit_native_identity.py",
                  "routerkit_seed_http.py", "routerkit_http_bounds.py")}
        require(needed.issubset(observed), "INSTALL_RUNTIME_CLOSURE_INCOMPLETE")
        require(files.get('etc/routerkit-seed/source-commit', (None, b''))[1] == config['source_commit'].encode(),
                'INSTALL_SOURCE_PIN_MISMATCH')
        prefix = 'lib/routerkit-seed/runtime/'
        bootstrap_runtime = {name[len(prefix):]: {'sha256': sha(entry[1]), 'size': len(entry[1]), 'mode': entry[3]}
                             for name, entry in files.items() if name.startswith(prefix) and entry[0] == 'file'}
        require(bootstrap_runtime == observed, 'INSTALL_RUNTIME_CLOSURE_INCOMPLETE')
    except (package.PackageSchemaError, InvalidSignature, ValueError, KeyError, tarfile.TarError):
        raise InstallError("INSTALL_RUNTIME_CAPSULE_REJECTED") from None
