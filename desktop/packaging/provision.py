"""Offline install-bundle provisioning. No private keys, network or target execution.

prepare emits exact purpose-separated signing bytes. An external signer returns
only a detached signature. assemble/verify require independent public authority
pins, never keys from the chosen request/bundle. Outputs are private and atomic.
"""
import argparse
import contextlib
import ctypes
import errno
import io
import os
from pathlib import Path
import re
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'desktop'), str(ROOT / 'scripts')]

import routerkit_seed as seed
import routerkit_package_schema as package
from routerkit_installer.errors import InstallError, require
from routerkit_installer import native_schema
from routerkit_installer.private import metadata, protect, sync_directory
from routerkit_installer.provisioning import load_bundle, validate_payload

MAX_JSON = 128 * 1024


def read(root, relative, bound=MAX_JSON):
    root = Path(root).absolute()
    root_info = root.lstat()
    require(root.is_dir() and not root.is_symlink() and not getattr(root_info, 'st_file_attributes', 0) & 0x400,
            'PROVISION_INPUT_INVALID')
    require(package.safe_relative(relative), 'PROVISION_INPUT_INVALID')
    path = root
    for part in relative.split('/'):
        path = path / part
        info = path.lstat()
        require(not path.is_symlink() and not getattr(info, 'st_file_attributes', 0) & 0x400,
                'PROVISION_INPUT_INVALID')
    require(path.is_file() and info.st_nlink == 1 and info.st_size <= bound, 'PROVISION_INPUT_INVALID')
    with path.open('rb') as stream:
        data = stream.read(bound + 1)
    require(len(data) <= bound, 'PROVISION_INPUT_INVALID')
    return data


def file_read(path, bound=MAX_JSON):
    path = Path(path).absolute()
    return read(path.parent, path.name, bound)


def authority(value):
    require(isinstance(value, dict) and set(value) == {'schema', 'source_commit', 'lock_sha256', 'keys', 'runtime_fingerprint'}
            and value['schema'] == 'routerkit.seed-authority.v1', 'INSTALL_AUTHORITY_INVALID')
    for key, length in (('source_commit', 40), ('lock_sha256', 64), ('runtime_fingerprint', 64)):
        require(isinstance(value[key], str) and re.fullmatch('[a-f0-9]{%d}' % length, value[key]), 'INSTALL_AUTHORITY_INVALID')
    keys = value['keys']
    require(isinstance(keys, dict) and 1 <= len(keys) <= 8, 'INSTALL_AUTHORITY_INVALID')
    for name, raw in keys.items():
        require(re.fullmatch(r'[A-Za-z0-9._-]{1,64}', name) and isinstance(raw, str)
                and re.fullmatch('[a-f0-9]{64}', raw), 'INSTALL_AUTHORITY_INVALID')
    return value


def application(root, config):
    """Verify all public data, not just the control/lock subset needed by GUI."""
    manifest = seed.load(read(root, 'install-bundle.json'))
    require(isinstance(manifest, dict) and manifest.get('schema') == 'routerkit.install-bundle.v1'
            and manifest.get('source_commit') == config['source_commit']
            and manifest.get('target') == 'linux-arm64' and manifest.get('source_format') == 'json', 'INSTALL_SOURCE_PIN_MISMATCH')
    records = manifest.get('public_runtime')
    require(isinstance(records, dict) and 1 <= len(records) <= package.MAX_ENTRIES, 'INSTALL_APPLICATION_INVALID')
    public = {}
    total = 0
    for name, record in records.items():
        require(package.allowed_content(name) or name == 'manifests/entware-seed.json', 'INSTALL_APPLICATION_INVALID')
        require(isinstance(record, dict) and set(record) == {'sha256', 'size'}
                and type(record['size']) is int and 0 < record['size'] <= package.MAX_FILE, 'INSTALL_APPLICATION_INVALID')
        data = read(root, 'public-runtime/' + name, package.MAX_FILE)
        require(len(data) == record['size'] and seed.sha(data) == record['sha256'], 'INSTALL_APPLICATION_CHANGED')
        public[name] = data
        total += len(data)
    require(total <= package.MAX_PACKAGE and {'scripts/routerkit_control.py', 'manifests/xray-artifacts.json',
            'manifests/entware-seed.json'}.issubset(public), 'INSTALL_APPLICATION_INVALID')
    lock = seed.lock_validate(seed.load(public['manifests/entware-seed.json']))
    require(seed.sha(seed.encode(lock)) == config['lock_sha256'], 'INSTALL_LOCK_PIN_MISMATCH')
    require(manifest.get('xray_manifest_sha256') == seed.sha(public['manifests/xray-artifacts.json']), 'XRAY_PIN_INVALID')
    bootstrap_records = manifest.get('seed_bootstrap')
    require(isinstance(bootstrap_records, dict) and set(bootstrap_records) == set(seed.BOOTSTRAP_PATHS),
            'INSTALL_SEED_BOOTSTRAP_PIN_REQUIRED')
    bootstrap = {}
    for name, record in bootstrap_records.items():
        data = read(root, 'seed-bootstrap/' + name, package.MAX_FILE)
        require(record == {'sha256': seed.sha(data), 'size': len(data)}, 'INSTALL_SEED_BOOTSTRAP_CHANGED')
        bootstrap[name] = data
    return manifest, public, bootstrap


