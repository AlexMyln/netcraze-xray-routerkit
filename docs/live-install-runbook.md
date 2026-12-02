# RouterKit live installation runbook

[Русский](live-install-runbook.ru.md) · [Current architecture](architecture/overview.md)


This runbook is the **short production path** for an operator or AI/automation agent installing RouterKit on a supported Netcraze/Keenetic-style router.

Read and obey the repository-root [`AGENTS.md`](../AGENTS.md) first. That file is normative for agent behavior. This runbook turns those rules into an installation sequence.

The objective is to complete the requested installation safely, not to turn one maintenance window into an open-ended audit.

## 1. Operating model

Use one bounded discovery pass for the current state epoch, then act.

A new state epoch begins only after a material change such as:

- router reboot;
- firmware/component change;
- USB or `/opt` change;
- RouterKit/Xray replacement;
- operator-reported drift;
- contradictory live evidence.

Within one epoch, reuse facts that already passed. Do not repeat the same preflight merely to increase confidence.

## 2. Full happy path

This section is the target-side `--runtime-mode local-router` flow. It is
valid only when `live-install` itself runs on the target router and literal
`/opt` belongs to that router. Runtime execution and native router transport
are separate choices.

For an installation whose goal includes per-device VPN routing, use this order:

1. ordinary router network stable;
2. one bounded preflight;
3. external USB identified;
4. EXT4 + Entware mounted at literal `/opt`;
5. RouterKit bootstrap;
6. protected profile-source acquisition;
7. setup/generation/strict plan/install/healthcheck;
8. autostart enablement;
9. native Proxy client component present;
10. one controlled reboot if authorized/required;
11. after-reboot proof;
12. native Proxy interfaces;
13. native Internet-access policies;
14. only operator-selected clients assigned;
15. final production verification;
16. SSH hardening and backup follow-up.

Do not postpone checking the native **Proxy client** component until after RouterKit is otherwise declared complete when per-device routing is part of the requested goal.

### 2.1 First-class `live-install` command

Use the unified coordinator for the complete bounded scope:

```sh
python3 scripts/routerkit.py live-install plan \
  --transport external \
  --runtime-mode external-evidence \
  --adopt-existing-runtime \
  --endpoint-manifest-file /private/routerkit-local-endpoints.json \
  --selected-device-mac 02:00:00:00:00:01 \
  --profile-slot 1

python3 scripts/routerkit.py live-install apply \
  --transport external \
  --runtime-mode external-evidence \
  --adopt-existing-runtime \
  --endpoint-manifest-file /private/routerkit-local-endpoints.json \
  --receipt-file /private/live-install-receipt.json \
  --selected-device-mac 02:00:00:00:00:01 \
  --profile-slot 1 \
  --evidence-file /private/live-install-evidence.json
```

`plan` reads no protected profile source, performs no discovery, creates no
receipt, prompts for nothing, and writes nothing. `apply` prints the same full
scope and asks once; `--yes` acknowledges only that complete displayed scope.
Successful stages do not add new prompts. A real component/reboot/transport,
DNS, or client-probe boundary returns a named bounded handoff and exit `4`.
Continue without repeating proved stages:

```sh
python3 scripts/routerkit.py live-install resume \
  --transport external \
  --runtime-mode external-evidence \
  --adopt-existing-runtime \
  --endpoint-manifest-file /private/routerkit-local-endpoints.json \
  --receipt-file /private/live-install-receipt.json \
  --selected-device-mac 02:00:00:00:00:01 \
  --profile-slot 1 \
  --evidence-file /private/live-install-evidence-next-epoch.json

python3 scripts/routerkit.py live-install status \
  --receipt-file /private/live-install-receipt.json
```

For `external-evidence`, the default receipt is an owner-only
`.routerkit-live-install/receipt.json` below the current directory. Supply an
explicit protected path for production operations. Paths below the
workstation's `/opt` are rejected. `local-router` retains the owner-only
`/opt/var/lib/routerkit/live-install/receipt.json` default.

The receipt is a
[`routerkit.live-install.v1`](../hardware/routerkit-live-install.v1.schema.json)
file below an exact `0700` directory. It contains stage/epoch state, the
hardware/artifact/native-transport/runtime-mode/endpoint fingerprints, runtime
disposition, reboot epoch, native
transaction status, DNS status, and final classifications. It never contains
the profile source, VLESS URI, UUID/Reality keys, raw configs, passwords,
tokens, private keys, or the selected MAC itself. Resume recomputes the
intended-installation fingerprint and rejects an incompatible receipt.

