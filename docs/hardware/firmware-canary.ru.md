# Ограниченный packet аппаратной приёмки firmware

[English](firmware-canary.md) · [Матрица](firmware-compatibility.ru.md) · [Live runbook](../live-install-runbook.ru.md)

[Source-only fault lab и будущие сценарии](canary-fault-harness.ru.md).

Это подготовленная процедура, не аппаратный результат. На 2026-12-01 нет
доступного изолированного canary. Нужны один непродуктивный роутер, отдельный USB
и явно выбранный расходный клиент; до записи определяются management/recovery и
ограниченное окно. Не прошивайте/понижайте production firmware ради полноты
матрицы. Packet не даёт разрешения менять router/USB/components/cloud/client/reboot.

## Сформировать точный packet offline

В рассмотренном checkout на рабочей станции:

```sh
python3 scripts/routerkit_firmware_compatibility.py validate
python3 scripts/routerkit_firmware_compatibility.py packet \
  --model NC-3812 --channel main --display-version 5.1.10 \
  --exact-build 5.01.C.10.0-0 \
  --routerkit-revision 137b4a80acfab48b7ce9687633980ef14f15f96f
```

Пример — кандидат из официального архива, а не выбранное текущее устройство.
Подставьте независимо наблюдённую точную комбинацию. `query` принимает ту же
identity и одну `--operation`; exit 4 означает отсутствие текущего hardware
evidence. Unknown model/version/build/channel/revision не совпадает по префиксу.
Packet содержит prerequisites, acceptance, implementation gate и существующие
owning CLI references для каждой операции. Он ничего не исполняет и не создаёт
receipt. Аргументами владеют CLI help и код; список команд — ссылки этапов, не
unattended script для последовательного запуска.

Поле `evidence` packet указывает датированную source-ревизию и Xray pin;
`matches_reviewed_revision=false` оставляет новый runtime непроверенным. Нельзя
подставлять старый SHA снимка вместо установленной ревизии или понижать устройство
ради ledger. Новое runtime evidence требует отдельного рассмотрения до продвижения
hardware result. CLI нужен полный Git checkout с закреплёнными объектами;
отсутствующее/изменённое evidence даёт ошибку, без fallback к текущим файлам.

Для воспроизводимого извлечения публичных источников сохраните точную официальную
страницу без credentials в приватный файл:

```sh
python3 scripts/routerkit_firmware_compatibility.py import-notes \
  --html-file "$ROUTERKIT_NOTES_HTML" --model NC-3812 --channel main
python3 scripts/routerkit_firmware_compatibility.py import-archive \
  --html-file "$ROUTERKIT_ARCHIVE_HTML" --model NC-3812 --branch 5.01
```

Вывод содержит хеш capture и typed facts. Notes не порождают выдуманный build;
archive filename не порождает Beta label. Рассмотрите model-specific delta
относительно dated ledger; импорт сам по себе не устанавливает поддержку.

## Один preflight и приватное evidence

Ограничьте discovery одним проходом за material state epoch. Предпочитайте точные
typed vendor tools для component/status/startup/reboot/client; затем targeted
CLI/RCI через поддержанный transport. Если нет shell-capable transport целевого
роутера, runtime работа останавливается на `ROUTERKIT_RUNTIME_EXECUTION_REQUIRED`;
нельзя выполнять target `/opt` команды на рабочей станции. Отсутствие official
connector не разрешает Web UI fallback.

Запишите только model, OS family, firmware channel/display/exact build, дату,
точный RouterKit commit, Xray archive/binary identity, architecture, component
states, package versions, intended USB identity и общие resource/boot результаты.
До записи сопоставьте их packet. Получите приватный saved/startup checkpoint и
recovery image именно этого hardware; проверьте получение/хеш. Один раз
зафиксируйте обычные WAN/PPPoE/default route/DNS/LAN/Wi-Fi/management, USB EXT4
на literal `/opt`, trusted `/opt` opkg/Python/curl/OpenSSL, компонент Proxy client
и принятое состояние Xray/autostart/cron/panel. Raw snapshots, profile inputs,
receipt/checkpoint paths и inventory остаются вне public Git с owner-only доступом.
Публичный результат не содержит serial/MAC/hostname/domain, provider config,
секретов, приватных путей или raw output.

