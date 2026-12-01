# PR #65: coordinator review packet

[Русский](first-install-6.1.ru.md) · [PR #65](https://github.com/AlexMyln/netcraze-xray-routerkit/pull/65)

This began as an author-prepared review map. Independent coordinator review and
its corrections are recorded below. The scope is the Windows/Linux source/
synthetic first-install preview. Production trust, full-GUI hardware acceptance
and release remain outside this work; source review does not open those gates.

The accepted base is `137b4a80acfab48b7ce9687633980ef14f15f96f`. Use the exact
head and matching checks/artifact digests recorded in the PR description; do not
review a transient GitHub merge ref. PR #64 history/patch is excluded. The 16
operator copies are untracked and are not source/build inputs.

## Ownership map

| Review surface | Owners and evidence |
|---|---|
| GUI and source choice | `desktop/routerkit_installer/gui.py`, `source.py`, `core.py`: hidden inputs, exact 1–3 selection, immutable scope and explicit erasure. Registered-client network reads run in the worker, not the Qt UI thread. `tests/installer/test_native_gui.py` exercises actual widgets. |
| Native identity/storage/write boundary | `native.py`, `native_schema.py`, `native_install.py`, `native_stages.py`: fixed typed operations, exact target/USB, startup checkpoint, readback/save, operation-specific no-replay status. Tests use one explicitly synthetic firmware tuple; this is not a compatibility matrix. |
| Read-only reconnect and private receipt | `reconnect.py`, `private.py`, `core.py`: credentials in memory, fresh login in a new process, exact identity after reconnect, separate private native/stage/core locks. No automatic mutation retry. |
| Seed authority and complete payload | `provisioning.py`, `desktop/packaging/provision.py`, `scripts/routerkit_seed.py`: independent pins, purpose-bound signature, full installer/IPK/bootstrap/runtime reconstruction. Authority stays pinned through re-reads and the build's post-copy verification. |
| Target execution | `desktop/seed/*`, `scripts/routerkit_first_install.py`, `routerkit_seed_service.py`, `routerkit_seed_http.py`: detached bounded target jobs, literal intended USB EXT4 `/opt`, root/arm64/trusted prerequisites and fresh accepted-generation dispatch after adoption. |
| Existing semantics | Common profile/source/generator/strict-plan/bootstrap/install/health/autostart/subscription/update/Home/native owners remain authoritative. `routerkit_package_schema.py`, `routerkit_native_identity.py` and `routerkit_http_bounds.py` are shared helpers, not alternate semantics. |
| Error/report boundary | `routerkit_first_install_protocol.py` owns fixed public error markers used by both seed HTTP and desktop. Unknown response text cannot become a public GUI error. Private input/receipt contents are not report payloads. |
| Packaging | `desktop/packaging/build.py`, `archive.py`, `smoke.py`, pinned wheel closure and workflow: no test modules/private keys/receipts/generated configs. Default artifacts reject an authority directory and verify all six bootstrap pins. |

Frozen control-v1 is not changed. The Xray pin, download/TLS/destination/hash/
exact-version/extraction gates and the copied subscription-worker contract remain
in the existing owners. A passing GUI or seed job cannot authorize a workstation
to execute `/opt`, open an unadopted Home panel or change Default/all clients.

## Author follow-up after `4ba18fb`

| Confirmed issue | Fix and regression |
|---|---|
| Provisioning checked independent authority, then re-read trust from the candidate | `load_bundle(expected_authority=...)` binds that verification to the same public pins. The builder also rechecks copied authority and exact verified metadata/archive before emitting its manifest. A test swaps to a second ephemeral signer between reads; verification rejects it. No hardware row is fabricated. |
| An empty output could appear between existence check and `os.rename` | Native exclusive publication is used: Windows no-replace move, Linux `renameat2` NOREPLACE, macOS development `renamex_np` EXCL. Unsupported filesystems fail closed. The real publication test injects an arriving empty directory and proves its identity/content are retained. |
| Windows junction at the input root was not checked | Root reparse attributes are checked; Windows CI creates a real NTFS junction and verifies rejection. POSIX symlink coverage remains separate. |
| A seed error response could carry arbitrary text into the GUI | Both server and client use the same fixed error catalog. Unknown strings/objects map to a safe review marker; `BUSY` and known target gates remain meaningful. |
| Registered-client discovery ran in the GUI callback | Network reads finish inside the worker task. A Qt test proves the read runs off the UI thread. Fresh-window completed handoff also preserves the correct synthetic/provisioned banner. |

Those fixes are author checks, distinct from the coordinator review below.

## Independent coordinator review: 2026-12-02

The coordinator reviewed the delta from the accepted base through `1af4159`
and the resulting corrections. Findings addressed before merge:

| Finding | Correction and evidence |
|---|---|
| The locked cron init script sourced `rc.func`, absent from the seed and installed closure | Restore the exact pinned service support dependency and test it against the real vendor closure. QEMU prerequisite version checks alone did not cover this dependency. |
| An empty disabled OPKG form allowed USB initialization but was rejected at activation | Both boundaries use the same exact unconfigured-state predicate. A complete format/upload/activate regression reproduced the old failure; unknown fields, an existing path and integer `no` remain rejected before format. |
| GUI/seed builders labelled dirty tracked worktree bytes with the HEAD source commit | Builds require committed tracked source and recheck it before completing output. A real temporary Git repository proves staged/unstaged rejection and preservation/exclusion of untracked operator files. |
| Invalid registered MACs escaped the shared inventory error contract | Catch the owning MAC validator's exception and return the fixed inventory gate; malformed, multicast, zero and broadcast identities remain rejected. |

The original head passed an independent full run: 1123 tests, two platform
skips. Final correction tests and matching Windows/Linux build/seed checks are
recorded on the exact PR head. Frozen control-v1 remains unchanged. All 16
operator copies remain untracked and excluded from source/artifacts.

Disposition: source/synthetic preview only, with final checks required before
merge. No production trust, hardware support row or release is approved.

## Recovery boundaries to inspect

| Stage with uncertain outcome | Allowed continuation |
|---|---|
| Components/commit | Query exact queued/preserved catalog and build; after reboot require identity, uptime/catalog and ordinary network recovery. Never commit unrelated firmware. |
| Selected USB format | Read the same serial/port/size disk and new EXT4/SWAP UUID. Missing/no-op/ambiguous outcome stops; no second initialize submission. Format is irreversible. |
| Upload/OPKG | Read both fixed archives, then running and saved OPKG values. Changed/partial upload or only one matching configuration stops without blind persistence/replay. |
| Runtime job | Query the accepted id/action/digest; a live job is polled. Unknown/dead claims stop. Existing install/source/update recovery scopes are not a new whole-install power-loss transaction. |
| Final reboot | Normal initrc must be verified/saved first. Require changed boot identity, intended device/UUID, active runtime/autostart and ordinary network recovery. No repeated reboot after an unknown response. |
| Native/panel | Fresh active-generation owners plan/read back/save selected clients only. Completion requires actual Home/runtime proof and the completed panel job. Desktop saves handoff before seed retirement; native completion receipt supports a fresh process afterward. |

Certificate trust is explicit and scoped. The browser handoff does not suppress
TLS warnings or install a global CA. Address changes after upload require
re-enrollment review. The temporary seed enrollment has a bounded lifetime;
expired/unknown enrollment does not allow a reset. LAN panel access is independent
of CrazeDNS; automatic remote HTTPS remains a separate capability handoff.

## Reproduce without hardware

Use the hash-pinned desktop dependencies. Set `PYTHONPATH=desktop:scripts` on
Linux/macOS development or `desktop;scripts` on Windows. Keep logs/work products
private; tests generate ephemeral signers, not production authorities.

```sh
python -m unittest tests.installer.test_bundle_tooling -v
python desktop/packaging/test.py
python -m unittest discover -s tests -p 'test_*.py' -q
git diff 137b4a80acfab48b7ce9687633980ef14f15f96f HEAD -- scripts/routerkit_control.py
python scripts/check_public_data.py
```

Linux GUI tests use Xvfb in CI; macOS offscreen is development evidence only.
The workflow additionally builds the real 51-package candidate and runs ARM64
Python/SSL, OpenSSL, curl, opkg and detach primitives under QEMU. Build artifacts
are inspected before upload, then their digests/manifests/bootstrap pins and
PE/ELF identities are independently checked. Exact results belong to the PR's
matching head, not this stable replay map.

## Explicitly unproven

No router/stand was available and none was contacted. Full-GUI hardware acceptance
is zero; historical runtime acceptance is not acceptance of this new pipeline.
Kernel/NDM/USB/Xray effects and eligibility in the end-to-end lab are synthetic.
QEMU does not run the target install hook/postinst or prove mount/USB/NDM/traffic/
reboot recovery. Production key custody/channel/publication are not provisioned.
The hardware-accepted binary branch is blocked and unexercised; tests never
invent acceptance to compile it. Windows preview has no Authenticode/AV approval.

These limits permit merging the reviewed source preview after successful checks.
They do not permit a production installation or release claim. Hardware acceptance
remains explicitly open until a router is available.