Typed vendor/operator observations use the separate owner-only
[`routerkit.live-install.evidence.v1`](../hardware/routerkit-live-install-evidence.v1.schema.json)
shape. Its strict `runtime` object records target locus, `/opt` and Entware
readiness, exact semantic Xray release, running/listener/autostart/reboot-
recovery results, and the verified endpoint-manifest fingerprint. It contains
no profile source or configuration secrets. A secret-free example is
[`live-install-evidence.example.json`](../examples/live-install-evidence.example.json).
One evidence fingerprint is accepted per state epoch. A new discovery is
allowed only after a declared component, reboot, `/opt`, RouterKit/Xray,
contradictory-evidence, or native-policy state change; contradictory evidence
in one epoch fails closed.

`local-router` is the only mode that launches preflight, bootstrap, setup,
backup, install, healthcheck, or autostart. Mutable apply must spell out
`--runtime-mode local-router`, which is the bounded declaration that the
command is executing on the target. Existing stage order and rollback
boundaries are unchanged.

On the target router, a fresh local flow remains:

```sh
python3 scripts/routerkit.py live-install apply \
  --transport local-ndmc \
  --runtime-mode local-router \
  --source-file /private/profile-source.txt \
  --selected-device-mac 02:00:00:00:00:01 \
  --profile-slot 1 \
  --evidence-file /private/live-install-evidence.json
```

`external-evidence` never launches those subprocesses. `--transport external`
infers this safe mode when no runtime mode is supplied. A fresh or mutating
runtime request returns `ROUTERKIT_RUNTIME_EXECUTION_REQUIRED`; run the existing
RouterKit commands through a shell-capable transport on the target, then resume
with fresh evidence and the target-generated `--endpoint-manifest-file`.
Neither `router_exec`, raw MCP commands, nor the browser/Web UI is a substitute.

For the already installed NC-3812 brownfield runtime, use
`--adopt-existing-runtime`. It requires exact contract evidence, prior reboot
recovery, and an explicit RouterKit-valid manifest. It does not read a profile
source, regenerate configuration, or change runtime state. The receipt records
`ADOPTED`; bootstrap/source/generate/plan/backup/install are `SKIPPED`, while
current health and autostart checks are evidence-backed `PASS`.

`local-ndmc` calls the existing `routerkit-netcraze-live.py` plan/apply path.
It never invents a component-install command. `external` creates the existing
external-transaction packet, verifies pre-state, requires a distinct fresh
running-state snapshot even for NOOP, authorizes save only after RouterKit
running-state verification, and requires a distinct saved-state snapshot for
a mutating transaction. External native operation requires no Entware SSH.
Browser/Web UI is not a fallback.

In `local-router`, the install stage still delegates to `install-xray-direct.sh`; therefore an
existing `/opt/etc/routerkit/routing-overrides.json` is reconciled by the
existing local-routing module. No RU service pack is automatically selected.

Installation validates the complete candidate and persisted direct overrides before publication, starts/restarts and verifies the configured runtime, then healthchecks before autostart. A completed install is not automatically undone by later healthcheck failure. See [recovery](restore.md).

Recurring subscription enrollment/scheduling is a separate explicit [subscription operation](subscription-refresh.md); neither `setup` nor `live-install` automatically performs it. When recurring refresh is part of the declared goal, include that target-side opt-in and its acceptance in the scope/report. Existing-runtime adoption does not acquire a source or authorize unrelated subscription mutation.

## 3. One bounded preflight

Before destructive or mutable work, establish only what is needed to execute safely:

- exact router model and firmware/build;
- architecture (`aarch64`/`arm64` for the current RouterKit path);
- management path/RMM availability;
- ordinary WAN/LAN/Wi-Fi health;
- external USB identity and size;
- whether the native Proxy client component is already installed when per-device routing is in scope;
- whether a reboot is required for pending component changes.

Do not perform a second inventory, audit, or configuration review unless the state epoch changes.

## 4. USB and Entware

Formatting is destructive. Proceed only when the external target is unambiguous and the operator authorized formatting.

Expected end state:

```text
USB=external intended device
FILESYSTEM=EXT4
MOUNT=/dev/... -> /opt
/opt/etc=present
/opt/sbin=present
opkg=working and /opt-scoped
ARCH=aarch64|arm64
```

If Entware activation or a required native router component requires a reboot and the operator already authorized completing the installation, the reboot is part of the job rather than a reason to stop.

## 5. Bootstrap

Use the repository implementation and manifest. Preserve all real integrity gates:

```sh
python3 scripts/routerkit.py bootstrap
python3 scripts/routerkit.py bootstrap --apply --yes
```

