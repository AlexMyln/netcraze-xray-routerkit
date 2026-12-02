# Независимое review native contract PR #57 — 2026-12-03

[English](pr57-native-contract.md) · [PR #57](https://github.com/AlexMyln/netcraze-xray-routerkit/pull/57)

Проверен исходный head `e85a99b9330c092811efbefa2b4e8c8852bd7715` относительно main
`3837d65de7eb8eae50480d1642aed6aa502a9f55`. Изменение не дублируется main: там
native CLI, external packets и live-install schemas принимают только 5.1.5.
Точный selector native syntax/transaction 5.1.8 полезен как source change.
Аппаратного стенда нет; действий на роутере не выполнялось.

## Findings и исправления

- Ветка предшествует JSON-only profiles, текущему Xray, update/panel и desktop.
  Выполнен merge main без переписывания опубликованной истории; четыре docs
  conflicts разрешены с сохранением текущих guides, нового точного selector и
  legacy default.
- Исходный fixture — реконструкция описанного синтаксиса, не сохранённый capture.
  В PR нет исходного capture/hash и точной revision установленного RouterKit.
  Уточнены attribution и границы; исторические descriptions заменены примерами.
  LF/CRLF equality доказывает только parsing. Сообщение оператора о reboot
  сохранено с attribution, без утверждения о target-side proof.
- Общее «software support» можно ошибочно принять за текущую installation
  acceptance. RU/EN формулировки сужены до native syntax/transactions. Датированные
  firmware ledger и platform manifest сохранены. Identifier 5.1.8 не добавляет
  hardware rows и не разрешает desktop/native writes.

## Проверка consumers

| Owner | Результат |
|---|---|
| Native CLI/core | Allowlist из двух точных значений; public apply требует explicit contract; default 5.1.5 |
| External planner/verifier | Contract связан с fingerprint packet; explicit verify должен совпадать; fresh readback/save/rollback/Default guards сохранены |
| Live-install | Contract связан с intent/receipt; чужие discovery/runtime evidence и external packet отклоняются до продвижения |
| Home/panel | Общий semantic parser/planner, legacy packet default сохранён; новой firmware selection/acceptance нет |
| Registered-client identity | Отдельный строгий parser, без определения firmware support |
| Firmware evidence | Runtime ledger `137b4a8`, hardware пуст и legacy exact native identity сохранены; текущий allowlist не импортируется |
| Desktop seed/native | Отдельные signature/pins, exact firmware tuple и per-operation acceptance; пустая acceptance запрещает writes |
| Frozen dispatcher | Control-v1 bytes, ABI и dispatch trust не менялись |

## Проверки и оставшиеся границы

Regression coverage проверяет оба exact selector и отклонение unknown/version-
prefix/cross-contract inputs. Реконструированный пример проверен на отказ
readback при drift upstream/protocol/enabled/auth/policy/client. Отдельные
firmware/seed тесты доказывают, что syntax acceptance не даёт hardware acceptance
и не обходит exact identity. Существующие home/panel/update/desktop тесты относятся
к их собственным source/synthetic contracts.

Точные локальные totals, committed head и CI URLs записываются в PR description
после проверки. Тесты/CI не подтверждают native writes, клиентский traffic,
reboot/rollback, current Xray/JSON, package/panel/GUI hardware acceptance.
Integration/closure остаётся решением независимого координатора.
