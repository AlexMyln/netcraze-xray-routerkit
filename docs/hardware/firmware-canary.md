# Bounded firmware acceptance packet

[Русский](firmware-canary.ru.md) · [Matrix](firmware-compatibility.md) · [Live runbook](../live-install-runbook.md)

[Source-only fault lab and future scenarios](canary-fault-harness.md).

This is a prepared procedure, not a hardware result. No isolated canary was
available on 2026-12-01. Use one nonproduction router, dedicated USB and explicitly
selected expendable client. Agree management/recovery access and a bounded window
before writes. Do not flash/downgrade production firmware for matrix coverage.
The packet itself grants no router/USB/component/cloud/client/reboot authority.

## Generate the exact packet offline

Run in the reviewed checkout on a workstation:

```sh
python3 scripts/routerkit_firmware_compatibility.py validate
python3 scripts/routerkit_firmware_compatibility.py packet \
  --model NC-3812 --channel main --display-version 5.1.10 \
  --exact-build 5.01.C.10.0-0 \
  --routerkit-revision 137b4a80acfab48b7ce9687633980ef14f15f96f
```

This example is an official archive candidate, not a selected current device.
Substitute the independently observed exact tuple. `query` takes the same identity
and one `--operation`; it returns exit 4 for missing current hardware evidence.
Unknown model/version/build/channel/revision never matches a prefix. The emitted
packet contains every operation's prerequisites, acceptance, current implementation
gate and existing owning CLI references. It executes nothing and writes no receipt.
CLI help and source own arguments; command lists are stage references, not an
unattended script to execute from top to bottom.

The packet's `evidence` identifies the dated source revision and Xray pin;
`matches_reviewed_revision=false` keeps a newer runtime unreviewed. Never substitute
the snapshot's old SHA for the installed runtime or downgrade a device to satisfy
the ledger. Review the new runtime evidence separately before promoting a hardware
result. CLI use requires the pinned repository objects in a full Git checkout;
missing or changed evidence is an error, not a current-file fallback.

To reproduce public-source extraction, capture an exact official page without
credentials into a private file, then use:

```sh
python3 scripts/routerkit_firmware_compatibility.py import-notes \
  --html-file "$ROUTERKIT_NOTES_HTML" --model NC-3812 --channel main
python3 scripts/routerkit_firmware_compatibility.py import-archive \
  --html-file "$ROUTERKIT_ARCHIVE_HTML" --model NC-3812 --branch 5.01
```

Outputs include the capture hash and typed facts. Notes never supply an invented
build; archive filenames never supply an invented Beta label. Review model-specific
differences against the dated ledger; do not treat new imports as accepted support.

## One preflight and private evidence

Timebox discovery to one pass per material state epoch. Prefer exact typed vendor
component/status/startup/reboot/client tools; otherwise use targeted CLI/RCI through
the supported transport. If no shell-capable target transport exists, stop runtime
work at `ROUTERKIT_RUNTIME_EXECUTION_REQUIRED`; never execute target `/opt` commands
on the workstation. An unavailable official connector is not a Web UI fallback.

Record only model, OS family, firmware channel/display/exact build, date, exact
RouterKit commit, Xray archive and binary identity, architecture, component states,
package versions, intended USB identity and generic resource/boot results.
Compare to the generated packet before mutation. Obtain a private saved/startup
checkpoint and recovery image for this exact hardware; verify retrieval/hash.
Record existing ordinary WAN/PPPoE/default route/DNS/LAN/Wi-Fi/management health,
USB EXT4 mount at literal `/opt`, trusted `/opt` opkg/Python/curl/OpenSSL, Proxy
client component, and accepted Xray/autostart/cron/panel state. Protect raw snapshots,
profile inputs, receipt/checkpoint paths and device inventory outside public Git
with owner-only access. The public result contains no serial/MAC/hostname/domain,
provider configuration, secret, private path or raw output.

Preserve management independently of the VPN. Formatting, firmware/component
changes, cloud enrollment, selected-client movement and reboot need the concrete
canary scope. Once authorized, continue successful stages without repeated
confirmations. Reuse PASS until reboot/components/storage/runtime/drift changes
the relevant epoch. Do not collect a fleet inventory.

## Ordered acceptance

Before panel setup in step 4, complete the isolated package prerequisites and
accepted adoption/generation described in step 5 and the update guide. Step 5
then exercises transactions after the panel is available. Do not attempt panel
setup on an unadopted runtime or provision production authority to satisfy it.

1. **Runtime:** use existing bootstrap → protected JSON source/selection → generator
   → strict plan → preflight/backup → full candidate install → healthcheck → accepted
   autostart. Verify the current exact pin, both JSON settings forms and selected
   supported transports; reject dependencies before publication. Keep autostart off
   on failed healthcheck. Config install is not a whole-install boot transaction.
2. **Subscription:** configure/enroll a protected recurring HTTPS source explicitly;
   enable once to refresh/verify the copied worker. Read exact schedule/boot mode,
   run changed and unchanged refresh, then one scheduler-driven run with a protected
   receipt. Check old configuration remains on missing/ambiguous identity and
   candidate failure. Static JSON cannot pass recurring-refresh acceptance.
