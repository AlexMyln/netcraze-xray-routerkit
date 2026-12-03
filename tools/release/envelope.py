"""Offline runtime envelope producer. External signatures and independent pins only.

This POSIX maintenance tool is excluded from runtime/desktop payloads. It never
imports source candidate modules, downloads, signs, or invokes target operations.
"""
import argparse
import contextlib
import importlib.util
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'desktop')]
import routerkit_package as package
import routerkit_seed as seed
import check_public_data as guard
from routerkit_control import ControlError, encode, decode, digest
from routerkit_installer.errors import InstallError, require
spec = importlib.util.spec_from_file_location('release_provision_io', ROOT / 'desktop/packaging/provision.py')
provision = importlib.util.module_from_spec(spec)
spec.loader.exec_module(provision)

FROZEN = 'ebd1f240d56416e56bfdd8b37726fb59da565d381e1ee84da678d95bdbfccfa1'


def identity(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def directory(path):
    fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in Path(path).absolute().parts[1:]:
            nxt = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = nxt
        return fd
    except BaseException:
        os.close(fd)
        raise


def read(path, bound=package.MAX_PACKAGE):
    """Pin each directory with no-follow descriptors; bound private regular files."""
    require(os.name == 'posix', 'RELEASE_POSIX_REQUIRED')
    path = Path(path).absolute()
    fd = directory(path.parent)
    try:
        file_fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        try:
            before = os.fstat(file_fd)
            require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and before.st_uid == os.geteuid()
                    and stat.S_IMODE(before.st_mode) == 0o600 and before.st_size <= bound, 'RELEASE_PRIVATE_INPUT_REQUIRED')
            with os.fdopen(os.dup(file_fd), 'rb') as stream:
                data = stream.read(bound + 1)
            after = os.fstat(file_fd)
            named = os.stat(path.name, dir_fd=fd, follow_symlinks=False)
            require(identity(before) == identity(after) == identity(named) and len(data) == before.st_size, 'RELEASE_INPUT_CHANGED')
            return data
        finally:
            os.close(file_fd)
    finally:
        os.close(fd)


