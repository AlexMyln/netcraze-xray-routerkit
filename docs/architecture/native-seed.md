# Native API and offline seed: source contract

[Русский](native-seed.ru.md) · [Desktop architecture](desktop-installer.md)

[Offline provisioning tooling](../install-bundle-provisioning.md) now supplies
prepare → external signature → assemble → verify. It reconstructs all seed
entries from the pinned installer/IPKs and app-bound bootstrap/runtime source.
No private-key interface exists. Empty acceptance supports synthetic verification
only; the build boundary rejects it before embedding any authority. Default
public artifacts remain unprovisioned. The accepted-hardware binary path and
production key custody/publication remain untested/unperformed here.

This continuation of 6.1 implements typed native primitives, an offline seed
builder, purpose-separated Ed25519 verification and a narrow target first-run
service. `NativeStages` now connects these owners to the Qt wizard, including
read-only reconnect and durable substep resume. The public build still performs
real-router **diagnostics only**: no production seed authority, runtime capsule
or exact hardware acceptance is provisioned. These modules must not be advertised as a
working production installer. Neither CI nor a static firmware image proves USB,
component, reboot, native identity or network recovery on a router.

## Primary evidence, inspected as data on 2026-12-01

| Source | Identity | Facts used |
|---|---|---|
| [Vendor NC-3812 CLI 5.1 manual](https://files.support.netcraze.ru/Download/CLI/5.1/RU/cli_manual_nc-3812.pdf) | SHA-256 `d6f6fb0bd62f18b34b13036b1e0f0686a0497406a6062a4fd7f58c3a36f8dfa5` | Pages 69–71: component catalog/queue/commit; 472: explicit EXT4 initialization; 551–552: OPKG disk/initrc; 689–691: media identity/partitions. USB default preset is NTFS. |
| [Official firmware](https://osvault.netcraze.ru/NC-3812/5.01/NC-3812_stable_5.1.9_5.01.C.9.0-3.bin) | 28,966,972 bytes; SHA-256 `39b74270e3eb8d7fe17aee4a43840f5af151530a6a7d3b0cd69f3960d8f209e2` | Read-only SquashFS inspection at offset 2,097,152. Web client `main-F2B3C5E.js`: typed media/component/OPKG objects; RCI `put`, multipart `fui`, CI file read. `/bin/ndmc` hash is pinned separately. No firmware code was executed on the development Mac. |
| [Official OPKG component source documentation](https://github.com/ndmsystems/packages/wiki/Opkg-Component) | Vendor-owned documentation | Native `/opt`, archive extraction and prefixed hook interpreter; hook queue has a 24-second bound. |
| [Entware ARM64 installer](https://bin.entware.net/aarch64-k3.10/installer/aarch64-installer.tar.gz) | 3,239,233 bytes; SHA-256 `a34c04cca5b5da3d8b7f8fa6e2a20f9e9f78b68157129da8754e117b08bcc287` | Initial ARM64 loader, libraries, BusyBox and opkg. The original install script/HTTP feeds/SSH setup are excluded. |
| [Base catalog](https://bin.entware.net/aarch64-k3.10/Packages), [Keenetic catalog](https://bin.entware.net/aarch64-k3.10/keenetic/Packages) | Snapshot hashes and 51 exact package records in `manifests/entware-seed.json` | Full prerequisite closure, explicit virtual provider `ca-certs -> ca-bundle`, exact versions/sizes/hashes. Mutable catalogs are never queried by the target installer. |

These are schema/source observations, not matrix acceptance. In particular the
native identity/network schemas are also represented in the [original Rust client
0.1.1 source](https://docs.rs/crate/keenetic-rci/0.1.1/source/src/model/identification.rs): version,
identification, system mode, internet status and interface summaries. This is
primary implementation evidence, not vendor certification. The adapter binds
all five identification fields, checks `hwid == hw_id`, and retains display
release separately from exact NDM build. The complete ordinary network/boot
snapshot remains unproven on hardware. The typed adapter rejects missing identity
instead of inferring it from a model name. Its empty signed acceptance list cannot
authorize any write. No pending compatibility-matrix patch was imported.

## Exact native operations

`NativeInstall` exposes named methods, no caller-supplied RCI/path/command. It
requires verified native HTTPS and an accepted exact target/operation from a
verified seed envelope. The existing explicit LAN HTTP option remains diagnostic.

Before writes it retains a protected startup checkpoint and fresh target/media
evidence. Initialization always names the explicitly confirmed external disk and
`preset: ext4`. Internal/ambiguous/in-use storage and any existing OPKG volume are
rejected. An unused auto-mounted USB now has an explicit, immutable partition
plan and a separate `storage-unmount` acceptance/journal step; see below. Success needs a fresh mounted EXT4 UUID plus SWAP on the same USB
serial/port/size. Unknown submission is queried, never repeated. Component
planning preserves installed entries, resolves catalog dependencies/conflicts,
and rejects a different catalog firmware/channel. Queue, commit and reboot proof
are separate; a decreased uptime alone never proves ordinary network recovery.

Upload uses native RCI `put` with a fixed volume/path/size, then `fui` multipart.
Every seed and non-secret binding archive is read back through authenticated CI
and hashed. OPKG disk/initrc must match running readback before save, and saved
readback afterward. A saved OPKG configuration is not seed/runtime health.
An unknown activation can be resolved only by matching both states, without
repeating activation or persistence. Journal files use the existing private
Windows DACL / POSIX fsync store, with bounded no-replay claims.
Both uploaded archives are re-read immediately before OPKG activation; an old
upload receipt cannot authorize replaced bytes.

The v2 seed envelope includes an exact firmware tuple and explicit WAN/LAN/Wi-Fi
interface ids/types. No first-interface heuristic establishes network health.
GUI provisioning loads public keys only from the application release root,
never the selected bundle directory. Before USB confirmation it verifies the
seed signature/source/lock, every IPK, the standard signed runtime capsule and
authority fingerprint, Xray pin, frozen control bytes, archive metadata and the
complete identical bootstrap/runtime file tree. Source/CI provides none of those
production authorities. Synthetic acceptance is rejected by the public policy.

`Session` retries reads only, with bounded reconnect and fresh authenticated
target identity. Passwords remain memory-only; a new GUI process requires login.
Native mutations have a local intent before submission and operation-specific
readback queries. Seed jobs also bind action and request digest. Unknown/dead
claims stop, running jobs are polled, and a completed result is never resubmitted.
After seed upload an address change requires explicit re-enrollment review;
automatic address rebinding is not implemented. Before seed, component reboot
evidence uses exact identity, decreasing uptime, catalog and full network reads;
after seed, boot id and USB device/UUID plus fresh runtime proof are required.

## Seed, target execution and secrets

`desktop/packaging/seed.py` downloads only the locked official HTTPS artifacts,
verifies hashes, IPK control identity/dependencies and all data paths/links/modes,
then builds a reproducible archive. Current BusyBox IPK has setuid mode and is
excluded; the pinned initial BusyBox is normalized to ordinary executable mode.
No dropbear, default password, vendor installer, feed update or SSH change is
included. Offline opkg receives the complete local closure with a feed-free
configuration. Cron enrollment is still owned by the existing explicit opt-in
subscription path; this seed does not configure a schedule.

The pinned cron service unconditionally sources `/opt/etc/init.d/rc.func`.
The lock therefore also pins `opt-ndmsv2_1.0-17_aarch64-3.10_kn.ipk` as a
provenance-only source: only the hash/mode-bound `rc.func` is extracted. Its
accounts, boot scripts, profile and lifecycle hooks are not installed. The raw
source IPK is retained outside the install-package glob for exact offline
reconstruction. Five pinned initial BusyBox applet links (`pidof`, `expr`,
`sleep`, `logger`, `killall`) and a feed-free default `/opt/etc/opkg.conf`
complete these service dependencies. `/opt/lib/functions.sh` is intentionally
absent: the actual locked package hooks guard that optional import with an
immediate successful exit. No new vendor lifecycle helper starts services.
Build, offline reconstruction and GUI verification before USB confirmation use
the same closure check, including the source IPK and exact extracted helper.

The seed hook detaches with the provided BusyBox primitive and a PID file. The
job proves root/Linux/arm64, one literal USB EXT4 `/opt` and the confirmed volume
UUID before package work. Its durable claim prohibits another install after an
unknown result. After Python installation it uses `Runtime.guard`, proves the
same filesystem identity and exact installed package versions. Source/CI builds
without a runtime capsule stop at the explicit capsule-required state.

An optional separately provisioned standard signed RouterKit capsule is verified
by the existing package/TargetWorker owners. The seed contains only tracked
allowlisted public runtime source; signed seed delivery binds it to the exact
source commit and lock. No permanent signing key is generated. Desktop Ed25519
verification uses pinned PyCA cryptography, a separate signature purpose, explicit
out-of-band public keys, exact source/lock/archive/file checks, and no TOFU.

Only after package acceptance may the narrow TLS first-run service be provisioned.
It generates its TLS key and random enrollment capability on the target in a
private directory. Desktop obtains the public certificate and capability through
the already authenticated native HTTPS file channel, binding certificate, address
and selected volume. Normal TLS hostname/certificate validation remains enabled;
no global CA is installed. Router admin credentials never enter the seed/spool.
The service has an hour bound, Host/Origin/header/body/time limits, no CORS and a
fixed job allowlist. Profiles/panel passwords travel in TLS bodies and protected
request files, never argv/query/logs. Runtime jobs use the verified package;
native/panel jobs use fresh frozen dispatch after adoption. Worker PID epochs
distinguish running, dead/reused and unknown states without replay.

The seed resume hook is enabled only after healthy adoption. The controller must
switch OPKG to the normal `/opt/etc/initrc` with verified save before final boot
recovery; `NativeStages` implements the readback/save/reboot/reconnect sequence.
Final panel
handoff is explicit: only a completed panel job plus the existing Home gate may
retire enrollment and the seed boot hook. A panel config file alone is insufficient.
A durable target completion receipt is written before listener retirement. The
desktop stores the verified panel handoff first; a fresh process can finish by
reading that receipt through native TLS without reopening enrollment.

## Verification and remaining gates

Windows/Linux tests cover native TLS wire operations, authentication boundaries,
signature/source/lock/hash checks, archive rejection, exact USB selection,
no-op/component catalog guards, corrupt upload, fresh-process resume and detached
private job claims. The new TLS lab exercises the real native/seed protocols,
v2 signature/closure/package validators and `NativeStages` through actual Qt
controls. It covers eight lost-response points, cancellation, a fresh process
after format, a new window during an accepted runtime job, and final real panel
assets over validated TLS after seed retirement. Kernel/NDM/USB/Xray effects and
hardware eligibility alone are synthetic; the test authority is temporary and
its acceptance cannot pass the production verifier. Legacy tests remain separate.
Linux CI additionally builds the real locked dependency candidate and executes
ARM64 Python/SSL, OpenSSL, curl, opkg and the detach primitive under QEMU userspace.
Real-closure regressions remove required service files/links/provenance and
exercise both pre-confirmation and reconstruction rejection. A shell harness
uses the pinned `S10cron`/`rc.func` logic with only the source path relocated;
stub commands model start/status/repeated-start/stop in a private directory.
QEMU also probes the five actual BusyBox applets; signalling/syslog applets use
help-only invocations. No cron daemon or host `/opt` is used by these checks.
The ARM64 check does **not** run the target install hook, format/mount USB, emulate
NDM, prove package postinst execution, or supply hardware acceptance. No unsigned
Entware seed binary is published as an artifact.

Still required: accepted exact native identity/network/boot/media behavior,
a separately provisioned
seed/runtime trust delivery, and a canary hardware run. Source paths and typed
fixtures are useful reviewable implementation; all of these gates remain closed
in the public app. Production release and roadmap item 7 remain outside this preview.


## Auto-mounted USB and first native TLS trust (source continuation)

The same pinned NC-3812 CLI manual documents `system mount`/`no mount` on page
790 and partition mount on page 474. Page 472 describes initialization's own
unmount/cache-sync/partition-table destruction. The pinned firmware web client
uses `system.mount` with a list of `{filesystem: UUID + ":", no: true}`.
This adapter chooses that typed operation as a separately journalled substep,
rather than relying on initialization to erase a mounted disk. These are static
source observations; no current model/build acceptance is implied.

Before consent the Qt page shows exact router build, USB serial/port/size,
partition ids, UUIDs, filesystems and mount states, whole-disk data loss and
SWAP + EXT4. The private receipt digest binds this plan. New mounted disks need
an independently accepted `storage-unmount` operation in the signed seed;
old acceptance for initialization alone does not authorize unmount. Plans reject
internal/system storage, unknown/busy states, any application use, active swap,
existing OPKG and UUID collisions across disks. Only those exact mounted UUIDs
are submitted. Readback must retain the same disk and partition identities and
show all partitions unmounted before initialization. The completed native unmount
receipt is required as well; a caller cannot skip it by supplying an old plan. `UNMOUNTING` is polled by
reads; unchanged/no-op, partial/unknown and lost-before-claim outcomes never
permit replay. UUID/serial/port/size drift stops. After components/reboot, the
confirmed plan is checked again; consent is not reconstructed from a new disk.

`native_tls` implements the first native trust ceremony without a network TOFU
path. Select one public PEM/DER certificate obtained through an independently
trusted channel, review the displayed exact origin/SHA-256/expiry, and explicitly
confirm independent fingerprint verification. The app verifies time and IP SAN,
keeps standard certificate/hostname verification and checks the exact leaf hash
before any HTTP bytes, including `/auth`. This is per-origin app trust, never an
OS/browser CA install. Public certificate bytes and the authenticated target
identity hash persist in the private local store, so restart needs login but no
new certificate import/confirmation. Origin, leaf or authenticated identity
changes fail closed; automatic rotation/rebinding is absent. Seed TLS continues
to enroll over that authenticated native file channel and now pins its leaf too.

An out-of-band native certificate with the correct IP SAN is still a required
input. The vendor's [initial setup guide](https://support.netcraze.ru/giga/nc-1013/ru/13521-initial-setup-wizard.html)
describes a human certificate installation, not an authenticated programmatic
first-enrollment endpoint; no such endpoint is invented here. Merely downloading
an unknown server certificate or using HTTP diagnostics cannot establish trust.
The [Python TLS contract](https://docs.python.org/3.12/library/ssl.html#ssl.create_default_context)
explains the standard validation retained by this adapter. On the pinned desktop
Python 3.12 runtime, `VERIFY_X509_PARTIAL_CHAIN` makes the explicitly confirmed
exact leaf a trust anchor, including a CA-issued non-self-signed leaf, without
importing its issuer. `CERT_REQUIRED`, hostname/time checks and the mandatory
peer SHA check before HTTP/auth remain intact. Real local TLS regressions cover
that positive handshake, wrong leaf, a TLS-valid sibling under a trusted issuer,
IP mismatch and expired leaf. This desktop OpenSSL result does not establish
native CrazeDNS upstream certificate acceptance. This trust does not
establish browser trust for the final panel; its authenticated fingerprint and
explicit browser handoff remain separate. Remote HTTPS/CrazeDNS has its own owner.
Public GUI stays diagnostic until genuine release provisioning and exact real
hardware acceptance, including this new operation, are supplied.
