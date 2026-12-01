# Installer scope

[Русский](installer-scope.ru.md) · [Guided installer](guided-installer.md)

The current guided setup prepares Xray profiles and explicitly applies runtime changes. Full per-device completion is the separate bounded `live-install` scope; it may stop at a named transport/operator handoff.

## Required target state

- A supported architecture/storage path from the dated [platform compatibility audit](hardware/platform-compatibility.md), with target model/build verified for the authorized operation.
- Intended external EXT4 storage mounted read-write at literal `/opt`; an ordinary directory is insufficient.
- Official Entware activation, trusted `/opt`-scoped `opkg`, Python and an authorized target shell-capable transport.
- Stable ordinary networking and an available recovery path.
- Native Proxy client component when per-device routing is requested.

A static candidate is not hardware acceptance. A native-only MCP/RMM transport cannot run Entware helpers, and `--transport external` cannot turn workstation `/opt` into the target.

## Implemented boundaries

| Operation | Scope |
|---|---|
| `setup` | Source/reuse validation, explicit selection, private generation, strict plan |
| `setup --apply` | Confirmed preflight → backup → staged config/init install → runtime start/verification → healthcheck |
| `--bootstrap-apply` with setup apply | Additional pinned binary/package transaction before preflight |
| `--enable-autostart` with apply | Additional reviewed enable transaction only after successful healthcheck |
| `subscription configure/enable` | Separate opt-in recurring HTTPS source, exact bindings, copied worker and cron |
| Discovery/native plan/simulation | Protected input and deterministic no-write planning |
| `live-install` | Runtime locus, native transport/evidence, typed prerequisite/reboot handoffs, selected-client final gates |

The installer preserves extra config fragments and persisted direct overrides in its full candidate. Config/init publication follows validation. Target architecture/root/storage checks run before its first lock/checkpoint write even if an outer preflight is skipped. Install and subscription operations share the worker lock; this is not a global lock across every RouterKit command.

## Separate prerequisites and future work

Setup does not format storage, activate Entware, install firmware/components, create native policies, assign clients, perform a reboot or prove client traffic. Full installation prerequisites must be resolved through the accepted native management flow in [live-install](live-install-runbook.md).

RouterKit never substitutes transparent firewall rules or silent browser clicks for the native mechanism. Web UI instructions are an explicit human choice, not automatic agent fallback. Default changes and whole-segment assignments need explicit scope.

A unified RouterKit/Xray updater and panel remain [planned work](roadmap.md). JSON-only input and [installed JSON migration](json-profiles.md) are implemented with a bounded import contract. Current binary, config, subscription and autostart rollback boundaries are separate. Package additions may remain; later healthcheck failure does not undo an installed candidate. See [architecture](architecture/overview.md) and [recovery](restore.md).
