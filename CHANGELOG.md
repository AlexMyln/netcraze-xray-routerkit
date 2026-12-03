# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

### Offline tools and stage checkpoint (2026-12-04)

- Document the [offline runtime envelope producer](docs/release-preparation.md): independent public pins, external detached signature and existing client verification; no signer, production authority or release publication.
- Document the [manual upstream metadata checker](docs/upstream-check.md), without a schedule or automatic pin/ledger/PR updates.
- Document the separate [target-only updater fault adapter](docs/hardware/target-updater-fault.md), its owned-process interruption and frozen recovery boundaries; no real target run or physical-fault acceptance.
- Record the [completed source stage and next controlled router acceptance](docs/reviews/2026-12-04-stage-freeze.md); additional suggestions remain optional and deferred.

### Entware VPN/update panel (source readiness, 2026-12-01)

- Add light/dark theme switching with a soft slate palette and a remembered
  browser preference, available both before and after login.
- Add a light Russian-first VPN/Updates UI with local assets, HTTPS, separate
  authentication, strict request protection and detached persistent jobs.
- Share CLI actions with profile/source selection, subscription scheduling,
  routing exceptions, exact selected native-device transactions and the signed
  RouterKit/Xray updater. Preserve slots, sources, overrides and disabled modes.
- Keep frozen control ABI 1 unchanged; guard stable panel bootstrap compatibility
  across package update/rollback and restart the web daemon on generation change.
- Document client certificate trust/native remote-access handoffs and private
  recovery boundaries. Synthetic tests/browser QA do not add router acceptance,
  a firmware matrix, production authority or a channel.

### Package update backend
- Add secret-safe check/plan/apply/status/rollback and one-time accepted-runtime adoption, with authenticated Ed25519 release metadata and a deterministic unsigned package builder.
- Keep frozen recovery ABI separate from immutable runtime generations; journal and restore the complete accepted tuple before importing active code or normal boot startup.
- Share writer exclusion across install/bootstrap/routing/autostart/subscription; prove old epoch exit before executable replacement and new epoch/listeners/direct/all-profile HTTPS before commit.
- Preserve JSON slots/config fragments/direct/source bindings and accepted init/cron modes; bound retained generations, refuse drift and retain UNPROVEN checkpoints. No production authority/channel/package publication or new hardware acceptance.

### JSON input and Xray pin
- Pin official stable Xray v26.11.9 for Linux arm64 with independently verified archive SHA-256; preserve existing bootstrap integrity and binary rollback gates.
- Replace URI/text/Base64 input and the legacy wizard with bounded JSON-only VLESS outbound/config subscriptions, accepting vnext and flat settings together. Preserve supported TCP/raw, TLS/Reality and XHTTP objects; reject unsupported dependencies and ambiguous identities.
- Add read-only `migrate-profiles` export of installed JSON, preserving local profile names/slot order/ports. Config installation and copied-worker enrollment/refresh remain separate operations.
- Use exact JSON identities for recurring bindings; normalize vnext/flat only for enrollment comparison. Old HTTPS VLESS bodies fail before apply. Document RU/EN migration and no new router/hardware acceptance.

### Documentation
- Synchronized RU/EN entry points, installation, subscription, maintenance, recovery and troubleshooting with current runtime behavior.
- Documented separate rollback boundaries, actual profile/FD verification, target execution versus native transport, and copied-worker lifecycle.
- Added a documentation index and current architecture; distinguished implemented updater/panel/source firmware evidence from dated hardware records and remaining production/hardware acceptance.

### Installation and runtime fixes
- Shared the bounded high-FD socket scanner across core, standalone subscription worker and copied bundle; retained the fail-closed 4096-entry bound.
- Healthcheck discovers the actual one-to-three-profile set and fails on process/listener ownership or required HTTPS errors without printing helper output.
- Stage the complete config directory and persisted routing before validation/publication; restore configs/init state on apply errors, start/restart and verify Xray as part of installation before healthcheck, and keep autostart gated on healthcheck. New backup checkpoints/archives are private.

### Subscription refresh
- Added `routerkit subscription configure|run|enable|disable|status`: protected HTTPS source retention, exact node-name bindings and an on-router Entware cron job every two hours.
- Refresh changes only the existing VLESS outbound fragment after staged Xray validation; loopback listeners, split routing and native client policies are preserved. Post-restart process/listener and HTTPS checks gate acceptance, with a bounded write-ahead rollback journal for interruption recovery.
- Enrollment can adopt a subscription after a server-port-only change. Reordered nodes retain their slots; missing/ambiguous names fail closed. An unchanged configuration is checked without restarting Xray.
- Explicit migration with `configure --selection-file` accepts only a protected RouterKit-generated selection with the exact installed profile set and exact current subscription-node parameters, supporting intentional endpoint replacements without fuzzy or index-based enrollment.
- Shared outbound generation between setup and refresh, and removed URI/Base64 parsing in favor of strict JSON import.
- Added offline subscription transaction, scheduler installation, copied-worker, signal, recovery and one-profile verifier coverage. Hardware deployment/cron execution remain separate acceptance steps.