Do not bypass:

- architecture validation;
- literal `/opt` validation;
- trusted `/opt`-scoped `opkg`;
- HTTPS/TLS/destination checks;
- repository-pinned Xray artifact;
- archive SHA-256 verification;
- semantic Xray release verification;
- safe extraction;
- transactional replacement/rollback.

A narrow parser compatibility difference is not permission to disable a gate. If the underlying invariant is proven, make the smallest strict fix, add regression coverage, run targeted tests, and continue the already-authorized installation.

Known live compatibility forms include:

- Entware `Status: install ok installed`;
- Entware `Status: install user installed`;
- the exact pinned Xray semantic release followed by the official Xray banner/build metadata.

## 6. Profile source

Use only protected input paths:

- hidden interactive input;
- owner-only protected file;
- dedicated `ROUTERKIT_*` environment variable.

Never put a raw subscription/VLESS secret in argv, reports, Git, or chat logs.

HTTPS shortlinks are supported inputs. If a shortlink resolves to an HTML landing page rather than JSON, obtain the provider’s JSON subscription; do not reconstruct a VLESS URI. Use the normal protected subscription action/browser flow to obtain the actual subscription source, then feed it back into RouterKit's protected resolver.

Preserve HTTPS/TLS/SSRF controls throughout.

## 7. Setup, install, healthcheck, autostart

Normal integrated path:

```sh
python3 scripts/routerkit.py setup --apply --enable-autostart
```

Use the exact current CLI options required by the checked-out version and source mode. The expected logical stages are:

```text
source
-> selection
-> generation
-> strict plan
-> preflight
-> backup
-> install
-> healthcheck
-> autostart enable
```

Do not insert extra audits between successful stages.

The resulting listeners must remain loopback-only:

```text
127.0.0.1:1082  primary
127.0.0.1:1083  fallback-1, if configured
127.0.0.1:1084  fallback-2, if configured
```

Never expose them on `0.0.0.0`, LAN, or WAN.

## 8. Controlled reboot and after-reboot proof

When the operator authorizes a reboot, use **one** controlled reboot to prove the actual production chain rather than performing repeated restart experiments.

Before reboot retain only the minimal recovery facts needed.

After reboot prove:

```text
RMM/management=ONLINE
PPPoE/default route=UP
DNS=OK
LAN=OK
Wi-Fi=OK
USB=present
/opt=mounted from intended external EXT4 device
Entware=available
Xray=RUNNING
expected 127.0.0.1 listeners=present and owned by Xray
```

If a diagnostic helper fails but independent bounded checks prove these exact invariants, record a tooling defect separately. Do not reinstall a healthy service solely because one verifier has a known implementation limit.

## 9. Per-device routing

RouterKit listeners are not client routing by themselves.

Use the native chain:

```text
Xray loopback SOCKS
-> native Proxy interface
-> native Internet-access policy
-> selected registered client
```

For a three-profile layout, the usual mapping is:

```text
Proxy/profile A -> 127.0.0.1:1082
Proxy/profile B -> 127.0.0.1:1083
Proxy/profile C -> 127.0.0.1:1084
```

Create one native policy for each desired profile. Assign only explicitly selected clients.

Do not use TPROXY, REDIRECT, xkeen, iptables marking, or hand-edited config files when the native Proxy/policy mechanism is available.

Unselected clients should keep direct PPPoE as their normal path unless the operator explicitly asks for another behavior.

If the operator explicitly authorizes adding proxy paths as fallbacks to Default, report that actual state precisely; do not claim that Default remained unchanged.

### 9.1 Official MCP/RMM transport without Entware shell

The official Netcraze MCP/RMM is a supported native command transport even if
it cannot execute an arbitrary Linux/Entware shell. The external agent must
retrieve the exact running configuration into a private mode-`0600` temporary
file and let RouterKit own the plan and verification:

```sh
python3 scripts/routerkit-netcraze-external.py plan \
  --snapshot-file /private/run-before.txt \
  --manifest-file /private/local-endpoints.json \
  --transaction-file /private/netcraze-transaction.json \
  --contract nc3812-netcrazeos-5.1.5

python3 scripts/routerkit-netcraze-external.py verify \
  --phase pre \
  --snapshot-file /private/run-before.txt \
  --manifest-file /private/local-endpoints.json \
  --transaction-file /private/netcraze-transaction.json
```

For a mutating packet, execute only the exact `commands` array, in order, by
official MCP/RMM. Retrieve a fresh running-config snapshot and run `verify
--phase running`. Only `save_authorized=true` permits the exact packet
`save_command`. If saved/startup configuration can be retrieved in the same
syntax, verify that fresh snapshot with `--phase saved`.

