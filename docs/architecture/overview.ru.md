# Текущая архитектура и ограничения

[English](overview.md) · [Документация](../README.ru.md)

Эта страница описывает владельцев текущего source и оставшиеся gates приёмки. Реализованное поведение отделено от [следующих этапов](../roadmap.ru.md); новая аппаратная приёмка не заявляется.

[Package updater](update-transaction.ru.md) добавляет authenticated release metadata, immutable runtime generations, общий mutation lock и stable recovery до imports/boot. Гарантии относятся к adopted package transactions; старые install/bootstrap/subscription ниже сохраняют более узкие rollback boundaries. Production channel и новая аппаратная приёмка не предоставляются.

## Данные и выполнение

```text
защищённый JSON/HTTPS source
  -> profile-source resolver/parser и явный выбор
  -> приватный input генератора
  -> 03_inbounds.json + 04_outbounds.json + 05_routing.json
  -> strict plan -> optional pinned bootstrap -> preflight -> backup
  -> проверка полного candidate -> публикация configs/init -> runtime verification
  -> healthcheck -> optional autostart enable

127.0.0.1 SOCKS -> native Proxy -> native policy -> выбранный зарегистрированный клиент

защищённый регулярный HTTPS source + точные привязки JSON identity
  -> cron worker на роутере -> staged outbound update -> runtime/HTTPS checks
```

Owner-only `routerkit.local-endpoints.v1`, создаваемый генератором, содержит только RouterKit slots/labels, loopback ports и protocol. Это детерминированный input native planner, а не подписка или инвентаризация клиентов.

| Компонент | Чем управляет | Чего не доказывает/не делает |
|---|---|---|
| `routerkit.py setup` | Защищённый source/reuse, private generation, strict plan и явные router stages | Native policy apply и приёмка выбранного клиента |
| `routerkit_bootstrap_apply.py` | Недостающие фиксированные prerequisites, pinned archive/hash/version, замена/откат binary | Restart runtime, проверка трафика, обновление всего RouterKit |
| `routerkit_install.py` | Полный candidate, сохранённые direct rules, публикация configs/init, проверенный start/restart | Замена binary, native policy writes, автоматическое power-loss recovery |
| `routerkit_healthcheck.py` | Настроенные профили, identity процесса/socket ownership, direct и per-profile HTTPS | Native assignment, реальный клиент либо reboot |
| `routerkit_autostart.py` | Init modes, проверенный launcher и строгая runtime verification | Reboot роутера или native policies |
| `routerkit_subscription.py` | Source/bindings, outbound-only refresh, копия worker, cron и recovery одной предыдущей версии | Upgrade RouterKit/Xray/firmware |
| Native planner/adapters | Точные reuse/conflict/delta и проверка read-back/save | Разрешение выбрать лишних клиентов либо менять Default |
| `live-install` | Ограниченный stage receipt, runtime locus, evidence, handoff и финальные gates | Отсутствующие transport capabilities либо неявный `/opt` рабочей станции |

## Профили и граница JSON

Текущий ввод — JSON-only: независимые VLESS outbounds, ограниченные Xray configs либо массивы этих документов. Прежний `vnext` и flat settings принимаются вместе. Поддерживаемые settings/streamSettings сохраняются, включая TCP/`raw`, TLS/Reality и XHTTP. Source inbounds/routing/DNS и неподдерживаемые proxy/file dependencies явно отклоняются. Local listeners/rules/bindings принадлежат RouterKit. См. [точную границу и миграцию](../json-profiles.ru.md). URI/text/Base64 и legacy wizard удалены.

Локальных slots от одного до трёх. Общий runtime parser отклоняет неверные/дублирующиеся slots, неподдерживаемые порты и SOCKS не на `127.0.0.1`. Core, autostart, healthcheck и скопированный bundle подписки используют общий FD scanner: до 4096 entries, fail closed при превышении bound либо недоступном ownership evidence. CLI monkeypatch не нужен.

## Установка и границы отката

Installer копирует дополнительные существующие fragments в неопубликованный private candidate, заменяет там три generated fragments и восстанавливает persistent direct overrides через routing module. Полный `xray run -test` выполняется до записи активных configs/init. Перед публикацией проверяется drift активных configs/init. При ошибке публикации/start выполняется попытка восстановления configs/init и ранее проверенного runtime. Успешный restart обязан доказать новый process epoch.

Чистая установка запускает runtime вручную через проверенный init; executable bit для загрузки остаётся выключенным до healthcheck и явного autostart enable. Healthcheck требует direct HTTPS и HTTPS через каждый настроенный SOCKS, не позволяет curl rc/proxy bypass обойти проверку и даёт ненулевой результат при обязательной ошибке. Firewall summaries диагностические и не доказывают firewall policy.

