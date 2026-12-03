# Source-only isolated target updater fault adapter

[Русский](target-updater-fault.ru.md) · [Synthetic laboratory](canary-fault-harness.md) · [Owning transaction](../architecture/update-transaction.md)

`tests/hardware/routerkit_target_fault.py` and `routerkit_target_worker.py` are a
separately reviewable **target-only source adapter**. No router was available;
hardware acceptance remains **not_tested**. This is not an installed product
feature, native/seed executor, provisioning authority or hardware result. The
existing synthetic laboratory remains the workstation process experiment.

## Scope and external review

The only operation is one ordinary signed offline `update apply` on an already
accepted/adopted isolated runtime, paused at durable `mutating` or `committed`,
followed by SIGKILL of the worker this invocation created. `mutating` is observed
before quiescence/service stop; `committed` is observed after new-runtime health
and epoch verification, before schedules are restored. This is a controlled
process interruption, **not** a physical power/USB fault or boot-order test.

The entrypoint rejects non-Linux, non-arm64 and non-root execution before `/opt`
access or receipt creation. There is no root, executable, command, PID, transport,
service, native operation, test mode or environment passthrough. Literal `/opt`,
external writable EXT4 USB identity, trusted opkg/Python/OpenSSL/curl, installed
frozen bytes/entrypoints, accepted active tree/binary/storage, signed metadata,
exact package/Xray pins, sequence floor and shared writer lock stay mandatory.
Do not provision trust, adopt a runtime, install prerequisites or use another
firmware label merely to pass this adapter. Missing prerequisites require their
separately authorized owning procedure.

Before any target invocation an independent reviewer must approve the exact
private plan bytes and return their SHA-256 through the operator's trusted review
channel. The plan hash is an **operator review binding**, not a signature. The
adapter does not create, authenticate or infer that external authorization. A
self-generated hash, matching campaign packet, synthetic receipt or source PASS
cannot establish isolation, independent recovery or current hardware acceptance.
No real reviewed target plan/evidence is supplied by this change. Until supplied,
the handoff is: select one isolated target/USB and independent recovery path,
review the exact lab source and adopted runtime, prepare signed isolated inputs
under existing accepted trust, then review the plan/window privately. No native,
component, seed, firmware, network, power or reboot authority is implicit.

## Private immutable plan contract

Use a fresh canonical owner-only directory outside the checkout and `/opt` for
each attempt. Keep it on independently recoverable private storage. Its mode must
be 0700; all input/receipt files must be 0600, owned by the invoking root, regular,
without symlinks or hard links. Plan identity includes the directory's device and
inode. This directory holds sensitive artifacts; never publish it or raw output.
All metadata is bounded, duplicate JSON keys are rejected and receipts cannot be
overwritten. The adapter creates candidates; external review alone authorizes
the exact plan. Sealed execution copies have mode 0400 in a private 0700 directory.

`plan.json` has exactly these fields (owning validator: `validate_plan`):

| Field | Required reviewed value |
|---|---|
| `schema` | `routerkit.target-fault-plan.v1` |
| `source` | Exact `source_identity(reviewed_commit)` from the target's clean full committed checkout. It binds raw Git blobs with replace refs disabled, every Python file in `scripts/` and `tests/hardware/`, aggregate closure, two-file adapter hash, Python/host identity and frozen ABI/hash. It grants no execution authority. |
| `scope` | `one-isolated-target-signed-package-owned-child-sigkill` |
| `isolation` | `dedicated-nonproduction-router-expendable-usb` |
| `target` | Exact `storage` object returned by the owning target guard (`device`, `major`, `minor`, EXT4 `filesystem_id`), `boot_epoch` from frozen `boot_identity()`, `active_sha256` of the accepted `active.json` bytes, and `tuple_sha256` from the owning snapshot (all present tuple hashes/modes, including protected JSON/configs). Runtime identity is not a firmware acceptance row. |
| `recovery` | SHA-256 of canonical encoded `target`, SHA-256 of private `recovery-evidence.json`, and literal true `independent_management_verified`/`restore_path_verified`, all independently reviewed. These are reviewer attestations, not network probes performed by the adapter. |
| `phase` | Exactly `mutating` or `committed`. |
| `window` | Integer Unix `start`/`end`, 1800–7200 seconds apart. Mutation and interruption must leave 900 seconds for cleanup plus the bounded 240-second worker deadline. No automatic window renewal. |
| `nonce` | Fresh 64-character lowercase hex nonce for this single attempt. |
| `root_identity` | Two integers: receipt directory device and inode. |
| `inputs` | Exact hashes of fixed `metadata.json`, `signature.bin`, `package.tar`, `xray.zip` files. The real updater still validates signatures, metadata, full package, archive/version and sequence; these hashes replace none of its gates. |

