# Source and backlog reconciliation — 2026-12-03

[Русский](continuation-source.ru.md) · [Architecture](../architecture/overview.md) · [Roadmap](../roadmap.md)

This is a source review, not a release, hardware report or router authorization.
No router/stand was available. The dated firmware ledger and historical records
retain their original pins, hashes, revisions and evidence limits.

| Area | Merged source or current proposal | Remaining gate |
|---|---|---|
| Historical/native compatibility | PR #56 preserves bounded 5.1.6 observations without selectors. PR #57 accepts explicit 5.1.8 native syntax/transaction binding; 5.1.5 remains default. | Fresh exact target/operation evidence; native selectors do not grant firmware-ledger, panel/Home or desktop acceptance. |
| JSON/runtime/native | Protected JSON vnext/flat, strict pinned runtime stages, native reuse/delta/read-back/save and live-install handoffs are implemented. | Current executable, real selected-client DNS/HTTPS, ordinary network, rerun, reboot and recovery. |
| Desktop storage/trust | Merged PR #68: exact reviewed mounted-partition unmount with independent operation acceptance; scoped native TLS leaf/time/IP/identity enrollment, including a CA-issued leaf anchor. | Complete verified-unmount receipt/read-back; independently obtained certificate; signed seed/runtime provisioning and exact real hardware. |
| Committed build source | Merged PR #68: GUI/seed runtime, bootstrap and lock delivery uses canonical raw committed Git blobs, no replace refs and tracked-drift rejection. | Windows/Linux artifact/source proof keeps strict verifiers and no consumer line-ending normalization; it is not target installation or hardware acceptance. |
| Optional remote panel | Merged PR #66: protected consent/intent, read-only typed projection and source-import-bound helper closure with complete legacy panel rollback. | No executor, upstream CA/name/auth proof or external-origin activation; access stays configured=false. |
| Recovery test source | [POSIX synthetic lab](../hardware/canary-fault-harness.md) stays separate from the [target-only adapter](../hardware/target-updater-fault.md), which binds reviewed plan/source/tuple/recovery/window/sealed inputs and one owned child. | Hardware not_tested; independent plan approval and real target/service/physical-fault acceptance remain required. |
| Delivery | [Offline runtime envelope producer](../release-preparation.md) adds prepare/assemble/verify with independent public pins/external detached signature; seed provisioning remains separate. | No signer/private-key input or authority/publication; production custody/channel/package, hardware acceptance and item 7 remain open. |
| Manual upstream review | [Bounded metadata checker](../upstream-check.md), CLI/workflow_dispatch only, preserves reviewed-subset/unverified semantics. | No schedule, auto pin/ledger/PR update, archive-byte verification or firmware/remote/hardware acceptance. |

Public backlog: [#1](https://github.com/AlexMyln/netcraze-xray-routerkit/issues/1)
is retired legacy wizard work; [#2](https://github.com/AlexMyln/netcraze-xray-routerkit/issues/2)
closes delivered RU/EN guide scope. Optional watchdog and manual demo illustrations
remain [#3](https://github.com/AlexMyln/netcraze-xray-routerkit/issues/3) /
[#4](https://github.com/AlexMyln/netcraze-xray-routerkit/issues/4).
[#5](https://github.com/AlexMyln/netcraze-xray-routerkit/issues/5),
[#15](https://github.com/AlexMyln/netcraze-xray-routerkit/issues/15),
[#21](https://github.com/AlexMyln/netcraze-xray-routerkit/issues/21) and
[#16](https://github.com/AlexMyln/netcraze-xray-routerkit/issues/16) stay open for
their remaining full-flow/native/discovery/hardware scope; the separate
brownfield network/mesh matrix is preserved.

Owning contracts: [native evidence](../hardware/nc3812-netcrazeos-5.1.8.md),
[desktop/seed](../architecture/native-seed.md), [remote preparation](../panel-remote-access.md), [panel](../panel.md),
[fault lab](../hardware/canary-fault-harness.md),
[firmware packet](../hardware/firmware-canary.md) and
[recovery](../restore.md). Common JSON, target, TLS, pin, signature, shared lock,
durable recovery and frozen control-v1 gates are unchanged. Source/synthetic,
QEMU and CI do not fill hardware cells or provision production trust.
