# Troubleshooting

[Русский](troubleshooting.ru.md) · [Recovery](restore.md) · [Architecture](architecture/overview.md)

Run target checks only in the router's Entware shell through the accepted management path. Keep configs, journals, raw preflight/firewall/process output and Xray logs private. Share a sanitized stage/result, not a terminal dump. Do not rerun a passed stage without relevant drift.

## Start with safe status

```sh
python3 scripts/routerkit.py healthcheck
python3 scripts/routerkit.py autostart --verify
python3 scripts/routerkit.py subscription status
```

Healthcheck is read-only and probes the network. It returns nonzero for invalid configured profiles, failed process/listener ownership or required direct/profile HTTPS failure. Firewall summaries are informational. It checks only configured profiles; `PORTS` cannot hide one. An optional second/third profile that was never configured is not a missing-listener error.

Autostart verify also requires the reviewed enabled init state. A manually running, healthy service with autostart intentionally disabled can therefore pass healthcheck and fail autostart verify; report those states separately.

## Install or healthcheck failed

Identify the exact stage. Rejected staging leaves active configs unchanged. Publication/start failure attempts rollback, but exit `3` / `UNPROVEN` needs manual recovery proof. A healthcheck failure after a completed install does not automatically revert it. Preserve the private checkpoint and do not enable autostart until health passes.

For private config diagnostics only:

```sh
set -eu
umask 077
DIAGNOSTIC_DIR="$(mktemp -d /opt/backups/routerkit-diagnostic.XXXXXX)"
/opt/sbin/xray run -test -confdir /opt/etc/xray/configs > "$DIAGNOSTIC_DIR/xray-test.log" 2>&1
```

This test can write sensitive helper output locally; it does not repair/start Xray. Inspect the file privately. Never paste it or `/opt/var/log/xray-direct.log` into a public report. See [layer-specific recovery](restore.md).

## Runtime or listener ownership failed

Check the PID receipt, expected executable and exact `run -confdir` invocation, stable epoch and kernel listener ownership through the approved bounded diagnostic path. A PID alone or a successful init return code is insufficient. The common scanner is already shared by core/autostart/worker and accepts up to 4096 descriptors; above that bound or with unreadable evidence it fails closed. Do not reintroduce the historical CLI shim or a permissive ownership test.

If RouterKit's listener is exposed outside `127.0.0.1`, stop the verified RouterKit process through its reviewed launcher and restore a validated loopback-only candidate. Do not kill a foreign listener blindly, expose SOCKS to LAN/WAN or add transparent firewall routing as a fix.

## HTTPS failed

- Direct HTTPS failure: inspect ordinary WAN/default route/DNS/TLS and reachability of the configured probe destination through the accepted transport.
- One SOCKS profile failed: inspect that profile's retained source, supported node parameters and upstream availability privately. A source rename/removal requires explicit binding repair.
- All SOCKS profiles failed with runtime ownership PASS: inspect source/egress/DNS reachability; do not infer service health from listener presence.

Never disable TLS verification or bypass the destination policy. A restored old outbound may still refer to an upstream the provider removed.

## Subscription did not update

Inspect `configured`, `enabled`, `scheduler_running`, `pending_recovery`, timestamps and result. A cron file alone is not a running scheduler. The fixed job uses router time; check the router clock before expecting a tick. Static JSON exports cannot refresh. This revision accepts JSON-only with an explicit [import boundary and migration](json-profiles.md); old URI/text/Base64 bodies are rejected before apply.

The installed bundle is independent of a Git checkout. Deploy a reviewed compatible checkout and explicitly repeat `subscription enable --yes` when updating its copy; that command performs an immediate real refresh. Do not delete a journal/source or rebind by node order. See [subscription](subscription-refresh.md).

## Router SOCKS works, client still uses the wrong route

Check the selected registered client's accepted native policy, its sole corresponding Proxy path, and whether private/random MAC changed its identity. Check policy-reachable DNS: a resolver bound only to direct PPPoE may be unavailable to a Proxy-only policy. Use the deterministic native planner/read-back flow; do not change DNS or Default speculatively.

Verify actual domain DNS and HTTPS from that client and policy sessions/counters when available. IP difference is only supporting evidence. Intentional direct-routing overrides may keep selected destinations direct.

## After reboot

Confirm management, ordinary network, intended external USB, literal `/opt`, Entware, Xray and configured listeners. For enabled autostart expect reviewed `S23xray-direct` executable and `S24xray` non-executable; a missing S24 is acceptable. Do not repair a failed mount by writing runtime files into an internal-storage `/opt` directory.

After prerequisites are restored, an explicit reviewed manual start may be used for diagnosis, followed by healthcheck and autostart verification. It does not by itself prove the next reboot. Inspect cron startup separately if refresh is enabled. Do not require the operator to return to LAN when RMM still supplies the needed transport.

## Unexpected firewall markers

RouterKit does not create TPROXY/REDIRECT/xkeen rules. Privately inspect existing rules and their owner, preserve ordinary connectivity and remove only an explicitly understood conflict. Do not call `xkeen -start` or erase the whole firewall. A diagnostic marker is not permission to broaden the installation scope.