Транзакции раздельные:

- Binary bootstrap откатывает binary; добавленные packages могут остаться.
- Config install сохраняет private checkpoint под `/opt/backups/xray-routerkit-install-*`, прежние configs/init и metadata режимов. Он использует общий lock с подпиской. Единой атомарной транзакции с bootstrap либо последующим healthcheck нет.
- Healthcheck сообщает об отказе, но не отменяет завершённый install. Autostart после этого не включается.
- Subscription refresh меняет только `04_outbounds.json`, сохраняя durable journal одной предыдущей версии. Следующий запуск worker восстанавливает pending journal до нового fetch. Это не универсальный recovery hook перед загрузкой.

Код `3` config install означает недоказанный откат, в том числе при неудачном start, когда PID receipt не позволяет доказать cleanup. Сохраните checkpoint и management path. `SIGKILL`, потеря питания и сбой host/kernel не могут выполнить in-process rollback installer. См. [восстановление](../restore.ru.md).

## Runtime locus и native transport

Runtime writes выполняются в Linux/Entware shell целевого роутера, на принятом `aarch64`/`arm64` пути и реальном предназначенном `/opt`. Каталог `/opt` рабочей станции не является target runtime.

`live-install --runtime-mode local-router` — явный target-side mode. `--transport external` выбирает native configuration transport и по умолчанию использует безопасный `external-evidence`; он не разрешает локальные runtime commands. Для adoption уже установленного runtime нужны свежие ограниченные evidence и точный endpoint manifest. Иначе требуется handoff к shell-capable target transport. Недостающие typed component/reboot/client capabilities дают именованные handoff, а не browser fallback или придуманные native commands.

Native операции используют protected snapshots, минимальную delta RouterKit, проверку read-back и save только после подтверждения running state. Перемещаются только выбранные клиенты. Native plan/simulation сам по себе не выполняет live write. См. [live runbook](../live-install-runbook.ru.md) и [external transport](netcraze-external-transport.ru.md).

## Доказательства совместимости

- [Platform manifest и audit](../hardware/platform-compatibility.ru.md) — статический снимок от 2026-08-23; source-ready labels не являются hardware validation.
- [Postmortem NC-3812 от 2026-09-09](../postmortems/2026-09-09-nc3812-live-install.md) описывает установку и reboot recovery на NetcrazeOS 5.1.5. Состояние issues историческое; поздние scanner fixes не переписывают это событие.
- [Предварительные наблюдения 5.1.6 от 2026-09-30](../hardware/nc3812-netcrazeos-5.1.6-readonly-observation.ru.md) — исторические read-only отчёты. Они не добавляют native selector или current runtime/write/reboot acceptance.
- [Subscription record от 2026-10-31](../hardware/subscription-refresh-acceptance-2026-10-31.md) описывает ограниченные worker/cron checks на установленном runtime без новой reboot или real-client приёмки.
- Более новые shared-scanner/config-install changes имеют offline/synthetic regression и CI evidence. Они не распространяют датированные hardware records на каждую ревизию, модель или прошивку.

Явный [native syntax contract 5.1.8](../hardware/nc3812-netcrazeos-5.1.8.ru.md) добавлен отдельно от аппаратной приёмки; наблюдения 2026-10-17 исторические, fixture синтетический. Он не расширяет current Xray/JSON/update/panel/desktop acceptance.

[Firmware ledger/матрица 2026-12-01](../hardware/firmware-compatibility.ru.md) добавляет актуальные model/channel/archive источники и [acceptance packet](../hardware/firmware-canary.ru.md). Рассмотренная runtime revision записана явно; synthetic evidence не имеет firmware scope. Текущая hardware validation пуста: изолированного canary нет. NetcrazeOS 5.1.5 остаётся исторической нижней границей, а не заявлением о поддержке каждой следующей model/build/operation. Расширение native contract и remote HTTPS панели остаются конкретными gates.

## Панель Entware

[VPN/update панель](../panel.ru.md) использует общие CLI actions и прежние updater/native owners. HTTPS/auth, detached durable jobs, stable pre-import recovery dispatch и supervisor generation handoff реализованы в source с synthetic/browser evidence. Control-v1 не изменён. Package closure checks сохраняют полные legacy panel generations и требуют remote helper для поколений, чей проверенный source его импортирует; rollback не теряет эту зависимость молча. LAN доступ не требует cloud DNS.