Management должен сохраняться независимо от VPN. Format, firmware/components,
cloud enrollment, selected-client movement и reboot требуют конкретного canary
scope. После разрешения продолжайте успешные этапы без повторных подтверждений.
PASS переиспользуется до reboot/component/storage/runtime/drift изменения нужного
epoch. Полный fleet inventory не собирается.

## Порядок приёмки

До panel setup в шаге 4 выполните isolated package prerequisites и accepted
adoption/generation из шага 5 и update guide. Затем шаг 5 проверяет транзакции
при доступной панели. Не запускайте panel setup на unadopted runtime и не
создавайте production authority ради этого prerequisite.

1. **Runtime:** существующие bootstrap → protected JSON source/selection → generator
   → strict plan → preflight/backup → полный candidate install → healthcheck →
   принятый autostart. Проверьте exact current pin, обе settings формы JSON и
   выбранные поддерживаемые transports; зависимости отклоняются до publication.
   При failed healthcheck autostart остаётся выключен. Config install не является
   whole-install boot transaction.
2. **Subscription:** явно configure/enroll protected recurring HTTPS source;
   один enable обновляет/проверяет copied worker. Прочитайте точный schedule/boot
   mode, выполните changed/unchanged refresh и один настоящий scheduler run с
   приватным receipt. Missing/ambiguous identity и candidate failure сохраняют
   старый config. Статический JSON не проходит recurring-refresh acceptance.
3. **Native:** сначала подтвердите точную parser-visible schema наблюдённой
   model/build. В reviewed runtime этого ledger named contract — NC-3812 5.1.5.
   Позднейший [syntax selector 5.1.8](nc3812-netcrazeos-5.1.8.ru.md) не меняет
   датированный ledger и не доказывает tuple. Нерассмотренная комбинация требует
   reviewed contract adaptation и valid/negative fixtures до записи; нельзя подставить старый label ради разрешения операции. Передайте
   protected snapshots и accepted endpoint manifest в
   `routerkit-netcraze-external.py plan/verify`. Исполняйте только resolved delta;
   прочитайте свежий running snapshot, проверьте, сохраните только при разрешении
   verifier, проверьте свежий startup и DNS/domain HTTPS одного selected клиента.
   Exact reuse не пишет/не сохраняет. Восстановите прежнее назначение, проверьте
   Default и unrelated objects.
4. **Panel LAN:** нужны accepted package adoption/generation. Existing setup
   использует явный home address, hidden отдельный password и out-of-band trust
   сертификата. Проверьте отказы и успех TLS/auth/CSRF/Host/Origin, direct и каждый
   профиль, stopped-runtime import refusal, явный interrupted `source.recover`,
   реальные resource peaks и S80 supervision. CrazeDNS не требуется.
5. **Package:** явно ограниченная isolated test authority и reviewed test artifacts
   через existing `update check|plan|adopt|apply|status|rollback`; production
   trust/channel не создаётся. Зафиксируйте signed source commit/pins, tuple hashes
   и принятые init/cron modes. Check/plan не меняют target `/opt`. Проверьте apply,
   повторный apply `UNCHANGED`, rollback, неизменность native state и sequence
   floor. Self-update панели сохраняет detached worker/session/result и загружает
   свежую accepted generation через frozen recovery.
6. **Reboot:** один controlled reboot в принятом scope. Проверьте management,
   обычные WAN/PPPoE/default route/DNS/LAN/Wi-Fi, тот же USB EXT4 `/opt`, trusted
   Entware, exact Xray epoch/loopback ownership/all-profile HTTPS, cron/init modes,
   panel TLS/auth/S80 и порядок S00 → S10/S23 → S80. Выключенные сервисы и
   отсутствовавшие schedules должны остаться выключенными/отсутствующими.
