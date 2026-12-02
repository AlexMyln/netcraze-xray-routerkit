# Isolated fault laboratory and future hardware campaign

[Русский](canary-fault-harness.ru.md) · [Owning firmware packet](firmware-canary.md)

No router was available for this work. All hardware cases remain **not tested**.
The source-only tool is `tests/hardware/routerkit_canary.py`; it has two separate
outputs: an offline hardware campaign and an executable synthetic process lab.
Neither can authorize writes, create hardware ledger rows or provide release trust.

## A campaign reuses the existing packet

Generate the exact packet with `scripts/routerkit_firmware_compatibility.py packet`
as described in the owning runbook. Keep it in an owner-only file outside Git.
Model, channel, display version, exact build and RouterKit revision must come from
the selected isolated target; do not relabel a newer firmware as the legacy native
contract. Unknown revisions stay unreviewed. Then choose one bounded window:

```sh
python3 tests/hardware/routerkit_canary.py campaign \
  --packet-file "$ROUTERKIT_CANARY_PACKET" --scenario clean-gui \
  --isolation dedicated-nonproduction-router --window-seconds 7200
```

The tool reconstructs and verifies the owning packet using its existing ledger
and repository verifier, preserving every operation gate. It adds scenario check
IDs, `not_tested`/null evidence, a maximum two-hour window and a protected 15-minute
cleanup reserve. It does not copy or update the ledger. Each invocation plans one
window, not an unattended full matrix. Its JSON is planning data, not an executable
synthetic plan. No command accepts hardware results or promotes them to PASS.

| Scenario | Future observations in the separately authorized stand |
|---|---|
| `clean-gui` | Exact USB confirmation → authenticated seed/Entware → JSON vnext and flat → strict install/health/autostart → selected native client/read-back/save → fresh generation/LAN panel TLS → explicit recurring subscription → controlled reboot and ordinary network. |
| `rerun` | Same immutable scope, no reformat, exact native reuse without save, no duplicate worker, unchanged subscription without restart, Default/unselected clients preserved. |
| `package-roundtrip` | Check/plan leave `/opt` unchanged; isolated test authority/artifacts; apply, reapply UNCHANGED, rollback byte/mode tuple, retained sequence floor and detached panel worker/fresh generation. |
| `package-precommit-boot` | Observe durable `mutating`; interrupt only a bound owned worker in its approved window; unchanged frozen recovery before candidate import; previous tuple; S00 does not start Xray, S23 obeys accepted boot bit. |
| `package-committed-boot` | Observe durable `committed`; bounded interruption; forward completion and schedules; fresh generation without a second binary replacement. |
| `subscription-recovery` | Protected HTTPS binding, changed/unchanged and scheduled cycle, missing/ambiguous node refusal, separate subscription journal recovered before next fetch. |
| `config-failure` | Full unpublished candidate rejected; catchable apply failure/old tuple recovery; failed health leaves autostart disabled; exit 3 preserves checkpoint and management. No whole-install power-loss guarantee. |

For every window compare WAN/PPPoE/default route/DNS, LAN/Wi-Fi, independent
management, USB EXT4 `/opt`, trusted Entware, loopback ownership and selected versus
unselected client traffic before/after. Stop writes if ordinary connectivity or
recovery access degrades. No network monitor or host test sentinel can prove real
client routing. Remote HTTPS/CrazeDNS remains a separate optional owning scope,
not a prerequisite that this tool enables.

## Run the synthetic process lab

Use a clean committed checkout and a canonical owner-only parent directory outside
Git and `/opt`; avoid a symlinked spelling such as `/tmp` on macOS. Each scenario
requires a new directory. Do not run as root. The only accepted scope is synthetic
files and the process created by this invocation:

```sh
python3 tests/hardware/routerkit_canary.py prepare \
  --lab-root "$ROUTERKIT_LAB_RUN" --revision "$ROUTERKIT_REVIEWED_COMMIT" \
  --scenario update-precommit --isolation synthetic-process \
  --scope synthetic-files-owned-child-only
python3 tests/hardware/routerkit_canary.py run --lab-root "$ROUTERKIT_LAB_RUN"
python3 tests/hardware/routerkit_canary.py inspect --lab-root "$ROUTERKIT_LAB_RUN"
python3 tests/hardware/routerkit_canary.py recover --lab-root "$ROUTERKIT_LAB_RUN"
```