def exact_layout(root, expected):
    """Bounded descriptor walk: exact private files/directories, no links/extras."""
    require(len(expected) <= package.MAX_ENTRIES + 32
            and sum(map(len, expected.values())) <= 3 * package.MAX_PACKAGE
            and all(package.safe_relative(n) for n in expected), 'RELEASE_LAYOUT_BOUND')
    root = Path(root).absolute()
    def walk(fd, prefix):
        before = os.fstat(fd)
        require(stat.S_ISDIR(before.st_mode) and stat.S_IMODE(before.st_mode) == 0o700
                and before.st_uid == os.geteuid(), 'RELEASE_PRIVATE_DIRECTORY_REQUIRED')
        children = {name[len(prefix):].split('/')[0] for name in expected if name.startswith(prefix)}
        seen = set()
        with os.scandir(fd) as entries:
            for entry in entries:
                require(entry.name in children and entry.name not in seen, 'RELEASE_LAYOUT_INVALID')
                seen.add(entry.name)
                name = prefix + entry.name
                info = entry.stat(follow_symlinks=False)
                if name in expected:
                    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                            and info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o600,
                            'RELEASE_PRIVATE_INPUT_REQUIRED')
                    require(read(root / name) == expected[name], 'RELEASE_COPY_CHANGED')
                else:
                    require(stat.S_ISDIR(info.st_mode), 'RELEASE_LAYOUT_INVALID')
                    child = os.open(entry.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                    try:
                        require(identity(info) == identity(os.fstat(child)), 'RELEASE_INPUT_CHANGED')
                        walk(child, name + '/')
                    finally:
                        os.close(child)
                require(identity(info) == identity(os.stat(entry.name, dir_fd=fd, follow_symlinks=False)),
                        'RELEASE_INPUT_CHANGED')
        require(seen == children and identity(before) == identity(os.fstat(fd)), 'RELEASE_LAYOUT_CHANGED')
    fd = directory(root)
    try:
        walk(fd, '')
        rebound = directory(root)
        try:
            require(identity(os.fstat(fd)) == identity(os.fstat(rebound)), 'RELEASE_LAYOUT_CHANGED')
        finally:
            os.close(rebound)
    finally:
        os.close(fd)


def git(repo, *args, data=None):
    return subprocess.run(['git', '--no-replace-objects', *args], cwd=repo, input=data,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=60).stdout


def source(repo, commit):
    require(re.fullmatch('[0-9a-f]{40}', commit) is not None, 'RELEASE_SOURCE_REQUIRED')
    require(git(repo, 'rev-parse', 'HEAD').decode().strip() == commit, 'RELEASE_SOURCE_MISMATCH')
    git(repo, 'diff', '--quiet', 'HEAD', '--')
    entries = git(repo, 'ls-tree', '-rz', '--full-tree', commit).split(b'\0')
    blobs = {}
    selected = lambda n: package.allowed_content(n) or n in ('manifests/entware-seed.json', 'desktop/requirements.lock') or n in {'desktop/seed/' + x for x in seed.BOOTSTRAP_PATHS}
    for entry in entries:
        if not entry:
            continue
        header, rawname = entry.split(b'\t', 1)
        name = rawname.decode('utf-8')
        if not selected(name):
            continue
        mode, kind, oid = header.split()
        require(kind == b'blob' and mode in (b'100644', b'100755') and package.safe_relative(name), 'RELEASE_SOURCE_INVALID')
        blobs[name] = oid.decode()
    names = list(blobs)
    require(len(names) <= package.MAX_ENTRIES + 32, 'RELEASE_SOURCE_BOUND')
    batch = ''.join(blobs[n] + '\n' for n in names).encode()
    sizes = git(repo, 'cat-file', '--batch-check=%(objecttype) %(objectsize)', data=batch).splitlines()
    require(len(sizes) == len(names) and all(row.startswith(b'blob ') for row in sizes), 'RELEASE_SOURCE_INVALID')
    lengths = [int(row.split()[1]) for row in sizes]
    require(all(0 < n <= package.MAX_FILE for n in lengths) and sum(lengths) <= package.MAX_PACKAGE, 'RELEASE_SOURCE_BOUND')
    raw = git(repo, 'cat-file', '--batch', data=batch)
    offset = 0
    for name in names:
        end = raw.find(b'\n', offset)
        fields = raw[offset:end].split()
        require(end >= offset and len(fields) == 3 and fields[1] == b'blob', 'RELEASE_SOURCE_INVALID')
        size = int(fields[2])
        require(0 < size <= package.MAX_FILE and raw[end + size + 1:end + size + 2] == b'\n', 'RELEASE_SOURCE_BOUND')
        blobs[name] = raw[end + 1:end + size + 1]
        offset = end + size + 2
    require(offset == len(raw), 'RELEASE_SOURCE_INVALID')
    require({'manifests/entware-seed.json', 'desktop/requirements.lock', *('desktop/seed/' + n for n in seed.BOOTSTRAP_PATHS)}.issubset(blobs), 'RELEASE_SEED_SOURCE_INCOMPLETE')
    seed.lock_validate(seed.load(blobs['manifests/entware-seed.json']))
    require(not any(guard.forbidden_path(name) or list(guard.content_findings(data)) for name, data in blobs.items()), 'PUBLIC_CONTENT_REJECTED')
    require(digest(blobs['scripts/routerkit_control.py']) == FROZEN, 'CONTROL_ABI_HANDOFF')
    require(sum(map(len, blobs.values())) <= package.MAX_PACKAGE, 'RELEASE_SOURCE_BOUND')
    git(repo, 'diff', '--quiet', 'HEAD', '--')
    require(git(repo, 'rev-parse', 'HEAD').decode().strip() == commit, 'RELEASE_SOURCE_CHANGED')
    return blobs


def build(repo, pins, destination):
    blobs = source(repo, pins['source_commit'])
    tree = destination / 'tree'
    tree.mkdir(mode=0o700)
    for name, data in blobs.items():
        provision.write(tree, name, data)
    value = package.build(tree, destination / 'package', version=pins['version'], sequence=pins['sequence'],
                          expires=pins['expires'], source_commit=pins['source_commit'], package_url=pins['package_url'])
    require(value['xray'] == decode(blobs['manifests/xray-artifacts.json']), 'XRAY_PIN_MISMATCH')
    package.unpack(destination / 'package/routerkit.tar', value, destination / 'unpacked')
    return blobs, value


def application_files(blobs, commit):
    records, bootstrap, files = {}, {}, {}
    for name, data in blobs.items():
        record = {'sha256': digest(data), 'size': len(data)}
        if package.allowed_content(name) or name == 'manifests/entware-seed.json':
            files['application/public-runtime/' + name] = data
            records[name] = record
        elif name.startswith('desktop/seed/'):
            short = name[len('desktop/seed/'):]
            files['application/seed-bootstrap/' + short] = data
            bootstrap[short] = record
    manifest = {'schema': 'routerkit.install-bundle.v1', 'source_commit': commit, 'target': 'linux-arm64',
                'source_format': 'json', 'production_provisioned': False, 'hardware_acceptance': [],
                'release_authority': None, 'native_write_contract': None, 'public_runtime': records,
                'xray_manifest_sha256': records['manifests/xray-artifacts.json']['sha256'],
                'dependency_lock_sha256': digest(blobs['desktop/requirements.lock']), 'seed_bootstrap': bootstrap}
    files['application/install-bundle.json'] = encode(manifest)
    return files


def request(metadata, archive, trust):
    return encode({'schema': 'routerkit.runtime-signing-request.v1', 'purpose': 'routerkit.release.v1',
                   'metadata_sha256': digest(metadata), 'signing_input_sha256': digest(metadata),
                   'archive_sha256': digest(archive), 'trust_sha256': digest(encode(trust))})


def reject_opt_mutation(path):
    """Read-only destination gate, including existing aliases and /opt aliases."""
    absolute = Path(path).absolute()
    resolved = absolute.resolve(strict=False)
    roots = {Path('/opt'), Path('/opt').resolve(strict=False)}
    require(not any(candidate == root or root in candidate.parents
                    for candidate in (absolute, resolved) for root in roots),
            'RELEASE_OPT_MUTATION_FORBIDDEN')
    return resolved


@contextlib.contextmanager
def workspace():
    # gettempdir() may probe candidates with writes. Select/validate first, then
    # pin tempfile's default too so nested client verifiers use this same parent.
    selected = tempfile.tempdir
    if selected is None:
        selected = next((os.environ[name] for name in ('TMPDIR', 'TEMP', 'TMP') if os.environ.get(name)), '/tmp')
    parent = reject_opt_mutation(os.fsdecode(selected))
    fd = directory(parent)
    os.close(fd)
    previous = tempfile.tempdir
    tempfile.tempdir = str(parent)
    try:
        with tempfile.TemporaryDirectory(prefix='routerkit-release-', dir=parent) as temporary:
            # Canonicalize only tool-owned paths; user inputs stay no-follow.
            yield reject_opt_mutation(Path(temporary).resolve(strict=True))
    finally:
        tempfile.tempdir = previous


def run(args):
    # Reject forbidden destinations before any directory creation or build.
    if args.mode != 'verify':
        reject_opt_mutation(args.output)
    # Authority and all release expectations are supplied outside the candidate.
    trust_data = read(args.trust, 16384)
    trust = package.schema.validate_trust(trust_data)
    pins = {k: getattr(args, k) for k in ('source_commit', 'version', 'sequence', 'expires', 'package_url')}
    require(pins['sequence'] >= trust['minimum_sequence'], 'RELEASE_SEQUENCE_FLOOR')
    with workspace() as base:
        blobs, value = build(args.source, pins, base)
        metadata = read(base / 'package/release.json', package.MAX_FILE)
        archive = read(base / 'package/routerkit.tar')
        unsigned = {'release.json': metadata, 'routerkit.tar': archive,
                    'signing-input.bin': metadata, 'request.json': request(metadata, archive, trust),
                    **application_files(blobs, pins['source_commit'])}
        layout = unsigned
        if args.mode != 'prepare':
            if args.mode == 'assemble':
                exact_layout(args.candidate, unsigned)
                signature = read(args.signature, 64)
            else:
                signature = read(args.candidate / 'release.sig', 64)
            layout = {name: data for name, data in unsigned.items() if name not in ('request.json', 'signing-input.bin')}
            layout.update({'release.sig': signature, 'trust.json': encode(trust)})
            if args.mode == 'verify':
                exact_layout(args.candidate, layout)
            provision.write(base, 'release.sig', signature)
            verified = package.obtain(trust, metadata_file=base / 'package/release.json', signature_file=base / 'release.sig')
            require(verified == value, 'RELEASE_METADATA_CHANGED')
        # Re-read authority and source after all potentially lengthy verification.
        require(read(args.trust, 16384) == trust_data and source(args.source, pins['source_commit']) == blobs,
                'RELEASE_INPUT_CHANGED')
        if args.mode == 'verify':
            return {'result': 'RELEASE_OFFLINE_VERIFIED', 'source_commit': pins['source_commit'],
                    'package_sha256': digest(archive), 'hardware_tested': False, 'published': False}
        with provision.output(args.output) as output:
            for name, data in layout.items():
                provision.write(output, name, data)
            if args.mode == 'assemble':
                # Always verify against the original independent authority.
                verified = package.obtain(trust, metadata_file=output / 'release.json', signature_file=output / 'release.sig')
                require(verified == value, 'RELEASE_METADATA_CHANGED')
            # Rebind every copied byte and type, including authority/signature and
            # the entire application closure, before atomic publication.
            exact_layout(output, layout)
        return {'result': 'RELEASE_UNSIGNED_PREPARED' if args.mode == 'prepare' else 'RELEASE_ASSEMBLED',
                'hardware_tested': False, 'published': False}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise InstallError('RELEASE_ARGUMENTS_INVALID')


def main(argv=None):
    parser = Parser(description=__doc__)
    commands = parser.add_subparsers(dest='mode', required=True)
    for mode in ('prepare', 'assemble', 'verify'):
        cmd = commands.add_parser(mode)
        for option in ('source', 'trust'):
            cmd.add_argument('--' + option, type=Path, required=True)
        for option in ('source-commit', 'version', 'package-url'):
            cmd.add_argument('--' + option, required=True)
        for option in ('sequence', 'expires'):
            cmd.add_argument('--' + option, type=int, required=True)
        if mode != 'prepare':
            cmd.add_argument('--candidate', type=Path, required=True)
        if mode == 'assemble':
            cmd.add_argument('--signature', type=Path, required=True)
        if mode != 'verify':
            cmd.add_argument('--output', type=Path, required=True)
    try:
        args = parser.parse_args(argv)
        require(os.name == 'posix', 'RELEASE_POSIX_REQUIRED')
        print(encode(run(args)).decode(), end='')
        return 0
    except (ControlError, InstallError) as error:
        code = error.code
    except Exception:
        code = 'RELEASE_VERIFICATION_FAILED'
    print(encode({'result': code}).decode(), end='')
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