7. **Interruption boundary:** catchable config failure, subscription recovery и
   package precommit/committed recovery — разные операции. Existing synthetic
   tests проверяют SIGKILL/fresh process и supervisor handoff, а не hardware
   power loss. В stock CLI нет deterministic phase-pause/fault-injection API.
   Настоящей precommit/committed USB/boot приёмке нужны отдельно рассмотренные
   isolated fault-test harness/window с наблюдённой durable phase и точной
   instrumented revision. Нельзя редактировать/создавать journal или убивать
   произвольный router PID ради evidence. До реального прогона эти ячейки имеют
   `needs_canary`, даже если обычный reboot прошёл.

Precommit package recovery должна вернуть полный прежний tuple до импорта active
code; committed — завершить новый tuple вперёд с точными schedules и fresh
generation. Проверьте отсутствие второй замены binary после старта recovered
процесса. Boot recovery восстанавливает без старта Xray, затем guarded S23 следует
принятому boot bit. USB loss/corruption не исправляется этим протоколом.

<a id="remote-capability-probe"></a>
## Remote capability probe

Это отдельный optional cloud/domain scope. Текущая remote панель остаётся
`NATIVE_HTTPS_PROXY_HANDOFF`; не выставляйте её наружу при отсутствии origin
enrollment. Один подтверждённый model/build случай доказывает именно его, без
требования проверить каждую модель роутера.

Сначала прочитайте router mode, установленный **Агент облачной службы и CrazeDNS**,
точную firmware eligibility после cloud change 2026-11-19 и документированные
native `ip http proxy` capabilities. Proxy client не относится к webapp пути.
Для NC-3812 собственный CLI 5.1 документирует read-only `show ip http proxy`, `force-host`, `force-origin` (с 5.00), `preserve-origin`, native `auth` (default off) и `upstream https`. Не вводите `ip http proxy NAME` при discovery: команда может создать объект. До configuration command подтвердите exact target contract. Read/save checkpoints берутся один раз; ради inspection не включаются
cloud, DNS, forwarding или firewall.

При отдельном optional scope используйте disposable authenticated HTTPS test
upstream без настоящих секретов, а не панель. Зафиксируйте native upstream
HTTP/HTTPS, CA/name validation, auth/security level и preserve-host. Проверьте
успех trusted сертификата и отказ неверного/untrusted. Наблюдайте реальные
Host/Origin на test upstream; подтвердите обязательность native authorization,
безопасные cookies/CSRF и отсутствие авторизации по поддельным forwarded-user
headers. Для каждого native delta: read-before-write → exact read-back → verified
save → saved-state verification → functional HTTPS → exact removal/recovery.
Если native tooling не выражает операцию, запишите точный transport gap;
никакого browser или непроверенного CLI fallback.

Самой панели по-прежнему нужны reviewed external Host/Origin enrollment, её
собственная auth, TLS upstream trust и полные login/POST tests. Переписанного Host
недостаточно для fixed LAN Origin. Сохраните handoff: успех test HTTPS upstream
не превращает текущую remote панель в доступную функцию и не разрешает большую
remote-access реализацию в рамках firmware-исследования.

## Остановка, откат и отчёт

Остановитесь при ambiguous target/storage, artifact/hash/version failure, unknown
contract, потере `/opt`/management/обычной сети, unsafe pending state или read-back
mismatch. Не сохраняйте silent no-op/несовпавший native результат. Используйте
owning reverse delta/verifier; при unproven recovery (exit 3) сохраните checkpoint.
Не удаляйте journals, не восстанавливайте startup от другой модели и не включайте
transparent proxy workaround.

Для каждой операции укажите PASS/FAIL/SKIPPED/needs-canary, наблюдённую комбинацию,
дату, точные source/artifact, evidence kind, принятый scope и ограничения. Source
hash, fixture PASS, packet, loopback-only probe или прежний runtime не повышают
статус непроверенной операции. Публикуется только рассмотренное обезличенное
evidence; private raw records/checkpoints сохраняются до независимой проверки
recovery и cleanup.
