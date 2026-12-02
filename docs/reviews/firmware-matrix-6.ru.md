# Независимое ревью PR #64 — 2026-12-02

[English](firmware-matrix-6.md) · [PR #64](https://github.com/AlexMyln/netcraze-xray-routerkit/pull/64)

Проверен исходный head `27c538d`; принятый main `81a62d9` включён без переписывания
истории. Конфликты разрешены с сохранением firmware guidance и desktop-контракта/
roadmap пункта 6.1. Матрица сохраняет vendor snapshot 2026-12-01 и рассмотренный
runtime `137b4a8`; новые исходники не переименованы в старый проверенный прогон.

| Замечание | Исправление |
|---|---|
| Незнакомый заголовок release пропускался, оставляя старую версию "current" | Неизвестные NDMS headings отклоняются до частичного извлечения; unknown dates/builds сохраняются. |
| Capability handoff учитывался только для remote panel | Gate применяется ко всем операциям. Hardware rows не могут переопределить отсутствие реализации или непринятый native contract. |
| Нижняя граница firmware проверялась только по LTS label | Граница 5.1.5 действует независимо от channel; переименование старой сборки не разрешает её продвижение. |
| Хеши репозиторных источников и Xray pin проверялись только структурно | CLI проверяет immutable Git blobs в явных evidence-ревизиях и Xray manifest рассмотренного runtime. Current hardware rows связывают archive hash. Отсутствующий/изменённый report даёт отказ; публикация report и проверенный runtime — разные коммиты. |

Все четыре начальных regression воспроизвели ошибку до исправления. Исправленный
focused suite содержит 24 теста, включая подмену настоящим Git replacement ref:
replacement refs не меняют закреплённые evidence bytes. Независимо сверены все 107 хешей внешних
источников с сохранёнными публичными captures, воспроизведены 27 release-note
страниц и проверены выбранные archive facts по сохранённым индексам. Более старые
archive entries вне scope намеренно исключены. Firmware images не скачивались
и не исполнялись.

Дополнение по CI: один Windows push run исчерпал общий 180-секундный бюджет
desktop-тестов при повторном вызове PowerShell для шлюза очередного synthetic
окна. GUI fixtures теперь задают фиксированную пустую подсказку адреса; адрес
тестового роутера они и раньше вводили явно. Smoke собранного приложения сохраняет
обычное OS discovery. Product code, target guards и timeouts не ослаблены.
Следующий более медленный Windows run снова достиг общего таймера, продолжая
успешные тесты. Диагностический watchdog на 180 секунд теперь сбрасывается для
каждого теста; существующий пятиминутный лимит всего CI-шага сохранён.

Финальные owning tests и exact-head/main CI указаны в PR. Frozen control-v1,
исторический platform manifest и существующие runtime/native write gates не
изменены. Все 16 пользовательских копий остаются untracked и вне публикации.

Аппаратная приёмка по решению оператора остаётся открытой: роутера/стенда нет,
подключений к устройствам не было. Публичный массив `hardware` остаётся пустым.
In-memory shape tests не являются принятыми reports. Production trust/channel,
firmware/component/cloud changes, recurring jobs и пункт 7 не provisioned.
