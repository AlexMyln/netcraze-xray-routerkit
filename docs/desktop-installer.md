# Windows / Linux first-install preview (6.1)

[Русский](desktop-installer.ru.md) · [Architecture](architecture/desktop-installer.md)

This is a **working source/synthetic preview, not a production installer**.
It includes native Qt screens, a common Python core, a restricted synthetic
native server, a fresh-process target worker, durable resume, and portable build
workflows. Real-router writes are deliberately unavailable in this preview.
No router or hardware canary was available for this work. No production device,
firmware, USB, component, management configuration or recurring job was changed.

## Intended journey and current boundary

The intended release journey is: download/open the application → connect a new
USB to the router → authenticate → check the exact router/build/USB identity and
confirm its erasure and required component/reboot scope → enter JSON/HTTPS VPN
source, explicitly choose 1–3 nodes and optional devices → automatic preparation
and verification → separate-password HTTPS RouterKit panel. All selected nodes
become contiguous slots 1–3; selected devices initially use slot 1, as stated by
the wizard. Unselected devices and Default are preserved.

The preview executable can attempt bounded native login/version diagnostics for
one explicitly selected RFC1918 IPv4 address. The default route supplies a hint;
there is no subnet/fleet scan. An unknown native response is a diagnostic,
never permission to write. Without release provisioning authentication ends at
`NATIVE_WRITE_CONTRACT_REQUIRED`. The source GUI now connects native API/seed via
`NativeStages`. Its synthetic TLS journey uses the same auth/RCI/upload/seed
protocols and real common JSON/generation/strict-plan/native-verification code;
USB/components/boot/Entware/Xray traffic remain simulated OS boundaries.

Typed HTTP schemas, authenticated seed handoff, pinned offline closure and the
full GUI stage adapter are implemented with source/fixture proof. **Hardware
acceptance and production provisioning are absent.** Choosing a bundle folder
supplies no trust keys: app-provisioned authority, a signed v2 seed, standard
runtime capsule and exact model/build/operation acceptance are required. The
complete bundle is verified before USB confirmation. No `/opt` code runs on
the workstation. The firmware matrix in
separate PR #64 is not included in this branch; its later exact-tuple adapter
must not infer support from build/version prefixes.

## New USB preparation

The USB page now shows an irreversible target-specific plan before the single
erase consent: router/build, USB serial/port/size and exact partition UUIDs.
Unused auto-mounted storage uses a separately accepted typed unmount, readback,
then SWAP + EXT4 initialization. Busy/in-use/internal/system/ambiguous/existing
OPKG targets remain blocked. A changed UUID or unknown operation cannot trigger
another write. No desktop formatting or operator shell/Python/Git is required by
this source GUI flow. Real media/component behavior is still an acceptance gate.

## Portable builds

Maintainer GUI/seed builds require committed tracked source and recheck its
identity before publishing output. Unstaged or staged changes return
`COMMITTED_SOURCE_REQUIRED`; untracked operator files remain excluded. This
keeps the recorded `source_commit` tied to the reviewed Git state. Runtime,
bootstrap and lock delivery reads canonical committed Git blobs, so a clean CRLF
Windows checkout cannot change target bytes. Builder Git reads disable replace
objects; local replacement refs cannot substitute the pinned source. Verifiers
compare exact bytes without line-ending normalization.