`source_identity` is a read-only source helper, not an installed CLI or target
preflight. The reviewer must compare the lab source and active generation closure
independently; an accepted generation is selected by the frozen owner, never by a
candidate path supplied to the tool. No production key/private signing material
is accepted. Only separately prepared isolated signed input files are inputs.

First take the read-only snapshot into a new protected file outside `/opt`/Git:

```sh
/opt/bin/python3 -I -B tests/hardware/routerkit_target_fault.py snapshot \
  --revision "$ROUTERKIT_REVIEWED_COMMIT" \
  --output-file "$ROUTERKIT_TARGET_SNAPSHOT"
```

It uses the owning frozen read-only dispatch/tree proof before importing the
exact reviewed installed snapshot owner; it never runs recovery or writes `/opt`.
The reviewer uses the private `target_sha256` to bind the independently verified
recovery evidence. `recovery-evidence.json` has exactly `schema` =
`routerkit.target-recovery-review.v1`, `target_sha256`,
`management_evidence_sha256`, `checkpoint_sha256`, and literal true
`independent_management_verified`/`restore_path_verified`. The two evidence hashes
refer to independently checked private management and recovery-checkpoint material;
the tool does not manufacture or validate those external facts.

Then prepare a candidate using the fixed four files in a private inputs directory:

```sh
/opt/bin/python3 -I -B tests/hardware/routerkit_target_fault.py prepare \
  --run-root "$ROUTERKIT_TARGET_FAULT_RUN" \
  --revision "$ROUTERKIT_REVIEWED_COMMIT" --phase mutating \
  --window-start "$ROUTERKIT_WINDOW_START_UNIX" --window-seconds 3600 \
  --inputs-directory "$ROUTERKIT_ISOLATED_INPUTS" \
  --recovery-evidence-file "$ROUTERKIT_RECOVERY_EVIDENCE"
```

`prepare` rechecks the exact target/source/tuple and recovery binding, copies private
inputs and deterministically captures device/inode/hashes/scope/window; only its
new attempt nonce is random. It writes a private candidate, not `/opt`, acceptance,
a trust key or a permission receipt. It does not execute recovery or import a
candidate. Review the resulting plan and return its exact hash separately.

After review, on that exact target and inside the reviewed window:

```sh
/opt/bin/python3 -I -B tests/hardware/routerkit_target_fault.py run \
  --run-root "$ROUTERKIT_TARGET_FAULT_RUN" \
  --reviewed-plan-sha256 "$ROUTERKIT_REVIEWED_PLAN_SHA256"
/opt/bin/python3 -I -B tests/hardware/routerkit_target_fault.py inspect \
  --run-root "$ROUTERKIT_TARGET_FAULT_RUN" \
  --reviewed-plan-sha256 "$ROUTERKIT_REVIEWED_PLAN_SHA256"
/opt/bin/python3 -I -B tests/hardware/routerkit_target_fault.py recover \
  --run-root "$ROUTERKIT_TARGET_FAULT_RUN" \
  --reviewed-plan-sha256 "$ROUTERKIT_REVIEWED_PLAN_SHA256"
```

