# netcraze-xray-routerkit

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![CI](https://github.com/AlexMyln/netcraze-xray-routerkit/actions/workflows/ci.yml/badge.svg)](https://github.com/AlexMyln/netcraze-xray-routerkit/actions/workflows/ci.yml)

RouterKit installs and operates Xray client profiles on supported Netcraze/Keenetic-style routers. Xray runs from Entware on external EXT4 storage, exposes SOCKS only on loopback, and connects selected clients through native router Proxy interfaces and Internet-access policies.

[Русская версия](README.ru.md) · [Documentation](docs/README.md) · [Changelog](CHANGELOG.md)

## Current behavior

| Area | Implemented contract |
|---|---|
| Platform | Linux `aarch64`/`arm64`, intended external EXT4 storage mounted at literal `/opt`, trusted Entware `opkg` |
| Xray artifact | Repository pin **v26.11.9**, exact archive SHA-256 and semantic version; see the [manifest](manifests/xray-artifacts.json) |
| Profile input | JSON-only VLESS outbounds/config subscriptions; both `vnext` and flat settings; TCP/`raw` and XHTTP, TLS/Reality |
| Output | Private Xray JSON fragments and a secret-free-in-content, owner-only local endpoint manifest |
| Profiles | One primary and up to two fallbacks on `127.0.0.1:1082–1084` |
| Subscription refresh | Separate opt-in HTTPS worker on the router every two hours, with exact JSON-identity bindings |
| Installation | Validate a full unpublished candidate, publish configs/init, start or restart Xray, verify runtime, then run healthcheck |
| Client routing | Native Proxy → native policy → explicitly selected registered client; SOCKS alone does not route a client |
| Updates | Authenticated package updater backend + durable tuple recovery; light HTTPS VPN/update panel in source; no production channel or new hardware acceptance yet |

[JSON input and migration](docs/json-profiles.md) defines supported full-config boundaries, exact identities and one-step export of installed JSON. URI/text/Base64 inputs and the old wizard are removed. Unsupported DNS/routing/proxy/file dependencies fail closed; local slots, loopback listeners and native bindings remain RouterKit-owned.

Hopper SE NC-3812: [exact 5.1.8 native syntax contract and dated read-only observations](docs/hardware/nc3812-netcrazeos-5.1.8.md). Explicit selection does not certify the current runtime, panel or desktop installation; the legacy 5.1.5 default is preserved.

## Choose a workflow

- [Windows/Linux graphical preview (6.1)](docs/desktop-installer.md): native Qt wizard and portable builds with synthetic proof; real-router writes remain gated.

- [Install from zero](docs/install-from-zero.md): prepare storage/Entware, install the runtime, configure selected clients and prove reboot recovery.
- [Guided setup](docs/guided-installer.md): generate/plan on a workstation, or explicitly apply on the target router.
- [Live installation runbook](docs/live-install-runbook.md): bounded runtime and native configuration orchestration, including supported external MCP/RMM transport and named handoffs.
- [Subscription refresh](docs/subscription-refresh.md): enable, inspect or disable the on-router worker on an existing installation.
- [Maintenance and updates](docs/update.md), [recovery](docs/restore.md), [troubleshooting](docs/troubleshooting.md).

## Quick start

Run these from a trusted RouterKit checkout. Plain setup acquires a source, selects nodes, writes private generated files and runs a strict plan; it does not install on a router:

```sh
python3 scripts/routerkit.py setup
```

Input is hidden by default. Alternatively pass an existing owner-only file or the **name** of a dedicated environment variable, never the secret value in argv:

```sh
python3 scripts/routerkit.py setup --source-file /protected/path/source.secret
python3 scripts/routerkit.py setup --source-env ROUTERKIT_PROFILE_SOURCE
```

A source may require HTTPS access. To preview setup without reading a source, prompting, networking, creating a workspace or starting subprocesses:

```sh
python3 scripts/routerkit.py setup --apply --bootstrap-apply --enable-autostart --dry-run
```

On the prepared **target router**, as root with Python available, explicitly apply the pinned bootstrap, config installation and autostart:

```sh
python3 scripts/routerkit.py setup --apply --bootstrap-apply --enable-autostart
```

Omit `--bootstrap-apply` when binary preparation is not needed. The install step starts/restarts Xray before healthcheck; a separate manual start is not required. Permanent autostart is enabled only after healthcheck. `setup` does not create native policies or assign clients. Complete the [native routing stage](docs/netcraze-ui.md) before declaring a per-device installation finished.

For an installed runtime with a recurring HTTPS subscription, opt in separately on the router:

```sh
python3 scripts/routerkit.py subscription configure --yes
python3 scripts/routerkit.py subscription enable --yes
python3 scripts/routerkit.py subscription status
```

`configure` uses hidden input. `enable` performs one immediate checked refresh before installing the worker/schedule; it requires Entware cron. Updating this checkout alone neither enables the schedule nor updates an already copied worker.

## Verify the intended result

On the target router:

```sh
python3 scripts/routerkit.py healthcheck
python3 scripts/routerkit.py autostart --verify
```

Healthcheck derives the actual one-to-three-profile set. Missing/wrong process identity, exposed or wrongly owned reserved listeners, and required direct/profile HTTPS failures return nonzero. Firewall output is diagnostic. A differing egress IP alone is not proof that a selected client uses the intended policy; verify native assignment, policy-reachable DNS and real client HTTPS as well.

Autostart verification checks boot configuration and the current runtime; it does not itself prove a reboot. After an authorized real reboot, also prove management, WAN/default route/DNS, LAN/Wi-Fi, USB, `/opt`, Entware and Xray recovery.

## Safety and recovery boundaries

- No `xkeen -start`, TPROXY, REDIRECT, transparent firewall routing or public SOCKS listeners.
- Unselected clients keep their accepted ordinary path. Any change to Default requires explicit scope and accurate reporting.
- Bootstrap, config install, autostart and subscription refresh have distinct rollback boundaries. A later healthcheck failure does not automatically roll back the completed install.
- Install checkpoints are private. Catchable apply failures attempt verified config/init/runtime recovery; exit `3` means rollback is unproven. Uncatchable interruption/power loss requires manual install recovery.
- Subscription refresh has its own single-generation journal; recovery occurs at the next worker run. It is not a general boot-time recovery system.
- Agents must follow [AGENTS.md](AGENTS.md), use RouterKit planners/verifiers and supported native transport, and never treat the router Web UI as an automatic fallback.

See [architecture and limits](docs/architecture/overview.md) and [recovery instructions](docs/restore.md).

## Compatibility evidence

The [platform and firmware audit](docs/hardware/platform-compatibility.md) is dated static research, not a live catalog or a blanket hardware support claim. Historical NC-3812/NetcrazeOS 5.1.5 installation and subscription evidence has its own [scope and limits](docs/architecture/overview.md#compatibility-evidence). Neither a successful offline suite nor documentation maintenance proves newer firmware or the full current checkout on hardware. The [2026-12-01 firmware evidence matrix](docs/hardware/firmware-compatibility.md) records source review for 40 products and marks 9 source candidates; candidates are not accepted hardware. Expansion of exact hardware acceptance remains open. See the [current stage and next controlled router acceptance](docs/reviews/2026-12-04-stage-freeze.md).

## Public repository

Never commit or attach real subscription URLs, VLESS exports, credentials, generated configs, router startup configs, backups, device inventories or raw diagnostic logs. Keep them in protected local storage outside Git. Commit author and committer identities must use GitHub noreply.

Before publishing:

```sh
python3 scripts/check_public_data.py
```

The guard checks reachable history, index and tracked working files. Review untracked candidates before adding them; a clean guard is not permission to upload private artifacts. See [SECURITY.md](SECURITY.md) and [public data hygiene](docs/public-data-hygiene.md).

## Development

```sh
python3 -m unittest discover -s tests -v
python3 scripts/validate_routerkit_platform_compatibility.py
```

CI checks syntax, offline behavior and public data. Compatibility-specific tests retain Python 3.8 coverage; the full suite runs on the primary Python job. Hardware canary tools and historical evidence are indexed in the [documentation](docs/README.md).

MIT license. See [CONTRIBUTING.md](CONTRIBUTING.md).

- [Entware VPN / updates panel](docs/panel.md)
