"""One authenticated RouterKit + pinned Xray update transaction, control ABI 1."""
from __future__ import annotations
import argparse
import contextlib
import json
import os
from pathlib import Path
import shutil
import signal
import stat
import sys
import tempfile
import time

import routerkit_control as c
import routerkit_package as package
from routerkit_artifact_network import ArtifactNetworkError, download_pinned_archive
from routerkit_bootstrap_apply import (resolve_opkg, extract_xray_candidate, validate_version_output,
                                      run_bounded_process, sanitized_environment, BootstrapApplyError)
from routerkit_subscription import BUNDLE, CRON

TRUST = "etc/routerkit/update-trust.json"
PREVIOUS = c.STATE + "/previous.json"
PROTECTED = ("etc/routerkit/subscription/source.json", "etc/routerkit/routing-overrides.json",
             "etc/routerkit/routerkit-local-endpoints.json", TRUST)

class Runtime:
    def guard(self, root, storage=None):
        actual = c.require_target(root, storage["device"] if storage else None)
        if storage and actual != storage:
            raise c.ControlError("STORAGE_IDENTITY_MISMATCH", 1)
        resolve_opkg(root)
        # Verification is an explicit prerequisite; never install untrusted crypto
        # or replace Python/OpenSSL during an in-flight recovery transaction.
        for name in ("bin/python3", "bin/openssl", "bin/curl"):
            path = root / name
            if root not in path.resolve(strict=True).parents:
                raise c.ControlError("TRUSTED_PREREQUISITES_REQUIRED", 1)
            m = path.resolve(strict=True).stat()
            if not stat.S_ISREG(m.st_mode) or m.st_uid != 0 or m.st_mode & 0o022 or not os.access(str(path), os.X_OK):
                raise c.ControlError("TRUSTED_PREREQUISITES_REQUIRED", 1)
        handle = resolve_opkg(root)
        m = handle.resolved_path.stat()
        if m.st_uid != 0 or m.st_mode & 0o022:
            raise c.ControlError("TRUSTED_PREREQUISITES_REQUIRED", 1)
        return actual
    def version(self, binary, version, root):
        result = run_bounded_process([str(binary), "version"], timeout=10, cwd=root,
                                     env=sanitized_environment(root, root), lifecycle=None)
        if result.returncode:
            raise c.ControlError("XRAY_VERSION_INVALID", 1)
        try:
            validate_version_output(result.stdout, "Xray " + version)
        except BootstrapApplyError:
            raise c.ControlError("XRAY_VERSION_INVALID", 1) from None
    def validate(self, root, generation, binary, directory):
        try:
            c.run([str(root / "bin/python3"), "-I", "-B", str(generation / "scripts/routerkit_update_candidate.py"),
                   "validate", str(root), str(binary), str(directory)], 180)
        except c.ControlError as exc:
            if getattr(exc, "helper_returncode", None) == 4:
                raise c.ControlError("JSON_SOURCE_HANDOFF", 1) from None
            raise
    def verify(self, root, generation, traffic=True):
        c.verify(root, generation, traffic)
    def identity(self, root):
        from routerkit_autostart import AutostartPaths, verify_runtime
        from routerkit_runtime_config import configured_ports
        verification = verify_runtime(AutostartPaths(root), expected_ports=configured_ports(root / "etc/xray/configs"))
        if not verification.ok or verification.identity is None:
            raise c.ControlError("PROCESS_IDENTITY", 1)
        i = verification.identity
        return (i.pid, i.start_time, i.executable_device, i.executable_inode)
    def exited(self, identity):
        return c.epoch(identity[0]) != identity
    def schedules(self, root, generation):
        c.run([str(root / "bin/python3"), "-I", "-B", str(generation / "scripts/routerkit_update_candidate.py"), "schedule", str(root)], 30)
    def stop(self, root, hashes):
        return c.stop(root, hashes)
    def start(self, root, generation):
        c.raw_init(root, generation, "start")

@contextlib.contextmanager
def interrupted():
    def handler(signum, frame):
        raise c.ControlError("INTERRUPTED", 1)
    previous = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    try:
        for s in previous:
            signal.signal(s, handler)
        yield
    finally:
        for s, h in previous.items():
            signal.signal(s, h)

@contextlib.contextmanager
def recovery_signals():
    previous = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    try:
        for s in previous:
            signal.signal(s, signal.SIG_IGN)
        yield
    finally:
        for s, h in previous.items():
            signal.signal(s, h)