def policy(contract, accepted):
    firmware = contract.get('firmware') if isinstance(contract, dict) else None
    require(isinstance(firmware, dict) and set(firmware) == set(native_schema.FIRMWARE), 'NATIVE_CONTRACT_REQUIRED')
    for value in firmware.values():
        native_schema.text(value)
    require(firmware['arch'] in ('arm64', 'aarch64'), 'SEED_ARM64_REQUIRED')
    native_schema.contract(contract, firmware)
    require(isinstance(accepted, list) and len(accepted) <= len(native_schema.OPERATIONS), 'SEED_ACCEPTANCE_INVALID')
    operations = []
    for row in accepted:
        require(isinstance(row, dict) and set(row) == {'target', 'operation', 'evidence'}
                and row['target'] == firmware and row['operation'] in native_schema.OPERATIONS
                and row['evidence'] == 'hardware', 'SEED_ACCEPTANCE_INVALID')
        operations.append(row['operation'])
    require(len(set(operations)) == len(operations), 'SEED_ACCEPTANCE_INVALID')
    return firmware


def envelope(data, config, key_id, contract, accepted):
    require(key_id in config['keys'], 'SEED_AUTHORITY_REQUIRED')
    policy(contract, accepted)
    files = seed.members(data)
    value = {'schema': 'routerkit.seed.v2', 'key_id': key_id, 'source_commit': config['source_commit'],
             'target': 'linux-arm64', 'archive': {'size': len(data), 'sha256': seed.sha(data)},
             'lock_sha256': config['lock_sha256'], 'native_contract': contract, 'acceptance': accepted,
             'files': {n: {'kind': k, 'sha256': seed.sha(d), 'target': t, 'mode': m} for n, (k, d, t, m) in files.items()}}
    encoded = seed.encode(value)
    require(len(encoded) <= MAX_JSON, 'SEED_MANIFEST_INVALID')
    return encoded


def write(root, relative, data):
    path = root / relative
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    for parent in [path.parent, *path.parent.parents]:
        if parent == root.parent:
            break
        protect(parent)
    with path.open('xb') as stream:
        protect(path)
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


