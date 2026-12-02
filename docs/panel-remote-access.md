# Optional native HTTPS / CrazeDNS panel access

[Русский](panel-remote-access.ru.md) · [LAN panel](panel.md) · [Architecture](architecture/panel.md)

The panel now has an explicit **Access from outside** request form, shared with
`routerkit panel action --request-file`. It prepares a protected, deterministic
source plan. It does **not** configure remote access. LAN HTTPS, separate panel
password, sessions, CSRF and exact LAN Host/Origin checks remain available.
No cloud enrollment, component installation, port forwarding, firewall, native
account change, router save or external-origin activation occurs.

## Operator flow

1. Complete accepted LAN setup and client certificate trust first. LAN requires
   neither CrazeDNS nor an Internet domain.
2. Open **VPN → Доступ к панели извне → Подготовить доступ**. Enter the exact
   external HTTPS origin and the native router account name (never its password).
   Explicitly select the cloud service, domain publication and authenticated
   native HTTPS web-application scopes. These choices start unchecked.
3. Confirm **Сохранить запрос**. This persists only owner-only intent. The domain
   and native account are not included in status, job receipts or URLs. They are
   sent only in the authenticated, CSRF-protected HTTPS POST body.
4. **Проверить условия** reads `show running-config` and `more startup-config`
   through the existing trusted native transport, when available. It records a
   private proposed projection and precise blockers, with no executable commands.
   A transport/schema gap is a capability handoff, not permission to use Web UI.
5. **Отменить запрос** removes only this request and its private plan. It does not
   disable remote access configured by another owner. A different request must be
   cancelled explicitly before replacement; old request IDs cannot cancel a new one.

The input is one canonical HTTPS DNS origin without credentials/path/query/fragment
or default-port aliases. Accepted cloud HTTPS ports are 443 (omit it), 5083, 5443,
8083, 8443 and 65083. This does not claim that a router's current listener uses that
port. The leftmost DNS label is a proposed native application name; existing
CrazeDNS base-domain binding must still be proven. Static/custom-domain provisioning
is outside this initial request contract. No URL is fetched and no discovery scan
is performed from the entered domain.

## Shared typed request

A first-install desktop adapter can submit the same stable action after accepted
LAN setup and fresh active-generation dispatch. It must present the three scopes
and collect a separate confirmation. It must not turn a diagnostic success into a
native write. This source change does not modify the desktop adapter.

Generic synthetic shape (supply real input through an owner-only protected file
or panel POST, never argv/logs/public artifacts):

```json
{
  "action": "remote.request",
  "params": {
    "external_origin": "https://panel.router.example",
    "native_user": "operator",
    "consent": {"cloud": true, "domain": true, "native_https": true},
    "confirm": true
  }
}
```

The safe result contains an opaque `request_id`. `remote.plan` accepts only that
ID; `remote.forget` accepts that ID and `confirm: true`. `remote.apply`, arbitrary
commands, paths, acceptance receipts, trust keys and authentication headers are
not accepted actions/parameters. The normal target, active-generation, shared
writer-lock, source-recovery and durable job guards apply equally to CLI and HTTP.

Intent lives at the generic private target path
`/opt/var/lib/routerkit/panel/remote-request.json`; the private proposed plan is
`/opt/var/lib/routerkit/panel/remote-plan.json`. Do not publish these files. Intent
binds the exact active record, LAN origin and public TLS certificate fingerprint.
Identical intent reuses its ID. Different intent or binding is a conflict; a plan
for a changed generation/certificate is stale. Package tuple rollback does not
restore this optional intent, auth or access state. A complete older panel-v1 package remains compatible for apply/rollback. The
verified source of the panel/Home owners is parsed without executing it: a new
generation importing the remote helper must include that helper. A partial base
panel or missing new dependency receives `PANEL_PACKAGE_HANDOFF` before cutover;
the frozen supervisor ABI remains unchanged.

## Deterministic source plan and verification limits

The source-only parser projects documented native HTTP proxy command groups,
selected account `http-proxy` permission, and a digest of all other native state.
A missing application proposes `create`; exact HTTPS/auth/public/preserve-host/
preserve-origin settings propose `reuse`; any other same-name settings produce
`conflict`. Unknown properties prevent exact reuse. A missing account permission
is a blocker, never an implicit grant: the native `http-proxy` tag is not an
application-scoped permission. Running/startup drift blocks the proposed operation.
Raw native configuration and account credentials are never copied into public
receipts. All other applications/settings remain guarded by the projection.

