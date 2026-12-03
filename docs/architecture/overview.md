# Current architecture and limits

[Русский](overview.ru.md) · [Documentation](../README.md)

This page describes current source ownership and the remaining acceptance gates. It separates implemented behavior from the [planned next stages](../roadmap.md); it makes no new hardware acceptance claim.

The [package updater](update-transaction.md) adds authenticated release metadata, immutable runtime generations, a shared mutation lock and stable pre-import/boot recovery. These guarantees apply to adopted package transactions; legacy install/bootstrap/subscription operations below retain their own narrower rollback scope. No production channel or new hardware acceptance is supplied.

## Data and execution paths

```text
protected JSON/HTTPS source
  -> profile-source resolver/parser and explicit selection
  -> private generator input
  -> 03_inbounds.json + 04_outbounds.json + 05_routing.json
  -> strict plan -> optional pinned bootstrap -> preflight -> backup
  -> full candidate validation -> config/init publication -> runtime verification
  -> healthcheck -> optional autostart enable

127.0.0.1 SOCKS -> native Proxy -> native policy -> selected registered client

protected recurring HTTPS source + exact JSON identity bindings
  -> on-router cron worker -> staged outbound update -> runtime/HTTPS checks
```

The generated owner-only `routerkit.local-endpoints.v1` manifest exposes only RouterKit-owned slots/labels, loopback ports and protocol. It is the deterministic input to native planning, not a subscription or a client inventory.

| Component | Owns | Does not prove/do |
|---|---|---|
| `routerkit.py setup` | Protected source/reuse, private generation, strict plan and explicit router stages | Native policy application or selected-client acceptance |
| `routerkit_bootstrap_apply.py` | Fixed missing prerequisites, pinned archive/hash/version, binary replacement/rollback | Runtime restart, traffic health, whole RouterKit update |
| `routerkit_install.py` | Full candidate, persisted direct rules, config/init publication, reviewed runtime start/restart | Binary replacement, native policy writes, automatic power-loss recovery |
| `routerkit_healthcheck.py` | Configured profile set, process/socket ownership, direct and per-profile HTTPS | Native assignment, a real client, or a reboot |
| `routerkit_autostart.py` | Init modes, reviewed launcher, strict runtime verification | Router reboot or native policies |
| `routerkit_subscription.py` | Source/bindings, outbound-only refresh, copied worker, cron, one-generation recovery | RouterKit/Xray/firmware upgrade |
| Native planner/adapters | Exact reuse/conflict/delta and read-back/save verification | Authority to select extra clients or change Default |
| `live-install` | Bounded stage receipt, runtime locus, evidence, handoffs and final gates | Missing transport capabilities or implicit workstation `/opt` execution |

## Profile and JSON boundary

Current input is JSON-only: independent VLESS outbounds, bounded Xray configs or arrays of either. Legacy `vnext` and flat settings are accepted together. Supported JSON settings/streamSettings are preserved, including TCP/`raw`, TLS/Reality and XHTTP. Source inbounds, routing, DNS and unsupported proxy/file dependencies are rejected explicitly. RouterKit owns local listeners/rules/bindings. See [exact boundary and installed migration](../json-profiles.md). URI/text/Base64 and the legacy wizard are removed.

There are one to three code-owned local slots. The common runtime parser rejects invalid/duplicate slots, unsupported ports and non-`127.0.0.1` SOCKS bindings. Core, autostart, healthcheck and the copied subscription bundle use the shared FD ownership scanner: up to 4096 entries, fail closed above the bound or on unreadable ownership evidence. No CLI monkeypatch is required.

## Installation and rollback boundaries

The installer copies current extra config fragments into an unpublished private candidate, replaces the three generated fragments there, and reconciles persistent direct overrides through the routing module. Full `xray run -test` precedes active config/init writes. Active config/init drift is checked before publication. Publication/start errors attempt config/init restoration and recovery of the previously verified runtime. A successful restart must prove a new process epoch.

A fresh installation starts manually through the reviewed init script; its boot executable bit remains off until healthcheck and explicit autostart enable. Healthcheck requires direct and each configured SOCKS HTTPS probe, ignores curl rc/proxy bypass settings, and returns nonzero on a mandatory failure. Firewall summaries are diagnostic; they are not a firewall-policy proof.