3. **Native:** first confirm the observed model/build's exact parser-visible schema.
   At the ledger's reviewed runtime, the named contract is NC-3812 5.1.5.
   The later [5.1.8 syntax selector](nc3812-netcrazeos-5.1.8.md) does not update
   this dated ledger or prove the tuple. An unreviewed tuple requires reviewed
   contract adaptation and valid/negative fixtures before mutable use; never pass the old label merely to enable it. Feed protected snapshots and
   accepted endpoint manifest into `routerkit-netcraze-external.py plan/verify`.
   Execute only its resolved delta; obtain a fresh running snapshot, verify, save
   only if authorized by the verifier, verify fresh startup state, and exercise the
   one selected client's DNS/domain HTTPS. Exact reuse must produce no writes/save.
   Restore the exact prior assignment and verify Default/unrelated objects.
4. **Panel LAN:** accepted package adoption/generation is required. Use its existing
   setup with explicit home address, hidden separate password and out-of-band
   certificate trust. Verify TLS/auth/CSRF/Host/Origin failures and intended success,
   direct/all-profile traffic, stopped-runtime import refusal, explicit interrupted
   `source.recover`, actual resource peaks, and S80 supervision. No CrazeDNS needed.
5. **Package:** use an explicitly scoped isolated test authority and reviewed test
   artifacts through existing `update check|plan|adopt|apply|status|rollback`; do not
   create production trust/channel. Record signed source commit/pins, tuple hashes
   and accepted init/cron modes. Check/plan must leave target `/opt` unchanged.
   Verify apply, repeated apply `UNCHANGED`, rollback, unchanged native state and
   retained sequence floor. A panel self-update must preserve detached worker,
   session/result and load a fresh accepted generation through frozen recovery.
6. **Reboot:** one controlled reboot within the accepted scope. Verify management,
   ordinary WAN/PPPoE/default route/DNS/LAN/Wi-Fi, same USB EXT4 `/opt`, trusted
   Entware, exact Xray epoch/loopback ownership/all-profile HTTPS, cron/init modes,
   panel TLS/auth/S80 and S00 → S10/S23 → S80 recovery ordering. Disabled services
   and absent schedules must remain disabled/absent.
7. **Interruption boundary:** catchable config failure, subscription recovery and
   package precommit/committed recovery are separate operations. Existing synthetic
   tests exercise SIGKILL/fresh process and supervisor handoff; they are not hardware
   power-loss tests. Stock CLI has no deterministic phase-pause/fault-injection API.
   Real precommit/committed USB/boot acceptance therefore needs a separately reviewed
   isolated fault-test harness/window that records the observed durable phase and
   exact instrumented revision. Never edit/create a journal or kill an arbitrary
   router PID to manufacture this evidence. Until performed, report these cells
   `needs_canary`, even if a normal reboot passed.

For precommit package recovery expect the previous full tuple before importing
active code; for committed recovery expect forward completion, exact accepted
schedules and fresh generation. Verify no second binary replacement after recovered
process start. Boot recovery restores without starting Xray, then guarded S23 obeys
the accepted boot bit. USB loss/corruption is outside transactional repair.

## Remote capability probe

This is a separate optional cloud/domain scope. Current panel remote access stays
`NATIVE_HTTPS_PROXY_HANDOFF`; do not expose it while its origin enrollment is absent.
A single confirmed model/build case can establish that case without requiring every
router model to pass.

First read router mode, installed **Cloud services agent and CrazeDNS**, exact
firmware eligibility after the 2026-11-19 cloud change and documented native
`ip http proxy` capabilities. Native Proxy client is unrelated to this webapp path.
For NC-3812, the model-specific CLI 5.1 guide documents read-only `show ip http proxy`, `force-host`, `force-origin` (since 5.00), `preserve-origin`, native `auth` (default off) and `upstream https`. Do not enter `ip http proxy NAME` during discovery: it may create an object. Check the exact target contract before any configuration command.
Read/save checkpoints once; do not enable cloud, DNS, forwarding or firewall just
to inspect capabilities.

With explicit optional scope, use a disposable authenticated HTTPS test upstream
with no real secrets, not the panel. Record the native upstream HTTP/HTTPS choice,
CA/name validation behavior, auth/security level and preserve-host behavior. Test
trusted certificate success and wrong/untrusted certificate refusal. Observe actual
Host/Origin at the test upstream and prove native authorization is required, safe
cookies/CSRF behavior, and that forged forwarded-user headers do not authenticate.
For every native delta use read-before-write → exact read-back → verified save →
saved-state verification → functional HTTPS → exact removal/recovery. If current
native tooling cannot express the operation, record that exact transport gap; no
browser or unverified CLI fallback.

The panel itself still needs reviewed external Host/Origin enrollment and its own
auth, TLS upstream trust and complete login/POST tests. Host rewrite alone cannot
satisfy its current fixed LAN Origin check. Preserve this handoff; a successful
HTTPS test upstream does not turn the existing remote panel into an available
feature or authorize a large remote-access implementation during firmware research.

## Stop, rollback and reporting

Stop on ambiguous target/storage, artifact/hash/version failure, unknown contract,
lost `/opt`/management/ordinary network, unsafe pending state or read-back mismatch.
Do not save a silent no-op/mismatched native result. Use the owning reverse delta
and verifier; keep checkpoints on unproven recovery (exit 3). Do not delete journals,
restore a foreign model's startup config or install a transparent-proxy workaround.

Report each operation as PASS/FAIL/SKIPPED/needs-canary with observed tuple, date,
exact source/artifact, evidence kind, accepted scope and limits. A source hash,
fixture PASS, generated packet, loopback-only probe or prior runtime cannot promote
an untested operation. Publish only sanitized reviewed evidence; keep private raw
records/checkpoints until recovery and cleanup are independently verified.