### Security
- `live-install` now separates RouterKit runtime execution from native router transport: external native mode safely defaults to `external-evidence`, cannot launch local `/opt` runtime subprocesses or write receipt/transaction state below local `/opt`, and returns `ROUTERKIT_RUNTIME_EXECUTION_REQUIRED` for fresh/mutating target runtime work.
- Brownfield runtime reuse now requires strict target/runtime evidence plus an explicit validated, fingerprint-bound `routerkit.local-endpoints.v1` manifest; adoption performs no profile acquisition, generation, bootstrap, backup, install, or autostart mutation and is recorded distinctly as `ADOPTED`.
- Netcraze fixture simulation is now cryptographically bound to immutable desired endpoint semantics and the exact canonical source snapshot, validates complete plan/action/rollback integrity before mutation, verifies actual synthetic objects after every action, and proves reuse-only idempotent reruns without accepting an independent manifest.
- Direct `SelectedDeviceRef` input now passes the same public trusted-unicast MAC normalizer as #21 device discovery before planning; malformed, zero, broadcast, multicast/group, non-text, control-character, and invalid display-name input fails before any action.
- Local plan/snapshot integrity fingerprints are separated from public evidence; the public fingerprint covers every canonical default-policy projection field through a minimized digest and is never used as simulation or write authorization.
- Private POSIX publication directories now require exact mode `0700`; group/world-readable, traversal-only, missing-owner-permission, and special-bit directories are rejected without chmod or publication residue.
- Hardened fixture-first device discovery selection: nonzero choices now fail closed on degraded/partial inventories, raw public-evidence output no longer exposes source names or errors, selection handles are ephemeral/internal only, fixture data cannot elevate identifier trust, only valid unicast MACs are assignment-selectable, and the premature generic command runner has been removed until the hardware contract chooses an interface-specific execution boundary.
- Device discovery is fixture-first and read-only: live Netcraze/Keenetic command execution remains disabled as `contract_unverified`, protected inventory-file mode rejects symlinks/hardlinks/oversized/invalid UTF-8 input, IP-only devices cannot be selected, and public-evidence JSON redacts local identifiers.
- Autostart apply no longer exposes a public `--proc-root` override; production status, verify, and apply inspect real `/proc` only.
- Autostart runtime verification now requires stable PID start time, executable device/inode, exact command line, and listener ownership, and rejects PID reuse or identity changes during verification.
- Autostart enable now distinguishes runtime verification, restart performed, and restart verification; verified no-op paths no longer claim a restart.
- Autostart rollback now attempts to restore prior running state or stop a transaction-started process, removes stale receipts, and returns exit `3` when rollback cannot be proven.
- Autostart init child supervision now keeps ownership through pending signals, recovery-critical rollback, unexpected wait errors, and bounded JSON output capture before returning any signal result.
- Autostart recovery-critical sections now defer repeated or mixed catchable signals instead of forwarding them to recovery children; the first signal remains the ordinary signal result only after verified recovery, while rollback failure exit `3` keeps precedence.
- Autostart disable now defers catchable signals until `S24xray` and `S23xray-direct` are both verified non-executable and stale receipt state is removed.
- Autostart preflight now rejects symlinked or identity-changing Xray config directories instead of following them.
- `S23xray-direct` now fails closed on inaccessible proc identity, revalidates process epoch before TERM/KILL, uses owned lock directories, and cleans direct children after PID publication/start verification failures.
- `S23xray-direct` traps now clean any active child from the current invocation through bounded exact-epoch TERM/KILL before releasing the owned lock, and return exit `3` instead of ordinary signal codes when active-child cleanup or owned-lock release cannot be proven.
- `S23xray-direct` owned-lock cleanup now rejects symlinked or otherwise unsafe lock paths, including dangling symlinks, and returns exit `3` when cleanup cannot be proven; hardware and reboot validation remain tracked by #16.
- `S23xray-direct` now detects stale lock owners but does not automatically delete stale or unclear lock paths; operators must inspect the lock manually, avoiding POSIX shell path deletion that cannot be bound atomically to a previously proven inode identity.
- Autostart JSON apply output suppresses init-script stdout/stderr and emits one parseable JSON document without PID or command-line details.
- Setup now retains bootstrap-child ownership through unexpected wait errors and fails closed after signal-state restoration errors.
- Setup now snapshots bootstrap-supervisor signal state only after temporary handler teardown, preventing a late catchable signal from being lost before router apply stages.
- Setup supervises and forwards catchable signals to the standalone bootstrap child so verified binary recovery is not abandoned.
- Bootstrap now coordinates SIGINT through the same verified replacement-recovery boundary, closing the atomic-replacement cancellation gap.
- Bootstrap now treats signal-time rollback as a recovery critical section and never suppresses an unproven binary rollback.
- Bootstrap artifact acquisition is HTTPS-only, proxy-free, destination-validated, bounded, checksum-gated, and safely extracted.
- Unified setup now consumes dedicated `ROUTERKIT_*` source variables and removes them from resolver workers and all later generator, plan, and apply subprocess environments.
- Setup now coordinates child shutdown and private profile cleanup for catchable SIGTERM/SIGHUP termination; uncatchable process or host termination remains a documented residual risk.

