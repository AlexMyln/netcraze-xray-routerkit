# Entware VPN and updates panel

[Русский](panel.ru.md) · [Architecture](architecture/panel.md) · [Updates](update.md)

The lightweight Russian-first panel is implemented in source with Python's
standard library and local HTML/CSS/JavaScript. It has two sections: **VPN** and
**Updates**. There is no Node/framework runtime, CDN, raw JSON editor, command
console, RCI passthrough or path editor on the router. This is source/synthetic
readiness, not a production channel, firmware matrix or new hardware acceptance.

The header includes a light/dark theme switch, also available before login. The
dark palette uses soft slate surfaces rather than black. The light theme is the
default; the browser remembers your choice locally across reloads and login.

## First installation and home access

First complete the accepted RouterKit runtime installation and [package
adoption](update.md). The active verified generation must contain the panel.
An already adopted older generation is upgraded through the signed package
backend; a checkout refresh cannot activate new code. The frozen control ABI 1
is byte-identical. No production trust/channel/package is supplied here.

On the accepted target (root, arm64, literal USB EXT4 `/opt`), run:

```sh
routerkit panel setup --bind 192.168.1.1 --access home --yes
```

Use the router's actual home IPv4 address, not a WAN or wildcard address. The
port defaults to 8443. Setup asks twice for a **new separate panel password**
(12–256 characters), using hidden input. There is no default password and no
router-admin password storage. It creates a private TLS identity through trusted
Entware OpenSSL and installs its own guarded S80 supervisor. It does not enable
Xray autostart or a subscription schedule and does not alter router components,
DNS, Wi-Fi, policies, firewall, cloud access or port forwarding.

Setup returns one non-secret HTTPS LAN address and the certificate's SHA-256.
Home access does not require CrazeDNS/KeenDNS or Internet DNS. Before entering
the panel password, obtain the public certificate through the existing trusted
management path, compare the SHA-256 out of band, and install its trust on each
client. The certificate is at the generic target location
`/opt/etc/routerkit/panel/server.crt`; its private key stays on the router. Do not
bypass browser certificate warnings. Client trust is a real first-install
handoff, not an unprotected HTTP fallback. Certificate renewal/trust replacement
currently requires a protected operator maintenance step; this first version
has no automatic PKI or account recovery UI.

Use `routerkit panel status` for the configured address/access handoff.
`routerkit panel disable` stops only the panel and disables its S80 boot bit;
VPN and native device assignments remain in place. The recognized S80 entry
supports start/stop/restart/status. Restarting it does not cancel a detached job.

## Everyday VPN operations

- Check Xray identity/loopback ownership and direct/all-profile HTTPS; start,
  stop or restart VPN. Stopping warns about all assigned clients and preserves
  their native assignments. It does not change Xray's accepted autostart bit.
- Import a bounded JSON file, or submit a protected HTTPS subscription in a POST
  body. The existing resolver/TLS/destination/JSON gates apply. HTML shortlinks
  still require the protected source-acquisition handoff; a browser is not a
  router-configuration fallback.
- After inspection, explicitly choose a distinct node for **every installed
  slot**. The UI displays code-owned node/slot labels, not raw provider tags,
  UUIDs, Reality keys or source URLs. Both legacy `vnext` and flat JSON settings
  are accepted. Existing slot names, ports, extra fragments and local endpoint
  manifest remain unchanged. This UI does not add/remove slots implicitly.
  Confirmation carries the exact inspection's opaque receipt. Another inspection
  in any tab/session/CLI makes an older selection stale; read the source again.
- Applying selection updates only the existing outbounds through the common
  staged subscription backend. Existing recurring sources require HTTPS input;
  exact identity bindings are preserved/rebound only by explicit selection.
  Source enrollment does not enable cron. Refresh/enable/disable are separate
  actions; enable performs its existing immediate verification and compatible
  worker refresh. A static JSON export cannot refresh itself.
- Add/remove domain suffix or repository service-pack direct exceptions through
  the common routing planner and staged apply. Existing extra config remains
  part of validation.

## Registered devices

The local adapter uses trusted Entware `ndmc`, bounded `show running-config`,
registered `known host` records and the existing semantic Proxy/Policy
planner/external transaction verifier. The authenticated inventory is private;
only explicit registered-device references and selected slots are accepted.
Missing ndmc, unknown registration forms, conflicting semantics or an unavailable
saved checkpoint produce an error/handoff, never simulated production success.

For one selected device the backend reads state, resolves exact reuse/minimal
delta, retrieves `more startup-config`, checks fresh pre-state, writes only the
planner commands, verifies the complete parser-visible state, saves, verifies
startup state and checks the functional loopback HTTPS service. Other parsed
assignments and the Default guard must be unchanged. A successful transport
return is insufficient. Native syntax/model/build acceptance remains bounded by
the existing contract; this panel adds no general firmware support claim.

Before a first assignment, the ordinary path is retained: either the current
non-Proxy policy and its interfaces, or the current Default guard. “Ordinary
path” restores exactly that choice; it does not promise that an independently
configured Default is purely direct. Unknown/Proxy prior paths require explicit
operator selection rather than guessing. Return refuses later operator
assignment or ordinary-path drift. The panel never targets an entire segment.

