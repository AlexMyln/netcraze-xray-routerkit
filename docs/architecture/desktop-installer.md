# Desktop first-install adapter

[Русский](desktop-installer.ru.md) · [Operations](../desktop-installer.md)

## Ownership and execution locus

```text
Windows/Linux Qt widgets (no HTML/webview runtime)
  -> desktop Installer stage machine + private receipt
  -> NativeStages: typed native API + read-only Session reconnect
  -> authenticated native USB/OPKG seed handoff (source; release/hardware GATED)
  -> detached target process, not an NDM hook queue or a desktop /opt
  -> TargetWorker: accepted USB/root/arm64 + trusted prerequisites
  -> signed package owner + exact source pin + verified file tree
  -> common JSON selection/generator/strict plan
  -> bootstrap/preflight/backup/install/health/autostart owners
  -> exact HTTPS source binding + update adoption
  -> fresh accepted-generation native actions / panel setup
  -> certificate fingerprint/trust handoff -> browser
```

GUI code imports the common JSON/HTTPS parser directly. The target revalidates
the payload and explicit node selection, and rejects a changed HTTPS response.
`compile_selection` calls the existing generator functions; native transactions
call existing Home actions. No GUI-specific Xray/import/routing dialect exists.
Desktop code does not import frozen control-v1 or execute target scripts.
`first-install run|status|proof|retire` uses a fixed protected target spool,
not an arbitrary request-file, CLI, shell, RCI or filesystem passthrough.

The target worker verifies the standard signed package envelope, exact commit,
safe extraction and file tree before runtime entry. It requires literal accepted
USB EXT4 `/opt`, Linux arm64/root and trusted opkg/Python/OpenSSL/curl. Existing
bootstrap owns Xray HTTPS/destination/hash/version/archive and rollback gates.
After adoption, native/panel operations require a **fresh process from the active
verified generation**; the former seed process cannot impersonate Home.gate.
The frozen control-v1 bytes and panel setup/adoption guards are unchanged.

The signed offline seed supplies the pinned Entware/Python/OpenSSL dependency
closure before entering this Python worker. GUI verifies the complete capsule
before destructive confirmation; native OPKG activation and seed proof bridge
the cold start without opening the ordinary unadopted panel. The preview bundle
manifest still marks release provisioning unavailable.
There is no `curl|sh`, unsigned moving installer, trust-on-first-use, fake runtime
or `/a` Linux-shell assumption. Public builds have no write acceptance or authority.

## Native evidence and capability gates

Vendor documentation was reviewed on 2026-12-01:

