# PR #56 independent historical-evidence review — 2026-12-03

[Русский](pr56-historical-observations.ru.md) · [PR #56](https://github.com/AlexMyln/netcraze-xray-routerkit/pull/56)

Original head `74303a0dca8370e9c9666a54ebdd5358ef8542ce` was reviewed against
the accepted-source candidate for PR #57, `685e8dfa36f22c8bfa80ca30aeeb21061da5fc88`.
The 5.1.6 summary is not present in that source tree. Retaining it is useful as
dated context; it does not justify a new software contract or hardware claim.
This change adds documentation only. No router operation was performed.

## Findings and corrections

| Finding | Correction |
|---|---|
| 5.1.6 was called the latest observation | List dated 5.1.5, 5.1.6, 5.1.8 and later subscription records separately; do not infer missing display/channel from a shared build |
| 5.1.5 was described as the sole current contract | Describe current exact 5.1.5/5.1.8 syntax selectors, legacy default and the continuing absence of a 5.1.6 selector |
| Historical commit comparison appeared independently reproducible | Retain recorded IDs and the reported five-commit gap as attributed claims; both old Git objects are absent from this checkout; remove direct commit/compare links and do not invent mappings |
| Original report provenance was unclear | State that this review uses the public PR summary; no original report hash/raw response or installed runtime revision is retained |
| Exact client inventory counts were unnecessary | Remove counts/identities; retain only the inactive selected-client boundary needed to assess traffic evidence |

The 14 historical offline tests remain attributed to the reported older checkout.
They cannot validate current code or 5.1.6 runtime/native behavior. Reported Python
3.14.7 is a software-check environment, not proof of target Entware Python.

## Validation and limits

Validate the platform and firmware documents with their existing validators and
regression suites, check local links/whitespace, verify the exact six-file
documentation delta, then run the exact committed-head publication guard and a
separate candidate/report scan. Exact totals, head and CI links are recorded in
the PR description after publication.

Code, tests, schemas, both dated JSON manifests, Xray pin, frozen control and
release authority remain unchanged relative to PR #57. No synthetic fixture,
current hardware row or 5.1.6 apply path is added. Current JSON/Xray/update/panel/
GUI acceptance remains outside these reported reads. Integration/closure is an
independent coordinator decision.
