# RouterKit package update transaction (control ABI 1)

[Русский](update-transaction.ru.md) · [Operations](../update.md)

This is source/CI functionality. No production release authority, trusted channel,
package publication or new hardware/reboot acceptance is supplied by this change.
The [Entware panel](../panel.md) uses this same backend and leaves control-v1 byte-identical. The firmware matrix remains a separate roadmap stage.

## Layout and trust

- `/opt/lib/routerkit/control-v1/routerkit_control.py`: frozen, stdlib-only recovery
  and dispatch. Adoption installs it once; packages must carry identical bytes.
  An ABI change requires a separate reviewed adoption, never self-replacement.
- `/opt/lib/routerkit/releases/<content digest>`: complete immutable runtime code,
  templates, Xray pin and direct-service packs. Python runs with bytecode writes
  disabled; the active file lists every accepted file hash, size and mode.
- `/opt/bin/routerkit`, `S00routerkit-recover`, and guarded `S23xray-direct`:
  stable entrypoints. S00 recovery precedes S10cron and S23. Service and copied
  worker entrypoints also guard recovery; a failed pending recovery prevents them
  from importing/executing the candidate. Source-checkout audit/test tools are
  not on-router acceptance tools.
- `/opt/var/lib/routerkit/update`: active record, one retained private tuple,
  write-ahead journal, rollback receipt and monotonic sequence floor. These are
  private target state, never release assets. Two accepted code generations plus
  a candidate are bounded to three; unknown leftovers require a named handoff.
- `/opt/etc/routerkit/update-trust.json`: owner-only, explicitly provisioned
  out-of-band authority. No key, trust record or channel is created automatically.

The strict `routerkit.release.v1` envelope signs the exact JSON bytes with
Ed25519. It binds repository, numeric package version, monotonic sequence,
expiry, full source commit, compatibility ABI/schema/architecture, exact package
URL/length/hash, every file hash and the complete reviewed Xray manifest.
The package is deterministic uncompressed USTAR, at most 16 MiB / 256 regular
files / 4 MiB per file. Traversal, links, sparse files, duplicate/unknown members,
PAX extensions, extra files, wrong hashes and control-ABI changes fail closed.
Xray retains its bounded ZIP extraction, exact archive hash and exact semantic
release check, including the standard official banner.

