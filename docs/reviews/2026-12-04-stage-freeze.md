# RouterKit source stage and next acceptance

[Русский](2026-12-04-stage-freeze.ru.md) · [Roadmap](../roadmap.md) · [2026-12-03 source reconciliation](continuation-source.md)

This checkpoint freezes the current documentation state. It is not a router report, a release, or authorization to operate a router.

## Evidence boundary

The source baseline reviewed here is exactly [7f75d578d1d615b394f6c522005bb23e1d649332](https://github.com/AlexMyln/netcraze-xray-routerkit/commit/7f75d578d1d615b394f6c522005bb23e1d649332), the main head on 2026-12-03. This documentation-only branch starts from that revision. The source and build evidence below belongs to that exact head; it does not transfer to a later source revision or prove hardware behavior.

At that head, [CI run 47138867647](https://github.com/AlexMyln/netcraze-xray-routerkit/actions/runs/47138867647) and [Desktop installer run 47138867234](https://github.com/AlexMyln/netcraze-xray-routerkit/actions/runs/47138867234) succeeded on the first attempt on 2026-12-03. Windows and Linux artifacts were independently compared with raw committed Git source: 76 runtime files, 6 bootstrap files, both dependency locks and frozen control-v1 matched exactly. Both artifacts were unprovisioned. Independent artifact inspection did not execute binaries; the packaged-window smoke ran in CI. These results prove source/build properties only.

The 2026-12-01 [firmware evidence matrix](../hardware/firmware-compatibility.md) is a dated source review of 40 products and marks 9 source candidates. A candidate is not accepted hardware. The matrix records runtime 137b4a8 and predates the desktop 6.1 source; it is not a current firmware support list.

## What is implemented in source

- PRs #56, #57, #59 and #61–#73 are merged at this baseline. The later source commits include [#70](https://github.com/AlexMyln/netcraze-xray-routerkit/commit/07e149f7f7deb72220cee8f010a034b84af45ca0), [#71](https://github.com/AlexMyln/netcraze-xray-routerkit/commit/f0d6cf54a9cf544b1235aa1809bda7d63760970d), [#72](https://github.com/AlexMyln/netcraze-xray-routerkit/commit/5bb7ef71a0dbae49218b70cefb3c78c9348958fa) and documentation baseline [#73](https://github.com/AlexMyln/netcraze-xray-routerkit/commit/7f75d578d1d615b394f6c522005bb23e1d649332).
- RouterKit accepts JSON profile input only, including legacy vnext and flat settings. URI, text, Base64 and the old wizard are removed. The repository pin is Xray v26.11.9, set on 2026-12-01; this checkpoint makes no claim that it is the latest release on 2026-12-04.
- The signed updater transaction, local VPN/update panel, native selected-client planning and verification, and their recovery boundaries are implemented in source. No production update trust/channel/package has been provisioned.
- The offline envelope producer and bounded manual upstream metadata checker are source tools. They do not create production authority or a release; the checker has no schedule or automatic pin/ledger/PR updates.
- The POSIX fault lab is synthetic. The separate target-only updater adapter is source only and has not run on a router.
- The desktop installer remains a diagnostic/source-synthetic preview. It is not production provisioned and has no exact operation-level hardware acceptance.
- Optional remote access currently records protected consent/intent and prepares a read-only plan only. It stays configured=false: a native executor, proven upstream CA/name/authentication contract, and protected external-origin enrollment are absent.

## Hardware facts and open acceptance

The legacy 5.1.5 default, historical 5.1.6 observations, and explicit 5.1.8 native syntax contract have different evidence scopes. None establishes current full runtime, panel, desktop, or client-routing acceptance for every firmware. No exact current router acceptance was performed in this stage. In particular, live USB and /opt behavior, Entware and pinned Xray, JSON traffic, selected native client policies, panel/update rollback, desktop provisioning, target power-loss recovery and remote access remain unverified.

Issues [#5](https://github.com/AlexMyln/netcraze-xray-routerkit/issues/5) and [#16](https://github.com/AlexMyln/netcraze-xray-routerkit/issues/16) remain open. No hardware checklist entries were changed.

## Next practical stage: controlled router acceptance

This order is a planning index to the owning runbooks. It grants no permission for writes, reboots, destructive USB operations, package apply, or fault injection. Begin only in a separately scoped controlled hardware session. Reuse an already accepted recovery checkpoint where applicable; do not create unrelated or duplicate bulk backups.

1. **Bind the exact target and recovery path.** Record model, channel, displayed firmware version and exact build, current RouterKit/runtime identity, and the selected USB device/partition identity. Match the exact tuple and operation against the [dated firmware matrix](../hardware/firmware-compatibility.md), [bounded acceptance packet](../hardware/firmware-canary.md), and [canary checklist](../hardware/netcraze-canary-checklist.md). Confirm ordinary management/network health and the accepted saved-configuration/recovery route before any write. Unknown tuples or missing recovery proof stop that operation.
2. **Accept runtime, storage, profiles and selected clients.** Follow the [live-install runbook](../live-install-runbook.md) and [restore guide](../restore.md). Verify the intended external EXT4 device is mounted at literal /opt, the trusted /opt-scoped opkg and aarch64 path, pinned Xray identity/version, protected JSON source, generated and persisted configuration, runtime health, loopback-only listener ownership, mandatory direct/per-profile HTTPS and autostart. If per-device routing is in scope, verify only the explicitly selected registered clients through native Proxy interfaces and policies, while confirming unselected clients retain the ordinary path. Verify real DNS and HTTPS from selected clients and the ordinary network. Use the authorized controlled reboot to prove boot recovery when that is part of the accepted session; reuse existing authorization and follow the owning runbook.
3. **Accept panel and updater behavior.** Use the [panel guide](../panel.md), [update transaction contract](../architecture/update-transaction.md), and [update guide](../update.md). Verify LAN panel setup/status and the supported VPN/client operations. Hardware apply/rollback testing requires independently accepted target trust and exact signed test artifacts; the owning updater also accepts prestaged offline inputs. Provisioning that trust/material and authorizing the isolated run are separate prerequisites. These tests do not provision a production channel or authorize a release.
4. **Consider desktop only after its independent gates pass.** The [desktop contract](../desktop-installer.md), [native/seed contract](../architecture/native-seed.md), and [offline provisioning guide](../install-bundle-provisioning.md) require independently accepted seed/runtime trust provisioning, signed material, exact model/build acceptance, and separate acceptance for each native operation. Until then, the desktop remains diagnostic/source-synthetic and its write path remains unavailable.
5. **Treat remote access as a later optional capability.** The [remote panel contract](../panel-remote-access.md) is currently consent/intent plus read-only planning. Do not treat a plan or a test of that source path as a functioning remote executor. Test remote configuration only after the executor exists and the exact native upstream CA, hostname, authentication, and external-origin trust contract has independent proof.
6. **Keep physical USB and power-loss faults isolated.** Use the [target fault adapter](../hardware/target-updater-fault.md), [synthetic lab boundaries](../hardware/canary-fault-harness.md), and restore guide for a separately reviewed target-only plan, exact storage/recovery binding and bounded fault window. The adapter interrupts only its owned updater process; it does not implement USB removal or power switching. It has not been run on real hardware; synthetic results are not router evidence. Destructive media work and power-loss testing are separate operations with their own acceptance.

## Optional work deferred

Nine additional suggestions are optional follow-ups, not blockers for the first controlled hardware pass and not a new required feature queue: (1) VPN watchdog diagnostics; (2) scheduled upstream checks; (3) clean Windows/Linux host QA; (4) malformed-input fuzzing; (5) load and memory testing; (6) a safe diagnostic report; (7) SBOM, dependency and CI pin review; (8) extra UX, diagrams and illustrations; and (9) release-process design. Reopen one only if hardware evidence exposes a concrete defect or the operator chooses that separate scope.

The detailed source boundaries remain in the [2026-12-03 reconciliation](continuation-source.md) and [roadmap](../roadmap.md). No tests or new hardware evidence are implied by this documentation freeze.