These are separate transactions:

- Binary bootstrap rolls back its binary; package additions may remain.
- Config install retains a private checkpoint under `/opt/backups/xray-routerkit-install-*`, old configs/init copies and mode metadata. It shares the subscription lock. It does not form one atomic transaction with bootstrap or the following healthcheck.
- Healthcheck failure reports failure; it does not undo an already completed install. Autostart is not enabled afterward.
- Subscription refresh changes only `04_outbounds.json`, with a durable journal of one previous generation. Next worker execution recovers a pending journal before fetching again. This is not a universal boot recovery hook.

Exit `3` from config install means rollback is unproven, including a failed start whose PID receipt cannot prove cleanup. Preserve the checkpoint and management path. `SIGKILL`, power loss and host/kernel failure cannot run the install's in-process rollback. See [restore](../restore.md).

## Runtime locus and native transport

Runtime writes belong on the target router's Linux/Entware shell, on the accepted `aarch64`/`arm64` path and real intended `/opt` storage. A directory named `/opt` on a workstation is never a target runtime.

`live-install --runtime-mode local-router` is the explicit target-side mode. `--transport external` selects native configuration transport and defaults safely to `external-evidence`; it does not authorize local runtime commands. Existing-runtime adoption requires fresh bounded runtime evidence and the exact endpoint manifest. Otherwise a shell-capable target handoff is required. Missing typed component/reboot/client capabilities produce named handoffs, not browser fallbacks or invented native commands.

Native operations use protected snapshots, RouterKit's resolved minimal delta, read-back verification, and save only after verified running state. Only selected clients move. A native plan/simulation does not itself perform a live write. See the [live runbook](../live-install-runbook.md) and [external transport](netcraze-external-transport.md).

## Compatibility evidence

- The [platform manifest and audit](../hardware/platform-compatibility.md) are a static snapshot reviewed on 2026-08-23; their source-ready labels are not hardware validation.
- The [2026-09-09 NC-3812 postmortem](../postmortems/2026-09-09-nc3812-live-install.md) records installation and reboot recovery on NetcrazeOS 5.1.5. Its issue state is historical; later scanner fixes do not rewrite that event.
- The [2026-09-30 preliminary 5.1.6 observations](../hardware/nc3812-netcrazeos-5.1.6-readonly-observation.md) are historical read-only reports. They add no native selector or current runtime/write/reboot acceptance.
- The [2026-10-31 subscription record](../hardware/subscription-refresh-acceptance-2026-10-31.md) records bounded worker/cron checks on an existing runtime, with no new reboot or real-client acceptance.
- The newer shared-scanner/config-install changes have offline/synthetic regression and CI evidence. Those checks do not extend the dated hardware records to every revision, model or firmware.

The explicit [5.1.8 native syntax contract](../hardware/nc3812-netcrazeos-5.1.8.md) is separate from hardware acceptance; the 2026-10-17 observations are historical and the fixture is synthetic. It does not extend current Xray/JSON/update/panel/desktop acceptance.

The [2026-12-01 firmware ledger/matrix](../hardware/firmware-compatibility.md) adds current model/channel/archive research and an [acceptance packet](../hardware/firmware-canary.md). Its reviewed runtime revision is recorded explicitly; synthetic evidence has no firmware scope. Current hardware validation remains empty because no isolated canary was available. NetcrazeOS 5.1.5 remains a historical lower bound, not a declaration that every later model/build/operation is supported. Native contract expansion and panel remote HTTPS remain specific gates.

## Entware panel

The [VPN/update panel](../panel.md) uses common CLI actions and the existing updater/native owners. HTTPS/auth, detached durable jobs, stable pre-import recovery dispatch and supervisor generation handoff are implemented in source with synthetic/browser evidence. Control-v1 is unchanged. Package closure checks preserve complete legacy panel generations while requiring the remote helper for generations whose verified source imports it; rollback does not silently drop that dependency. Local access needs no cloud DNS.