@contextlib.contextmanager
def output(destination):
    destination = Path(destination).absolute()
    metadata(destination.parent, True)
    require(not destination.exists() and not destination.is_symlink(), 'PROVISION_OUTPUT_EXISTS')
    with tempfile.TemporaryDirectory(prefix='.routerkit-provision-', dir=destination.parent) as temporary:
        stage = Path(temporary) / 'output'
        stage.mkdir(mode=0o700)
        protect(stage)
        yield stage
        for path in sorted((p for p in stage.rglob('*') if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
            sync_directory(path)
        sync_directory(stage)
        require(not destination.exists() and not destination.is_symlink(), 'PROVISION_OUTPUT_EXISTS')
        publish_directory(stage, destination)
        sync_directory(destination.parent)


def publish_directory(source, destination):
    """Atomic same-volume publication that cannot replace an arriving output."""
    if os.name == 'nt':
        move = ctypes.WinDLL('kernel32', use_last_error=True).MoveFileExW
        move.argtypes = (ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32)
        move.restype = ctypes.c_int
        if move(str(source), str(destination), 0x8):  # WRITE_THROUGH, no REPLACE_EXISTING
            return
        error = ctypes.get_last_error()
        require(error not in (80, 183) and not destination.exists(), 'PROVISION_OUTPUT_EXISTS')
    elif sys.platform == 'darwin':
        libc = ctypes.CDLL(None, use_errno=True)
        function = getattr(libc, 'renamex_np', None)
        require(function is not None, 'PROVISION_ATOMIC_PUBLISH_UNAVAILABLE')
        function.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint32)
        function.restype = ctypes.c_int
        if function(os.fsencode(source), os.fsencode(destination), 0x4) == 0:  # RENAME_EXCL
            return
        require(ctypes.get_errno() not in (errno.EEXIST, errno.ENOTEMPTY), 'PROVISION_OUTPUT_EXISTS')
    elif sys.platform.startswith('linux'):
        libc = ctypes.CDLL(None, use_errno=True)
        function = getattr(libc, 'renameat2', None)
        require(function is not None, 'PROVISION_ATOMIC_PUBLISH_UNAVAILABLE')
        function.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
        function.restype = ctypes.c_int
        if function(-100, os.fsencode(source), -100, os.fsencode(destination), 1) == 0:  # AT_FDCWD, NOREPLACE
            return
        require(ctypes.get_errno() not in (errno.EEXIST, errno.ENOTEMPTY), 'PROVISION_OUTPUT_EXISTS')
    raise InstallError('PROVISION_ATOMIC_PUBLISH_UNAVAILABLE')


def reconstruct(data, installer, manifest, public, bootstrap):
    """Every extracted seed entry derives from pins and reviewed app source."""
    lock = seed.load(public['manifests/entware-seed.json'])
    initial = seed.checked(file_read(installer, seed.MAX_ARCHIVE), lock['installer'])
    files = seed.members(data)
    artifacts = {lock['installer']['sha256']: initial}
    for record in lock['packages']:
        artifacts[record['sha256']] = files['lib/routerkit-seed/packages/' + record['filename']][1]
    base = 'etc/routerkit-seed/capsule/'
    capsule = {name: files[base + name][1] for name in ('trust.json', 'release.json', 'release.sig', 'routerkit.tar')}
    runtime = {n: body for n, body in public.items() if package.allowed_content(n)}
    expected = seed.build(lock, artifacts, bootstrap, runtime, capsule, manifest['source_commit'])
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as archive:
        require(all(member.uid == member.gid == member.mtime == 0 and not member.pax_headers
                    and not member.uname and not member.gname for member in archive), 'INSTALL_SEED_RECONSTRUCTION_MISMATCH')
    # gzip's OS header/compressor can differ across Windows/Linux Python.
    # Exact archive bytes remain signed; every extracted entry must be identical.
    require(seed.members(expected) == files, 'INSTALL_SEED_RECONSTRUCTION_MISMATCH')


def prepare(app_root, archive, config, key_id, contract, accepted, destination, *, installer):
    config = authority(config)
    manifest, public, bootstrap = application(app_root, config)
    data = file_read(archive, seed.MAX_ARCHIVE)
    encoded = envelope(data, config, key_id, contract, accepted)
    # Validate inner standard signature/closure before asking anyone to sign.
    validate_payload(seed.VerifiedSeed(seed.load(encoded), data), config, Path(app_root) / 'public-runtime')
    reconstruct(data, installer, manifest, public, bootstrap)
    request = {'schema': 'routerkit.seed-signing-request.v1', 'source_commit': config['source_commit'],
               'authority_sha256': seed.sha(seed.encode(config)), 'metadata_sha256': seed.sha(encoded),
               'signing_input_sha256': seed.sha(seed.DOMAIN + encoded), 'archive_sha256': seed.sha(data),
               'installer_sha256': seed.sha(file_read(installer, seed.MAX_ARCHIVE))}
    with output(destination) as stage:
        for name, body in (('seed.json', encoded), ('seed.tar.gz', data), ('signing-input.bin', seed.DOMAIN + encoded),
                           ('request.json', seed.encode(request)), ('installer.tar.gz', file_read(installer, seed.MAX_ARCHIVE))):
            write(stage, name, body)
    return {'result': 'SIGNING_REQUEST_PREPARED', 'hardware_acceptance_count': len(accepted)}


def verify(root, app_root, config, *, installer):
    config = authority(config)
    _, public, bootstrap = application(app_root, config)
    require(seed.load(read(root, 'provisioning/seed-authority.json')) == config, 'INSTALL_AUTHORITY_MISMATCH')
    manifest, candidate_public, candidate_bootstrap = application(root, config)
    require(candidate_public == public and candidate_bootstrap == bootstrap and manifest == seed.load(read(app_root, 'install-bundle.json')),
            'INSTALL_APPLICATION_CHANGED')
    expected = {'install-bundle.json', 'provisioning/seed-authority.json',
                'provisioning/bundle/seed.json', 'provisioning/bundle/seed.sig', 'provisioning/bundle/seed.tar.gz'}
    expected |= {'public-runtime/' + name for name in public}
    expected |= {'seed-bootstrap/' + name for name in bootstrap}
    actual = set()
    for path in Path(root).rglob('*'):
        info = path.lstat()
        require(not path.is_symlink() and not getattr(info, 'st_file_attributes', 0) & 0x400,
                'PROVISION_INPUT_INVALID')
        if path.is_file():
            actual.add(path.relative_to(root).as_posix())
    require(actual == expected, 'INSTALL_BUNDLE_UNEXPECTED_CONTENT')
    value = load_bundle(release_root=root, expected_authority=config)
    reconstruct(value.data, installer, manifest, public, bootstrap)
    policy(value.metadata['native_contract'], value.metadata['acceptance'])
    ready = True
    for operation in native_schema.OPERATIONS:
        try:
            value.eligible(value.metadata['native_contract']['firmware'], operation)
        except seed.SeedError:
            ready = False
    return value, {'result': 'INSTALL_BUNDLE_VERIFIED', 'install_eligible': ready,
                   'hardware_acceptance_count': len(value.metadata['acceptance']), 'source_commit': config['source_commit']}


def assemble(request_root, signature, app_root, config, destination):
    config = authority(config)
    manifest, public, bootstrap = application(app_root, config)
    encoded = read(request_root, 'seed.json')
    data = read(request_root, 'seed.tar.gz', seed.MAX_ARCHIVE)
    request = seed.load(read(request_root, 'request.json'))
    expected = {'schema': 'routerkit.seed-signing-request.v1', 'source_commit': config['source_commit'],
                'authority_sha256': seed.sha(seed.encode(config)), 'metadata_sha256': seed.sha(encoded),
                'signing_input_sha256': seed.sha(seed.DOMAIN + encoded), 'archive_sha256': seed.sha(data),
                'installer_sha256': seed.sha(read(request_root, 'installer.tar.gz', seed.MAX_ARCHIVE))}
    require(request == expected and read(request_root, 'signing-input.bin', MAX_JSON + len(seed.DOMAIN)) == seed.DOMAIN + encoded,
            'PROVISION_SIGNING_REQUEST_CHANGED')
    signature = file_read(signature, 64)
    seed.verify(encoded, signature, data, {k: bytes.fromhex(v) for k, v in config['keys'].items()},
                source_commit=config['source_commit'], lock_sha256=config['lock_sha256'])
    with output(destination) as stage:
        write(stage, 'install-bundle.json', seed.encode(manifest))
        for name, body in public.items():
            write(stage, 'public-runtime/' + name, body)
        for name, body in bootstrap.items():
            write(stage, 'seed-bootstrap/' + name, body)
        write(stage, 'provisioning/seed-authority.json', seed.encode(config))
        for name, body in (('seed.json', encoded), ('seed.sig', signature), ('seed.tar.gz', data)):
            write(stage, 'provisioning/bundle/' + name, body)
        _, report = verify(stage, app_root, config, installer=Path(request_root) / 'installer.tar.gz')
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='mode', required=True)
    for mode in ('prepare', 'assemble', 'verify'):
        command = commands.add_parser(mode)
        command.add_argument('--application-root', type=Path, required=True, help='Independently verified app data root')
        command.add_argument('--authority', type=Path, required=True, help='Independent public pins; never from bundle input')
        if mode == 'prepare':
            for option in ('seed', 'native-contract', 'acceptance', 'installer'):
                command.add_argument('--' + option, type=Path, required=True)
            command.add_argument('--key-id', required=True)
        if mode == 'assemble':
            command.add_argument('--request', type=Path, required=True)
            command.add_argument('--signature', type=Path, required=True, help='External detached Ed25519 signature, exactly 64 bytes')
        if mode == 'verify':
            command.add_argument('--bundle', type=Path, required=True)
            command.add_argument('--installer', type=Path, required=True, help='Exact locked original installer archive, offline')
        else:
            command.add_argument('--output', type=Path, required=True, help='New directory under an existing private parent')
    args = parser.parse_args(argv)
    try:
        config = seed.load(file_read(args.authority, 16384))
        if args.mode == 'prepare':
            report = prepare(args.application_root, args.seed, config, args.key_id,
                             seed.load(file_read(args.native_contract)), seed.load(file_read(args.acceptance)), args.output, installer=args.installer)
        elif args.mode == 'assemble':
            report = assemble(args.request, args.signature, args.application_root, config, args.output)
        else:
            _, report = verify(args.bundle, args.application_root, config, installer=args.installer)
        print(seed.encode(report).decode())
        return 0
    except (InstallError, seed.SeedError) as error:
        code = error.code if isinstance(error, InstallError) else str(error)
        print(seed.encode({'result': code if re.fullmatch('[A-Z][A-Z0-9_]{1,79}', code) else 'PROVISION_VERIFICATION_FAILED'}).decode())
    except Exception:
        print('{"result":"PROVISION_VERIFICATION_FAILED"}')
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
