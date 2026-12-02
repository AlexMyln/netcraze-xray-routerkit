# Первая установка с Windows / Linux: preview (6.1)

[English](desktop-installer.md) · [Архитектура](architecture/desktop-installer.ru.md)

Это **работающий source/synthetic preview, а не production-установщик**.
Реализованы нативные Qt-экраны, общий Python core, ограниченный synthetic native
server, отдельный процесс worker, durable resume и portable build workflows.
Запись на реальные роутеры в этом preview закрыта. Роутера/стенда для аппаратного
canary не было. Production-устройства, прошивка, USB, компоненты, настройки
управления и recurring jobs не изменялись.

## Сценарий и текущая граница

Целевой путь выпуска: скачать/открыть приложение → подключить новую флешку к
роутеру → войти → проверить конкретные model/build/USB и подтвердить очистку,
нужные компоненты и перезагрузку → ввести JSON/HTTPS источник VPN, явно выбрать
1–3 узла и необязательные устройства → автоматическая подготовка и проверка →
HTTPS-панель RouterKit с отдельным паролем. Узлы получают последовательные слоты
1–3; выбранные устройства первоначально используют первый профиль — это явно
указано в мастере. Остальные устройства и Default сохраняются.

Preview-приложение выполняет ограниченную native login/version диагностику
одного указанного RFC1918 IPv4-адреса. Default gateway служит подсказкой; сканирования
подсети/fleet нет. Неизвестная схема ответа не разрешает запись. Успешный вход
без release provisioning заканчивается `NATIVE_WRITE_CONTRACT_REQUIRED`. Source
GUI теперь связан с native API/seed через `NativeStages`: полный synthetic TLS
путь проходит те же auth/RCI/upload/seed protocols и настоящий общий JSON
importer/generator/strict plan/native verifier. USB, компоненты, boot, Entware и
трафик Xray остаются симуляцией границы ОС.

Typed HTTP schemas, authenticated seed handoff, pinned offline closure и полный
GUI stage adapter реализованы и проверены по source/fixtures. **Hardware acceptance
и production provisioning отсутствуют.** Выбор папки комплекта не поставляет ключи
доверия: требуются app-provisioned authority, подписанный v2 seed, стандартная
runtime capsule и точное acceptance для модели/сборки/операции. Проверка полного
комплекта идёт до подтверждения USB. `/opt` на ПК не выполняется.
Отдельный PR #64 с firmware matrix в эту ветку не включён; последующий adapter
должен использовать точные комбинации, без вывода поддержки из префиксов версий.

## Подготовка новой флешки

До единственного согласия на стирание USB-экран показывает необратимый план для
конкретного target: роутер/сборка, USB serial/port/size и точные UUID разделов.
Неиспользуемый auto-mounted USB проходит отдельно accepted typed unmount,
readback, затем SWAP + EXT4 initialization. Busy/in-use/internal/system/ambiguous/
existing OPKG остаются заблокированы. Смена UUID или неизвестный результат не
разрешают новую запись. Этот source GUI flow не требует форматирования на ПК
или ручных shell/Python/Git. Реальное media/component поведение остаётся gate
аппаратной приёмки.

## Portable-сборки

Сборка GUI/seed требует закоммиченных tracked-исходников и повторно проверяет
их состояние перед публикацией результата. Staged/unstaged изменения дают
`COMMITTED_SOURCE_REQUIRED`; untracked-файлы пользователя остаются исключены.
Так `source_commit` соответствует проверенному состоянию Git. Runtime, bootstrap
и lock поставляются из точных закоммиченных Git blobs: Git-clean CRLF checkout
Windows не меняет bytes для target. Git-чтения builders отключают replace objects,
поэтому локальные replace refs не подменяют pinned source. Verifiers сравнивают
точные bytes без нормализации переводов строк.

CI независимо собирает Windows Server 2022 x64 и Ubuntu 22.04 x64 с CPython 3.12,
PySide6 Essentials 6.8.3 и PyInstaller 6.12.0. Целевые desktop-системы: Windows
10/11 x64 и glibc Linux x64 (Ubuntu 22.04+, X11/XWayland и системные display
библиотеки Qt). ARM desktop, musl-only Linux и macOS как продукт вне scope.
Доказательство CI относится к конкретной ОС runner, не ко всем Windows 10/11
и дистрибутивам. Локальная macOS используется только для разработки/QA.

В portable-каталоге находятся Python и Qt: пользователю не нужны Python/Git/Node.
Распаковывайте Actions artifact целиком. Linux требует графическую сессию,
EGL, xkbcommon/XCB; headless QA использует Xvfb и Openbox для native close.
Внутренний `tar.gz` Linux artifact сохраняет executable permissions при
графической распаковке; внешний Actions ZIP сам по себе их не сохраняет.
Qt остаётся shared-библиотеками,
с уведомлениями лицензий и возможностью замены.