### Added
- Exact `nc3812-netcrazeos-5.1.8` native syntax/transaction selection alongside the unchanged 5.1.5 default across native CLI, external transactions, live-install receipts/evidence, and JSON schemas. Added a synthetic reconstruction of reported native syntax, cross-contract and firmware/desktop boundary tests, and bilingual historical read-only observations with provenance limits; full 5.1.8 runtime/write/reboot/rollback acceptance remains pending.
- Explicit `local-router` and `external-evidence` runtime modes, target-side execution handoff/resume, runtime evidence fields, endpoint-manifest input, and regression coverage proving external workstation execution cannot mutate local `/opt`.
- First-class `routerkit live-install plan|apply|resume|status` orchestration for issue #41, with the complete bounded stage order, one installation-scope confirmation, stop-on-failure behavior, and resume without rerunning proved stages.
- Owner-only versioned `routerkit.live-install.v1` receipts and `routerkit.live-install.evidence.v1` observations with intent/endpoint fingerprints, explicit state epochs, component/reboot handoffs, secret/config exclusion, and checked-in schemas.
- Replaceable `local-ndmc` and `external` native modes that compose the existing live adapter or `routerkit.netcraze.external-transaction.v1`; external NOOP stays commandless/unsaved and mutation requires fresh RouterKit running/saved verification rather than transport success.
- Policy-aware protected DNS reuse/rejection semantics and an explicit final selected-client assignment/domain-DNS/domain-HTTPS acceptance gate. Software completion still requires a post-merge brownfield NC-3812 rerun for #41; the clean spare-hardware matrix remains #16.
- Versioned `routerkit.netcraze.external-transaction.v1` packets and a protected snapshot CLI for transport-neutral native Netcraze planning, pre-state checks, running-state verification, gated save, and saved-state verification through official MCP/RMM without an arbitrary Entware shell.
- Integrity-bound exact native command/rollback lists, manifest/pre/post/Default fingerprints, semantic duplicate rejection, brownfield description compatibility, and focused external-transport coverage.
- An exhaustive public-source platform and firmware compatibility audit covering the complete current Netcraze router catalog, the current detailed Keenetic catalog, and bounded recent legacy candidates, with a strict machine-readable manifest, bilingual human guides, and regression tests.
- Explicit static gates for CPU/userspace architecture, general USB storage, EXT4 persistence, Entware/OPKG, `/opt`, Python, and the pinned Xray arm64 artifact; every model remains marked not hardware-tested.
- Versioned `routerkit.netcraze.hardware-canary.v1` packet with the exact alpha.16 baseline, P0–P13 dependency graph, bounded timeouts, 120-minute session ceiling, protected 15-minute cleanup reserve, stop routes, authorization gates, evidence mapping, rollback, device return, and the complete #16 matrix.
- Pure offline `routerkit-hardware-canary.py status|validate|render|matrix`, a consolidated print-only inert probe, strict private evidence-manifest schema, bilingual primary runbooks/checklists/public-evidence/compatibility-patch templates, and readiness architecture.
- Mutation-tested hardware-canary guards covering unknown fields, cycles, time bounds, read-before-write order, rollback/default-policy audits, secret-like fields, live primitives, inert probe behavior, EN/RU synchronization, and public-evidence boundaries.
- Hardened hardware-canary readiness so the committed packet must match canonical phase/check/cleanup/rollback contracts, every hard-timeout route fits the 120-minute window, custom packets cannot self-certify READY, and evidence manifests enforce released-baseline provenance plus timestamp, check-outcome, cleanup, and final-outcome lifecycle rules.
- Fixture-first Netcraze policy planning with a secret-safe local-endpoint manifest, strict cross-reference validation, typed future-object dependencies, exact equivalence/conflict detection, derived default-policy invariants, deterministic fingerprints, local/public renderers, and an in-memory rollback simulator.
- Standalone and unified `netcraze-plan status|plan|simulate`, explicit plan-only setup integration, an inert #15 hardware-contract packet, EN/RU research and architecture documentation, synthetic fixtures, and focused static/behavioral tests.
- Read-only `routerkit devices` and `scripts/routerkit-devices.py` with deterministic synthetic inventory normalization, stable-ID deduplication, text/JSON output, public-evidence redaction, and explicit no-assignment selection.
- Explicit `routerkit setup --discover-devices` fixture/offline stage after strict planning, with no policy writes, proxy writes, active scanning, or device assignment.
- Device-discovery architecture, interface research, read-only hardware probe packet, synthetic fixtures, focused tests, and CI fixture guards.
- Explicit standalone `routerkit autostart` status/verify/enable/disable documentation and an autostart execution-model ADR in English and Russian.
- Focused autostart transaction, signal-supervision, and `S23xray-direct` shell-contract tests, with CI syntax and focused-suite coverage.
- Explicit `routerkit setup --apply --bootstrap-apply` orchestration for the reviewed standalone bootstrap transaction.
- Transactional standalone bootstrap apply for fixed Entware prerequisites and the manifest-pinned Xray artifact.
- Verified existing-binary backup, atomic replacement, post-install validation, rollback, and provenance receipt.
- Default setup integration for hidden/local/HTTPS profile sources and primary/fallback selection.
- Private setup-owned profile workspace with post-generator cleanup.
- Explicit secure existing-profiles reuse and legacy-wizard compatibility modes.
- Secret-free abstract setup dry-run rendering.
- Bounded HTTPS subscription and redirect-based shortlink resolution.
- Per-hop DNS/address validation with pinned-IP TLS connections.
- Secret-safe network acquisition shared by profile-source and generator paths.
- Offline DNS, TLS, redirect, timeout, and SSRF-focused tests.
- Python 3.8 and primary-runtime CI coverage for the explicit destination-address policy.
- Offline secret-safe profile-source parser for raw, newline, Base64, and JSON VLESS payloads.
- Interactive primary/fallback node selection with private profiles output.
- Reusable parser shared by the profile-source tool and Xray config generator.
- Offline profile-source fixtures and security-focused tests.
- Hardened local source-file validation, generic URI-scheme rejection, and atomic no-clobber private output publication.
- Read-only bootstrap environment planner with text and JSON output.
- Strict pinned-Xray artifact manifest and validation.
- Bootstrap execution-model ADR and artifact-pin verification documentation.
- Offline synthetic bootstrap fixtures and unit tests.
- Initial `setup` orchestrator for wizard, generation, strict planning, explicit apply confirmation, and the hardened install pipeline.
- Setup dry-run rendering and failure-propagation tests.
- Wizard-only mode for orchestration without duplicate generator prompts.
- Hardened `install --apply` pipeline with strict plan, preflight, backup, install, and healthcheck steps.
- Apply summaries and rollback hints for failed install/healthcheck flows.
- CLI tests for apply pipeline ordering, dry-run behavior, failure handling, and skip flags.
- Safe `install` subcommand in the unified CLI.
- Plan-only install mode by default.
- Explicit `--apply` gate for install operations.
- Unified `scripts/routerkit.py` CLI entrypoint for wizard, generate, plan, preflight, healthcheck, and backup commands.
- CLI tests for command construction and dry-run behavior.
- Dry-run install plan script for previewing routerkit install operations.
- Unit tests for install plan generation and secret suppression.
- Unit tests for the config generator and local profiles wizard.
- CI test discovery for the Python test suite.
- Guided installer foundation: preflight script and interactive local profiles wizard.
- Guided installer documentation in English and Russian.

