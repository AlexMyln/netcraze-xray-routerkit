# NC-3812 / NetcrazeOS 5.1.6: историческое резюме read-only отчёта

Заявленная дата наблюдения: **2026-09-30** (Europe/Samara, UTC+04).
Независимое docs review: **2026-12-03** относительно head PR #57 `685e8df`.
[English](nc3812-netcrazeos-5.1.6-readonly-observation.md).

## Источник и provenance

Исходный [PR #56](https://github.com/AlexMyln/netcraze-xray-routerkit/pull/56)
содержит обезличенное резюме, приписанное переданному оператором файлу
`RouterKit-5.1.6-readonly-report.md`. Это review читает публичное резюме;
оно не является независимым запуском на устройстве или проверкой подлинности
исходного отчёта. В PR нет raw response fixture, hash исходного отчёта или
revision установленного RouterKit. Эти факты остаются неизвестными.

Резюме сообщает об одном Hopper SE **NC-3812**, display **5.1.6**, точном build
**`5.01.C.6.0-1`**, прочитанном с устройства, и строке канала **stable**. Это
не устанавливает normalized channel mapping или текущий firmware tuple.

Заявленный checkout software-проверок — `6e416de00a201e65b05ef7358b8f4d369f092665`;
отдельное source review называло `084a42fbce13997948b9586ac8c2a9b684a03742`.
Исходное резюме описывало разницу в пять коммитов с более поздними external
transport/live-install changes. Это исторически записанные IDs; их Git objects
отсутствуют в текущем checkout. Это review не повторяет сравнение и не выдумывает
переписанные equivalents. См. [очистку публичной истории](../public-data-hygiene.ru.md).
Python 3.14.7 относится к заявленному software-check environment, а не к
доказанному Entware Python или revision runtime цели.

## Ограниченный метод и заявленные наблюдения

В резюме описаны typed MCP reads и одиночные `cli_show`, проверенные через
доступный тогда helper `kb_command`. Заявлено отсутствие native configuration
writes, `cli`/`cli_batch`, браузера/SSH, полного configuration capture, активных
HTTP/DNS-проб, изменений служб/firmware и reboot. Эти исторические имена tools
не заменяют текущий execution contract RouterKit.

| Заявленное наблюдение | Указанное чтение | Граница |
|---|---|---|
| Model/build и доступность управления | Device inventory/info, `show version`, availability status | Один отчёт об одном устройстве |
| WAN/LAN подняты, обычный default route через PPPoE | Internet/interface status | Нет сопоставимого before-update snapshot; неизменность не доказана |
| Proxy component и три Proxy-интерфейса присутствуют, remote endpoints на loopback | Component/interface status | SOCKS protocol, exact ports и владение Xray listeners не доказаны |
| У каждой описанной policy IPv4/IPv6 default routes через свой Proxy | Policy status | Есть другие service routes; это не running-config parser или traffic proof |
| Назначенный VPN-клиент был неактивен | Assignment status | Нет DNS/HTTPS активного selected клиента и proof intended scope/Default contents |
| HTTPS DNS настроен для System и policies | `show dns-proxy` | Конфигурация не доказывает успешность или policy-reachable DNS |
| USB и storage/opkg components присутствуют | USB/component status | Filesystem, literal `/opt`, trusted Entware и Xray не доказаны |

Сообщение оператора о работающем сервисе остаётся attributed user testimony.
Идентификаторы клиентов, inventory counts, адреса, raw configs и приватные пути
исключены. Таблица — резюме утверждений, а не сохранённые live evidence.

## Исторические офлайн-проверки

Исходное резюме сообщает об успешном platform validator. Первая команда из
пяти модулей не импортировала отсутствовавшие тогда external/live-install
модули; повтор трёх существовавших native modules дал **14 тестов PASS**.
Заявлено отсутствие tracked source changes. Эти результаты относятся к старому
checkout и не подтверждают current source, JSON/Xray или поведение устройства.
Import mismatch не является установленным firmware defect.

## Текущая граница

В пределах своих чтений резюме не определило конкретный несовместимый ответ.
Без raw configuration или fixture оно не устанавливает RouterKit parser
compatibility, exact semantic reuse и необходимость code fix. Документ не
добавляет code, test, schema, firmware row или supported selector.

Текущие native syntax/transaction identifiers — `nc3812-netcrazeos-5.1.5`
и явно выбираемый `nc3812-netcrazeos-5.1.8`; legacy default — 5.1.5.
**Selector 5.1.6 отсутствует.** Нельзя выдавать это устройство за 5.1.5 или
5.1.8 ради apply. [Запись 5.1.8](nc3812-netcrazeos-5.1.8.ru.md) — более поздний
исторический материал, а не validation 5.1.6. [Датированный platform manifest](../../hardware/routerkit-platform-compatibility.v1.json)
и [firmware ledger](firmware-compatibility.ru.md) не меняются; reviewed revision
ledger и пустой current hardware list не повышаются до приёмки.

Более сильные утверждения требуют отдельно разрешённых свежих exact target
identity, protected running/startup state и actual RouterKit parser/verifier;
target-side evidence USB EXT4 `/opt`, trusted Entware, pinned Xray/process/
loopback/autostart; domain DNS/HTTPS активного selected клиента и direct path
невыбранных; scoped native write/readback/save, rollback/idempotence и reboot
recovery, если эти операции запрошены. Сообщение о здоровом сервисе не разрешает
вмешивающиеся проверки или переустановку.

Этот отчёт не подтверждает текущие JSON importer, Xray 26.11.9, updater,
panel или GUI и не создаёт release trust/channel либо write authority.
См. [датированные записи](platform-compatibility.ru.md#17-датированные-последующие-записи),
[текущую архитектуру](../architecture/overview.ru.md) и
[независимое review](../reviews/pr56-historical-observations.ru.md).