| Capability | Primary evidence | Consequence |
|---|---|---|
| USB formatting | [Netcraze storage guide](https://support.netcraze.ru/giga/nc-1013/ru/100924-formatting-and-checking-a-file-system-on-a-usb-drive.html) | OS 5.1 adds native storage management, requiring filesystem utilities. This does not document a complete HTTP format schema. |
| Entware architecture/activation | [NC-3812 vendor guide](https://support.netcraze.ru/hopper-se/nc-3812/ru/20980-installing-the-entware-repository-on-a-usb-drive.html) | aarch64 installer is named; downloaded installer bytes and its dependency closure still need authenticated pins. |
| OPKG mount/extract/initrc | [OPKG component](https://support.netcraze.ru/giga/nc-1012/ru/42407-opkg-component-description.html) | Native volume mounts at `/opt`; install extraction/initrc are documented. Long work must detach/supervise: hooks have a 24-second queue limit and extraction a 120-second limit. |
| Native file manager | [File access guide](https://support.netcraze.ru/hopper-se/nc-3812/ru/18486-accessing-files-on-a-usb-drive-remotely-from-the-internet.html) | Human upload/folder capabilities are documented; an exact authenticated upload API remains a gate. |
| Proxy client | [Vendor Proxy guide](https://support.netcraze.ru/giga/nc-1012/ru/49443-proxy-client.html) | Required early for per-device scope; native identifiers/readback/reboot behavior need exact evidence. |
| NDM CLI | [Vendor CLI guide](https://support.netcraze.ru/ultra/nc-1812/ru/18480-command-line-interface--cli-.html) | Native management CLI is not an Entware/Linux shell. No browser automation fallback. |

The bounded native `/auth` challenge/cookie adapter is tested against explicit
synthetic fixtures. The challenge/MD5/SHA256 formula is also observable in
[the original client implementation](https://github.com/vladpi/keenetic-routes/blob/master/keenetic/client.go).
That code is primary evidence of its implementation, **not vendor certification
or proof of the current Netcraze model/build**. The vendor pages above do not
establish every HTTP auth/media/upload response. Unknown forms produce fixed
diagnostics. Only auth and version are exercised by the public diagnostic flow;
candidate read paths cannot confer write capability. No fake firmware label
is promoted to compatibility evidence.

The minimal future firmware dependency is an exact `(model, display, build,
channel, ISA, RouterKit revision, operation)` eligibility/capability decision.
PR #64's ledger and canary packet can later supply evidence after independent
review/merge. No code/history from that pending branch was copied into 6.1.
An empty hardware ledger means no current hardware acceptance, regardless of
successful source builds, synthetic operations or historical 5.1.5 records.

## Stage machine and durable state

Stages: checkpoint → required components → **selected USB format** → verified
bundle upload → Entware `/opt` activation → common runtime install/adoption →
controlled reboot/recovery proof → selected native clients → separate-password
panel. A prerequisite component reboot, if required before storage preparation,
belongs to its typed component job and does not replace final runtime recovery.

Before any operation the core checks ordinary WAN/route/DNS/LAN/Wi-Fi/management,
the exact router/build/architecture and selected USB id/serial/port/size. Internal,
system, ambiguous, in-use or existing `/opt` targets cannot be formatted.
An unused auto-mounted USB is eligible only through the explicit partition/UUID
plan and separately accepted `storage-unmount` operation described in the
[native contract](native-seed.md). Initialization still requires every partition
to be unmounted; it never silently erases a mounted volume.
Confirmation is explicit, never prechecked, bound to a freshly re-read inventory.
The original saved/startup checkpoint precedes mutation; a running snapshot is
not a substitute. The selected source digest, cron opt-in and device scope become
immutable before the first write; fresh GUI restart cannot silently change them.

Each operation gets a random id and request digest, fsynced locally **before**
submission. A pending operation is queried, never blindly resubmitted. Its id,
stage and digest must match, then the typed verifier reads the resulting state.
A missing receipt, process death with running receipt, partial/unknown result,
silent no-op or changed binding stops further writes. Cancel is checked only at
safe boundaries; in-flight target work is independent of a network connection.
Only verified stages advance. The target worker similarly claims once under the
existing shared lock and keeps a running receipt after unknown completion.

`NativeStages` implements operation-specific no-replay status, fresh exact
identity/storage/network reads, verified save, component reboot and final boot
recovery. Native `Session` reconnects reads only; it never replays a POST. The
native SDK and stage journals use separate private locks under the core writer
lock, avoiding recursive lock acquisition. Missing native receipts stop writes.
See the [native contract](native-seed.md) for exact schemas and remaining gates.

Target jobs do not hold the common lock while starting a panel supervisor.
Runtime/native writers retain their existing lock/recovery owners. The worker
is not a new whole-install transaction. Health failure retains the completed
install/checkpoint with autostart unenabled. Native/package/source/format have
different rollback scopes; unknown recovery preserves management and private
state. Filesystem/hardware failure is not repaired by these receipts.

## Trust, package contents and proof

Qt widgets use the same light/soft-slate theme direction as the panel, with
native accessible controls and hidden password/source entry. There is no embedded
webview, browser CORS/LAN bypass, disabled TLS, global CA install or remote script.
Native HTTP is an explicit diagnostic-only LAN choice. Sources never travel over
that connection. HTTPS uses normal certificate/hostname validation or an
explicitly confirmed trusted certificate scoped to that one origin. Private trust
retains its leaf hash and authenticated target identity across restarts; see
[native trust](native-seed.md#auto-mounted-usb-and-first-native-tls-trust-source-continuation).

Build closure is pinned by version **and wheel SHA-256**, including transitive
PyInstaller dependencies. Each native runner builds its own executable. Packaging
uses `git ls-files` and a strict public runtime allowlist; it cannot collect the
operator's untracked copies, tests, config output, receipts, keys, backups, Git
history or temp evidence. Data payloads and embedded module TOCs are inspected
before artifact upload. Build manifests record public files/hashes/source commit,
with absent release authority/seed/signed package explicitly marked. Preview
artifacts are unsigned; no permanent test authority is generated or bundled.

Synthetic HTTP/native/OS fixtures are test-only and excluded from the app; the
public entrypoint has no test/skip-target/skip-lock/insecure/download switch.
Source Qt tests inject a test transport through a Python constructor, exercise
actual controls and real socket requests, generate real JSON/strict plans in a
fresh process, apply and verify real native planner deltas to synthetic state,
and hand off to the existing panel assets served by the test server. This is
not Xray traffic, a real USB format, Entware boot, a production HTTPS panel setup,
or hardware proof. Existing owning tests separately prove those source contracts
with their documented OS fixtures. Packaged smoke opens/closes the real OS window.

## Native/seed continuation

See the [native API/offline seed contract](native-seed.md) for the implemented
typed primitives, signed seed verification, offline closure builder and target
TLS job service. The public GUI remains diagnostic-only because provisioning and
hardware acceptance remain absent. The source GUI now uses the complete native
stage adapter when an independently provisioned v2 bundle passes all gates.
Synthetic Qt/TLS tests exercise that same adapter, including fresh-window/job
continuation and completion after seed retirement; no public test-mode selector
is shipped.