### Changed
- Local `ndmc` apply now treats all-reuse Proxy/Policy plus none/reuse assignment as a verified NOOP with no backup, native write, or configuration save; mutating apply verifies running state before save and verifies again after save.
- Installer and hardware-canary documentation now fail closed on model/firmware mismatches, distinguish Main from Preview firmware, preserve the immutable v1 canary packet, and point operators to the audited 5.1.x UI locations without claiming a live contract.
- The repository can now report `READY_FOR_HARDWARE_CANARY` only as an offline preparation gate; every validator result also states `hardware_validated=false` and `live_contract_confirmed=false`, and normal `routerkit setup` remains unchanged with no integrated live Netcraze stage.
- The generator publishes an owner-only `routerkit.local-endpoints.v1` manifest with fixed code-owned labels, validated no-clobber replacement, file and parent-directory synchronization, and stale-current-manifest retirement.
- Fixture-first Netcraze planning no longer exposes caller-created update authorization; non-equivalent existing objects and assignment moves remain blocked until the hardware ownership/revision/rollback contract is defined.
- Combined `setup --plan-netcraze --apply` confirmation, `--yes`, cancellation, dry-run, and final summaries explicitly state that Netcraze actions are offline preview only and excluded from RouterKit apply.
- The roadmap documentation now distinguishes fixture-first #21 software readiness from pending target-hardware discovery contract confirmation and #15 assignment writes.
- `install --apply --enable-autostart` and `setup --apply --enable-autostart` run the explicit autostart stage after healthcheck through the transactional child supervisor; neither performs reboot proof or policy/firewall/Web UI work.
- The unused autostart receipt is removed from the trust/idempotency boundary; stale receipt state is removed during enable/disable cleanup.
- Bootstrap remains opt-in inside setup and runs only after strict planning and the visible setup confirmation.
- `routerkit bootstrap` remains read-only by default; writes require explicit `--apply` and confirmation.
- `routerkit setup` no longer silently reuses a current-directory `profiles.json`.
- Profile-source cancellation messaging no longer makes an unconditional no-write claim.
- Clarified HTTPS resolver browser-redirect, cleanup, address-policy, compatibility-test, and local-file security boundaries after independent security review.
- HTTPS source values now normalize only outer whitespace at the single-URL boundary; protected LF/CRLF files work while raw/offline payloads remain unchanged.
- Bootstrap plans retain explicit command-to-Entware-package mappings, including `sha256sum -> coreutils-sha256sum`; standalone apply now installs only missing fixed prerequisites, while the initial arm64/aarch64 package names still require hardware validation.

