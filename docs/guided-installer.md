# Guided installer

[Русский](guided-installer.ru.md) · [Documentation](README.md) · [Scope](installer-scope.md)

`setup` coordinates protected profile input, private generation, strict planning and explicit target-side apply. For a complete installation including native client routing, use the [live-install runbook](live-install-runbook.md). This page describes existing commands, not the planned updater/panel.

## Execution location

Workstation-safe operations include local generation/planning, abstract setup dry-run and offline native planning. A real HTTPS source may use the network during ordinary setup/profile-source parsing.

Mutable runtime commands run as root in the target router's Entware/Linux shell: supported `aarch64`/`arm64`, the intended external EXT4 device mounted read-write at literal `/opt`, trusted `/opt`-scoped `opkg`, and Python already available. Bootstrap does not format USB or activate Entware. Verify prerequisites in the [from-zero guide](install-from-zero.md).

Official MCP/RMM can deliver native commands without an arbitrary shell. That capability does not execute Linux/Entware helpers on the target; see [runtime locus and transport](architecture/overview.md#runtime-locus-and-native-transport).

## Preview without a source or writes

```sh
python3 scripts/routerkit.py setup --apply --bootstrap-apply --enable-autostart --dry-run
```

Setup dry-run reads no source/environment value/reuse file, prompts for nothing, performs no DNS/HTTPS, creates no workspace and starts no subprocess. In contrast, standalone `profile-source --dry-run` is no-write but may fetch HTTPS. Bootstrap's read-only planner inspects local inventory and the manifest without downloading/installing.

## Generate and plan

```sh
python3 scripts/routerkit.py setup
python3 scripts/routerkit.py setup --source-file /protected/path/source.secret
python3 scripts/routerkit.py setup --source-env ROUTERKIT_PROFILE_SOURCE --primary-index 1
```

Use one of these commands, not all three. Hidden input is the default. Files must be regular, owner-only and not symlinked/hardlinked. Setup accepts only a dedicated `ROUTERKIT_*` environment-variable name; populate it through a protected mechanism, not a literal secret in shell history. Its value is removed from later setup-child environments.

Current input is [JSON-only VLESS outbounds/config subscriptions](json-profiles.md), with both vnext/flat forms, TCP/raw and XHTTP, TLS/Reality. URI/text/Base64 are rejected. The bounded HTTPS resolver enforces TLS, destination/SSRF policy and redirects; it does not execute HTML/JavaScript. A legitimate landing page may require the protected subscription acquisition flow described in [AGENTS.md](../AGENTS.md), then the real source goes back through RouterKit validation.

Choose one primary and zero to two fallbacks. The code-owned slots use loopback ports 1082–1084. Setup creates a private workspace, suppresses generator output, deletes temporary selected profiles after generation, and runs the strict plan. Generated config fragments and the endpoint manifest remain in the private generated directory. Treat configs as credentials; never attach them to an issue.

Explicit private profiles reuse remains available:

```sh
python3 scripts/routerkit.py setup --reuse-profiles /protected/path/profiles.json
```

Reuse validates/copies the input privately without modifying its original. `--profiles` is a deprecated reuse alias. Reuse requires `routerkit.profiles.v2`; an old `./profiles.json` is never silently adopted. Legacy wizard/force-wizard and URI formats are rejected. See [installed JSON migration](json-profiles.md#existing-installations-one-json-transition).

## Apply on the target router

For an installed binary:

```sh
python3 scripts/routerkit.py setup --apply --enable-autostart
```

To include the repository-pinned binary preparation explicitly:

```sh
python3 scripts/routerkit.py setup --apply --bootstrap-apply --enable-autostart
```

The pipeline is:

1. acquire/select, privately generate, clean the temporary workspace;
2. strict install plan;
3. one setup apply confirmation (`--yes` suppresses only this confirmation);
4. optional explicit pinned bootstrap;
5. preflight and private backup;
6. full candidate validation and config/init installation, then reviewed runtime start/restart and strict ownership verification;
7. mandatory healthcheck;
8. optional explicit autostart transaction.

Stop on failure. A first install needs no additional manual start before healthcheck. The installer derives the configured one-to-three-profile set and checks actual process/listener ownership. Init scripts remain non-executable for boot until explicit autostart enable.

Install includes current extra fragments in its full candidate and applies saved direct-routing overrides there, before active writes. A checksum, architecture, version or ownership failure is not a reason to weaken a gate. Rollback is stage-specific: a later healthcheck failure does not undo a completed install. See [recovery](restore.md).

## Install previously generated configs

```sh
python3 scripts/routerkit.py install --generated generated
python3 scripts/routerkit.py install --generated generated --apply --enable-autostart
```

The first command plans; the second applies on the target. The generated directory must be the reviewed private input, not a production archive dropped into Git. Advanced `--skip-preflight`, `--skip-backup` and `--skip-healthcheck` flags do not bypass the installer's target gate. `--enable-autostart` conflicts with `--skip-healthcheck`.

## Autostart and subscription are separate

```sh
python3 scripts/routerkit.py autostart --verify
python3 scripts/routerkit.py autostart --enable --apply
python3 scripts/routerkit.py autostart --disable --apply
```

For standalone enable outside setup/install, run healthcheck successfully first; the autostart helper itself verifies local runtime, not HTTPS. Enable verifies template, init conflicts, process epoch, executable/cmdline and owned loopback listeners before enabling `S23xray-direct`; `S24xray` stays disabled. A verified enabled state is a no-op. Disable removes boot execution, not the running Xray process. After an actual authorized reboot, verify the entire storage/network/runtime chain.

Setup uses static selected nodes. Recurring HTTPS refresh is a separate opt-in:

```sh
python3 scripts/routerkit.py subscription configure --yes
python3 scripts/routerkit.py subscription enable --yes
python3 scripts/routerkit.py subscription status
```

See [subscription setup/recovery](subscription-refresh.md) for Entware cron prerequisites, exact node bindings and copied-worker updates.

## Native routing and final acceptance

`setup --discover-devices` and `--plan-netcraze` are optional protected-inventory/offline preview paths; they do not apply native changes. Standalone `netcraze-plan`/simulation is also planning, not a live write. Native execution uses RouterKit's local adapter or protected external transaction with exact snapshot/read-back/save gates. Use [live-install](live-install-runbook.md), not an agent-invented policy or browser fallback.

The endpoint manifest feeds one native Proxy and one native policy per desired profile. Assign only selected registered clients; keep the accepted ordinary path for others. Verify DNS and real HTTPS from the selected client. Successful router-side SOCKS health does not prove this last stage.

## Diagnostics and detailed contracts

```sh
python3 scripts/routerkit.py healthcheck
python3 scripts/routerkit.py autostart --verify
```

Keep raw preflight/firewall/process/Xray output private. Healthcheck prints safe summaries and returns nonzero for mandatory runtime or direct/profile HTTPS failures; optional firewall summaries are diagnostic.

- [Architecture/rollback boundaries](architecture/overview.md)
- [Profile-source network protection](architecture/profile-source-network-security.md)
- [Bootstrap transaction](architecture/bootstrap-execution-model.md) and [artifact pin](xray-artifact-pin.md)
- [Autostart transaction](architecture/autostart-execution-model.md)
- [Update procedures](update.md) · [Troubleshooting](troubleshooting.md)
