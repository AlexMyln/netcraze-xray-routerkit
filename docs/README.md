# Documentation

[Русский](README.ru.md) · [Project README](../README.md)

These operational guides describe the current repository behavior. Commands that apply runtime changes run on the target router's Entware shell, never on an operator workstation's `/opt`. Native MCP/RMM transport and runtime execution are separate capabilities.

The [2026-12-04 stage checkpoint](reviews/2026-12-04-stage-freeze.md) records completed source work, remaining gates and the next controlled router acceptance. Additional suggestions are deferred; this index authorizes no router operation.

| Task | Guide |
|---|---|
| Understand components and rollback boundaries | [Architecture and limits](architecture/overview.md) |
| Prepare a new installation | [Install from zero](install-from-zero.md) |
| Generate, plan and apply configs | [Guided installer](guided-installer.md) · [scope](installer-scope.md) |
| Complete a bounded production installation | [Live-install runbook](live-install-runbook.md) |
| Connect selected devices | [Native Proxy/policies](netcraze-ui.md) · [end-user switching](friend-instruction.md) |
| Refresh a recurring source | [Subscription refresh](subscription-refresh.md) |
| Maintain code, binary, configs or worker | [Updates](update.md) |
| Recover a known working state | [Restore](restore.md) |
| Diagnose a failed stage | [Troubleshooting](troubleshooting.md) |
| Preserve selected direct routes | [Local routing](local-routing.md) |
| Publish safely | [Public data hygiene](public-data-hygiene.md) · [security policy](../SECURITY.md) |
| Work as an external agent | [Agent contract](../AGENTS.md) |
| See planned work | [Roadmap](roadmap.md) |
| Check exact firmware evidence and prepare a canary | [2026-12-01 firmware matrix](hardware/firmware-compatibility.md) · [Acceptance packet](hardware/firmware-canary.md) |
| Operate the VPN/update panel | [Panel](panel.md) · [optional remote preparation](panel-remote-access.md) |
| Prepare an offline release envelope | [Preparation and verification](release-preparation.md) |
| Review upstream metadata | [Manual checker](upstream-check.md) |
| Plan isolated updater process-fault tests | [Target-only adapter](hardware/target-updater-fault.md) · [synthetic lab](hardware/canary-fault-harness.md) |

- [JSON input and installed migration](json-profiles.md).

## Detailed design

- [Bootstrap transaction](architecture/bootstrap-execution-model.md) and [artifact pin](xray-artifact-pin.md).
- [Autostart transaction](architecture/autostart-execution-model.md).
- [Profile-source network protections](architecture/profile-source-network-security.md).
- [Live-install orchestration](architecture/live-install-orchestration.md).
- [Native planning](architecture/netcraze-policy-plan.md) and [external transport](architecture/netcraze-external-transport.md).
- [Device discovery](architecture/device-discovery.md).

## Dated research and evidence

These are evidence records or development tools, not current blanket support claims:

- [Platform/firmware audit](hardware/platform-compatibility.md).
- [NC-3812 installation postmortem](postmortems/2026-09-09-nc3812-live-install.md).
- [Subscription acceptance record](hardware/subscription-refresh-acceptance-2026-10-31.md).
- [Hardware canary runbook](hardware/netcraze-hardware-canary.md), [checklist](hardware/netcraze-canary-checklist.md) and [readiness model](architecture/hardware-canary-readiness.md).
- [Device interface research](research/device-discovery-interface.md) and [native policy research](research/netcraze-policy-interface.md).

A static candidate, offline PASS, historical installation, target-side SOCKS probe and real selected-client acceptance prove different things. Carry their dates, model/build and limits into any support statement.


- [Windows/Linux graphical first-install preview (6.1)](desktop-installer.md) and [architecture](architecture/desktop-installer.md).
- [Offline bundle provisioning](install-bundle-provisioning.md) and [PR #65 coordinator review packet](reviews/first-install-6.1.md).