Actions artifacts хранятся семь дней и являются **preview build artifacts**,
не production release/channel. Windows binary без Authenticode и без AV approval.
Signing account, permanent keys и release authority не создаются. У каждого
артефакта manifest source commit/file hashes и явно неполный
`routerkit.install-bundle.v1`; `null` seed/authority/package не позволяют считать
сборку доверенным комплектом для развёртывания.

Для разработчика на соответствующей Windows/Linux машине:

```sh
python -m pip install --require-hashes --only-binary=:all: -r desktop/requirements.lock
python desktop/packaging/build.py --output app-dist
```

## Секреты, доверие и продолжение

Пароль/сессия роутера остаются в памяти. Источник вводится скрыто и проверяется
общим importer; после перезапуска GUI его нужно повторно ввести, если он ещё
нужен. Для уже принятой pending runtime job источник заново не отправляется;
GUI читает её сохранённый результат. Python не обещает гарантированного обнуления памяти. Target сохраняет
защищённый источник/exact bindings через существующие subscription owners.
Пароль администратора роутера не становится паролем панели и не пишется на USB.
Нет telemetry, cloud relay, command console или raw native passthrough.

HTTPS проверяет сертификат и hostname. Выберите один публичный PEM/DER-сертификат,
полученный независимым доверенным способом, проверьте exact address/SHA-256/expiry
и явно подтвердите независимую сверку. Приложение проверяет IP SAN, срок и exact
leaf до authentication. Private per-origin trust переживает restart и привязывает
authenticated identity роутера; OS/browser roots не меняются, network TOFU нет.
Изменение адреса, сертификата или identity требует отдельной проверки. См.
[границу native-доверия](architecture/native-seed.ru.md#auto-mounted-usb-и-первое-native-tls-доверие-source-continuation). Отдельное явное согласие на LAN HTTP
касается только native login/диагностики, с видимым сообщением о незашифрованном
соединении; оно не разрешает HTTP downloads источников/артефактов или provisioning.

Обычная панель по-прежнему требует работающий adopted runtime. Отпечаток её
сертификата должен вернуться через authenticated target handoff. Мастер показывает
его перед открытием системного браузера, без обхода warnings и скрытой установки
CA. Доставка сертификата/доверие на новом реальном target остаются частью
недоказанного authenticated handoff. Native remote HTTPS/CrazeDNS вне 6.1.

Локальное состояние private: POSIX 0700/0600, no-follow/lock/fsync; Windows —
protected owner/SYSTEM DACL, byte lock и write-through replacement. Receipt
содержит точный router/USB, неизменяемый выбор source/devices, завершённые этапы
и opaque ids; raw source/password не сохраняются. Checkpoints, inventory и
receipts нельзя прикладывать к публичным issues. Public report содержит только
фиксированные stage/result поля.

Cancel останавливает работу между этапами. Обрыв соединения не отменяет target
job. Чтение автоматически переподключается и заново доказывает identity; POST
никогда не повторяется транспортом. Новый процесс требует обычного login. Resume
спрашивает durable outcome и проверяет актуальные target/USB/network; running
опрашивается, отсутствующий/неизвестный результат не разрешает replay. Format
не повторяется вслепую. Смена роутера, USB, mount, firmware или отказ обычной сети
блокируют дальнейшую запись. Existing RouterKit/Entware/`/opt` переводят в
read-only update/resume handoff, без форматирующего reset.
После upload смена IP требует отдельной проверки re-enrollment; автоматической
перепривязки нет. После завершения native TLS completion receipt позволяет новому
окну открыть сохранённый handoff без повторного seed enrollment.

Format необратим: saved router config не восстанавливает данные USB. Компоненты,
format, runtime install, adoption и native transactions имеют отдельные границы
recovery. Неизвестное завершение требует проверки восстановления, а не скрытого
повтора или отката всей конфигурации.

## Доказательства

`tests/installer` проверяет настоящие Qt controls и sockets, общую source selection,
отдельный worker process, native plan/readback/save, private receipts, cancel,
смену target/mount, component no-op и новый процесс после format. Новый native/seed
TLS lab проверяет восемь потерянных ответов, Qt cancel/restart с pending job и
handoff к panel assets по проверенному TLS после retirement. CI отдельно запускает
окно упакованного приложения. Существующий suite
сохраняет проверки signatures/hash/version/archive, runtime/install/health,
adopted recovery, native и HTTPS-панели. Точные границы описаны в
[архитектуре](architecture/desktop-installer.ru.md).

Продолжение native/seed в source: [контракт и открытые gates](architecture/native-seed.ru.md).
[Offline provisioning tooling](install-bundle-provisioning.ru.md) готовит точный
request для внешней подписи, проверяет и собирает app data. Production-ключи не
создаются; пустое hardware acceptance по-прежнему запрещает provisioning binary.