def snapshot(root):
    names = {"sbin/xray", "etc/init.d/S23xray-direct", "etc/init.d/S24xray",
             "etc/cron.d/routerkit-subscription", c.ACTIVE, *PROTECTED}
    for relative in ("etc/xray/configs", "lib/routerkit/subscription"):
        directory = root / relative
        if directory.exists():
            if directory.is_symlink() or not directory.is_dir():
                raise c.ControlError("UNSAFE_DIRECTORY", 1)
            entries = list(directory.iterdir())
            if len(entries) > 128:
                raise c.ControlError("TUPLE_BOUND", 1)
            names.update(str(p.relative_to(root)) for p in entries)
    result = {}
    total = 0
    for name in sorted(names):
        c.chain(root, root / name)
        item = c.optional(root / name)
        if item and item[1] not in (0o600, 0o644, 0o700, 0o755):
            raise c.ControlError("TUPLE_MODE_HANDOFF", 1)
        result[name] = item
        total += len(item[0]) if item else 0
    if total > 150 * 1024 * 1024:
        raise c.ControlError("TUPLE_BOUND", 1)
    if result["etc/cron.d/routerkit-subscription"] and result["etc/cron.d/routerkit-subscription"][0] != CRON.encode():
        raise c.ControlError("SCHEDULE_HANDOFF", 1)
    if (root / "var/lib/routerkit/subscription/pending.json").exists():
        raise c.ControlError("SUBSCRIPTION_RECOVERY_REQUIRED", 1)
    return result

def clean_checkpoint(root):
    if os.path.lexists(root / c.JOURNAL):
        raise c.ControlError("RECOVERY_REQUIRED")
    # The previous rollback generation is retired only before preparing another
    # update, while the accepted running tuple is still untouched and locked.
    retirement = root / c.STATE / "retiring.json"
    previous = c.optional(root / PREVIOUS)
    if previous and not retirement.exists():
        receipt = c.decode(previous[0])
        record = receipt["entries"][c.ACTIVE]["before"]
        old = c.decode(c.read(root / c.STATE / "tuple" / record["sha256"])[0])
        accepted, _ = c.active(root)
        if old["release"] != accepted["release"]:
            c.publish(root, retirement, c.encode({"release": old["release"], "files": old["files"]}))
    # Retire the rollback intent durably before deleting any of its code/blobs.
    c.remove(root, root / PREVIOUS)
    if retirement.exists():
        retired = c.decode(c.read(retirement, 1024 * 1024)[0])
        accepted, _ = c.active(root)
        if (not isinstance(retired, dict) or set(retired) != {"release", "files"}
                or not re_hash(retired["release"]) or retired["release"] == accepted["release"]
                or not isinstance(retired["files"], dict) or len(retired["files"]) > package.MAX_ENTRIES):
            raise c.ControlError("RETIREMENT_DRIFT")
        directory = root / c.RELEASES / retired["release"]
        if directory.exists():
            actual = {p.relative_to(directory).as_posix() for p in directory.rglob("*") if not p.is_dir() or p.is_symlink()}
            if not actual.issubset(retired["files"]):
                raise c.ControlError("RETIREMENT_DRIFT")
            for name, record in retired["files"].items():
                if not package.allowed_content(name):
                    raise c.ControlError("RETIREMENT_DRIFT")
                item = c.optional(directory / name)
                if item and (c.digest(item[0]), len(item[0]), item[1]) != (record["sha256"], record["size"], record["mode"]):
                    raise c.ControlError("RETIREMENT_DRIFT")
            for name in retired["files"]:
                if (directory / name).exists():
                    c.remove(root, directory / name)
            for path in sorted([p for p in directory.rglob("*") if p.is_dir()], key=lambda p: len(p.parts), reverse=True):
                path.rmdir()
            directory.rmdir()
            c.sync(directory.parent)
        c.remove(root, retirement)
    c.remove(root, root / PREVIOUS)
    directory = root / c.STATE / "tuple"
    if directory.exists():
        c.chain(root, directory / "placeholder")
        for p in directory.iterdir():
            if not re_hash(p.name):
                raise c.ControlError("CHECKPOINT_DRIFT")
            c.read(p)
            p.unlink()
        c.sync(directory)
        directory.rmdir()
        c.sync(directory.parent)

def re_hash(value):
    import re
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None