These are future reviewed-stand commands, not instructions to run on a workstation
or production router now. There is no download or remote transport in the adapter;
the fixed updater invocation receives all four local offline input files.

## Owning execution and recovery

The parent finishes its bounded target/preflight checks under the product lock,
releases that lock, snapshots the reviewed inputs into exclusive hash-checked
0400 `sealed/` copies, durably records `run-intent.json`, then spawns one fixed
`/opt/bin/python3` worker with an inherited private socket. The child rechecks
plan/sealed inputs/target under its own product lock. The owning updater only
opens those fixed sealed copies; swapping an original file after preflight cannot
select another valid signed package. Same-root malicious modification remains
outside the trust boundary. It uses the real unchanged frozen
`dispatch`: target guard → locked frozen recovery → active tree/storage proof.
The separately pinned lab wrapper intercepts only dispatch's exact expected exec
handoff, restores `os.execve`, checks the selected interpreter/argv/environment,
and calls the accepted generation's public updater `main(apply)`. Every installed
Python owner/dependency must match the separately reviewed lab source closure; the
whole current tuple must match the plan before dispatch and again under the child
lock. A single pinned
`routerkit_control` module instance is shared with the updater, including `_HELD`;
there is no inherited lock FD, BUSY bypass or new recovery implementation.

Only the lab child wraps `control.publish`. It first calls the real publisher
(file/parent-directory fsync), then loads and validates the real journal/current
tuple before announcing the selected phase. It never edits/manufactures a journal,
changes services or substitutes synthetic runtime behavior. The parent independently
checks phase/journal/sequence-floor hashes and the before-active binding. It binds
the private handshake to its direct `Popen` child, nonce and Linux process epoch,
fsyncs interruption intent, checks identity again and SIGKILLs that unreaped child.
It never attaches to a saved PID, uses `killpg` or interrupts a foreign process.
Error cleanup also requires its own durable unknown/no-replay intent before a
signal and a still-open window; otherwise it closes the protocol channel only.
It can reap only that still-identified child and claims no fault PASS.

`recover` requires the exact proven interrupted journal and a fresh one-shot
intent. A new worker invokes unchanged frozen `recover(boot=True)` before any
generation import. It checks all tuple bytes/modes and accepted tree; another new
worker verifies recovery is a no-op. The sequence-floor hash must remain unchanged.
This stops real Xray and restores schedules/init modes according to the journal;
it deliberately does not start Xray. Its final status is
`FROZEN_RECOVERY_COMPLETE_SERVICE_START_HANDOFF`: use the owning authorized
service/start and live health/client/ordinary-network procedure afterwards.
This is not proof that S00/S23 or a physical reboot works.

## Unknown outcomes and remaining gates

Incomplete input sealing also stops without replay. Any run/recovery intent
without proven completion is `UNKNOWN_*_OUTCOME_NO_REPLAY`.
A missed phase, exited child, timeout, EOF, changed identity, corrupted journal or
receipt must preserve evidence and stop. `inspect` is read-only and permits an
expired window; mutation needs the original still-open window and unchanged boot.
Do not remove receipts, retry the update, kill a saved PID, renew a window or edit
a journal to make recovery run. After boot/storage/source drift or an unknown
outcome, hand off the preserved evidence to the reviewer and the owning frozen
recovery procedure; the adapter cannot resume an unknown child. A receipt hash
is not a signature; same-root malicious modification and host compromise are
outside this source tool's trust boundary.

All output keeps hardware validation/physical faults/production authority false.
Target execution has not been tested. Exact isolated hardware, externally reviewed
plan/isolation/recovery, accepted signed artifacts/runtime, real target phase
observation, client traffic, USB durability, power loss, boot and service recovery
remain required. No hardware ledger is written. Both runtime-package and portable
GUI allowlists exclude these test tools; regression tests check those exclusions,
frozen bytes, invalid plans/ownership, actual process journal interruption/recovery,
unknown no-replay, and real frozen dispatch before updater signature rejection.
