# Panel, common actions and lifecycle

[Русский](panel.ru.md) · [Operations](../panel.md)

```text
HTTPS client + separate panel password
  -> bounded HTTP allowlist + session/Host/Origin/CSRF checks
  -> private durable request + idempotency receipt
  -> detached /opt/bin/routerkit panel job <opaque id>
  -> frozen control-v1 recovery + verified active generation dispatch
  -> common Home action + shared writer lock
  -> existing runtime/subscription/routing/native/update owners
  -> safe durable completion receipt

S80 -> installed-once panel-v1 supervisor (stdlib only)
    -> frozen control recovery -> verified generation
    -> guarded CLI panel serve (no long-held writer lock)
    -> generation changed -> stop HTTP child -> new guarded CLI process
```

## HTTP trust boundary

Production setup/serve require the accepted literal `/opt` USB EXT4/root/arm64
runtime. Setup binds one explicit RFC1918/loopback IPv4 address and TLS port,
never wildcard/WAN. Client trust of its separately generated certificate is an
out-of-band prerequisite. Native router authentication is not impersonated.

The server uses Python stdlib HTTP/TLS, PBKDF2-HMAC-SHA256 (600,000 iterations,
32-byte random salt), constant-time password comparison, 256-bit random session
and CSRF tokens. Only hashed session identifiers persist; sessions expire after
one hour and survive a daemon replacement. Logout invalidates the session.
Cookies are `__Host-`, Secure, HttpOnly, SameSite=Strict, Path=/, without Domain.
The password, TLS key and session state are owner-only; reset/renewal is an
operator step, not a second unauthenticated provisioning endpoint.

Host must equal the configured authority, including port. A supplied Origin
must equal the configured HTTPS origin; POST always requires Origin, exact
JSON content type, Content-Length and (after login) the session's CSRF token.
Cross-site Fetch Metadata is rejected. Forwarded auth/host headers grant no
identity. There is no CORS permission. GET is read-only; methods and static
asset paths are fixed. Query strings, percent-encoded paths, traversal, body
length ambiguity, Transfer-Encoding, unknown keys/actions and arbitrary device
identities are rejected. Browser rendering uses textContent/DOM, not provider
HTML. CSP allows only local scripts/styles/connect, denies frames/base/default,
and responses use no-store, nosniff, no-referrer and HSTS.

Limits: 8 active connections, backlog 8, 8-second idle socket timeout,
15-second absolute connection lifetime (including TLS/headers/body), 16 KiB total
headers/8 KiB line, 2 MiB JSON body, 240 requests/minute globally, 5 login
attempts/minute per peer and 30 globally, bounded 256 peer rate records, 16
sessions and 32 retained jobs. Helpers retain their existing bounded timeouts.
A disconnected HTTP request never owns a mutation's process group. Raw request,
source/config, helper stdout/stderr, exception text and inventories are not
logged. Safe errors contain fixed uppercase codes only.

## Jobs, locks and recovery

`routerkit panel action --request-file <owner-only JSON>` and the HTTP adapter
call `Home.execute` with the same exact action/parameter allowlist. The CLI is
also subject to target/recovery/active-generation guards. Actions include
runtime/health, source inspect/selection, subscription schedule, direct routing,
selected-device assign/normal, update check/apply/rollback. There is no HTTP
implementation of Xray, source, native or updater semantics.

Job submission durably stores a private request plus a safe receipt bound to
its hash and a 128-bit request id. Reusing that id returns the same job; changing
its request is a conflict. Only one queued/running panel job is admitted. Launch
occurs **after** releasing the writer flock so frozen child dispatch cannot
race its parent's lock. Workers use a new process session, claim once under the
common lock and run in their main thread. Same-process library writers nest;
no bypass flag or inherited-lock exception exists.

Updated job readers and writers also share a short receipt I/O flock on the
existing jobs directory, with directory identity/owner/mode checks. Claim,
reconciliation, publication and retention acquire the common mutation lock
before this receipt lock when both are needed. Neither execution nor worker
launch holds the receipt lock. A live job remains pollable while the common
mutator is BUSY, and reading a receipt creates no lock file or recovery action.
Frozen protected reads retain their strict drift checks.

An already running historical worker without the receipt-lock protocol remains
under its old contract and does not participate in this coordination. Query and
verify its actual completion; never replay an unknown outcome or suppress a
protected-read failure. New-source tests and CI do not establish acceptance of
that historical old-to-new transition or of router hardware.