[Защищённый optional remote request/read-only plan](../panel-remote-access.ru.md)
реализован в source (PR #66). Request связывает принятую active generation, LAN origin и TLS
certificate с явным cloud/domain/native-HTTPS consent. Plan содержит typed
properties и blockers без исполняемой delta; configured, native mutation, save
и external-origin activation остаются false. Отмена intent не отключает
независимо настроенное exposure. Native executor, upstream CA/name validation,
native authentication и защищённая активация внешнего Host/Origin остаются
нереализованными gates. LAN authentication и origin checks независимы;
forwarded identity не аутентифицирует пользователя панели.

## Первая установка с desktop

[Нативный Qt adapter Windows/Linux](desktop-installer.ru.md) связывает private durable stage machine, typed native API, signed offline seed и target worker с теми же owners. Read-only reconnect, fresh-process/window resume и полный synthetic native/seed GUI flow реализованы. Source/build proof не заменяет release trust provisioning и точную hardware acceptance. Публичный preview разрешает только native auth/version diagnostics; реальных router writes и `/opt` на ПК нет.

## Source-only лаборатория восстановления

[Fault lab](../hardware/canary-fault-harness.ru.md) находится в test source под
`tests/hardware/` и исключена из installed runtime и GUI payloads. Offline campaign
plans восстанавливают owning firmware packet, оставляют hardware cells not-tested,
ограничивают окно и резервируют время cleanup. Непривилегированная POSIX lab
связывает committed source, private root и единственный созданный ею child.
Она наблюдает durable journal phase настоящего updater, прерывает только своего
child и проверяет frozen fresh-process recovery и полный synthetic tuple.
Unknown run/recovery outcomes запрещают replay.

Workstation lab даёт только evidence файловой системы/process хоста. Отдельный
[target-only adapter](../hardware/target-updater-fault.ru.md) предоставляет source
для одного signed offline update на принятом isolated Linux/root/arm64 runtime.
Он связывает независимо рассмотренные plan/source/tuple/storage/recovery,
sealed inputs, окно и owned child с durable phase. Frozen recovery сохраняет
явный service-start handoff. Target execution и physical USB/power-loss/boot/
client acceptance остаются not_tested.

## Offline delivery и ручная upstream проверка

[Runtime envelope producer](../release-preparation.ru.md) реализует offline
prepare/assemble/verify с canonical Git bytes, независимыми public pins и внешней
detached signature. Точный private inventory и прежние client validators
обязательны. Нет signer/private-key input, сети, target execution, создания
authority или публикации release.

[Manual upstream checker](../upstream-check.ru.md) сравнивает ограниченные
официальные metadata с committed pins и reviewed scope датированного ledger.
Unknown evidence остаётся unverified; drift является только кандидатом на ревью,
archive bytes не проверяются. CLI/workflow_dispatch не создаёт schedule и не
обновляет автоматически pin, ledger или PR. Эти инструменты не расширяют
firmware support, не создают production release и не начинают пункт 7.
Actual native remote execution и CrazeDNS upstream trust остаются отсутствующими.

## Desktop storage, native TLS и committed builds

[Слитый native continuation](native-seed.ru.md) (PR #68) реализует immutable reviewed disk/partition/UUID plan для неиспользуемого
auto-mounted USB: отдельная подписанная per-operation storage-unmount acceptance,
write-ahead receipt, read-back и доказанный завершённый unmount до initialization.
Unknown/no-op/partial outcome не разрешает replay. Existing OPKG, in-use storage
и target/USB drift остаются основаниями отказа.

Первичный native TLS enrollment использует независимо полученный public leaf,
явное подтверждение fingerprint, проверку времени/IP SAN, стандартную
certificate/hostname verification и точную проверку leaf до HTTP/auth.
Private per-origin trust связывает authenticated target identity между
перезапусками; OS/browser CA, network TOFU и автоматической ротации нет.
В pinned Python 3.12 подтверждённый точный leaf служит явным partial-chain trust
anchor, включая CA-issued leaf без импорта issuer. CERT_REQUIRED, hostname/time
validation и точный peer hash до HTTP/auth сохраняются. TLS-valid sibling также
отклоняется. Этот desktop результат не доказывает CrazeDNS HTTPS upstream trust
самого роутера.

GUI/seed builders получают raw committed Git blobs с отключёнными replacement
refs, сохраняют точные target delivery bytes и существующие archive mode rules
и отклоняют tracked drift. Runtime/bootstrap/lock bytes не зависят от CRLF
conversion чистого Windows checkout. Runtime/seed/package verifiers сохраняют
точные byte/hash checks; consumers не нормализуют переводы строк. Build proof не предоставляет release authority или точную
per-operation hardware acceptance. См. [сверку source](../reviews/continuation-source.ru.md).
