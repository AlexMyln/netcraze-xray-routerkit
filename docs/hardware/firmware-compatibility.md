# Netcraze firmware evidence matrix — 2026-12-01

[Русский](firmware-compatibility.ru.md) · [Canary packet](firmware-canary.md) · [Historical platform snapshot](platform-compatibility.md)

The current result is **source reviewed; hardware acceptance pending**. There are
zero currently hardware-validated tuples for the current JSON-only runtime,
Xray 26.11.9, package updater or panel. An isolated canary/transport was unavailable.
This matrix does not declare “NetcrazeOS >=5.1.5 supported”. Stage 7 production
release/channel publication and recurring maintenance are outside this work.

## Identity and method

The versioned [ledger](../../hardware/routerkit-firmware-compatibility.v1.json)
records source SHA-256, retrieval date, exact model and channel, display version,
exact build or explicit unknown, operation, RouterKit revision and evidence kind.
The reviewed runtime revision is `137b4a80acfab48b7ce9687633980ef14f15f96f`.
Its source/runtime files equal PR #63's head. The accepted
[exact-head CI run](https://github.com/AlexMyln/netcraze-xray-routerkit/actions/runs/46644188648)
is synthetic/source evidence, with no model/firmware applicability claim.

One bounded pass read the [current product catalog](https://netcraze.ru/ru/products)
then every linked product page: **40 products = 29 routers, 8 extenders/access
points, 3 accessories**. Detailed firmware research followed only the nine
AArch64/general-USB/EXT4/OPKG candidates below. The remaining products stay in
the machine-readable universe with their exclusion reason. Keenetic `KN-*`
models are a different universe; a matching suffix or SoC does not imply support.

For each candidate the pass read its own Main, Preview and Dev notes, official
Entware USB guide, and available `osvault.netcraze.ru` 5.01/5.02/4.03 indexes.
There are **252 release-note rows and 244 archive identities**. Exact public URLs,
model scopes, extracted facts and content hashes are in the ledger. No firmware
binary was downloaded, executed or flashed. Archive `.txt` sidecars are component
lists, not installed component evidence or display/build mappings.

The [offline tool](../../scripts/routerkit_firmware_compatibility.py) validates
strict field sets, source/model/channel/fact bindings, completeness of captured
facts and evidence levels. `import-notes` and `import-archive` reproduce extraction
from bounded public HTML captures; they perform no network or target execution.
Capture fresh official pages privately, run those commands, then review any delta;
do not silently overwrite this dated snapshot. Raw source captures are not release
artifacts. Missing source facts remain unknown. Source hashes provide reproducible
provenance, not vendor firmware authenticity or authority to install an image.

The CLI's `validate`, `query` and `packet` also read pinned Git blobs and check
repository evidence hashes and the Xray archive pin at the reviewed runtime
commit. Use a full Git checkout; missing objects fail closed, without a network
fetch or fallback to current working files. Repository sources carry their own
`revision`: a later hardware report's publication commit is separate from the
runtime commit it tests. Current hardware records must also bind
`xray_archive_sha256`; historical unknowns stay unknown.

This remains a 2026-12-01 snapshot of runtime `137b4a8`, predating desktop item
6.1. Merging newer source does not extend that evidence to the new revision.
The packet includes its evidence date/revision/pin and an explicit revision-match
flag. Unknown release headings stop extraction rather than retaining an older
"current" version. Firmware below 5.1.5 remains outside scope regardless of the
channel label; every operation respects an unresolved capability/contract gate.

The [independent PR #64 review](../reviews/firmware-matrix-6.md) records the
corrections and their regression evidence. Current hardware acceptance is still
empty; neither a schema-valid row nor a generated packet proves a hardware run.

## Candidate hardware and active tracks

All nine have documented external storage/EXT4/OPKG and a model-specific AArch64
Entware installer. New [Giga NC-1013](https://support.netcraze.ru/giga/nc-1013/en/20980-installing-the-entware-repository-on-a-usb-drive.html)
and [Titan SE NC-4210](https://support.netcraze.ru/titan-se/nc-4210/en/20980-installing-the-entware-repository-on-a-usb-drive.html)
are included by their own evidence, without borrowing Keenetic package mappings.
All nine notes report the vendor's **Standard Updates** period. This is a vendor
lifecycle observation, not RouterKit hardware acceptance. Actual firmware/component
catalog eligibility still requires a targeted read from the selected router.

| Model | RAM | Main notes / exact archive | Preview / Dev notes | LTS archive |
|---|---:|---|---|---|
| [Netcraze Giga NC-1012](https://netcraze.ru/ru/netcraze-giga-nc-1012) | 512 MB | 5.1.10 / 5.01.C.10.0-0 | 5.2 Beta 5 / 5.2 Beta 5 | 4.3.10 / 4.03.C.10.0-1 |
| [Netcraze Giga NC-1013](https://netcraze.ru/ru/netcraze-giga) | 512 MB | 5.1.10 / 5.01.C.10.0-0 | 5.2 Beta 5 / 5.2 Beta 5 | unknown |
| [Netcraze Ultra NC-1812](https://netcraze.ru/ru/netcraze-ultra) | 1024 MB | 5.1.10 / 5.01.C.10.0-0 | 5.2 Beta 5 / 5.2 Beta 5 | 4.3.10 / 4.03.C.10.0-1 |
| [Netcraze Hopper 4G+ NC-2312](https://netcraze.ru/ru/netcraze-hopper-4g-plus) | 512 MB | 5.1.10 / 5.01.C.10.0-0 | 5.2 Beta 5 / 5.2 Beta 5 | 4.3.10 / 4.03.C.10.0-1 |
| [Netcraze Hopper DSL NC-3611](https://netcraze.ru/ru/netcraze-hopper-dsl) | 512 MB | 5.1.10 / 5.01.C.10.0-0 | 5.2 Beta 5 / 5.2 Beta 5 | 4.3.10 / 4.03.C.10.0-1 |
| [Netcraze Hopper NC-3811](https://netcraze.ru/ru/netcraze-hopper) | 512 MB | 5.1.10 / 5.01.C.10.0-0 | 5.2 Beta 5 / 5.2 Beta 5 | 4.3.10 / 4.03.C.10.0-1 |
| [Netcraze Hopper SE NC-3812](https://netcraze.ru/ru/netcraze-hopper-se) | 512 MB | 5.1.10 / 5.01.C.10.0-0 | 5.2 Beta 5 / 5.2 Beta 5 | 4.3.10 / 4.03.C.10.0-1 |
| [Netcraze Hero 5G NC-4110](https://netcraze.ru/ru/netcraze-hero-5g) | 512 MB | 5.1.10 / 5.01.C.10.0-0 | 5.2 Beta 5 / 5.2 Beta 5 | unknown |
| [Netcraze Titan SE NC-4210](https://netcraze.ru/ru/netcraze-titan-se) | 1024 MB | 5.1.10 / 5.01.C.10.0-0 | 5.2 Beta 5 / 5.2 Beta 5 | unknown |

Main notes currently list **5.1.10 (2026-11-20)**; every candidate archive has the
explicit Main filename binding **5.1.10 / 5.01.C.10.0-0**. Preview and Dev notes
separately list **5.2 Beta 5 (2026-11-26)**. Their separate archive files expose
**5.02.B.5.0-4**, with **unknown display label in those filenames**. The ledger does
not manufacture a Beta-label/build join. A target's bounded identity read must
establish that complete tuple. The alias filename with display `5.2` and build
`5.02.B.4.0-0` is retained as a different entry.

The six older models with a 4.03 directory expose **LTS 4.3.10 / 4.03.C.10.0-1**.
This active security branch is inventoried but below this stage's 5.1.5 lower
scope and has no RouterKit runtime acceptance. No 4.03 index was available for
NC-1013, NC-4110 or NC-4210; that is unknown availability, not a support promise.
No additional active branch was found in this bounded source set. Release-note
pages and archived files do not establish a router's live update offer or a
complete history of unpublished/transient builds.

## Published versions and real differences

Main inventory is 5.1.5, 5.1.6, 5.1.7, 5.1.8, 5.1.9 and 5.1.10. Their model-specific
notes date them 2026-09-08, 09-24, 10-08, 10-15, 11-18 and 11-20 respectively.
NC-1013/NC-4210 notes include 5.1.5, but their archives begin the selected Main
range at 5.1.6. A notes entry does not fill a missing artifact/build.

Preview's active 5.2 page includes Beta 1–5. Dev includes Alpha 1–11 and Beta 0–5,
with separate channel/source bindings even where labels match. Archived Preview
5.01.C.5/7/8 builds are also retained, with unknown display labels; archived 5.02
builds do not cover every note heading. Missing Alpha/Beta files and suffix
variants remain distinct. Running a fixture under these labels would add no
firmware evidence and is not part of validation.

The [NC-3812 Main notes](https://support.netcraze.ru/hopper-se/nc-3812/en/46907-latest-main-release.html)
make specific probes necessary: 5.1.6 changes native OpenSSL/curl and RCI handling;
5.1.7 hardens HTTP proxy access (NDM-4692) and updates the CA bundle; 5.1.9 fixes
RCI authentication (NDM-4882); 5.1.10 fixes OPKG invocation (NDM-4915) and command
parsing. [Dev notes](https://support.netcraze.ru/hopper-se/nc-3812/en/46620-latest-development-release.html)
change HTTP authentication (NDM-4515), custom-policy routing, backup commands and
configuration limits. These changes identify canary boundaries. They establish
neither a RouterKit regression nor a hardware PASS.

Native firmware libraries are separate from Entware prerequisites. The dated
[arm64 feed](https://bin.entware.net/aarch64-k3.10/Packages) exposes Python
3.14.7-2, python3-openssl 3.14.7-2, openssl-util 3.5.9-3, curl 8.23.0-1 and cron
4.1-7. These are observations, not new pins or proof of installation. Verify full
Python stdlib `ssl`/`fcntl`, trusted `/opt` executables, Ed25519 `pkeyutl -rawin`,
cron and target-specific `ndmc` capability. `ndmc` was absent from the generic
feed; availability must be established through the accepted model package/native
transport path. Shell `flock` package presence is not a replacement for the shared
Python `fcntl.flock` writer lock. Measure actual RAM/load/USB free space and boot
order; 512 MB static RAM cannot prove panel/update resource acceptance.

## Operation evidence and gates

| Operation | Current source/synthetic evidence | Hardware gate |
|---|---|---|
| Bootstrap/clean install | Strict target/artifact gates, full candidate install and traffic verification | Intended USB EXT4 `/opt`, trusted packages, current pin and catchable recovery |
| JSON profiles | Both vnext/flat; raw/TCP TLS/Reality/XHTTP; dependency rejection | Actual current Xray validation and HTTPS on selected inputs |
| Subscription | Exact enrollment/bindings, copied worker, schedule and journal tests | Real scheduler, changed/unchanged refresh, compatible bundle and reboot |
| Native Proxy/Policy | Deterministic reuse/delta/verifier; legacy exact contract only | Fresh model/build schema; read-before-write/read-back/save; disposable client and restore |
| Panel LAN | TLS/auth/CSRF/Host/Origin, detached jobs, self-update and source recovery | Certificate trust, actual target resources, lifecycle and S80 boot |
| Package update | Signed metadata, frozen ABI, shared lock, full tuple/no-op/rollback/recovery tests | Target adoption and isolated signed artifacts; durable USB and precommit/committed boot recovery |
| Controlled reboot | Guarded boot code and synthetic fresh-process tests | USB → `/opt` → Entware → Xray/schedules/panel plus ordinary network recovery |
| Panel remote | Explicit capability handoff | Native TLS upstream trust/auth/Host/Origin/save and panel origin enrollment are unproven/unimplemented |

The ledger separates `excluded_by_prerequisites`, `source_reviewed_candidate`,
`synthetic_tested`, `historical_hardware_evidence`, `currently_hardware_validated`
and `unknown_needs_review`/`needs_canary`/unsupported gates. Synthetic evidence
has **no firmware scope**. Exact model/channel/display/build/revision lookup never
uses version prefixes or sibling aliases. A successful validator/packet command
means the evidence document is valid, not that installation is accepted.
`query` returns exit 4 while current hardware evidence is absent.

The [2026-09-09 record](../postmortems/2026-09-09-nc3812-live-install.md) proves the
old NC-3812 5.1.5 / 5.01.C.5.0-0 install/native/reboot path with Xray **26.3.27**.
The [2026-10-31 record](subscription-refresh-acceptance-2026-10-31.md) proves
bounded subscription/cron checks on build 5.01.C.8.0-2, Python 3.13.9 and Xray
26.3.27. Its display version/channel are not recorded. Neither record identifies
an exact RouterKit source commit; the ledger retains that unknown instead of
using the documentation commit as a runtime revision. Neither validates the new
JSON importer, current pin, package updater or panel.

## CrazeDNS and the remote panel boundary

The [2026-11-19 vendor notice](https://blog.netcraze.ru/ndms-and-crazedns-update-2026/)
restricts old firmware's CrazeDNS cloud access. It names Main 5.1.9, LTS 4.3.10
and Preview 5.2 Beta 4 as restoration versions; current model notes add later
updates. It does not establish every Dev build's eligibility. Direct mode is a
different path and the notice does not make it a safe workaround. LAN panel
access is independent of CrazeDNS and remains a separate acceptance operation.

The [native webapp guide](https://support.netcraze.ru/giga/nc-1013/ru/15884-remote-access-to-home-network-resources-with-dns.html)
requires router mode, a cloud/domain setup, application mapping and appropriate
native authorization. The component is **Cloud services agent and CrazeDNS**;
**Proxy client** serves per-client VPN routing. Documented cloud HTTPS ports
include 443, 5083, 5443, 8083, 8443 and 65083. This does not itself validate an
Entware self-signed HTTPS upstream, router-local target, or panel-origin behavior.

The model-specific [NC-3812 CLI 5.1 reference](https://files.support.netcraze.ru/Download/CLI/5.1/RU/cli_manual_nc-3812.pdf), pages 394–404 and 664–665, documents `upstream https`, `force-host`, `force-origin` (introduced in 5.00), `preserve-origin`, native `auth` (default off), and read-only `show ip http proxy`. This is stronger source evidence than the older sibling CLI guide, but does not prove exact current build behavior. The described HTTPS upstream syntax supplies no verified CA-enrollment/verification contract. That remains a specific canary gate. Entering `ip http proxy NAME` may create an object; it is not a read-only discovery command.

Current `routerkit_panel.py` validates exactly its configured LAN origin/Host
and does not enroll external origins. Rewriting only Host is insufficient for
an external login POST's Origin. `--access remote-handoff` still sets
`configured=false`; there is no automatic cloud/WAN configuration. The
[canary packet](firmware-canary.md#remote-capability-probe) defines the bounded
native TLS/auth/Host/Origin test and the remaining implementation boundary.

## Full catalog boundary

| Model | Role | RAM MB | Storage / ISA | Static verdict |
|---|---|---:|---|---|
| [Netcraze Orbiter 5 NAP-530](https://netcraze.ru/ru/netcraze-orbiter-5) | access_point | 128 | no general USB path / unknown | excluded |
| [Netcraze Orbiter 6 NAP-630](https://netcraze.ru/ru/netcraze-orbiter-6) | access_point | 512 | no general USB path / unknown | excluded |
| [Netcraze Stellar 6 NAP-650](https://netcraze.ru/ru/netcraze-stellar-6) | access_point | 256 | no general USB path / unknown | excluded |
| [Netcraze Orbiter 7 NAP-730](https://netcraze.ru/ru/netcraze-orbiter-7) | access_point | 512 | no general USB path / unknown | excluded |
| [Netcraze Giga NC-1012](https://netcraze.ru/ru/netcraze-giga-nc-1012) | router | 512 | USB EXT4 OPKG / aarch64 | candidate |
| [Netcraze Giga NC-1013](https://netcraze.ru/ru/netcraze-giga) | router | 512 | USB EXT4 OPKG / aarch64 | candidate |
| [Netcraze Start NC-1112](https://netcraze.ru/ru/netcraze-start) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze Starter NC-1121](https://netcraze.ru/ru/netcraze-starter) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze 4G NC-1213](https://netcraze.ru/ru/netcraze-4g) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze Launcher NC-1221](https://netcraze.ru/ru/netcraze-launcher) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze Air NC-1613](https://netcraze.ru/ru/netcraze-air) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze Explorer NC-1621](https://netcraze.ru/ru/netcraze-explorer) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze Extra NC-1714](https://netcraze.ru/ru/netcraze-extra) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze Carrier NC-1721](https://netcraze.ru/ru/netcraze-carrier) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze Ultra NC-1812](https://netcraze.ru/ru/netcraze-ultra) | router | 1024 | USB EXT4 OPKG / aarch64 | candidate |
| [Netcraze Viva NC-1913](https://netcraze.ru/ru/netcraze-viva) | router | 256 | USB EXT4 OPKG / mipsel | excluded |
| [Netcraze Speedster DSL NC-2113](https://netcraze.ru/ru/netcraze-speedster-dsl) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze Runner 4G NC-2212](https://netcraze.ru/ru/netcraze-runner-4g) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze Hopper 4G+ NC-2312](https://netcraze.ru/ru/netcraze-hopper-4g-plus) | router | 512 | USB EXT4 OPKG / aarch64 | candidate |
| [Netcraze Speedster 4G+ NC-2911](https://netcraze.ru/ru/netcraze-speedster-4g-plus) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze Speedster NC-3013](https://netcraze.ru/ru/netcraze-speedster) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze Buddy 4 NC-3211](https://netcraze.ru/ru/netcraze-buddy-4) | extender | 128 | no general USB path / unknown | excluded |
| [Netcraze Buddy 5 NC-3311](https://netcraze.ru/ru/netcraze-buddy-5) | extender | 128 | no general USB path / unknown | excluded |
| [Netcraze Buddy 6 NC-3411](https://netcraze.ru/ru/netcraze-buddy-6) | extender | 256 | no general USB path / unknown | excluded |
| [Netcraze Hopper DSL NC-3611](https://netcraze.ru/ru/netcraze-hopper-dsl) | router | 512 | USB EXT4 OPKG / aarch64 | candidate |
| [Netcraze Sprinter NC-3711](https://netcraze.ru/ru/netcraze-sprinter) | router | 512 | no general USB path / unknown | excluded |
| [Netcraze Sprinter SE NC-3712](https://netcraze.ru/ru/netcraze-sprinter-se) | router | 512 | no general USB path / unknown | excluded |
| [Netcraze Hopper NC-3811](https://netcraze.ru/ru/netcraze-hopper) | router | 512 | USB EXT4 OPKG / aarch64 | candidate |
| [Netcraze Hopper SE NC-3812](https://netcraze.ru/ru/netcraze-hopper-se) | router | 512 | USB EXT4 OPKG / aarch64 | candidate |
| [Netcraze Challenger NC-3910](https://netcraze.ru/ru/netcraze-challenger) | router | 512 | no general USB path / unknown | excluded |
| [Netcraze Challenger SE NC-3911](https://netcraze.ru/ru/netcraze-challenger-se) | router | 512 | no general USB path / unknown | excluded |
| [Netcraze Racer NC-4010](https://netcraze.ru/ru/netcraze-racer) | router | 512 | no general USB path / unknown | excluded |
| [Netcraze Hero 5G NC-4110](https://netcraze.ru/ru/netcraze-hero-5g) | router | 512 | USB EXT4 OPKG / aarch64 | candidate |
| [Netcraze Titan SE NC-4210](https://netcraze.ru/ru/netcraze-titan-se) | router | 1024 | USB EXT4 OPKG / aarch64 | candidate |
| [Netcraze Atlas SE NC-4310](https://netcraze.ru/ru/netcraze-atlas-se) | router | 512 | no general USB path / unknown | excluded |
| [Netcraze Buddy 6 SE NC-4410](https://netcraze.ru/ru/netcraze-buddy-6-se) | extender | 256 | no general USB path / unknown | excluded |
| [Netcraze Explorer 4G NC-4910](https://netcraze.ru/ru/netcraze-explorer-4g) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze PoE+ Adapter NPA-150](https://netcraze.ru/ru/netcraze-poe-plus-adapter) | accessory | unknown | no general USB path / unknown | excluded |
| [Netcraze 2.5G Switch 5 NS-1005M](https://netcraze.ru/ru/netcraze-25g-switch-5) | accessory | unknown | no general USB path / unknown | excluded |
| [Netcraze 2.5G Switch 8 NS-1008M](https://netcraze.ru/ru/netcraze-25g-switch-8) | accessory | unknown | no general USB path / unknown | excluded |

The [historical platform v1](../../hardware/routerkit-platform-compatibility.v1.json)
and dated hardware records are unchanged. A new hardware report must bind one
observed tuple and each accepted operation; it cannot promote every later build.