def stage_generation(root, staged, files):
    identity = c.digest(c.encode(files))
    releases = root / c.RELEASES
    c.mkdir(root, releases)
    destination = releases / identity
    if destination.exists():
        c.verify_tree(destination, files)
        return identity, destination
    # At most accepted + retained previous + candidate. Unknown leftovers must
    # be inspected, not recursively deleted by an updater.
    if len(list(releases.iterdir())) >= 3:
        raise c.ControlError("GENERATION_RETENTION_HANDOFF", 1)
    temporary = releases / ("stage-" + identity)
    c.mkdir(root, temporary)
    for path in temporary.rglob("*"):
        if path.is_symlink():
            raise c.ControlError("STAGING_DRIFT")
        if path.is_dir():
            continue
        name = path.relative_to(temporary).as_posix()
        if name not in files:
            if not path.name.startswith(".rk-"):
                raise c.ControlError("STAGING_DRIFT")
            c.read(path, package.MAX_FILE)
            c.remove(root, path)
    for name in sorted(files):
        c.mkdir(root, (temporary / name).parent)
        c.publish(root, temporary / name, c.read(staged / name)[0], files[name]["mode"])
    c.verify_tree(temporary, files)
    c.sync(temporary)
    os.replace(str(temporary), str(destination))
    c.sync(releases)
    return identity, destination

def expected_after(root, before, active_value, generation, binary, worker_bundle=BUNDLE):
    after = dict(before)
    after[c.ACTIVE] = (c.encode(active_value), 0o600)
    after["sbin/xray"] = (c.read(binary)[0], 0o755)
    old_init = before["etc/init.d/S23xray-direct"]
    if old_init is None:
        raise c.ControlError("INSTALLED_RUNTIME_REQUIRED", 1)
    after["etc/init.d/S23xray-direct"] = (c.S23, old_init[1])
    # Preserve disabled legacy S24; an enabled conflicting service is a handoff.
    old_s24 = before["etc/init.d/S24xray"]
    if old_s24 and old_s24[1] & 0o111:
        raise c.ControlError("LEGACY_INIT_CONFLICT", 1)
    worker_names = [n for n in before if n.startswith("lib/routerkit/subscription/")]
    if worker_names or before["etc/cron.d/routerkit-subscription"]:
        if before[PROTECTED[0]] is None:
            raise c.ControlError("JSON_SOURCE_HANDOFF", 1)
        for name in worker_names:
            after[name] = None
        for name in worker_bundle:
            after["lib/routerkit/subscription/" + name] = (c.read(generation / "scripts" / name)[0], 0o600)
    return after

def execute(root, before, after, generation, runtime):
    runtime.verify(root, c.active(root)[1], False)
    if snapshot(root) != before:
        raise c.ControlError("TUPLE_DRIFT", 1)
    clean_checkpoint(root)
    unique = {c.digest(item[0]): len(item[0]) for mapping in (before, after) for item in mapping.values() if item}
    required = sum(unique.values()) + max(unique.values()) + 16 * 1024 * 1024
    if shutil.disk_usage(root).free < required:
        raise c.ControlError("RECOVERY_SPACE_REQUIRED", 1)
    try:
        journal = c.checkpoint(root, before, after, was_running=True)
    except BaseException:
        if os.path.lexists(root / c.JOURNAL):
            with recovery_signals():
                try:
                    c.recover(root)
                except BaseException:
                    raise c.ControlError("UNPROVEN") from None
        raise
    try:
        journal["phase"] = "mutating"
        c.publish(root, root / c.JOURNAL, c.encode(journal))
        c.validate_current(root, journal)
        c.quiesce(root, journal)
        old_epoch = runtime.identity(root)
        runtime.stop(root, {c.digest(before["sbin/xray"][0])})
        if not runtime.exited(old_epoch):
            raise c.ControlError("STOP_UNPROVEN")
        # No executable path replacement precedes proof that the old epoch exited.
        c.write_side(root, journal, "after", schedules=False)
        runtime.start(root, generation)
        runtime.verify(root, generation, True)
        if runtime.identity(root) == old_epoch:
            raise c.ControlError("START_EPOCH_UNPROVEN")
        c.validate_current(root, journal)
        journal["phase"] = "committed"
        c.publish(root, root / c.JOURNAL, c.encode(journal))
        c.write_side(root, journal, "after", schedules=True, only_schedules=True)
        runtime.schedules(root, generation)
        c.publish(root, root / PREVIOUS, c.encode(journal))
        c.remove(root, root / c.JOURNAL)
        return "UPDATED"
    except BaseException:
        with recovery_signals():
            try:
                c.recover(root)
            except BaseException:
                raise c.ControlError("UNPROVEN") from None
        # A committed journal recovers forward; report it explicitly, not rollback.
        if c.decode(c.read(root / PREVIOUS)[0])["phase"] == "committed":
            return "UPDATED_RECOVERED"
        raise c.ControlError("ROLLED_BACK", 1) from None