Repeat in new roots for `update-prepared` and `update-committed`.
`update-rollback` runs actual updater tuple execute/rollback with synthetic services;
it completes in `run`, without a `recover` call. It does not exercise package
signatures/adoption or prove apply's UNCHANGED behavior; existing updater tests own
those contracts. There is no hardware, SSH, RMM, RCI, shell, PID, executable,
command, environment or target-root passthrough.

The lab build identity includes the exact Git HEAD, a clean tracked/untracked
source check, every Python file in `scripts/` and `tests/hardware/`, an aggregate
closure hash, fixed adapter ID, Python version/host platform and frozen ABI. A changed revision, worker, closure,
root inode, scope or synthetic target binding blocks execution before run intent.
All children revalidate that identity before work. No product flag is installed.

The fixed child uses the real `routerkit_update.execute` to create and progress its
own journal. A source-test adapter calls the original journal publisher first,
then pauses after its fsync; the parent independently uses the owning journal and
current-tuple validators and compares the observed phase/hash over a private
inherited socket. Only then does it fsync interruption intent and SIGKILL its
unreaped direct `Popen` child. It never attaches to a PID, kills a process group or
edits a journal to reach a phase. Timeout/error cleanup also reaps only that child
and makes no successful interruption claim.

`recover` launches a new process using a byte-identical frozen control copy,
with only the synthetic service boundary replaced. `recover(boot=True)` must
restore the previous complete tuple for prepared/mutating, or finish forward for
committed, without executing candidate code or starting a service. A further new
process checks recovery is a no-op with zero binary replacements. Verification
compares every tuple hash/mode, disabled autostart, schedule, protected JSON,
extra fragment, sequence floor and synthetic native/network sentinel. These
sentinels prove preservation of test files only.

## Receipts, interruption and limits

The new directory and all receipts are 0700/0600, owner-only, no symlinks/hard links
and no overwrite. Durable run/recovery intents precede dispatch; a per-root lock
excludes a second orchestrator. Root identity and nonce bind the child handshake.
Same-user malicious code and host compromise are outside this lab trust boundary;
receipt hashes are not signatures. Keep the root on private local storage, outside
cloud sync, public artifacts and Git; raw production sources/configs are not inputs.

If a parent dies, use `inspect`. Run/recovery intent without proven completion is
`UNKNOWN_*_OUTCOME_NO_REPLAY`; do not rerun, remove receipts, edit journals or kill a
saved PID. Preserve evidence and investigate privately. The lab cannot resume an
unknown live child or power-loss outcome. An interrupted receipt with unchanged
pending journal permits the one explicit fresh-process recovery. Failure leaves
its intent/checkpoint in place. Public output contains fixed statuses/guard codes,
never private paths, source values, credentials or raw worker errors.

`SYNTHETIC_PASS` proves process interruption/recovery in a directory on the host
filesystem. It is not USB durability, device power loss, actual S00/S23 boot order,
arm64 execution, Entware, Xray traffic, GUI provisioning, native policy, panel or
subscription acceptance. Every output keeps hardware validation false. Existing
stock CLI remains without a deterministic phase-pause API. A future real stand
needs a separately reviewed target-only instrumented build with exact source and
adapter hash, owned target worker proof, isolated scope and window, observed durable
phase and independent management. This change supplies no such target executor.
Do not enable hardware faults by adding a production environment switch or changing
frozen control-v1. Keep product/security/target/TLS/signature/lock/recovery gates.

The lab lives entirely under `tests/hardware/`, which both current runtime package
and portable GUI payload allowlists exclude. Regression tests enforce that boundary.
No changes to the desktop, seed or panel owners are required by this harness.

Git object reads disable replace refs. Terminal completion receipts have a strict
schema and expected result bound to the entire plan hash; empty, truncated, foreign
or incorrectly typed receipts block the terminal hint and cannot authorize replay.