### Security
- Protected private-file reads now reject hard-linked files in addition to symlinks, public POSIX permissions, identity changes, excessive size, and invalid UTF-8.
- Netcraze snapshots now reject orphan policy/assignment/default references, duplicate or multi-policy assignments, inconsistent default evidence, and incomplete proven-default semantics; simulation revalidates every mutation and rollback.
- Local-endpoint manifest publication preserves unrelated files byte-for-byte, rejects unsafe parents and targets, and reports parent-sync failures without falsely claiming rollback.
- Netcraze fixture input cannot grant ownership, update/delete permission, trusted revision, backup success, or live capability; hardware-confirmed local/external live adapters consume separate protected live state.
- HTTPS resolution now uses fixed reviewed special-purpose CIDR tables plus standard-library defense-in-depth checks, rejects IPv4-mapped/NAT64/Teredo/6to4/ORCHID forms conservatively, and preserves ordinary cancellation while attempting bounded best-effort resource cleanup.
- Unified setup now suppresses generator stdout and stderr so subscription-derived or credential-derived details do not appear in its transcript.

## [0.1.2] - 2026-07-09

### Added
- GitHub issue templates for bug reports and feature requests.
- Public changelog.

### Changed
- Documentation polish for a cleaner public repository presentation.

### Security
- No real subscription URLs, VLESS links, router configs, generated Xray configs, or backup archives are included.

## [0.1.1] - 2026-07-09

### Added
- Russian README.
- Russian from-zero installation guide.
- Russian Web UI guide.
- Russian troubleshooting guide.
- Russian end-user instruction.
- Russian announcement draft.
- Guided one-click installer roadmap.

### Changed
- Polished Russian documentation wording.
- Removed internal Codex publishing prompt from public docs.
- Replaced provider-like examples with generic profile names.

### Security
- Re-ran strict secret and critical-data audit.
- Confirmed no real subscription URLs, VLESS links, generated configs, router backups, or startup-config files are tracked.

## [0.1.0] - 2026-07-08

### Added
- Initial public starter kit.
- Xray direct-run init script for Entware.
- Multi-profile local SOCKS config generator.
- Healthcheck script.
- Backup script.
- Netcraze/Keenetic Web UI guide.
- Restore and troubleshooting docs.
- CI syntax checks and repository secret guard.

### Security
- Secret-safe examples only.
- `.gitignore` rules for generated configs, backups, profiles, archives, and local secrets.
