# Матрица evidence NetcrazeOS — 2026-12-01

[English](firmware-compatibility.md) · [Canary packet](firmware-canary.ru.md) · [Исторический platform snapshot](platform-compatibility.ru.md)

Текущий результат — **source review завершён, hardware acceptance ожидает стенд**.
Для текущего JSON-only runtime, Xray 26.11.9, package updater и панели нет ни одной
актуально аппаратно подтверждённой комбинации. Изолированный canary/transport
недоступен. Заявление «NetcrazeOS >=5.1.5 поддерживается» не делается. Пункт 7,
production release/channel и регулярное сопровождение этим этапом не выполняются.

## Идентичность и метод

Версионированный [ledger](../../hardware/routerkit-firmware-compatibility.v1.json)
содержит SHA-256 источника, дату чтения, точные model/channel, display version,
exact build либо явный unknown, operation, RouterKit revision и тип evidence.
Рассмотрена runtime-ревизия `137b4a80acfab48b7ce9687633980ef14f15f96f`;
её runtime/source файлы равны head PR #63. Принятый
[CI на точном head](https://github.com/AlexMyln/netcraze-xray-routerkit/actions/runs/46644188648)
доказывает source/synthetic свойства, без привязки к моделям/прошивкам.

Один ограниченный проход начал с [текущего каталога](https://netcraze.ru/ru/products)
и прочитал все product pages: **40 изделий = 29 роутеров, 8 ретрансляторов/точек
доступа, 3 аксессуара**. Детальное firmware-исследование продолжилось для девяти
AArch64/general USB/EXT4/OPKG кандидатов. Остальные изделия сохранены в машинной
вселенной с причиной исключения. Keenetic `KN-*` — другая вселенная; совпадение
суффикса или SoC не устанавливает совместимость.

Для каждого кандидата прочитаны собственные Main/Preview/Dev notes, инструкция
USB Entware и доступные индексы `osvault.netcraze.ru` 5.01/5.02/4.03. Получены
**252 release-note строки и 244 архивных идентификатора**. Точные публичные URL,
model scope, извлечённые факты и хеши включены в ledger. Firmware binaries не
скачивались, не исполнялись и не прошивались. Sidecar `.txt` — список компонентов
образа, а не доказательство установленных компонентов или связи display/build.

[Offline CLI](../../scripts/routerkit_firmware_compatibility.py) проверяет точные
наборы полей, связи source/model/channel/facts, полноту сохранённых фактов и уровни
evidence. `import-notes`/`import-archive` воспроизводят извлечение из ограниченных
публичных HTML captures без сети и target execution. Новые официальные страницы
сохраните приватно, извлеките факты и рассмотрите delta; не перезаписывайте этот
dated snapshot молча. Raw captures не являются release artifacts. Отсутствующие
факты остаются unknown. Хеш источника задаёт provenance, а не подлинность firmware
или полномочие установить образ.

CLI-команды `validate`, `query` и `packet` также читают закреплённые Git blobs,
проверяют хеши репозиторных доказательств и Xray archive pin в рассмотренном
runtime-коммите. Нужен полный Git checkout: отсутствующие объекты дают отказ,
без сетевого fetch и подмены текущими working files. Репозиторный источник имеет
собственное поле `revision`: коммит публикации более позднего hardware report
отделён от проверяемого runtime-коммита. Актуальная hardware-запись также обязана
связывать `xray_archive_sha256`; исторические unknown не заполняются догадками.

Это по-прежнему снимок 2026-12-01 для runtime `137b4a8`, до desktop-пункта 6.1.
Слияние новых исходников не переносит доказательства на новую ревизию. Packet
содержит дату/ревизию/pin evidence и явный флаг совпадения ревизий. Незнакомый
заголовок release останавливает извлечение, вместо сохранения старой "current"
версии. Прошивки ниже 5.1.5 остаются вне scope независимо от channel label;
незакрытый capability/contract gate действует для каждой операции.

[Независимое ревью PR #64](../reviews/firmware-matrix-6.ru.md) фиксирует исправления
и regression evidence. Current hardware acceptance остаётся пустым; валидная
schema-запись или сформированный packet не доказывают аппаратный прогон.

## Кандидаты и активные ветки

У всех девяти документированы USB storage/EXT4/OPKG и собственный AArch64
Entware installer. Новые [Giga NC-1013](https://support.netcraze.ru/giga/nc-1013/en/20980-installing-the-entware-repository-on-a-usb-drive.html)
и [Titan SE NC-4210](https://support.netcraze.ru/titan-se/nc-4210/en/20980-installing-the-entware-repository-on-a-usb-drive.html)
включены по своим источникам, без переноса Keenetic mapping. Notes всех девяти
указывают vendor lifecycle **Standard Updates**. Это наблюдение vendor support,
а не аппаратная приёмка RouterKit. Доступность firmware/component offer на
конкретном устройстве требует отдельного точечного read-only чтения.

| Модель | RAM | Main notes / exact archive | Preview / Dev notes | LTS archive |
|---|---:|---|---|---|
| [Netcraze Giga NC-1012](https://netcraze.ru/ru/netcraze-giga-nc-1012) | 512 MB | 5.1.10 / 5.01.C.10.0-0 | 5.2 Beta 5 / 5.2 Beta 5 | 4.3.10 / 4.03.C.10.0-1 |
| [Netcraze Giga NC-1013](https://netcraze.ru/ru/netcraze-giga) | 512 MB | 5.1.10 / 5.01.C.10.0-0 | 5.2 Beta 5 / 5.2 Beta 5 | unknown |
| [Netcraze Ultra NC-1812](https://netcraze.ru/ru/netcraze-ultra) | 1024 MB | 5.1.10 / 5.01.C.10.0-0 | 5.2 Beta 5 / 5.2 Beta 5 | 4.3.10 / 4.03.C.10.0-1 |
| [Netcraze Hopper 4G+ NC-2312](https://netcraze.ru/ru/netcraze-hopper-4g-plus) | 512 MB | 5.1.10 / 5.01.C.10.0-0 | 5.2 Beta 5 / 5.2 Beta 5 | 4.3.10 / 4.03.C.10.0-1 |
| [Netcraze Hopper DSL NC-3611](https://netcraze.ru/ru/netcraze-hopper-dsl) | 512 MB | 5.1.10 / 5.01.C.10.0-0 | 5.2 Beta 5 / 5.2 Beta 5 | 4.3.10 / 4.03.C.10.0-1 |
| [Netcraze Hopper NC-3811](https://netcraze.ru/ru/netcraze-hopper) | 512 MB | 5.1.10 / 5.01.C.10.0-0 | 5.2 Beta 5 / 5.2 Beta 5 | 4.3.10 / 4.03.C.10.0-1 |
| [Netcraze Hopper SE NC-3812](https://netcraze.ru/ru/netcraze-hopper-se) | 512 MB | 5.1.10 / 5.01.C.10.0-0 | 5.2 Beta 5 / 5.2 Beta 5 | 4.3.10 / 4.03.C.10.0-1 |
| [Netcraze Hero 5G NC-4110](https://netcraze.ru/ru/netcraze-hero-5g) | 512 MB | 5.1.10 / 5.01.C.10.0-0 | 5.2 Beta 5 / 5.2 Beta 5 | unknown |
| [Netcraze Titan SE NC-4210](https://netcraze.ru/ru/netcraze-titan-se) | 1024 MB | 5.1.10 / 5.01.C.10.0-0 | 5.2 Beta 5 / 5.2 Beta 5 | unknown |

Текущий Main в notes — **5.1.10 от 2026-11-20**; в архиве каждой модели есть
явная связь filename **5.1.10 / 5.01.C.10.0-0**. Preview и Dev раздельно указывают
**5.2 Beta 5 от 2026-11-26**. Их разные архивные файлы содержат build
**5.02.B.5.0-4**, но **display label в этих именах неизвестен**. Ledger не
вычисляет связь Beta-label/build. Полную комбинацию нужно прочитать со стенда.
Alias filename с display `5.2` и build `5.02.B.4.0-0` сохранён отдельно.

У шести старших моделей с каталогом 4.03 есть **LTS 4.3.10 / 4.03.C.10.0-1**.
Эта активная security-ветка инвентаризирована, но находится ниже scope 5.1.5 и не
имеет runtime acceptance RouterKit. Для NC-1013, NC-4110, NC-4210 каталог 4.03
недоступен: доступность неизвестна, обещание поддержки не делается. Других
активных веток в ограниченном наборе источников не найдено. Notes/архив не
доказывают live update offer или полную историю неопубликованных/временных builds.

## Версии и реальные отличия

Main inventory: 5.1.5, 5.1.6, 5.1.7, 5.1.8, 5.1.9, 5.1.10. Собственные notes
моделей датируют их соответственно 2026-09-08, 09-24, 10-08, 10-15, 11-18, 11-20.
Notes NC-1013/NC-4210 перечисляют 5.1.5, но выбранный Main диапазон их архивов
начинается с 5.1.6. Notes не заполняют отсутствующий artifact/build.

Активная Preview-страница 5.2 включает Beta 1–5, Dev — Alpha 1–11 и Beta 0–5.
Совпадающие labels остаются разными channel/source связями. Сохранены также
архивные Preview 5.01.C.5/7/8 с неизвестными display labels. Архивные 5.02 builds
не покрывают все заголовки notes; отсутствующие Alpha/Beta файлы и варианты
суффиксов не объединяются. Запуск одинакового fixture под этими labels не
добавил бы firmware evidence и не используется как приёмка.

[Main notes NC-3812](https://support.netcraze.ru/hopper-se/nc-3812/en/46907-latest-main-release.html)
обосновывают конкретные probes: 5.1.6 меняет native OpenSSL/curl и RCI handling;
5.1.7 усиливает HTTP proxy access (NDM-4692) и обновляет CA bundle; 5.1.9 исправляет
RCI authentication (NDM-4882); 5.1.10 — OPKG invocation (NDM-4915) и command
parsing. [Dev notes](https://support.netcraze.ru/hopper-se/nc-3812/en/46620-latest-development-release.html)
меняют HTTP authentication (NDM-4515), custom-policy routing, backup commands и
configuration limits. Это границы проверки на стенде, а не доказательство
регрессии RouterKit или hardware PASS.

Native-библиотеки firmware не заменяют Entware prerequisites. Датированный
[arm64 feed](https://bin.entware.net/aarch64-k3.10/Packages) содержит Python
3.14.7-2, python3-openssl 3.14.7-2, openssl-util 3.5.9-3, curl 8.23.0-1, cron
4.1-7. Это наблюдения, а не новые pins или доказательство установки. Нужны полный
Python stdlib `ssl`/`fcntl`, trusted `/opt` executables, Ed25519 `pkeyutl -rawin`,
cron и target-specific `ndmc`. В generic feed `ndmc` отсутствует; доступность
устанавливается принятым model package/native transport путём. Shell-пакет
`flock` не заменяет общий Python `fcntl.flock` writer lock. RAM/load, свободное
USB-пространство и boot order измеряются на стенде; статические 512 MB не
подтверждают resource acceptance панели/updater.

## Evidence по операциям

| Операция | Текущие source/synthetic свойства | Аппаратный gate |
|---|---|---|
| Bootstrap/clean install | Strict target/artifact gates, полная staged установка и traffic verification | Intended USB EXT4 `/opt`, trusted packages, current pin и catchable recovery |
| JSON profiles | vnext/flat; raw/TCP TLS/Reality/XHTTP; dependency rejection | Настоящий current Xray test и HTTPS выбранных inputs |
| Subscription | Exact enrollment/bindings, copied worker, schedule и journal tests | Реальный cron, changed/unchanged refresh, compatible bundle и reboot |
| Native Proxy/Policy | Deterministic reuse/delta/verifier; только прежний exact contract | Свежая model/build schema; read-before-write/read-back/save; disposable client и restore |
| Panel LAN | TLS/auth/CSRF/Host/Origin, detached jobs, self-update и source recovery | Trust сертификата, ресурсы target, lifecycle и S80 boot |
| Package update | Signed metadata, frozen ABI, shared lock, full tuple/no-op/rollback/recovery tests | Target adoption, isolated signed artifacts, durable USB и precommit/committed boot recovery |
| Controlled reboot | Guarded boot code и synthetic fresh-process tests | USB → `/opt` → Entware → Xray/schedules/panel и обычная сеть |
| Panel remote | Явный capability handoff | Native TLS upstream trust/auth/Host/Origin/save и external origin enrollment панели не доказаны/не реализованы |

Ledger разделяет `excluded_by_prerequisites`, `source_reviewed_candidate`,
`synthetic_tested`, `historical_hardware_evidence`, `currently_hardware_validated`
и `unknown_needs_review`/`needs_canary`/unsupported gates. Synthetic evidence не
имеет firmware scope. Lookup по model/channel/display/build/revision не применяет
prefix matching или sibling aliases. PASS validator/packet означает корректность
документа evidence, а не принятую установку. Пока нет текущего hardware evidence,
`query` возвращает exit 4.

[Запись 2026-09-09](../postmortems/2026-09-09-nc3812-live-install.md) подтверждает
старый install/native/reboot путь NC-3812 5.1.5 / 5.01.C.5.0-0 с Xray **26.3.27**.
[Запись 2026-10-31](subscription-refresh-acceptance-2026-10-31.md) подтверждает
ограниченный subscription/cron прогон на build 5.01.C.8.0-2, Python 3.13.9,
Xray 26.3.27. Display version/channel там не записаны. Обе записи не фиксируют
точный RouterKit runtime commit; ledger не подменяет unknown коммитом документа.
Они не подтверждают новый JSON importer, current pin, package updater или панель.

## CrazeDNS и граница remote панели

[Vendor notice от 2026-11-19](https://blog.netcraze.ru/ndms-and-crazedns-update-2026/)
ограничивает CrazeDNS cloud access старых firmware. Для восстановления названы
Main 5.1.9, LTS 4.3.10, Preview 5.2 Beta 4; текущие model notes добавляют следующие
обновления. Notice не подтверждает eligibility каждого Dev build. Direct mode —
другой путь и не становится безопасным обходом этого ограничения. LAN панель
от CrazeDNS не зависит и принимается отдельно.

[Native webapp guide](https://support.netcraze.ru/giga/nc-1013/ru/15884-remote-access-to-home-network-resources-with-dns.html)
требует режим роутера, cloud/domain setup, application mapping и подходящую native
авторизацию. Компонент — **Агент облачной службы и CrazeDNS**; **Клиент прокси**
служит VPN-маршрутизации клиентов. Документированные cloud HTTPS ports: 443, 5083,
5443, 8083, 8443, 65083. Это не подтверждает доверие к self-signed HTTPS upstream
Entware, router-local target или поведение Origin панели.

Собственный [CLI reference NC-3812 5.1](https://files.support.netcraze.ru/Download/CLI/5.1/RU/cli_manual_nc-3812.pdf), стр. 394–404 и 664–665, документирует `upstream https`, `force-host`, `force-origin` (добавлен в 5.00), `preserve-origin`, native `auth` (по умолчанию off) и read-only `show ip http proxy`. Это точнее старого справочника соседней модели, но не подтверждает поведение каждого current build. Описанный HTTPS upstream syntax не задаёт проверенный CA-enrollment/verification contract; это конкретный canary gate. Вход `ip http proxy NAME` может создать объект и не является read-only discovery.

Текущий `routerkit_panel.py` разрешает ровно настроенные LAN origin/Host и не
регистрирует external origins. Переписать только Host недостаточно для Origin
внешнего login POST. `--access remote-handoff` сохраняет `configured=false`;
автоматической cloud/WAN настройки нет. [Canary packet](firmware-canary.ru.md#remote-capability-probe)
задаёт ограниченный native TLS/auth/Host/Origin test и оставшуюся границу реализации.

## Полная граница каталога

| Модель | Роль | RAM MB | Storage / ISA | Static verdict |
|---|---|---:|---|---|
| [Netcraze Orbiter 5 NAP-530](https://netcraze.ru/ru/netcraze-orbiter-5) | access_point | 128 | no general USB path / unknown | excluded |
| [Netcraze Orbiter 6 NAP-630](https://netcraze.ru/ru/netcraze-orbiter-6) | access_point | 512 | no general USB path / unknown | excluded |
| [Netcraze Stellar 6 NAP-650](https://netcraze.ru/ru/netcraze-stellar-6) | access_point | 256 | no general USB path / unknown | excluded |
| [Netcraze Orbiter 7 NAP-730](https://netcraze.ru/ru/netcraze-orbiter-7) | access_point | 512 | no general USB path / unknown | excluded |
| [Netcraze Giga NC-1012](https://netcraze.ru/ru/netcraze-giga-nc-1012) | router | 512 | USB EXT4 OPKG / aarch64 | candidate |
| [Netcraze Giga NC-1013](https://netcraze.ru/ru/netcraze-giga) | router | 512 | USB EXT4 OPKG / aarch64 | candidate |
| [Netcraze Start NC-1112](https://netcraze.ru/ru/netcraze-start) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze Starter NC-1121](https://netcraze.ru/ru/netcraze-starter) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze 4G NC-1213](https://netcraze.ru/ru/netcraze-4g) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze Launcher NC-1221](https://netcraze.ru/ru/netcraze-launcher) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze Air NC-1613](https://netcraze.ru/ru/netcraze-air) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze Explorer NC-1621](https://netcraze.ru/ru/netcraze-explorer) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze Extra NC-1714](https://netcraze.ru/ru/netcraze-extra) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze Carrier NC-1721](https://netcraze.ru/ru/netcraze-carrier) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze Ultra NC-1812](https://netcraze.ru/ru/netcraze-ultra) | router | 1024 | USB EXT4 OPKG / aarch64 | candidate |
| [Netcraze Viva NC-1913](https://netcraze.ru/ru/netcraze-viva) | router | 256 | USB EXT4 OPKG / mipsel | excluded |
| [Netcraze Speedster DSL NC-2113](https://netcraze.ru/ru/netcraze-speedster-dsl) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze Runner 4G NC-2212](https://netcraze.ru/ru/netcraze-runner-4g) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze Hopper 4G+ NC-2312](https://netcraze.ru/ru/netcraze-hopper-4g-plus) | router | 512 | USB EXT4 OPKG / aarch64 | candidate |
| [Netcraze Speedster 4G+ NC-2911](https://netcraze.ru/ru/netcraze-speedster-4g-plus) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze Speedster NC-3013](https://netcraze.ru/ru/netcraze-speedster) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze Buddy 4 NC-3211](https://netcraze.ru/ru/netcraze-buddy-4) | extender | 128 | no general USB path / unknown | excluded |
| [Netcraze Buddy 5 NC-3311](https://netcraze.ru/ru/netcraze-buddy-5) | extender | 128 | no general USB path / unknown | excluded |
| [Netcraze Buddy 6 NC-3411](https://netcraze.ru/ru/netcraze-buddy-6) | extender | 256 | no general USB path / unknown | excluded |
| [Netcraze Hopper DSL NC-3611](https://netcraze.ru/ru/netcraze-hopper-dsl) | router | 512 | USB EXT4 OPKG / aarch64 | candidate |
| [Netcraze Sprinter NC-3711](https://netcraze.ru/ru/netcraze-sprinter) | router | 512 | no general USB path / unknown | excluded |
| [Netcraze Sprinter SE NC-3712](https://netcraze.ru/ru/netcraze-sprinter-se) | router | 512 | no general USB path / unknown | excluded |
| [Netcraze Hopper NC-3811](https://netcraze.ru/ru/netcraze-hopper) | router | 512 | USB EXT4 OPKG / aarch64 | candidate |
| [Netcraze Hopper SE NC-3812](https://netcraze.ru/ru/netcraze-hopper-se) | router | 512 | USB EXT4 OPKG / aarch64 | candidate |
| [Netcraze Challenger NC-3910](https://netcraze.ru/ru/netcraze-challenger) | router | 512 | no general USB path / unknown | excluded |
| [Netcraze Challenger SE NC-3911](https://netcraze.ru/ru/netcraze-challenger-se) | router | 512 | no general USB path / unknown | excluded |
| [Netcraze Racer NC-4010](https://netcraze.ru/ru/netcraze-racer) | router | 512 | no general USB path / unknown | excluded |
| [Netcraze Hero 5G NC-4110](https://netcraze.ru/ru/netcraze-hero-5g) | router | 512 | USB EXT4 OPKG / aarch64 | candidate |
| [Netcraze Titan SE NC-4210](https://netcraze.ru/ru/netcraze-titan-se) | router | 1024 | USB EXT4 OPKG / aarch64 | candidate |
| [Netcraze Atlas SE NC-4310](https://netcraze.ru/ru/netcraze-atlas-se) | router | 512 | no general USB path / unknown | excluded |
| [Netcraze Buddy 6 SE NC-4410](https://netcraze.ru/ru/netcraze-buddy-6-se) | extender | 256 | no general USB path / unknown | excluded |
| [Netcraze Explorer 4G NC-4910](https://netcraze.ru/ru/netcraze-explorer-4g) | router | 128 | no general USB path / unknown | excluded |
| [Netcraze PoE+ Adapter NPA-150](https://netcraze.ru/ru/netcraze-poe-plus-adapter) | accessory | unknown | no general USB path / unknown | excluded |
| [Netcraze 2.5G Switch 5 NS-1005M](https://netcraze.ru/ru/netcraze-25g-switch-5) | accessory | unknown | no general USB path / unknown | excluded |
| [Netcraze 2.5G Switch 8 NS-1008M](https://netcraze.ru/ru/netcraze-25g-switch-8) | accessory | unknown | no general USB path / unknown | excluded |

[Исторический platform v1](../../hardware/routerkit-platform-compatibility.v1.json)
и датированные hardware records не изменены. Новый hardware report должен
связывать одну наблюдённую комбинацию с каждой принятой операцией; он не
повышает статус всех следующих builds.