def installed_entrypoints(root):
    for name, data in (("lib/routerkit/control-v1/routerkit_control.py", Path(__file__).with_name("routerkit_control.py").read_bytes()),
                       ("etc/init.d/S00routerkit-recover", c.BOOT), ("bin/routerkit", c.CLI)):
        if c.optional(root / name) != (data, 0o600 if name.endswith(".py") else 0o755):
            raise c.ControlError("ENTRYPOINT_ADOPTION_REQUIRED", 1)
    if c.read(root / "etc/init.d/S23xray-direct")[0] != c.S23:
        raise c.ControlError("ENTRYPOINT_ADOPTION_REQUIRED", 1)

def acquire_xray(value, directory, *, archive=None):
    """Use the same pinned archive/extraction gate for adoption and apply."""
    artifact = value["xray"]["artifacts"]["linux-arm64"]
    candidate_archive = directory / "xray.zip"
    if archive:
        candidate_archive.write_bytes(c.read(archive)[0])
        candidate_archive.chmod(0o600)
    else:
        download_pinned_archive(artifact["download_url"], candidate_archive, expected_url=artifact["download_url"])
    if c.digest(c.read(candidate_archive)[0]) != artifact["sha256"]:
        raise c.ControlError("XRAY_HASH_INVALID", 1)
    binary = directory / "xray"
    extract_xray_candidate(candidate_archive, binary)
    return binary


