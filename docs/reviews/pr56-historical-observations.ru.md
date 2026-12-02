# Независимое review исторических данных PR #56 — 2026-12-03

[English](pr56-historical-observations.md) · [PR #56](https://github.com/AlexMyln/netcraze-xray-routerkit/pull/56)

Исходный head `74303a0dca8370e9c9666a54ebdd5358ef8542ce` проверен относительно
source candidate PR #57 `685e8dfa36f22c8bfa80ca30aeeb21061da5fc88`.
В этом дереве нет резюме 5.1.6. Его полезно сохранить как датированный контекст;
оно не обосновывает новый software contract или hardware claim. Изменяется
только документация; действий на роутере не выполнялось.

## Findings и исправления

| Finding | Исправление |
|---|---|
| 5.1.6 названа последним наблюдением | Отдельно перечислены датированные 5.1.5, 5.1.6, 5.1.8 и позднейшая subscription record; неизвестные display/channel не выводятся из общего build |
| 5.1.5 названа единственным текущим контрактом | Описаны exact syntax selectors 5.1.5/5.1.8, legacy default и отсутствие selector 5.1.6 |
| Историческое сравнение коммитов выглядело независимо воспроизводимым | IDs и заявленные пять коммитов сохранены как attributed claims; оба старых Git objects отсутствуют в checkout; прямые commit/compare links убраны, mapping не выдуман |
| Provenance исходного отчёта неясен | Уточнено использование публичного PR summary; исходные report hash/raw response и installed runtime revision не сохранены |
| Точные client inventory counts избыточны | Counts/identities удалены; сохранена только неактивность selected клиента как граница traffic evidence |

Исторические 14 офлайн-тестов остаются приписанными старому checkout. Они не
подтверждают current code или 5.1.6 runtime/native behavior. Python 3.14.7 —
software-check environment, а не proof target Entware Python.

## Проверки и границы

Platform/firmware документы проверяются существующими validators и regression
suites; проверяются local links/whitespace, точный delta из шести docs-файлов,
затем publication guard по committed head и отдельный candidate/report scan.
Точные totals, head и CI links записываются в PR description после публикации.

Code, tests, schemas, оба датированных JSON manifest, Xray pin, frozen control и
release authority не меняются относительно PR #57. Synthetic fixture, current
hardware row и путь apply на 5.1.6 не добавляются. Current JSON/Xray/update/panel/
GUI acceptance остаётся вне заявленных чтений. Integration/closure — отдельное
решение координатора.
