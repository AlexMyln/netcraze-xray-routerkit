# NC-3812 / NetcrazeOS 5.1.6: historical read-only report summary

Observation date reported: **2026-09-30** (Europe/Samara, UTC+04).
Independent documentation review: **2026-12-03** against PR #57 head `685e8df`.
[Русский](nc3812-netcrazeos-5.1.6-readonly-observation.ru.md).

## Source and provenance

The original [PR #56](https://github.com/AlexMyln/netcraze-xray-routerkit/pull/56)
contains a sanitized summary attributed to an operator-supplied
`RouterKit-5.1.6-readonly-report.md`. This review reads that public summary;
it is not an independent device run or authentication of the original report.
No raw response fixture, original report hash or installed RouterKit revision
is retained in the PR. Keep those facts unknown.

The summary reports one Hopper SE **NC-3812**, display **5.1.6**, exact build
**`5.01.C.6.0-1`** read from the device and channel string **stable**. This does
not establish a normalized channel mapping or a current firmware tuple.

The reported software-check checkout was `6e416de00a201e65b05ef7358b8f4d369f092665`;
the separate source review named `084a42fbce13997948b9586ac8c2a9b684a03742`.
The original summary described a five-commit gap with later external transport
and live-install changes. These are historical recorded IDs; their Git objects
are absent from the current checkout, so this review does not reproduce the
comparison or invent rewritten equivalents. See [public history cleanup](../public-data-hygiene.md).
Python 3.14.7 describes the reported software-check environment, not proven
Entware Python or a target runtime revision.

## Bounded method and reported observations

The summary describes typed MCP reads and individual `cli_show` commands,
checked with the then-available `kb_command` helper. It reports no native
configuration writes, `cli`/`cli_batch`, browser/SSH, full configuration capture,
active HTTP/DNS probe, service/firmware change or reboot. These historical tool
names do not replace the current RouterKit execution contract.

| Reported observation | Reported read | Limit |
|---|---|---|
| Model/build and management availability | Device inventory/info, `show version`, availability status | One report about one device |
| WAN/LAN up and ordinary default route via PPPoE | Internet/interface status | No comparable before-update snapshot; unchanged state unproven |
| Proxy component and three Proxy interfaces present, remote endpoints on loopback | Component/interface status | SOCKS protocol, exact ports and Xray listener ownership unproven |
| Each reported policy has IPv4/IPv6 default routes through its corresponding Proxy | Policy status | Other service routes exist; not running-config parser or traffic proof |
| An assigned VPN client was inactive | Assignment status | No active selected-client DNS/HTTPS test or proof of intended scope/Default contents |
| HTTPS DNS configured for System and the policies | `show dns-proxy` | Configuration alone does not prove successful or policy-reachable DNS |
| USB and storage/opkg components present | USB/component status | Filesystem, literal `/opt`, trusted Entware and Xray unproven |

The operator's statement that service worked remains attributed user testimony.
Client identities, inventory counts, addresses, raw configurations and private
paths are excluded. The table is a summary of claims, not retained live evidence.

## Historical offline checks

The original summary reports a successful platform validator. Its first
five-module command could not import the then-absent external/live-install
modules; a rerun of the three existing native modules passed **14 tests**.
It reported no tracked source changes. Those results are attributed to the
older checkout and do not verify current source, current JSON/Xray or device
behavior. The import mismatch is not a demonstrated firmware defect.

## Current boundary

The summary identified no concrete incompatible response within its reads.
Without raw configuration or a fixture, it cannot establish RouterKit parser
compatibility, exact semantic reuse or a code fix. This documentation adds no
code, test, schema, firmware row or supported selector.

Current native syntax/transaction identifiers are `nc3812-netcrazeos-5.1.5`
and explicit `nc3812-netcrazeos-5.1.8`; 5.1.5 is the legacy default. **There is
no 5.1.6 selector.** Do not relabel this device as 5.1.5 or 5.1.8 to enable apply.
The [5.1.8 record](nc3812-netcrazeos-5.1.8.md) is later historical material,
not validation of 5.1.6. Both [dated platform manifest](../../hardware/routerkit-platform-compatibility.v1.json)
and [firmware ledger](firmware-compatibility.md) remain unchanged; the ledger's
reviewed revision and empty current hardware list are not promoted.

Stronger claims require separately authorized, fresh exact target identity,
protected running/startup state and actual RouterKit parser/verifier checks;
target-side USB EXT4 `/opt`, trusted Entware, pinned Xray/process/loopback and
autostart evidence; an active selected client's domain DNS/HTTPS and direct
unselected path; and scoped native write/readback/save, rollback/idempotence
and reboot recovery where those operations are requested. A healthy service
report does not authorize disruptive testing or reinstallation.

This report does not validate the current JSON importer, Xray 26.11.9, updater,
panel or GUI, and creates no release trust/channel or write authority.
See [dated follow-ups](platform-compatibility.md#17-dated-follow-up-records),
[current architecture](../architecture/overview.md) and the
[independent review](../reviews/pr56-historical-observations.md).
