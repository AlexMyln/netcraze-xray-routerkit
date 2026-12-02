# Independent PR #64 review — 2026-12-02

[Русский](firmware-matrix-6.ru.md) · [PR #64](https://github.com/AlexMyln/netcraze-xray-routerkit/pull/64)

Reviewed original head `27c538d` and integrated accepted main `81a62d9` without
rewriting history. Conflicts preserve both the firmware guidance and item 6.1's
desktop contract/roadmap. The source matrix keeps its original 2026-12-01 vendor
snapshot and reviewed runtime `137b4a8`; newer code is not relabelled as that run.

| Finding | Correction |
|---|---|
| An unknown release heading could be skipped, leaving an older version "current" | Reject unrecognised NDMS headings before emitting any partial extraction; retain unknown dates/builds. |
| Only the remote-panel special case enforced a capability handoff | Every operation respects capability/unknown exact-contract gates. Current hardware rows cannot override unimplemented or unenrolled native operations. |
| The lower firmware scope was checked only through the LTS label | Enforce the 5.1.5 lower bound independently of channel; a relabelled old build cannot be promoted. |
| Repository source hashes and the Xray pin were only structurally validated | CLI checks immutable Git blobs at explicit evidence revisions and the reviewed runtime's Xray manifest. Current hardware rows bind the archive hash. Missing/tampered reports fail closed; publication and tested-runtime commits remain distinct. |

All four initial regressions failed before correction. The corrected focused
suite contains 24 tests, including an actual Git replacement-ref substitution
test: replacement refs cannot change pinned evidence bytes. Independently matched all 107 external source hashes
against retained public captures, reproduced 27 release-note pages, and checked
selected archive facts against their captured indexes. Older out-of-scope archive
entries remain deliberately excluded. No firmware image was downloaded or run.

CI follow-up: one Windows push run exhausted the aggregate 180-second desktop
test budget while another synthetic window repeated host PowerShell gateway
discovery. Synthetic GUI fixtures now use a fixed empty address hint; they
already supply explicit test-router addresses. The real packaged-window smoke
still executes ordinary OS discovery. No product code, target guard or timeout
was changed. A subsequent slower Windows run again reached the aggregate timer
while making progress. The 180-second diagnostic watchdog now resets for each
test; the workflow's existing five-minute complete-step limit is unchanged.

Final owning tests and exact-head/main CI are linked on the PR. Frozen control-v1,
the historical platform manifest and existing runtime/native write gates remain
unchanged. All 16 operator copies remain untracked and excluded from publication.

Hardware acceptance remains open by operator instruction: no router/stand is
available and none was contacted. The published `hardware` array remains empty.
In-memory shape tests are not accepted reports. No production trust/channel,
firmware/component/cloud change, recurring job or roadmap item 7 is provisioned.
