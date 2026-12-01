# Automatic subscription refresh

[Русский](subscription-refresh.ru.md) · [Updates](update.md) · [Recovery](restore.md)

RouterKit can refresh a recurring HTTPS source every two hours **on the router**. It follows server address/port/Reality changes while the provider preserves the exact unique names of selected nodes. No laptop, RMM connection or running AI is needed for the schedule.

Ordinary setup retains static selected nodes. Refresh is a separate opt-in; updating repository files alone neither enables it nor changes the installed worker copy.

## Enable on an existing installation

Run mutable commands as root in the target Linux/Entware shell on the supported `aarch64`/`arm64` path. Literal `/opt` must be read-write EXT4 on the intended external storage. Workstation execution is forbidden. Native-only RMM/CLI/RCI cannot install or run the Entware worker without a shell-capable target transport.

1. Prepare trusted Entware cron, `/opt/bin/python3`, `/opt/bin/curl` and the working reviewed `S23xray-direct`. The scheduler is Entware Vixie cron with `cron.d` support, `/opt/sbin/cron` and executable `S10cron`. If missing, install it through trusted `/opt`-scoped `opkg` within the operator's accepted scope; refresh does not install packages.
2. From the checkout, configure the source through hidden input:

   ```sh
   python3 scripts/routerkit.py subscription configure --yes
   ```

   Alternatives use an existing owner-only regular file (0600, current owner, no links) or a dedicated environment variable by name:

   ```sh
   python3 scripts/routerkit.py subscription configure --source-file /protected/path/source.secret --yes
   python3 scripts/routerkit.py subscription configure --source-env ROUTERKIT_SUBSCRIPTION_SOURCE --yes
   ```

   Never place the raw value in argv, shell history, chat or public files. The worker consumes/removes the chosen variable from its environment; the protected saved source supplies later scheduled runs.
3. Enable and inspect:

   ```sh
   python3 scripts/routerkit.py subscription enable --yes
   python3 scripts/routerkit.py subscription status
   ```

`enable` first performs one immediate checked refresh. It then copies/verifies the self-contained bundle under `/opt/lib/routerkit/subscription/`, verifies worker execution, installs only its own `/opt/etc/cron.d/routerkit-subscription` entry, and starts/verifies the Entware cron executable. No checkout is needed for later scheduled runs. Repeat `enable --yes` from a deployed reviewed compatible checkout to update that installed bundle; this is a real refresh/schedule mutation, not a passive code sync.

The fixed `0 */2 * * *` schedule uses router time, at minute zero of each even hour. Cron startup and recovery after an actual reboot require separate target acceptance; an enabled file alone does not prove a running scheduler. Runtime Xray autostart is a different mechanism.

## Binding and supported input

Enrollment compares vnext and flat forms canonically; their supported JSON settings remain intact. The protected state field `label` stores the exact JSON identity, not a display label.

Enrollment compares already installed VLESS outbounds with the current source and permits a server-port-only difference. Larger identity drift is not guessed. For an explicit migration, `configure --selection-file PATH` accepts an owner-only RouterKit-generated `04_outbounds.json` selection with the exact installed profile-tag set. Every selected outbound must match exactly one current source node, including port. This file supplies bindings only; it does not import inbounds, routing or native policies.

Later refresh uses the exact original JSON identity (outbound tag or explicit config remarks), independent of source order. Server UUID/address/port/Reality changes can update under that stable name. A missing, renamed or ambiguous selected node fails the whole cycle and preserves current configs. New profiles/nodes are never added automatically.

The protected source lives at `/opt/etc/routerkit/subscription/source.json` (0600, directory 0700). Redirects do not replace the original retained HTTPS URL with a temporary final URL. The common resolver retains TLS/destination/SSRF and size/time/redirect bounds. Current input is [JSON-only VLESS outbounds/config subscriptions](json-profiles.md), both vnext/flat with preserved supported settings. Old URI/text/Base64 is rejected before enrollment/apply. A landing page requires the protected real-subscription acquisition flow. A static JSON export cannot refresh.

## Apply, verification and recovery

- Unchanged server parameters trigger runtime and per-profile HTTPS checks without rewriting configs or restarting Xray.
- Changed parameters are tested in a private staging copy of all JSON fragments. Only `04_outbounds.json` is atomically replaced. Local slots/ports, inbounds, direct overrides, native objects and client assignments stay outside the mutation.
- Restart uses the reviewed launcher. Common verification checks the expected executable/process and owned loopback listeners for the actual one-to-three-profile set; the copied bundle includes the shared high-FD scanner with a fail-closed 4096-entry bound. HTTPS probes use remote DNS and TLS verification through every selected SOCKS endpoint.
- Apply failure attempts restoration/restart of the previous outbound. A local rollback cannot promise reachability of an upstream the provider already retired.
- `/opt/var/lib/routerkit/subscription/pending.json` retains one previous generation until verification succeeds. The next worker run recovers it before another fetch, including after power loss. Unknown outbound drift stops recovery rather than overwriting foreign state. This is not whole-install/boot recovery.
- A kernel lock excludes concurrent worker/configure/enable and config-installer operations; process exit releases it. It is not a common lock for every RouterKit feature. Network/TLS/empty/unsupported-source failure does not replace current configs. A later scheduled run retries; an operator may explicitly run earlier.

## Without a checkout

```sh
/opt/bin/python3 /opt/lib/routerkit/subscription/routerkit-subscription.py run
/opt/bin/python3 /opt/lib/routerkit/subscription/routerkit-subscription.py status
/opt/bin/python3 /opt/lib/routerkit/subscription/routerkit-subscription.py disable --yes
```

`run` can recover/write/restart and uses the network. `status` returns only configuration/schedule state, `scheduler_running`, interval, pending recovery, allowed timestamps and `updated`/`unchanged`/`failed`. It does not return the source, original node names or credentials. `enabled` means the exact cron entry exists; real client acceptance remains separate.

Disable removes only the recognized own cron entry. It preserves current Xray configs, the protected source and other cron jobs. Binary/RouterKit/firmware upgrades, native policy changes, DNS and firewall configuration are outside refresh. The [dated hardware record](hardware/subscription-refresh-acceptance-2026-10-31.md) does not replace a new acceptance run.