CI builds independently on Windows Server 2022 x64 and Ubuntu 22.04 x64 with
CPython 3.12, pinned PySide6 Essentials 6.8.3 and PyInstaller 6.12.0. The target
desktop systems are Windows 10/11 x64 and glibc Linux x64 (Ubuntu 22.04 or later,
with an X11/XWayland desktop and Qt's system display libraries). ARM desktops,
musl-only systems and macOS are outside product scope. CI evidence is for its
actual runner OS, not a claim of tests on every Windows 10/11 distribution.

The portable directory includes Python and the required Qt libraries: end users
do not install Python/Git/Node. Keep the directory intact when extracting the
CI artifact. Linux needs a desktop session, EGL, xkbcommon/XCB libraries; headless
QA uses Xvfb and Openbox for native close handling. Linux artifacts contain an
inner `tar.gz` so graphical extraction preserves executable permissions; the
Actions ZIP wrapper alone does not preserve them. The build includes replaceable
shared Qt libraries and notices.

Actions artifacts are seven-day **preview build artifacts**, not a production
release/channel. Windows executables have no Authenticode signature or antivirus
approval. No signing account, permanent key or release authority is created.
Each artifact has a source-commit/file-hash manifest and an explicitly
unprovisioned `routerkit.install-bundle.v1` record; `null` seed/authority/package
fields prevent a build from masquerading as a deployable trusted bundle.

For contributors on the appropriate Windows/Linux build host:

```sh
python -m pip install --require-hashes --only-binary=:all: -r desktop/requirements.lock
python desktop/packaging/build.py --output app-dist
```

## Credentials, trust and recovery

The router password/session are memory-only. Source input is hidden, validated by
the common importer, retained in memory for the current attempt and re-entered
after a desktop restart if still needed. An already accepted pending runtime job
is queried without reposting its source. Python cannot promise memory zeroization.
The target keeps only protected source/bindings through existing subscription
owners. Router admin credentials never become a panel password or a USB file.
There is no telemetry, cloud relay, command console or raw native passthrough.

HTTPS verifies certificates and hostnames. Select one public PEM/DER certificate
obtained through an independently trusted path, review the exact address/SHA-256/
expiry and explicitly confirm the independent fingerprint check. The app checks
IP SAN, validity and the exact leaf before authentication. Private per-origin
trust survives restart and binds authenticated router identity; it does not
modify OS/browser roots or accept a network TOFU certificate. Address, certificate
or target identity changes require separate review. See the
[native trust boundary](architecture/native-seed.md#auto-mounted-usb-and-first-native-tls-trust-source-continuation). Explicit optional LAN HTTP
consent is for native login/diagnostics only, with a visible unencrypted-transport
warning. It never enables HTTP artifact/source downloads or source provisioning.

Panel setup continues to require a working adopted runtime. Its certificate
fingerprint comes back through the authenticated target handoff. The wizard
shows it before opening the system browser, without suppressing warnings or
silently installing a root CA. Certificate delivery/trust for a fresh real
target remains part of the unproven authenticated handoff, not a solved browser
onboarding claim. Native remote HTTPS/CrazeDNS remain outside 6.1.

Desktop state is private: POSIX 0700/0600 and no-follow locks/fsync; Windows uses
a protected owner/SYSTEM DACL, byte lock and write-through replacement. Local
receipts record the exact router/USB, immutable selected-device/source scope,
completed stages and opaque operation ids. They contain no raw source/password.
Checkpoint/inventory/receipts are private and must never be attached to a public
issue. Public reports contain only fixed stage/result fields.

Cancel stops at a safe stage boundary. A disconnection does not cancel a target
job. Reads reconnect automatically and re-prove identity; transport never replays
a POST. A new process requires ordinary login. Resume queries durable outcome
and current target/USB/network state; running jobs are polled, absent/unknown
results do not authorize replay. The same format
is never blindly submitted again. Changed router, USB, mount, firmware or failed
normal networking prevents further writes. Existing RouterKit/Entware/`/opt`
is a read-only update/resume handoff and is never an erasing reset.
After upload an address change requires re-enrollment review; automatic address
rebinding is unavailable. A native TLS completion receipt lets a new window
finish the saved handoff after seed retirement without reopening enrollment.

Formatting is irreversible; a saved router configuration cannot restore erased
USB data. Component additions, format, runtime install, adoption and native
transactions have separate recovery boundaries. Unknown target completion
requires explicit recovery review, not an automatic whole-config restoration.

## Evidence

`tests/installer` exercises actual Qt controls and sockets, common source
selection and a separate worker process, native plan/readback/save, private
receipts, cancellation, mismatched targets/mounts, component no-op and fresh
process continuation after format. The native/seed TLS lab covers eight lost
responses, Qt cancel/restart during a pending job and handoff to real panel assets
over validated TLS after seed retirement. CI separately launches the
packaged public window. Existing tests retain artifact/signature/version/archive,
runtime/install/health, adopted recovery, native and HTTPS panel coverage.
See the [architecture](architecture/desktop-installer.md) for precise boundaries.

Native/seed source continuation: [contract and remaining gates](architecture/native-seed.md).
Maintainer [offline provisioning tooling](install-bundle-provisioning.md) prepares
exact external signing requests and verifies/assembles app data. No production
key is created; empty hardware acceptance still blocks executable provisioning.