The private packet includes typed desired properties, expected projection,
checkpoint/readback/save/rollback requirements and precise blockers.
`commands` and `rollback_commands` are empty; `configured`,
`native_mutation_authorized`, `save_authorized` and `origin_enrollment_active` are
always false. The offline projection verifier checks pre/running/saved/rollback
shapes and unrelated-state preservation; even `PROJECTION_MATCH` authorizes no
save or native operation. This is testable source preparation, not a native
transaction executor or a hardware acceptance receipt.

These blockers require a separately reviewed exact operation contract and an
isolated canary before an executor/enrollment path can be implemented:

- Exact model/channel/display/build and RouterKit revision; router mode and
  installed Cloud services agent/CrazeDNS; current cloud eligibility and the
  selected domain/certificate/HTTPS listener.
- Native proxy reachability to the router-local Entware TLS listener and actual
  CA **and hostname** verification. Trusted success plus wrong CA, wrong name and
  untrusted/self-signed refusal must be proven. `upstream https` alone is not trust.
  A workstation's successful TLS probe is not proof of the native proxy's checks.
- Preserved exact external Host/Origin and paired panel-origin enrollment. Forced
  Origin rewriting is not a substitute: it could erase browser CSRF evidence.
  This version never activates external origins, even after an exact source reuse.
- Native authorization before upstream access; separate panel login POST, secure
  host-only cookies, CSRF, logout/session expiry and unauthenticated failures.
  Forwarded identity/host/proto headers grant no identity or origin authority.
- Fresh checkpoint and prestate, minimum native delta, exact running read-back,
  save only after proof, saved read-back, functional external HTTPS and independent
  LAN recovery. Catchable failure needs verified reverse delta; unknown outcome
  prohibits replay. Current source performs none of these native writes.

No hardware/remote login acceptance was available for this source change. Use the
[exact dated firmware matrix](hardware/firmware-compatibility.md) and
[bounded remote probe](hardware/firmware-canary.md#remote-capability-probe); source
and synthetic PASS do not fill hardware cells or provision production trust.

## Primary source review (2026-12-03)

The model-specific [NC-3812 CLI 5.1 reference](https://files.support.netcraze.ru/Download/CLI/5.1/RU/cli_manual_nc-3812.pdf),
pages 394–404 and 664–665, documents native `auth` (default **off**), `domain ndns`,
`upstream https`, `preserve-host`, `preserve-origin`, `force-host`, `force-origin`
and read-only `show ip http proxy`. Entering `ip http proxy NAME` may create an
object and is not discovery. `security-level public` permits public/private/
protected interfaces; its default is private. It does not by itself enforce TLS
or establish native authentication. The published upstream syntax supplies no
verified CA-enrollment/hostname-verification contract.

The vendor [web-application guide](https://support.netcraze.ru/giga/nc-1013/ru/15884-remote-access-to-home-network-resources-with-dns.html)
requires router mode and distinguishes external web-application proxying from
VPN Proxy client. The [CrazeDNS guide](https://support.netcraze.ru/giga/nc-1013/ru/15882-dns-service.html)
documents the cloud component, external HTTPS ports and router-held public TLS
identity. Those facts concern browser-to-router TLS, not native-to-Entware trust.
The [native authorization guide](https://support.netcraze.ru/giga/nc-1013/ru/19558-password-protected-remote-access-to-a-device-with-open-web-ui-via-dns.html)
explicitly permits double authentication for an application with its own login;
it does not describe a delegated identity header or panel session exchange.

The [2026-11-19 cloud restriction](https://blog.netcraze.ru/ndms-and-crazedns-update-2026/)
names restoration versions Main 5.1.9, LTS 4.3.10 and Preview 5.2 Beta 4. It is not
an exact-build acceptance allowlist, a promise for every Dev build or permission
to enable direct-mode exposure. No invented CA command, native-auth delegation,
HTTP upstream, TLS bypass or browser configuration fallback is supplied here.
