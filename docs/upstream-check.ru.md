# Ручная проверка изменений upstream metadata

[English](upstream-check.md)

Запуск из чистого полного Git checkout с Python 3.8 или новее:

```sh
python3 -m unittest tests.test_upstream_check -v
python3 tools/maintenance/upstream_check.py --output upstream-report.json
```

Выходной файл не должен существовать; пути внутри `/opt` запрещены; создаётся с режимом 0600 через закреплённый directory fd. Все родительские компоненты должны быть настоящими каталогами: symlink ancestors запрещены, включая обычные aliases временных каталогов на некоторых системах. На платформах без no-follow directory fd доступен только stdout. Без `--output`
санитизированный JSON поступает в stdout. `--model NC-3812` ограничивает firmware
источники одной моделью. Произвольных URL, credentials, router transport, fixture
или bypass options нет. Raw cache не сохраняется; отдельно полученные страницы
держите приватно. Не добавляйте отчёты в Git. Exit **0** означает отсутствие
изменений сравниваемых metadata в указанной области, **2** — unverified/ошибка,
**3** — требуется review. Ошибка не означает up to date. `checks` сохраняет
частичные результаты при сбое другого источника. Утилита ничего не устанавливает,
не меняет pin/ledger, не создаёт PR/issues/comments/notifications/releases.

Фиксированные официальные API XTLS/Xray-core: pinned tag, latest stable и первые
20 опубликованных releases. Последний источник — ограниченное окно, а не полная
история или обнаружение всех prereleases. Строго проверяются числовой тег
`vMAJOR.MINOR.PATCH`, draft/prerelease и точные URL arm64 ZIP и `.dgst`. Неизвестная
форма тега закрывает проверку. Более низкий latest stable — `rollback_needs_review`,
не upgrade. Отсутствующие, повторные, не uploaded или неверно привязанные artifacts
дают unverified. Если pinned release содержит SHA-256 digest metadata, он должен
совпасть с pin. Metadata/digest не проверяют байты архива: `archive_verified=false`
всегда. Смена pin по-прежнему требует exact archive hash/version/extraction gates.

Firmware использует extraction/validation владельца
`scripts/routerkit_firmware_compatibility.py`. Фиксированный allowlist — имеющиеся
в датированном ledger model-specific Main/Preview/Dev notes и archive indexes,
включая учтённые LTS. По умолчанию проверяются девять source-reviewed кандидатов;
это не все будущие/текущие продукты Netcraze, новые ветки или live update offers.
Факты ledger — reviewed subset сохранённого источника. Parsing/schema проверки
всегда выполняются первыми. Если SHA-256 наблюдённого body точно совпадает с
записанным источником и reviewed facts/current heading согласованы, результат —
`unchanged` в `comparison_scope=reviewed_metadata`; уже существовавшие записи вне
subset не считаются drift. Поля `baseline_reviewed_count`, `matched_reviewed_count`,
`observed_count`, `outside_reviewed_count` явно показывают границы обзора.
Неизвестная schema или противоречие reviewed facts остаются unverified даже при
совпадении hash.

Для изменившегося body отчёт показывает добавленные/исчезнувшие точные факты и
изменение текущего heading. `added_semantics=newly_observed_facts_not_publication_time`
означает additions относительно reviewed subset: это могут быть исторические
факты, уже имевшиеся на старой странице, а не недавно опубликованные релизы.
Само `source_bytes_unchanged=false` не доказывает metadata drift при равенстве всех
сравниваемых фактов. Изменённые current heading/date и исчезнувший reviewed fact
по-прежнему требуют review.
Новая запись — только `candidate_for_review`. Model/channel/display/build остаются
раздельными: неизвестный display в filename остаётся null. Build prefix, alias или
соседний label не создаёт соответствие. Неизвестные headings, model/channel или
archive aliases дают unverified. В Main notes NC-3812 от 2026-12-03 наблюдались
декоративные h3 `What’s new?` перед первым релизом и `Important` между 5.1.9
и 5.1.8. Допущены только эти точные имена, model/channel и структурные позиции;
произвольные новые headings остаются unverified. Впервые учтённые старые факты —
кандидаты для review, не рекомендации upgrade.

Отчёт связывает текущую repository revision и hash pin с собственной revision/date
датированного ledger. Ledger читается из canonical Git blobs и проходит owning
validator. Перед выводом bounded offline revalidation повторно проверяет HEAD,
tracked source state и точные canonical ledger/pin bytes. Drift даёт unverified
и не создаёт report file вместо записи unchanged. Merge исходников не расширяет
приёмку ledger.
`hardware=not_tested`, `write_authorized=false`, `remote_configured=false` явные.
Live device discovery, native remote executor и аппаратной приёмки нет. Исходник
в `tools/maintenance`; тесты отдельно проверяют исключение checker/workflow/docs/
fixtures из runtime package и portable GUI payload allowlists.

Лимиты: 64 запроса, 3 MiB на body, 96 MiB суммарного резервируемого body budget,
8 секунд на запрос, 180 секунд на запуск. Retry нет, redirects запрещены; смена
официального URL требует source review. Только GET без proxy/auth/cookies;
используются bounded DNS, public address validation, pinned peer и обычная
hostname/certificate TLS проверка RouterKit. Raw body, exceptions и локальные пути
не попадают в публичные фиксированные поля. Rate limit, HTTP/TLS/DNS errors,
неполный или слишком большой ответ дают unverified без ослабления gates.

Отдельный GitHub Actions workflow **Manual upstream metadata check** запускается
только через `workflow_dispatch`, имеет `contents: read`. После merge выберите его
вручную. Расписание и polling при push отсутствуют. Сначала offline tests и
publication guard точного head, затем candidate scan JSON и upload только отчёта
на семь дней. Drift/unverified завершают workflow ошибкой для ручного review;
notifications, publication и обновления pins не выполняются.

Protocol references проверены 2026-12-03:
[GitHub releases REST API](https://docs.github.com/en/rest/releases/releases)
(public unauthenticated GET и asset identity),
[pinned Xray release](https://github.com/XTLS/Xray-core/releases/tag/v26.11.9),
[NC-3812 Main notes](https://support.netcraze.ru/hopper-se/nc-3812/en/46907-latest-main-release.html),
[NC-3812 archive 5.02](https://osvault.netcraze.ru/NC-3812/5.02/).
Полный фиксированный набор firmware URL и исходные даты получения — в
[датированном ledger](../hardware/routerkit-firmware-compatibility.v1.json).
Реальные дата наблюдения/hash/URL нового запуска принадлежат его отчёту;
synthetic fixtures не доказывают актуальное upstream состояние.