def adopt(root, repo, *, device, runtime=None, archive=None):
    runtime = runtime or Runtime()
    storage = runtime.guard(root)
    if storage["device"] != device:
        raise c.ControlError("STORAGE_IDENTITY_MISMATCH", 1)
    with c.locked(root):
        c.mkdir(root, root / c.STATE)
        if os.path.lexists(root / c.JOURNAL):
            c.recover(root)
        if (root / c.ACTIVE).exists():
            try:
                installed_entrypoints(root)
            except c.ControlError:
                if c.active(root)[0]["sequence"] != 0:
                    raise
            else:
                runtime.verify(root, c.active(root)[1], True)
                return "UNCHANGED"
        # Safe additive seed installation precedes every wrapper. This ABI is
        # immutable; a different installed seed must never be overwritten.
        seed = root / "lib/routerkit/control-v1/routerkit_control.py"
        seed_data = (repo / "scripts/routerkit_control.py").read_bytes()
        old = c.optional(seed)
        if old and old != (seed_data, 0o600):
            raise c.ControlError("CONTROL_ABI_HANDOFF", 1)
        with tempfile.TemporaryDirectory(prefix="routerkit-adopt-") as temporary:
            base = Path(temporary)
            meta = package.build(repo, base / "package", version="0.0.0", sequence=1,
                expires=int(time.time()) + 86400, source_commit="0" * 40,
                package_url="https://github.com/" + package.REPOSITORY + "/releases/download/unpublished/routerkit.tar")
            staged = base / "staged"
            staged.mkdir(mode=0o700)
            package.unpack(base / "package/routerkit.tar", meta, staged)
            # All existing JSON/config/source checks happen before active writes.
            if c.read(root / "etc/init.d/S23xray-direct")[0] not in (c.S23, c.read(repo / "templates/S23xray-direct")[0]):
                raise c.ControlError("INIT_TEMPLATE_HANDOFF", 1)
            runtime.version(root / "sbin/xray", meta["xray"]["upstream"]["release_tag"][1:], root)
            pinned = acquire_xray(meta, base, archive=archive)
            installed_hash = c.digest(c.read(root / "sbin/xray")[0])
            if installed_hash != c.digest(c.read(pinned)[0]):
                raise c.ControlError("INSTALLED_XRAY_ARTIFACT_MISMATCH", 1)
            with tempfile.TemporaryDirectory(prefix="routerkit-config-") as config_tmp:
                config = Path(config_tmp)
                for p in (root / "etc/xray/configs").iterdir():
                    data, mode = c.read(p)
                    (config / p.name).write_bytes(data)
                    (config / p.name).chmod(mode)
                runtime.validate(root, staged, root / "sbin/xray", config)
            identity, generation = stage_generation(root, staged, meta["files"])
            existing = c.optional(root / c.ACTIVE)
            if existing:
                accepted, current = c.active(root)
                if accepted["release"] != identity:
                    raise c.ControlError("ALREADY_ADOPTED", 1)
            accepted = {"schema": 1, "release": identity, "files": meta["files"], "sequence": 0,
                        "version": "0.0.0", "storage": storage, "binary_sha256": installed_hash,
                        "provenance": provenance(meta)}
            for name, expected in (("etc/init.d/S00routerkit-recover", c.BOOT), ("bin/routerkit", c.CLI)):
                item = c.optional(root / name)
                if item and item[0] != expected:
                    raise c.ControlError("ENTRYPOINT_CONFLICT", 1)
            if c.digest(c.read(root / "sbin/xray")[0]) != installed_hash:
                raise c.ControlError("BINARY_DRIFT", 1)
            for path, data, mode in ((seed, seed_data, 0o600), (root / c.ACTIVE, c.encode(accepted), 0o600)):
                c.mkdir(root, path.parent)
                c.publish(root, path, data, mode)
            runtime.verify(root, generation, True)
            # Entry guards are safe additive adoption: they dispatch the already
            # coherent accepted generation. They never depend on a later update.
            c.publish(root, root / "etc/init.d/S23xray-direct", c.S23, c.read(root / "etc/init.d/S23xray-direct")[1])
            worker_entry = root / "lib/routerkit/subscription/routerkit-subscription.py"
            if worker_entry.exists():
                c.publish(root, worker_entry, c.read(generation / "scripts/routerkit-subscription.py")[0])
            # This hook remains available even if later adoption writes fail.
            c.publish(root, root / "etc/init.d/S00routerkit-recover", c.BOOT, 0o755)
            c.mkdir(root, root / "bin")
            c.publish(root, root / "bin/routerkit", c.CLI, 0o755)
            before = snapshot(root)
            after = expected_after(root, before, accepted, generation, root / "sbin/xray", meta["worker_bundle"])
            for name in after:
                c.mkdir(root, (root / name).parent)
            return execute(root, before, after, generation, runtime)

def panel_compatibility(root, files, generation):
    """Panel state/supervisor stay outside frozen tuple ABI 1 and survive rollback.

    Never strand an installed panel on a package without compatible entry/assets,
    or replace its stable bootstrap through a generation update.
    """
    if not (root / "etc/routerkit/panel/config.json").exists():
        return
    required = {"scripts/routerkit_home.py", "scripts/routerkit_home_native.py",
                "scripts/routerkit_panel.py", "scripts/routerkit_panel_boot.py",
                "assets/panel/index.html", "assets/panel/app.js", "assets/panel/style.css"}
    if not required.issubset(files):
        raise c.ControlError("PANEL_PACKAGE_HANDOFF", 1)
    try:
        package.verify_panel_closure(files, generation)
    except c.ControlError:
        raise c.ControlError("PANEL_PACKAGE_HANDOFF", 1) from None
    installed = c.read(root / "lib/routerkit/panel-v1/routerkit_panel_boot.py")[0]
    if c.read(generation / "scripts/routerkit_panel_boot.py")[0] != installed:
        raise c.ControlError("PANEL_BOOT_ABI_HANDOFF", 1)


