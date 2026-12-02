# Install from zero

[Русский](install-from-zero.ru.md) · [Documentation](README.md)

This is the operator sequence for a full installation, including selected-client routing. Use [live-install](live-install-runbook.md) for the bounded coordinator and [AGENTS.md](../AGENTS.md) for agent execution. RouterKit is not a ready-to-flash router/USB image.

## 1. Establish the scope and recovery path

Confirm the target model/build, intended selected clients/profiles, management transport and authorization for any component install, storage preparation or reboot. Check ordinary WAN/default route/DNS, LAN/Wi-Fi and management once. Preserve a relevant saved/startup-config checkpoint when the transport exposes it; a running snapshot is not the saved boot state.

Static [platform research](hardware/platform-compatibility.md) is dated. Historical NC-3812/5.1.5 evidence does not establish every model or newer firmware. Do not upgrade unrelated firmware while installing RouterKit.

## 2. Prepare external storage and Entware

Identify the external USB target unambiguously before destructive work. Use the vendor's documented procedure for that model to prepare EXT4 and activate official Entware/OPKG. Avoid generic formatting commands that could target internal storage.

The required end state is supported Linux `aarch64`/`arm64`, the intended external EXT4 volume mounted read-write at **literal `/opt`**, a trusted `/opt/bin/opkg` or `/opt/sbin/opkg`, target-side Python and stable private management. Python must already be runnable to enter RouterKit's Python bootstrap; bootstrap's package handling is not an Entware/Python activation procedure.

Check the native **Proxy client** component early if per-device VPN is the goal. Use typed vendor component tools where available. When a required component needs a reboot and it is authorized, arrange one controlled reboot after the runtime/autostart stages so the same reboot proves the recovery chain. Do not declare the installation complete while the required component is absent.

## 3. Prepare a trusted checkout

Use a reviewed release/commit from [the public repository](https://github.com/AlexMyln/netcraze-xray-routerkit). Record its commit locally. Transfer only the public code through the accepted management path; profile sources and generated artifacts travel separately through protected input/transfer.

A workstation may generate and plan. Actual bootstrap/install/autostart/subscription writes must execute on the target. Native-only RMM does not supply an Entware shell; use the exact target runtime handoff in the live runbook rather than running `/opt` commands on the workstation.

## 4. Generate, validate, install and enable autostart

On the target's Entware shell, from the checkout, use hidden source input:

```sh
python3 scripts/routerkit.py setup --apply --bootstrap-apply --enable-autostart
```

Omit `--bootstrap-apply` if binary preparation is unnecessary. The pin comes from the repository manifest, not an unreviewed upstream “latest” download. Architecture, trusted `opkg`, HTTPS/TLS/destination, archive SHA-256, exact semantic release, safe extraction and binary rollback gates stay intact. Official version banners/build metadata are accepted only under the exact semantic release check.

Alternatively use a protected source file or dedicated `ROUTERKIT_*` variable by **name**. Never put a subscription/VLESS value in argv, chat, Git or a report. Current input is [JSON-only VLESS outbounds/config subscriptions](json-profiles.md) with vnext/flat and supported TCP/raw/XHTTP settings; old URI/text/Base64 payloads are rejected. A provider's HTML landing page requires the protected subscription action, then the real source returns to RouterKit's resolver.

The [guided flow](guided-installer.md) privately generates, runs a strict plan and confirms apply. It then bootstraps when requested, runs preflight/backup, validates a full candidate with direct overrides, installs, starts/restarts Xray, checks owned loopback listeners, runs healthcheck and finally enables autostart. No separate manual first start is needed. Preserve printed private backup/checkpoint paths; never upload their contents.

Expected local endpoints are `127.0.0.1:1082` and optional `1083`/`1084`. Healthcheck requires exactly the configured set and rejects wrong ownership/exposure or required HTTPS failures. Review [recovery](restore.md) on any failure; exit `3` means rollback could not be proven.

## 5. Enable recurring subscription refresh when applicable

For a recurring HTTPS source, provision trusted Entware cron within the accepted scope, then:

```sh
python3 scripts/routerkit.py subscription configure --yes
python3 scripts/routerkit.py subscription enable --yes
python3 scripts/routerkit.py subscription status
```

This is separate from setup and Xray autostart. Configure preserves exact source-name bindings; enable checks a real immediate refresh before installing the copied worker and two-hour schedule. Static JSON exports cannot refresh. See [subscription instructions](subscription-refresh.md).

## 6. Prove the authorized reboot

Before reboot, record only the minimal recovery state and saved configuration. Reboot using the typed management operation when available. After recovery prove management, normal WAN/default route/DNS, LAN/Wi-Fi, the intended external EXT4 mount at `/opt`, Entware, Xray, the configured loopback listeners and autostart. If subscription is enabled, also check cron startup/running state and its job.

```sh
python3 scripts/routerkit.py healthcheck
python3 scripts/routerkit.py autostart --verify
python3 scripts/routerkit.py subscription status
```

These read-only checks do not trigger a reboot or substitute for observing one. A forbidden reboot remains a recorded acceptance limit.

## 7. Connect only selected clients through native objects

Use the generated protected endpoint manifest and a fresh relevant native snapshot. RouterKit's planner resolves exact equivalents/conflicts and the smallest missing delta:

```text
one loopback SOCKS endpoint
  -> one native Proxy interface
  -> one native Internet-access policy using only that Proxy
  -> operator-selected registered client
```

Prefer exact typed vendor tools; otherwise deliver the RouterKit-resolved commands through supported native CLI/RCI. Read back each intended state, verify with RouterKit, and save only a verified running configuration. Verify saved state when available. Official MCP/RMM external native transport is supported even without arbitrary Entware shell.

Do not improvise iptables marks, TPROXY, REDIRECT, hand-edited router configuration or browser fallback. The [native guide](netcraze-ui.md) also covers the human-selected UI path. Never assign a whole segment or all clients without explicit scope. Keep unselected clients on the accepted ordinary path; any authorized Default fallback change must be reported accurately.

## 8. Final acceptance and handover

Prove the selected client's actual assignment, policy-reachable DNS and real domain HTTPS. Router-side SOCKS or an IP-only probe does not satisfy client acceptance. Confirm ordinary networking/management remains healthy. Missing client probe capability is a named pending handoff, not PASS.

Use [end-user switching instructions](friend-instruction.md) with the actual accepted policy names. Preserve private startup-config, runtime checkpoints and subscription state outside Git. Install only the operator's public SSH key, prove a separate key login, then disable password authentication only if authorized and proven safe; otherwise leave the working access and record follow-up.

Report installed code/artifact, runtime and reboot evidence, selected policies/clients, ordinary/Default behavior and genuine unresolved limits. Distinguish a service failure from a tooling defect; do not reinstall a working service solely because of an auxiliary false-negative.

The [Windows/Linux graphical preview (6.1)](desktop-installer.md) implements the source/synthetic wizard and native portable builds. Real-router USB/component/upload/Entware writes remain gated; this preview does not replace the accepted target preparation below.
