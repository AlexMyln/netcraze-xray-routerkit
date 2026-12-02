# Hopper SE NC-3812: 5.1.8 native syntax contract

Historical observation date: **2026-10-17**, Europe/Samara. Independent source review: **2026-12-03** against main `3837d65`. Русская версия: [nc3812-netcrazeos-5.1.8.ru.md](nc3812-netcrazeos-5.1.8.ru.md).

## Syntax contract and evidence level

RouterKit accepts the exact `nc3812-netcrazeos-5.1.8` native syntax/transaction contract in the
native CLI, external transaction planner/verifier, and `live-install` intent,
receipt, and evidence validators. The existing `nc3812-netcrazeos-5.1.5`
contract remains supported and remains the default for backward compatibility.
Select 5.1.8 explicitly after establishing the target's model and firmware.
There is no automatic firmware detection, version-range expansion, or fallback
to the 5.1.5 contract for another firmware. Other models and unlisted versions
remain unsupported by these live adapters.

**The earlier PR reports read-only native compatibility on 5.1.8. This review
adds no independently reproducible hardware write or runtime acceptance.**

Adding the syntax contract does not turn unknown runtime facts into PASS, authorize router changes, or close the #16 hardware
matrix or #41 brownfield acceptance rerun. The 2026-09-09 installation/reboot
evidence for 5.1.5 remains specific to that firmware.

## Observed on the existing installation

The original PR #57 audit reports inspecting public RouterKit main `084a42f`
and one live Hopper SE without configuration, service, firmware, assignment or
reboot changes. That historical source ID is not the installed runtime revision.
The report says full owner-only snapshots were removed afterwards. No raw
capture, capture hash or installed RouterKit revision is retained in the PR.
The table below attributes those observations to that report; the 2026-12-03
source review cannot independently replay the hardware observations.

| Property | Observation | Scope |
| --- | --- | --- |
| Target | Hopper SE NC-3812, stable 5.1.8, build `5.01.C.8.0-2`, `aarch64` | Live version response |
| Network/control | RMM responds; PPPoE, LAN and three native Proxy interfaces are up/connected | Current state, not client traffic acceptance |
| Storage | External USB EXT4 is mounted and used by OPKG; the configured init path is `/opt/etc/init.d/rc.unslung` | Literal `/opt` mount and Entware package integrity were not inspected through a Linux shell |
| Xray | A running `xray` process uses `run -confdir /opt/etc/xray/configs` | Executable/hash, pinned semantic release and listener ownership were not verified |
| Native proxies | Three enabled, unauthenticated SOCKS5 upstreams at `127.0.0.1:1082`–`1084` | Proxy configuration; not proof of actual Xray listener binds |
| Native policies | Each of three policies permits only its corresponding Proxy; live IPv4/IPv6 default routes use it | Includes explicit negative permits for other global interfaces |
| Persistence | RouterKit-parsed Proxy/Policy/assignment semantics match in running and saved configuration | Readback only; no new save or reboot |
| Planning | The existing parser and semantic-reuse planner recognize all three Proxy/Policy pairs without a write | Expected endpoint manifest derived from observed native config; installed runtime manifest was not read |
| DNS/client | Unbound DoH is configured; the sole explicitly assigned VPN client was offline | DNS/HTTPS through that client was not tested |

The initial audit reported 81 focused software tests passing. These tests did not
exercise router writes. The committed
[native fixture](../../tests/fixtures/netcraze/nc3812-5.1.8-native.txt) retains
a synthetic reconstruction of the reported Proxy/Policy syntax. Descriptions
and the locally administered client MAC are examples. LF/CRLF tests construct
two serializations of that same example; they are not two independent running
and saved captures. The fixture has no firmware provenance or runtime authority.
Regression tests cover LF/CRLF parsing, semantic reuse, NOOP verification,
both supported contracts, and rejection of unknown/cross-contract inputs.

## Historical operator report of reboot

After the read-only audit, the operator confirmed that reboot had been checked.
This records the operator's confirmation for the existing 5.1.8 installation.
The repository work performed no reboot or other router action and collected no
new target-side post-reboot evidence. The remaining individual runtime, traffic
and rollback checks below retain their stated evidence requirements.

## Selecting the contract

An offline orchestration plan can select 5.1.8 without contacting a router:

```sh
python3 scripts/routerkit.py live-install plan \
  --transport external \
  --hardware-contract nc3812-netcrazeos-5.1.8 \
  --selected-device-mac 02:00:00:00:00:01 \
  --profile-slot 1
```

The MAC above is a synthetic example. The standalone native and external tools
use `--contract nc3812-netcrazeos-5.1.8`. Native apply still requires explicit
`--contract`; the external planner retains 5.1.5 as its omitted-option default.
External verification reads the packet's contract unless `--contract` is
supplied, in which case it must match. Receipts cannot switch firmware contract
on resume, and evidence/transactions for one contract cannot satisfy another
contract's receipt. Start a new scope with fresh evidence after a firmware
change.

## Remaining acceptance

Before claiming full 5.1.8 runtime or installation acceptance, obtain fresh
target-side evidence for literal external EXT4 `/opt`, Entware, pinned Xray
identity/version, actual loopback-only listener ownership, the installed
endpoint manifest, autostart, and recovery after an authorized reboot. Native
writes/save/rollback require their own authorized live verification; software
tests cannot provide that evidence. Final client acceptance still requires the
selected assignment plus real domain DNS and HTTPS through the selected policy.

The runtime-adoption, protected-DNS, read-before-write, fresh readback, verified
save, and rollback gates are unchanged. This compatibility addition was made
offline; it performs no action on Hopper SE.

## Current consumers and independent gates

This identifier selects shared native parsing/planning and binds intent, receipt,
evidence and transaction fingerprints. It does not detect or authenticate a
model, channel, display label or exact build. The orchestrator must establish the
actual target tuple; a caller-supplied contract name is not hardware evidence.

The [2026-12-01 ledger](firmware-compatibility.md) stays pinned to reviewed runtime
`137b4a80acfab48b7ce9687633980ef14f15f96f`, with `hardware=[]`. Its legacy native
identity gate remains 5.1.5. A ledger query for 5.1.8 still reports the unresolved
exact native contract gate and never grants writes. This is a dated review of a
different revision, not the current syntax allowlist. Do not rewrite its hashes,
revision or historical platform manifest to make this PR appear accepted.

Home/panel call the shared semantic parser/planner and retain the legacy default
transaction identifier; they do not select or prove the new firmware contract.
Their existing target, active-generation, readback/save and shared-lock gates are
unchanged. This PR adds no panel firmware detection, origin enrollment or remote
HTTPS capability. `native_identity` only parses registered-client identity.
The desktop adapter uses a separate signed seed, exact native firmware tuple and
per-operation hardware acceptance. Adding this identifier cannot enable its
component/media/upload/OPKG writes. No trust keys, package/channel authority or
frozen control-v1 bytes/ABI change is included.

Current JSON-only input, Xray **26.11.9**, subscription worker, package updater,
panel and desktop acceptance all remain separate from the 2026-10-17 observations.
See the [independent review packet](../reviews/pr57-native-contract.md).