The [protected optional remote request/read-only plan](../panel-remote-access.md)
is implemented in source (PR #66). Its request binds the accepted active generation, LAN origin and TLS
certificate, with explicit cloud/domain/native-HTTPS consent. The plan contains
typed properties and blockers, no executable delta; configured, native mutation,
save and external-origin activation remain false. Cancelling intent cannot
disable an independently configured exposure. Native executor, upstream CA/name
validation, native authentication and protected external Host/Origin activation
remain unimplemented acceptance gates. LAN authentication and origin checks
remain independent; forwarded identity cannot authenticate the panel.

## Desktop first installation

The [Windows/Linux native Qt adapter](desktop-installer.md) connects a private durable stage machine, typed native API, signed offline seed and target-worker delegation to these same owners. Read-only reconnect, fresh-process/window resume and full synthetic native/seed GUI flow are implemented. Source/build proof is separate from release trust provisioning and exact hardware acceptance. The public preview enables native auth/version diagnostics only; no real-router write or workstation `/opt` execution is available.

## Source-only recovery laboratory

The [fault laboratory](../hardware/canary-fault-harness.md) is test source under
`tests/hardware/`, excluded from installed runtime and GUI payloads. Offline campaign
plans reconstruct the owning firmware packet and retain not-tested hardware
cells with a bounded window and cleanup reserve. The unprivileged POSIX lab
binds committed source, a private root and one child it creates. It observes
a journal phase written by the real updater, interrupts only that owned child,
then checks frozen fresh-process recovery and the complete synthetic tuple.
Unknown run/recovery outcomes prohibit replay.

The workstation lab supplies host-filesystem/process evidence only. The separate
[target-only adapter](../hardware/target-updater-fault.md) supplies source for one
signed offline update on an accepted isolated Linux/root/arm64 runtime. It binds
the independently reviewed plan/source/tuple/storage/recovery, sealed inputs,
window and owned child to the durable phase. Frozen recovery retains an explicit
service-start handoff. Target execution and physical USB/power-loss/boot/client
acceptance remain not_tested.

## Offline delivery and manual upstream checks

The [runtime envelope producer](../release-preparation.md) implements offline
prepare/assemble/verify with canonical Git bytes, independent public pins and
an external detached signature. Exact private inventories and existing client
validators stay mandatory. No signer/private-key input, network, target
execution, authority creation or release publication is supplied.

The [manual upstream checker](../upstream-check.md) compares bounded official
metadata with committed pins and the dated ledger's reviewed scope. Unknown
evidence stays unverified; drift is only a review candidate and archive bytes
are not verified. CLI/workflow_dispatch has no schedule or automatic pin,
ledger or PR update. Neither tool expands firmware support, provisions a
production release or starts item 7. Actual native remote execution and
CrazeDNS upstream trust remain absent.

## Desktop storage, native TLS and committed builds

[The merged native continuation](native-seed.md#auto-mounted-usb-and-first-native-tls-trust-source-continuation) (PR #68) implements an immutable reviewed disk/partition/UUID plan for an unused
auto-mounted USB, with separate signed per-operation storage-unmount acceptance,
write-ahead receipt, read-back and completed-unmount proof before initialization.
Unknown/no-op/partial outcomes cannot authorize replay. Existing OPKG, in-use
storage and target/USB drift remain refusals.

First native TLS enrollment uses an independently obtained public leaf,
explicit fingerprint confirmation, time validity and IP SAN checks, standard
certificate/hostname verification, and an exact leaf check before HTTP/auth.
Private per-origin trust binds the authenticated target identity across restart;
it supplies no OS/browser CA, network TOFU or automatic certificate rotation.
On the pinned Python 3.12 runtime, the confirmed exact leaf is an explicit
partial-chain trust anchor, including a CA-issued leaf without importing its
issuer. CERT_REQUIRED, hostname/time validation and the exact peer hash before
HTTP/auth remain enforced. A TLS-valid sibling is still refused. This desktop
result does not prove the router's CrazeDNS HTTPS upstream trust.

GUI/seed builders now materialize raw committed Git blobs with replacement
refs disabled, preserve exact target delivery bytes and existing archive mode
rules, and reject tracked drift. Runtime/bootstrap/lock bytes are independent
of a clean Windows checkout's CRLF conversion. Runtime, seed and package
verifiers retain exact byte/hash checks; no line-ending normalization is added
to consumers. A build proof cannot supply release authority
or exact per-operation hardware acceptance. See the
[source reconciliation](../reviews/continuation-source.md).