The trust record has exactly `schema: routerkit.update-trust.v1`,
`public_key_der` (hex-encoded 44-byte Ed25519 SubjectPublicKeyInfo), its SHA-256
`fingerprint`, `metadata_url` and positive `minimum_sequence`. The URL must be
an exact HTTPS GitHub release asset under this repository; its detached
signature is at the same URL plus `.sig`. Signatures use the established
[OpenSSL pkeyutl verifier](https://docs.openssl.org/3.1/man1/openssl-pkeyutl/)
with `-verify -pubin -keyform DER -rawin`, never homemade crypto. Adoption/apply
require trusted `/opt` Python, curl, OpenSSL and opkg. The Entware
[arm64 catalog](https://bin.entware.net/aarch64-k3.10/) provides `openssl-util`;
install prerequisites separately through the accepted Entware package path.
The updater does not replace its Python/OpenSSL interpreter or install packages
inside a transaction. Any prerequisite additions are additive, not rolled back.
Clock correctness is required for expiry; minimum sequence and a retained floor
prevent replay even after explicit rollback. Key rotation is an explicit trust
provisioning operation, not a response downloaded from the channel.

Check/plan can verify on a workstation using temporary files and a supplied
public trust record. They never execute target code or write `/opt`. Network
acquisition reuses the bounded TLS, address/SSRF, pinned-peer, destination and
redirect policy; proxy environment, arbitrary upstream latest and adjacent
unsigned checksums never establish authority.

## State machine and write ordering

```text
check/signature -> bounded package verification -> target prerequisites
 -> stage all code + pinned Xray + complete existing config
 -> new Xray exact version + full run -test + JSON/source compatibility
 -> reserve checkpoint/restore space -> checkpoint/fsync -> journal(prepared)/fsync
 -> journal(mutating)/fsync -> suspend accepted schedule/init boot modes
 -> stop and prove exact old epoch exit
 -> publish code pointer/binary/config/init/compatible worker
 -> prove new executable/epoch + loopback ownership + direct/all-profile HTTPS
 -> journal(committed)/fsync -> restore accepted init/cron modes + verify scheduler
 -> durable rollback receipt -> retire journal
```

One confirmation covers the transaction; `--yes` records an already-authorized
invocation. Mutation requires root Linux arm64, literal read-write external USB
EXT4 `/opt`, the explicitly accepted device/filesystem identity, trusted
`/opt` prerequisites and a shared nonblocking flock. Each write checks the
mounted backing device. The lock is the existing subscription lock inode, so
older subscription workers also exclude an update. Current install, bootstrap,
routing, subscription and autostart writers share it. Same-process helpers nest;
no public skip-lock/environment bypass or inherited-FD exception exists.
After recovery and generation verification, subscription dispatch executes the
internal implementation directly, terminating the CLI/worker chain. Enable
inspects its copied bundle with a separate read-only helper in a fresh process
while retaining the parent writer lock. Recovery inspects an older accepted
bundle through its existing read-only API; it does not require the new copied
helper to exist in that before-tuple.
Raw service execution is private to the locked owning helper, preventing nested
CLI deadlock. A pending journal blocks unrelated writers.

Every blob is fsynced before journal publication. Every publication writes an
exclusive private temporary file, flushes content/mode, renames and fsyncs its
parent. All checkpoint blobs and their directory exist durably before the
journal authorizes active mutations. The journal includes both before/after
hashes and modes. Recovery accepts only either recorded value or the precisely
recorded quiescent init/cron forms. Unknown drift, unsafe paths, corrupt blobs,
unreadable process identity or an unproven stop preserves the checkpoint and
returns `UNPROVEN` / exit 3. Multi-path writes are recoverable, not atomic.

The tuple retains complete configs, extra fragments/local manifest when present,
source and exact bindings, routing overrides, binary, active code record,
init modes, compatible copied-worker files and accepted cron bytes. Configs and
endpoint/native state are not regenerated by an update. A source that no longer
supplies compatible JSON/exact bindings produces `JSON_SOURCE_HANDOFF` before
cutover. No URI conversion, credential guessing or implicit subscription
enrollment occurs. Native Proxy/Policy/client assignments, Default, DNS, Wi-Fi
and firewall are outside the write allowlist.

## Recovery and its limits

Before a durable commit, recovery stops any accepted old/new executable epoch,
restores the entire previous tuple, verifies all recovered code hashes, and only
then starts/verifies the old runtime. After a durable commit it completes the
verified new tuple forward, including accepted schedules. It never replaces the
binary path again after starting the recovered process. Nonboot recovery proves
local process/listeners and scheduler; it cannot promise that an old upstream
still serves traffic. Boot recovery restores state without starting Xray;
normal guarded S23 later obeys the accepted autostart bit. A disabled autostart
or absent schedule stays disabled/absent.

SIGINT/TERM/HUP trigger recovery after helper process-group cleanup. Stable
recovery also identifies and reaps orphan launcher epochs/groups before stopping
Xray; known stale launcher locks are cleared only after ownership/boot proof. SIGKILL
and power loss are handled by a new stable process using only durable state.
The stable control plane, trusted interpreter, readable USB and management path
must remain available; hardware/filesystem corruption is not repaired by this
protocol. Do not edit/delete the private journal or restore files independently
when recovery is UNPROVEN. Entware's S00/S10/S23 ordering and real USB reboot
behavior still require model/build hardware acceptance.

Explicit rollback restores the one retained accepted tuple; preparing another
update retires that rollback generation. It does not lower the sequence floor.
A failure while preparing a candidate leaves the accepted active runtime intact;
unknown staging debris is reported rather than recursively deleting unrelated
files. This is a package updater, not firmware installation or unattended apply.