Catchable native failures use the exact reverse delta, read it back and save
only a verified rollback. An interrupted or unproven native transaction keeps a
private checkpoint and blocks further native writes with
`NATIVE_RECOVERY_HANDOFF`. An operator must compare the saved/running state and
resolve the recorded delta. Never restore a whole config from another model.

## Updates and recovery

With an explicitly provisioned trusted channel the everyday flow is **Update
available → Update → Done**. The panel calls the existing shared
`update check/apply/rollback` implementation. Signature, archive/hash/version,
root/USB/prerequisite guards, shared flock and full tuple recovery remain intact.
Without authority it displays **Канал обновлений не настроен** and disables
Update. It never provisions a key, trusts an upstream latest release or claims
an update occurred.

A job is durable and detached from the web request. Reloading, logout, session
expiry or the panel replacing itself cannot cancel/repeat apply. After commit
the stable supervisor starts the newly accepted generation through frozen
recovery dispatch; sessions and safe job receipts survive. A lost completion
receipt is explicitly “review required”, never automatically replayed.

The Restore button is available only for the **one retained package tuple**:
code/Xray/config/source/overrides/accepted schedules at that update boundary.
Later settings inside that boundary may be replaced. Native assignments and
panel auth/access state are outside it. Config/source/routing operations retain
their narrower own recovery contracts; Restore is not a universal last-click
undo. A pre-panel rollback package produces `PANEL_PACKAGE_HANDOFF` before
mutation; use a reviewed CLI maintenance handoff if intentionally retiring the
panel. Unknown recovery/drift is preserved and fails closed.

Import requires a verified running local runtime: start VPN first if stopped.
Pre-journal refusal changes no config/source and never starts VPN. If the import
worker dies, the live panel marks it interrupted without replaying apply and
offers **Восстановить импорт** (Restore import). Explicit confirmation restores
the previous profiles/source, restarts and verifies VPN, then enables ordinary
actions. No SSH/manual journal removal is needed. GET performs no restoration;
normal panel restart also recovers this journal before serving.

## Optional access from outside

`--access remote-handoff` records the explicit preference and returns the typed
`native_authenticated_https_web_application` handoff. The home panel still
works. **Remote access is not configured.** There are no WAN/cloud writes.

See the [2026-12-01 firmware matrix](hardware/firmware-compatibility.md) and
[bounded remote capability test](hardware/firmware-canary.md#remote-capability-probe),
including the cloud firmware restriction effective 2026-11-19. LAN setup stays
independent of this optional remote path.

Official Netcraze documentation confirms [CrazeDNS HTTPS web application
proxying](https://support.netcraze.ru/giga/nc-1013/ru/15884-remote-access-to-home-network-resources-with-dns.html),
router-mode requirements and the optional native authorization layer. The
[component catalog](https://support.netcraze.ru/air/nc-1613/ru/16327-os-component-description.html)
names “Cloud services agent and CrazeDNS” separately from “Proxy client” (the
latter is for VPN client routing, not web access). The [official CLI
reference](https://docs.help.keenetic.com/cli/4.0/en/cli_manual_kn-1011.pdf)
documents `ip http proxy` domain/auth/security-level/preserve-host/upstream
HTTP/HTTPS, `known host`, and `more`. These published capabilities are not proof
of the exact Entware TLS upstream/auth/Host/Origin behavior on every Netcraze
model/build.

The remaining handoff requires router mode/component evidence, explicit cloud
and domain consent, verified TLS upstream trust to Entware, exact external
Host/Origin enrollment, and native read-back/save verification. This version
rejects unconfigured external hosts/origins and ignores forwarded identity
headers. It cannot safely auto-enable that remote path from the evidence above;
there is no invented native-auth delegation or Web UI fallback. Firmware matrix
and production publication remain separate stages.

An installed accepted endpoint manifest is required for exact slots. If it is not yet retained on the target, pass setup `--endpoint-manifest-file` with the previously accepted protected generated manifest. It is checked against active listener ports and retained as the common protected manifest. Inbound JSON array order is never the slot authority.

For a pre-existing VPN assignment without a saved ordinary path, the dialog explicitly offers the main policy as the return path; only that confirmation authorizes it. An exact NOOP never guesses a prior path. Parser-visible saved/running policy drift before write produces `STARTUP_STATE_DRIFT` without persisting unrelated unsaved changes.

The [desktop first-install preview](desktop-installer.md) keeps its cold-start wizard on the PC. It does not bypass this panel's working-runtime/adoption gate. Native seed delivery and first certificate trust remain explicit acceptance gaps.


The [optional remote request and read-only plan](panel-remote-access.md) now use the common
authenticated action allowlist and protected intent. The UI explicitly selects
cloud/domain/native HTTPS scopes; all native writes/save and external-origin
activation remain blocked pending exact firmware, upstream CA/name and native
auth/browser acceptance. A source projection match is never save authority.