def apply(root, value, staged, *, archive=None, runtime=None, verified_trust=None):
    runtime = runtime or Runtime()
    c.verify_tree(staged, value["files"])
    runtime.guard(root)
    with c.locked(root), interrupted():
        if os.path.lexists(root / c.JOURNAL):
            c.recover(root)
        from routerkit_mutation import require_source_consistent
        require_source_consistent(root)
        panel_compatibility(root, value["files"], staged)
        accepted, old_generation = c.active(root)
        runtime.guard(root, accepted["storage"])
        installed_entrypoints(root)
        if verified_trust is not None and package.load_trust(root / TRUST) != verified_trust:
            raise c.ControlError("TRUST_DRIFT", 1)
        enforce_floor(root, value)
        if value["sequence"] < accepted["sequence"] or value["sequence"] == accepted["sequence"] and c.digest(c.encode(value["files"])) != accepted["release"]:
            raise c.ControlError("REPLAY_REJECTED", 1)
        if value["sequence"] == accepted["sequence"]:
            runtime.verify(root, old_generation, True)
            return "UNCHANGED"
        with tempfile.TemporaryDirectory(prefix="candidate-", dir=str(root / c.STATE)) as temporary:
            base = Path(temporary)
            before = snapshot(root)
            conf = base / "configs"
            conf.mkdir(mode=0o700)
            for name, item in before.items():
                if name.startswith("etc/xray/configs/") and item:
                    (conf / Path(name).name).write_bytes(item[0])
                    (conf / Path(name).name).chmod(item[1])
            binary = acquire_xray(value, base, archive=archive)
            runtime.version(binary, value["xray"]["upstream"]["release_tag"][1:], root)
            c.verify_tree(staged, value["files"])
            runtime.validate(root, staged, binary, conf)
            if {p.name: c.read(p) for p in conf.iterdir()} != {Path(n).name: x for n, x in before.items() if n.startswith("etc/xray/configs/") and x}:
                raise c.ControlError("CANDIDATE_CONFIG_DRIFT", 1)
            clean_checkpoint(root)
            identity, generation = stage_generation(root, staged, value["files"])
            updated = dict(accepted, release=identity, files=value["files"], sequence=value["sequence"], version=value["version"],
                           binary_sha256=c.digest(c.read(binary)[0]), provenance=provenance(value))
            after = expected_after(root, before, updated, generation, binary, value["worker_bundle"])
            for name in after:
                c.mkdir(root, (root / name).parent)
            c.publish(root, root / c.STATE / "floor.json", c.encode({"sequence": value["sequence"], "release": identity}))
            return execute(root, before, after, generation, runtime)

def rollback(root, runtime=None):
    runtime = runtime or Runtime()
    runtime.guard(root)
    with c.locked(root), interrupted():
        if os.path.lexists(root / c.JOURNAL):
            c.recover(root)
            return "RECOVERED"
        from routerkit_mutation import require_source_consistent
        require_source_consistent(root)
        accepted, _ = c.active(root)
        runtime.guard(root, accepted["storage"])
        receipt = c.decode(c.read(root / PREVIOUS)[0])
        previous_active = c.decode(c.read(root / c.STATE / "tuple" / receipt["entries"][c.ACTIVE]["before"]["sha256"])[0])
        panel_compatibility(root, previous_active["files"], root / c.RELEASES / previous_active["release"])
        if receipt["phase"] != "committed":
            raise c.ControlError("NO_COMMITTED_ROLLBACK", 1)
        receipt["phase"] = "mutating"
        c.validate_journal(root, receipt)
        c.validate_current(root, receipt)
        # Journal durable first: validation failure never discards rollback data.
        c.publish(root, root / c.JOURNAL, c.encode(receipt))
        c.recover(root)
        return "ROLLED_BACK"

def provenance(value):
    return {"source_commit": value["source_commit"], "package_sha256": value["package"]["sha256"],
            "xray_version": value["xray"]["upstream"]["release_tag"],
            "xray_archive_sha256": value["xray"]["artifacts"]["linux-arm64"]["sha256"]}


def enforce_floor(root, value):
    floor = c.optional(root / c.STATE / "floor.json")
    if floor:
        saved = c.decode(floor[0])
        if not isinstance(saved, dict) or set(saved) != {"sequence", "release"} or type(saved["sequence"]) is not int or not 1 <= saved["sequence"] < 2**63 or not re_hash(saved["release"]):
            raise c.ControlError("SEQUENCE_FLOOR_UNPROVEN")
        if value["sequence"] < saved["sequence"] or value["sequence"] == saved["sequence"] and c.digest(c.encode(value["files"])) != saved["release"]:
            raise c.ControlError("REPLAY_REJECTED", 1)


def status(root):
    result = {"schema": "routerkit.update-status.v1", "result": "NOT_ADOPTED", "stage": "idle", "production_channel_configured": (root / TRUST).exists()}
    if (root / c.JOURNAL).exists():
        result.update(result="RECOVERY_REQUIRED", stage="recovery")
    elif (root / c.ACTIVE).exists():
        accepted, _ = c.active(root)
        result.update(result="ADOPTED", version=accepted["version"], sequence=accepted["sequence"])
    return result

