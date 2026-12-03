# Manual upstream metadata drift check

[Русский](upstream-check.ru.md)

Run from a clean, full Git checkout using Python 3.8 or later:

```sh
python3 -m unittest tests.test_upstream_check -v
python3 tools/maintenance/upstream_check.py --output upstream-report.json
```

The output must not exist; paths resolving beneath `/opt` are rejected. It is created with mode 0600 using a pinned directory descriptor. Every ancestor must be a real directory; symlink ancestors are rejected, including harmless aliases such as some systems’ temporary-directory paths. Platforms without no-follow directory descriptors can use stdout only. Omit `--output` for
sanitized JSON on stdout; `--model NC-3812` limits firmware sources to that model.
There is no custom URL, credential, router transport, fixture or bypass option.
No raw response cache is written. Keep any independently captured pages private.
Do not add reports to Git. Exit **0** means compared metadata is unchanged within
the report's scope, **2** means unverified evidence/error, **3** means review is
required. A failure never means up to date. `checks` preserves partial results
when another source fails. Nothing installs, updates a pin, edits a ledger or
creates a PR, issue, comment, notification or release.

The fixed official XTLS/Xray-core API sources are the pinned tag, latest stable
release and first 20 recent published releases. The latter is explicitly a
bounded window, not complete historical/prerelease discovery. Strict numeric
`vMAJOR.MINOR.PATCH` identities, draft/prerelease flags and the exact arm64 ZIP
and `.dgst` asset URLs are checked. Unknown tag forms fail closed. A lower latest
stable identity is `rollback_needs_review`, never an upgrade. Missing, duplicate,
unuploaded or misbound artifacts are unverified. A supplied SHA-256 metadata
digest must match the current pin on its pinned release. Metadata/digests do
**not** verify archive bytes: `archive_verified=false` always. A future pin
change still needs exact archive hash, semantic version and extraction checks.

Firmware checks reuse `scripts/routerkit_firmware_compatibility.py` extraction
and validation. The fixed allowlist is the existing dated ledger's model-specific
Main/Preview/Dev release-note URLs and firmware archive indexes (including its
inventoried LTS indexes). Default scope is its nine source-reviewed candidates,
not all current/future Netcraze products, new branches or live update offers.
The ledger facts are a reviewed subset of the captured source. Parsing and schema
checks always run first. If the observed body has exactly the recorded source
SHA-256 and agrees with reviewed facts/current heading, the result is `unchanged`
within `comparison_scope=reviewed_metadata`; already-present entries outside that
subset are not drift. `baseline_reviewed_count`, `matched_reviewed_count`,
`observed_count` and `outside_reviewed_count` keep that coverage explicit. Unknown
schema or contradictory reviewed facts remain unverified even with a matching hash.

For changed bodies, the tool reports added/removed exact facts and changed current
headings. `added_semantics=newly_observed_facts_not_publication_time` means additions
are relative to the reviewed subset: they may be historical facts already present
on the old page, not newly published releases. `source_bytes_unchanged=false` alone
does not prove a metadata change when all compared facts are equal. A changed
current heading/date or missing reviewed fact still requires review. A new
firmware identity is only `candidate_for_review`. Model/channel/display/build
remain separate: absent filename display labels stay null, and no build prefix,
alias or adjacent note supplies a missing correspondence. Unknown headings,
model/channel identities or archive aliases produce unverified evidence. The
NC-3812 Main page observed on 2026-12-03 also has exact decorative h3 headings
`What’s new?` before the first release and `Important` between 5.1.9 and 5.1.8.
Only those names, model/channel and structural positions are accepted; arbitrary
new headings remain unverified. Older newly inventoried facts are candidates for
review, not upgrade recommendations.

The report binds current repository revision, pin hash and the dated ledger's
own revision/date. Ledger bytes come from canonical Git blobs and pass the owning
validator. Before emission, a bounded offline revalidation checks HEAD, tracked
source state and exact canonical ledger/pin bytes again. Drift produces an
unverified error and no report file, rather than an unchanged report. Merging source does not extend that ledger's acceptance.
`hardware=not_tested`, `write_authorized=false`, `remote_configured=false` remain
explicit. There is no live device discovery, remote executor or hardware
acceptance. The checker lives under `tools/maintenance`; tests prove its source,
workflow, docs and fixtures are excluded by both runtime package and portable
GUI payload allowlists.

Every run is limited to 64 requests, 3 MiB per body, 96 MiB total reserved body
budget, 8 seconds per request and 180 seconds overall. There are no retries and
zero redirects; a changed official URL needs source review. Requests are GET
only, proxy/auth/cookie free, using RouterKit's existing bounded resolver,
public-address validation, pinned peer and normal hostname/certificate TLS.
No HTTP bodies, exception text or local paths enter the fixed public report.
Rate limits, HTTP errors, TLS/DNS failures and incomplete/oversized responses
produce unverified results without loosening any gate.

The separate **Manual upstream metadata check** GitHub Actions workflow is
`workflow_dispatch` only with `contents: read`. Select it manually after merging;
no schedule or push polling is enabled. It runs offline tests and the exact-head
publication guard, then scans the candidate JSON before uploading only that
report for seven days. Drift or unverified evidence makes the workflow fail for
manual review; it performs no notification, publication or pin update.

Protocol references reviewed on 2026-12-03:
[GitHub releases REST API](https://docs.github.com/en/rest/releases/releases)
(public unauthenticated GETs and asset identities),
[pinned Xray release](https://github.com/XTLS/Xray-core/releases/tag/v26.11.9),
[NC-3812 Main notes](https://support.netcraze.ru/hopper-se/nc-3812/en/46907-latest-main-release.html),
[NC-3812 5.02 archive](https://osvault.netcraze.ru/NC-3812/5.02/).
The complete fixed firmware URL set and baseline retrieval dates are in the
[dated ledger](../hardware/routerkit-firmware-compatibility.v1.json).
A new run's actual observation date, hashes and URLs belong to its report;
synthetic fixtures do not establish current upstream state.