The web daemon never holds the shared lock while serving. Under a short startup
lock it captures file metadata, runs the full owning integrity/storage guard,
and confirms unchanged metadata. Requests enforce throttle/Host/Origin/path
checks first, then use bounded read-only metadata/journal checks, without reading
the Xray binary or hashing the tree on every asset/login/poll. File ctime and
active-tree directory metadata detect drift; parent directories outside that
tree pin only identity/mode/owner (sibling staging is legitimate). Backend actions
repeat the full active/storage guard under their action's common lock and refuse
a pending package journal. Consistent state reads
use a short bounded lock; BUSY is honest. A stale daemon rejects requests after
active-generation change until the supervisor replaces it. The supervisor
imports only the installed frozen control file before recovery, then starts a
fresh guarded process; it never caches active-generation Python imports.
Its PID/epoch/executable argv and separate lock exclude duplicate supervisors.
Its bootstrap bytes are installed once and are outside package tuple ABI 1.

Safe receipts and sessions are outside release directories. Unknown worker
completion after death/power loss is recorded as review required and never
replayed. The one package transaction's existing before/after recovery runs
before future target imports. Apply and rollback verify installed-panel package
completeness plus exact stable-bootstrap bytes; old #62 adoption without a
panel remains valid, while retiring an installed panel needs a named handoff.
Panel auth, sessions, jobs, native ordinary-path receipts, S80 mode and TLS
identity persist outside the frozen package tuple. Package updates do not
silently reset those states or replace control-v1.

Source inspection returns a random opaque 128-bit `candidate_id`, bound to the
exact protected payload and active-config snapshot. Apply requires that receipt
and explicit slots/choices. A later inspection invalidates the earlier receipt,
including from another tab/session/CLI; mismatches write nothing. No credential
hash or source identity is exposed. The existing local-runtime verifier must
pass before the coupled journal; a stopped VPN is never started by failed import.

Explicit source rebinding additionally journals the previous/new outbound and
source bytes before publication. Catchable failure/next panel startup restores
the previous exact pair and verifies local runtime. An independent current
writer/copied worker or updater refuses the pending source state. The private
same-thread recovery context is internal, not an environment/CLI skip switch.
The compatible copied worker comes from accepted adoption/package publication;
a checkout refresh does not upgrade an older installed worker. This source
journal is not a replacement for package tuple recovery or native checkpoint.
Autostart enable/disable also enforce this exclusion under the common lock.
If a source worker dies while the daemon stays alive, bounded job polling or
submission marks its unknown completion terminal without replay. State reads
remain blocked. The UI offers explicit confirmed `source.recover` to restore
and verify the previous pair through the existing owner, then return to usable
state; GET never restores config or restarts VPN. Normal daemon startup also
recovers this journal before serving.

Native transactions compose the existing planner/external verifier and only
resolve ordinary-path restoration in the common native action module. The
saved checkpoint, full parser-visible readback, exact other-client preservation
and save gates apply to both directions. An interrupted native transaction is
a specific recovery handoff; there is no automatic replay or broad startup
restore. Functional HTTPS verifies the router's selected local profile, not a
real LAN client; client/reboot/power-loss acceptance still requires hardware.

## Evidence and limits

The test-only preview is outside the package allowlist and supplies synthetic
adapters. Browser asset/interaction QA uses loopback HTTP to avoid changing
browser/OS certificate trust. Production has no HTTP fallback or preview switch;
separate real TLS HTTP tests verify its auth and request boundary. Tests cover
fresh-process dispatch after commit, precommit/committed recovery and rollback,
the real supervisor/HTTPS child handoff with a still-running detached tuple
update job and persistent session/receipt, SIGKILL source recovery on a live daemon,
private jobs after request lifetime, competing writers, safe error paths,
source selection and selected native read-back/save/rollback. These are
source/synthetic proofs, not router installation or a firmware matrix.

Remote native HTTPS access remains the typed capability handoff described in
[operations](../panel.md). The current exact LAN Host/Origin is not automatically
extended to an arbitrary cloud domain. No authority/channel/key is published.


The [optional remote request and read-only plan](../panel-remote-access.md) now use the common
authenticated action allowlist and protected intent. The UI explicitly selects
cloud/domain/native HTTPS scopes; all native writes/save and external-origin
activation remain blocked pending exact firmware, upstream CA/name and native
auth/browser acceptance. A source projection match is never save authority.