def add_arguments(parser):
    parser.add_argument("mode", choices=("check", "plan", "apply", "status", "rollback", "adopt"))
    parser.add_argument("--trust-file")
    parser.add_argument("--metadata-file")
    parser.add_argument("--signature-file")
    parser.add_argument("--package-file")
    parser.add_argument("--xray-archive")
    parser.add_argument("--device", help="Explicit external USB block partition, adoption only")
    parser.add_argument("--yes", action="store_true")
    parser.add_argument("--json", action="store_true", help="All results are secret-safe JSON")

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    add_arguments(parser)
    args = parser.parse_args(argv)
    root = Path("/opt")
    try:
        if args.mode == "status":
            print(json.dumps(status(root), sort_keys=True))
            return 0
        if args.mode in ("apply", "rollback", "adopt"):
            # Fail on a workstation before downloads, subprocess target code or writes.
            c.require_target(root, args.device if args.mode == "adopt" else None)
            Runtime().guard(root)
            if args.trust_file:
                raise c.ControlError("APPLY_USES_INSTALLED_TRUST", 2)
            if not args.yes:
                print("Apply one RouterKit/Xray transaction with verified recovery? [y/N] ", end="", file=sys.stderr)
                if input().strip().lower() not in ("y", "yes"):
                    raise c.ControlError("CANCELLED", 1)
        if args.mode == "adopt":
            if not args.device:
                raise c.ControlError("USB_TARGET_SELECTION_REQUIRED", 2)
            result = adopt(root, Path(__file__).resolve().parents[1], device=args.device,
                           archive=Path(args.xray_archive) if args.xray_archive else None)
        elif args.mode == "rollback":
            result = rollback(root)
        else:
            trust_path = Path(args.trust_file) if args.trust_file else root / TRUST
            if not trust_path.exists():
                print(json.dumps({"schema": "routerkit.update-status.v1", "result": "TRUST_NOT_CONFIGURED", "stage": "trust"}))
                return 0 if args.mode in ("check", "plan") else 1
            trust = package.load_trust(trust_path)
            minimum = c.active(root)[0]["sequence"] if (root / c.ACTIVE).exists() else 1
            value = package.obtain(trust, metadata_file=Path(args.metadata_file) if args.metadata_file else None,
                signature_file=Path(args.signature_file) if args.signature_file else None, minimum=minimum,
                openssl=root / "bin/openssl" if args.mode == "apply" else None)
            enforce_floor(root, value)
            result = "UPDATE_AVAILABLE"
            if (root / c.ACTIVE).exists():
                accepted, _ = c.active(root)
                if value["sequence"] == accepted["sequence"]:
                    if c.digest(c.encode(value["files"])) != accepted["release"]:
                        raise c.ControlError("REPLAY_REJECTED", 1)
                    result = "UNCHANGED"
            if args.mode != "check":
                with tempfile.TemporaryDirectory(prefix="routerkit-package-") as temporary:
                    base = Path(temporary)
                    archive = Path(args.package_file) if args.package_file else base / "routerkit.tar"
                    if not args.package_file:
                        url = value["package"]["url"]
                        download_pinned_archive(url, archive, expected_url=url, max_archive_bytes=package.MAX_PACKAGE)
                    staged = base / "code"
                    staged.mkdir(mode=0o700)
                    package.unpack(archive, value, staged)
                    if args.mode == "apply":
                        result = apply(root, value, staged, archive=Path(args.xray_archive) if args.xray_archive else None, verified_trust=trust)
                    else:
                        result = "PLAN_READY"
            print(json.dumps({"schema": "routerkit.update-status.v1", "result": result, "stage": "complete" if args.mode == "apply" else "verified", "version": value["version"], "sequence": value["sequence"]}, sort_keys=True))
            return 0
        print(json.dumps({"schema": "routerkit.update-status.v1", "result": result, "stage": "complete"}, sort_keys=True))
        return 0
    except c.ControlError as exc:
        print(json.dumps({"schema": "routerkit.update-status.v1", "result": exc.code, "stage": "failed"}, sort_keys=True))
        return exc.exit_code
    except (ArtifactNetworkError, BootstrapApplyError, OSError, ValueError, TypeError, KeyError, EOFError, RecursionError):
        print('{"schema":"routerkit.update-status.v1","result":"PREPARATION_REJECTED","stage":"failed"}')
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