For the established three-profile NC-3812 brownfield state, semantic reuse of
`XRAY-NL` / `VPN-NL` and the equivalent Smart-RU/US objects must produce
`commands=[]`, `backup_required=false`, `write_required=false`, and
`save_required=false`. Retrieve a
fresh second running-config snapshot and run the normal `running` verifier;
do not issue `system configuration save` for this NOOP proof.

Never treat `router_exec success`, HTTP status, or MCP success as verification.
Never add commands or reconstruct Proxy/Policy semantics in the external
agent. Browser/Web UI remains a prohibited fallback. See
[`netcraze-external-transport.md`](architecture/netcraze-external-transport.md).

## 10. Stop conditions

Stop and involve the operator only when:

- a destructive target is ambiguous;
- a required secret or device/profile selection is needed;
- pinned artifact/checksum/architecture/semantic version is genuinely wrong;
- `/opt`, Entware, PPPoE, LAN, or RMM becomes unavailable and another write could worsen recovery;
- hardware behavior contradicts the known live contract and no safe next command is known;
- the next action exceeds the operator's authorization.

Do **not** stop merely because:

- a valid state uses a known equivalent status/banner form;
- CI is still pending after a narrow tested compatibility fix and the operator did not require CI first;
- the operator laptop left the local LAN while RMM still provides the needed transport;
- a secondary verifier false-fails while independent evidence proves service health;
- the next stage is already inside the operator's declared installation goal.

## 11. Final result classification

Separate service outcome from tooling defects.

Example:

```text
INSTALLATION=PASS
XRAY=PASS
AUTOSTART=PASS
NATIVE_ROUTING=PASS
DNS=PASS
CLIENT_DOMAIN_HTTPS=PASS
RESULT=PASS
TOOLING_ISSUES=#...
SSH_HARDENING=FOLLOW_UP
```

If the selected-client probe transport is absent, report
`CLIENT_FUNCTIONAL_VERIFICATION_REQUIRED` and keep `RESULT=PENDING`. Xray,
listener, or IP-only curl success cannot promote that gate to PASS.

Do not label a functioning production VPN installation `PARTIAL` solely because an auxiliary verifier has a known false-negative.

## 12. Proven NC-3812 baseline

Live evidence from 2026-09-09 established the following working path on **Netcraze Hopper SE NC-3812**, NetcrazeOS **5.1.5 / 5.01.C.5.0-0**:

- `aarch64`;
- external EXT4 USB mounted at `/opt`;
- Entware/OPKG;
- historical pinned Xray 26.3.27 with SHA-256 verification;
- RouterKit setup and healthcheck;
- autostart recovery after a controlled router reboot;
- three loopback SOCKS listeners;
- native Proxy client interfaces and native policies;
- selected-client routing through a RouterKit profile;
- ordinary PPPoE/LAN/Wi-Fi/RMM remaining healthy.

Treat that dated path as historical evidence. It does not validate the current JSON importer, Xray pin, package updater or panel. Use the [current firmware matrix and exact operation gates](hardware/firmware-compatibility.md) before claiming support for a new runtime/model/build. Do not relabel a new firmware as the old native contract to enable writes.

## 13. After the maintenance window

Do not refactor the project in the middle of a successful production run unless a concrete defect blocks progress.

After the service goal is complete:

1. preserve a sanitized factual installation record;
2. turn repeatable friction into code + regression tests, agent rules, concise docs, or a tracked issue;
3. keep production secrets, MAC inventories, startup configs, and subscription material out of the repository;
4. shorten the next run instead of adding another layer of approval or audit ceremony.

## Hopper SE on NetcrazeOS 5.1.8

The native syntax/transaction allowlist also accepts the exact `nc3812-netcrazeos-5.1.8` contract.
For that firmware, pass `--hardware-contract nc3812-netcrazeos-5.1.8` to
`live-install`, or `--contract nc3812-netcrazeos-5.1.8` to the standalone
native/external tools. The 5.1.5 examples/default remain valid for 5.1.5 only;
do not carry a receipt or evidence across firmware contracts. External verify
can use `--contract` to require an exact packet match.
See [the 2026-10-17 audit and remaining acceptance](hardware/nc3812-netcrazeos-5.1.8.md).
Native readback/parser compatibility is confirmed; pinned Xray identity, actual
listener ownership, runtime adoption, client DNS/HTTPS, native writes, reboot
and rollback still require their normal fresh evidence and authorization.
