# PR #57 independent native-contract review — 2026-12-03

[Русский](pr57-native-contract.ru.md) · [PR #57](https://github.com/AlexMyln/netcraze-xray-routerkit/pull/57)

Reviewed original head `e85a99b9330c092811efbefa2b4e8c8852bd7715` against main
`3837d65de7eb8eae50480d1642aed6aa502a9f55`. The original change is not duplicated
on main: native CLI, external packets and live-install schemas accept only
5.1.5 there. The new exact 5.1.8 syntax/transaction selector is a useful source
change. No hardware was available; no router operation was performed.

## Findings and corrections

- The branch predates JSON-only profiles, current Xray, update/panel and desktop
  work. Merge current main without rewriting the published PR history, resolve
  four documentation conflicts in favor of the current guides, and preserve
  the exact additional selector and legacy default.
- The original fixture is a reconstruction of reported syntax, not a retained
  capture. No original capture/hash or exact installed RouterKit revision is
  retained. Make attribution and limits explicit; replace historical object
  descriptions with examples. LF/CRLF equality proves parser behavior only.
  Keep the operator's reboot report attributed, without target-side proof.
- Broad “software support” wording can be mistaken for current installation
  acceptance. Narrow it to native syntax/transactions in RU/EN. Keep the dated
  firmware ledger and platform manifest unchanged. The 5.1.8 identifier must
  not promote firmware hardware rows or desktop/native write eligibility.

## Consumer review

| Owner | Result |
|---|---|
| Native CLI/core | Exact two-entry allowlist; public apply still requires explicit contract; 5.1.5 stays default |
| External planner/verifier | Contract bound to packet fingerprint; explicit verify selection must match; unchanged fresh readback, save, rollback and Default guards |
| Live-install | Contract bound to intent/receipt; cross-contract discovery, runtime evidence and external packets rejected before progress |
| Home/panel | Shared semantic parser/planner; legacy packet default retained; no new firmware selection or acceptance |
| Registered-client identity | Independent strict parser; does not determine firmware support |
| Firmware evidence | Ledger runtime `137b4a8`, hardware empty and legacy exact native identity retained; no import of the current allowlist |
| Desktop seed/native | Independent signature/pins, exact firmware tuple and per-operation acceptance; empty acceptance rejects writes |
| Frozen dispatcher | No control-v1 bytes, ABI or dispatch trust changes |

## Validation and remaining limits

Regression coverage includes both exact selectors and unknown/version-prefix/
cross-contract rejection. The reconstructed native example is checked for
readback rejection after upstream/protocol/enabled/auth/policy/client drift.
Separate firmware/seed tests prove syntax acceptance does not supply hardware
acceptance or bypass exact identity. Existing home/panel/update/desktop tests
remain applicable to their own source/synthetic contracts.

Exact local test totals, committed head and CI URLs are recorded in the PR
description after validation. Tests/CI cannot establish native writes, client
traffic, reboot, rollback, current Xray/JSON, package, panel or GUI hardware
acceptance. Integration/closure remains an independent coordinator decision.
