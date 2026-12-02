# Native API и offline seed: контракт исходников

[English](native-seed.md) · [Архитектура GUI](desktop-installer.ru.md)

[Offline provisioning tooling](../install-bundle-provisioning.ru.md) реализует
prepare → external signature → assemble → verify и воспроизводит seed entries
из pinned installer/IPKs и app-bound bootstrap/runtime source. Интерфейса
приватного ключа нет. Пустое acceptance допускает только synthetic verification;
build boundary отвергает его до встраивания authority. Публичные artifacts
остаются unprovisioned. Ветка binary с настоящим hardware acceptance, production
key custody и publication здесь не испытываются и не выполняются.

Продолжение 6.1 добавляет typed native operations, сборщик offline seed,
Ed25519-проверку с отдельным назначением подписи и узкий target first-run сервис.
Публичный GUI по-прежнему выполняет на настоящем роутере **только диагностику**.
`NativeStages` связывает эти owners с Qt GUI, включая read-only reconnect и
durable substep resume. Production authority, runtime capsule и точная аппаратная
приёмка не provisioned. Это ещё не готовый production installer.

## Первичные доказательства на 2026-12-01

Точные URL, размеры, SHA-256 и страницы перечислены в [английском контракте](native-seed.md#primary-evidence-inspected-as-data-on-2026-12-01).
Изучены официальный CLI manual NC-3812 5.1, SquashFS официальной 5.1.9
`5.01.C.9.0-3` и её web client как данные, документация OPKG и официальный
Entware ARM64 installer. Код прошивки на Mac не выполнялся. Наблюдение схемы
не является проверкой поведения на железе; unreviewed patch матрицы не импортирован.
Identity/network schemas дополнительно представлены в [исходниках клиента Rust
0.1.1](https://docs.rs/crate/keenetic-rci/0.1.1/source/src/model/identification.rs): version,
identification, system mode, internet status и interface summary. Это доказательство
реализации клиента, не vendor certification. Binding использует пять полей
identification, совпадение `hwid == hw_id`, раздельные display release/exact NDM
build. Полный network/boot snapshot ещё требует аппаратного доказательства.

В CLI подтверждены media identity/partitions, EXT4 initialize, OPKG disk/initrc и
components list/install/commit. Для USB preset по умолчанию — NTFS: код всегда
явно передаёт EXT4. Статический web client подтверждает RCI `put`, multipart
`fui` и чтение файла через CI. Пустой список acceptance не разрешает запись.

## Native операции и восстановление

`NativeInstall` принимает только именованные операции; raw RCI/CLI/path API нет.
Нужны проверенный native HTTPS, подписанный seed и точный принятый target/operation.
Опция HTTP остаётся только диагностической. До записи сохраняется private startup
checkpoint и повторно проверяются target и USB. Internal, ambiguous, in-use и
existing OPKG storage запрещены. После format нужны новый UUID EXT4, SWAP и
прежние serial/port/size. Неизвестный результат не разрешает повторную команду.

Компоненты планируются с сохранением installed set, dependency/conflict closure
и запретом смены firmware/channel. Queue, commit и reboot proof разделены;
уменьшение uptime не доказывает восстановление обычной сети. Upload передаёт
фиксированные seed/binding archives, затем читает их обратно и проверяет хеш.
OPKG save следует только после точного running readback, затем проверяется saved
state. Неизвестная activation разрешается только совпадением обоих состояний.
Настроенный OPKG ещё не означает исправную установку Entware/RouterKit.
Оба загруженных архива повторно читаются непосредственно перед OPKG activation;
старый upload receipt не разрешает исполнить заменённые байты.

V2 envelope связывает точный firmware tuple и явные WAN/LAN/Wi-Fi interface ids/
types; первый попавшийся interface не выбирается. До подтверждения USB GUI
проверяет подпись seed, source/lock, каждый IPK, стандартную signed runtime capsule
и её authority fingerprint, Xray pin, frozen control, metadata и полное совпадение
bootstrap/runtime file tree. Ключи берутся только из release root приложения;
выбранная папка комплекта не поставляет доверие. Source/CI не provision-ит эти
production authorities. Публичный verifier отклоняет synthetic acceptance.

`Session` повторяет только чтение, с bounded reconnect и проверкой identity после
нового входа. Пароль остаётся в памяти; новый процесс GUI требует обычного login.
Native writes имеют durable intent и точный readback query; seed jobs дополнительно
связаны action/request digest. Running jobs опрашиваются, unknown/dead останавливают
продолжение. После upload смена IP требует проверки re-enrollment; автоматической
перепривязки адреса нет. До seed component reboot доказывается identity, снижением
uptime, catalog и полными network reads; после seed — boot id, USB device/UUID и
свежим runtime proof.

## Seed и доверие

`manifests/entware-seed.json` фиксирует snapshot каталогов и полную closure из
51 пакета с versions/sizes/SHA-256 и единственным явным virtual provider.
Сборщик проверяет IPK control identity/dependencies, data paths/links/modes.
Текущий BusyBox IPK имеет setuid и исключён; начальный закреплённый BusyBox
получает обычный executable mode. Vendor installer, HTTP feeds, dropbear,
известные пароли и изменения SSH не включены. На target используется только
offline opkg с локальной closure, без update/сетевого resolver. Cron schedule
не создаётся; recurring subscription остаётся явным opt-in существующего owner.

Закреплённый `S10cron` безусловно читает `/opt/etc/init.d/rc.func`. Поэтому lock
также закрепляет `opt-ndmsv2_1.0-17_aarch64-3.10_kn.ipk` только как provenance
source: извлекается лишь `rc.func` с точными hash/mode. Accounts, boot scripts,
profile и lifecycle hooks этого IPK не устанавливаются. Исходный IPK сохраняется
вне install-package glob для точной offline reconstruction. Пять symlink applets
из начального pinned BusyBox (`pidof`, `expr`, `sleep`, `logger`, `killall`) и
feed-free `/opt/etc/opkg.conf` дополняют зависимости сервиса. `functions.sh`
не добавлен: реальные locked package hooks проверяют его наличие и при отсутствии
сразу успешно завершаются. Новый vendor lifecycle helper не запускает сервисы.
Build, offline reconstruction и GUI до подтверждения USB используют одну проверку
closure, включая source IPK и точное совпадение извлечённого helper.

Hook отсоединяет job через BusyBox/PID file, освобождая очередь NDM. До пакетов
проверяются root/Linux/arm64, буквальный USB EXT4 `/opt` и подтверждённый UUID.
Durable claim запрещает повтор после неизвестного результата. После Python
используется общий `Runtime.guard`, проверяется тот же filesystem identity и
точные версии установленных пакетов. Без provisioned runtime capsule job
останавливается с конкретным состоянием capsule-required.

Опциональная стандартная подписанная RouterKit capsule проверяется общими
package/TargetWorker owners. Seed содержит только allowlisted tracked public
source; подпись связывает exact commit, lock, архив и файлы. Подпись проверяет
hash-pinned PyCA cryptography с отдельным purpose и явно provisioned public key.
Постоянные signing keys не создаются; TOFU нет.

Только после package acceptance можно подготовить отдельный TLS first-run сервис.
Ключ TLS и случайная enrollment capability создаются на target в private directory.
Desktop получает public certificate/capability через уже аутентифицированный native
HTTPS file channel и связывает их с адресом/томом. Обычные TLS/hostname checks
сохраняются, системный CA не устанавливается. Пароль роутера не записывается.
Часовой TTL, Host/Origin/header/body/time bounds, отсутствие CORS и фиксированный
job allowlist ограничивают сервис. Secrets передаются TLS body/private spool;
argv/query/logs их не содержат. Runtime использует проверенный package, последующие
native/panel jobs — свежий frozen dispatch после adoption. PID epoch различает
живую работу, гибель/reuse процесса и неизвестный исход без повторной записи.

Resume hook включается только после healthy adoption. Перед финальным reboot
контроллер должен точно перевести OPKG на обычный `/opt/etc/initrc` и проверить
save; эту последовательность и reconnect реализует `NativeStages`. Завершение панели
подтверждается completed job и обычным Home gate; наличие config файла не
отключает first-run канал. После явного handoff capability и boot hook выключаются.
Target completion receipt сохраняется до retirement listener, desktop — до него
сохраняет проверенный panel handoff. Новый процесс завершает проверку через native
TLS receipt без повторного открытия enrollment.

## Границы проверки

Windows/Linux tests проверяют native TLS wire, подписи/pins/closure/archives,
selected USB, component/noop/catalog guards, повреждение upload, fresh-process
resume и private detached jobs. Новый TLS lab проходит native/seed wire и v2
signature/closure/package validators через настоящий Qt GUI: восемь потерянных
ответов, cancel, новый процесс после format, новое окно во время принятой runtime
job и финальные настоящие panel assets по проверенному TLS после retirement.
Kernel/NDM/USB/Xray effects и hardware eligibility остаются synthetic; временная
test authority не проходит production acceptance. Старые tests сохранены отдельно.
Linux CI дополнительно собирает реальную pinned closure и запускает ARM64
Python/SSL, OpenSSL, curl, opkg и detach primitive через QEMU userspace.
Regression на реальной closure удаляет обязательные files/links/provenance и
проверяет отказ pre-confirmation и reconstruction. Shell harness исполняет логику
закреплённых `S10cron`/`rc.func`, меняя только путь source; stub commands моделируют
start/status/repeated-start/stop в private directory. QEMU дополнительно проверяет
пять настоящих BusyBox applets; signalling/syslog applets вызываются только с help.
Cron daemon и `/opt` хоста в этих проверках не используются.
Это не запуск install hook, не проверка package postinst, USB/mount/NDM/reboot и
не аппаратная приёмка. Unsigned Entware seed binary не публикуется в artifacts.

Открыты exact native identity/network/boot/media acceptance, отдельная provisioning цепочка доверия
seed/runtime и canary на оборудовании. Исходники/fixtures пригодны для ревью,
но публичный app сохраняет gates. Production release и пункт 7 остаются вне preview.


## Auto-mounted USB и первое native TLS-доверие (source continuation)

Тот же pinned NC-3812 CLI manual описывает `system mount`/`no mount` на стр. 790,
partition mount на стр. 474. Стр. 472 описывает собственные unmount/cache-sync и
уничтожение таблицы разделов при initialization. Pinned firmware web client
использует `system.mount` со списком `{filesystem: UUID + ":", no: true}`.
Adapter выполняет эту typed операцию отдельным журналируемым подэтапом, а не
полагается на стирание mounted диска внутри initialization. Это статические
source observations; текущая аппаратная приёмка модели/сборки из них не следует.

До согласия Qt-экран показывает точную сборку роутера, serial/port/size USB,
partition ids, UUID, filesystem/mount states, необратимое удаление всех данных и
SWAP + EXT4. Digest private receipt привязывает этот план. Для новой mounted
флешки требуется отдельно accepted операция `storage-unmount` в signed seed;
старый acceptance initialization сам по себе не разрешает unmount. План отвергает
internal/system, неизвестные/busy состояния, использование любым приложением,
active swap, existing OPKG и совпадающие UUID на других дисках. Отправляются только
точные mounted UUID. Readback обязан сохранить identity диска/разделов и показать
все разделы unmounted до initialization. Также обязателен завершённый native
unmount receipt; передача старого плана не позволяет пропустить этот этап. `UNMOUNTING` опрашивается чтением;
unchanged/no-op, partial/unknown и lost-before-claim не разрешают replay.
Смена UUID/serial/port/size останавливает запись. После компонентов/reboot план
проверяется снова; согласие не восстанавливается из нового inventory.

`native_tls` реализует первое native-доверие без network TOFU. Выберите один
публичный PEM/DER-сертификат, полученный независимым доверенным способом,
проверьте показанные exact origin/SHA-256/expiry и явно подтвердите независимую
сверку отпечатка. Приложение проверяет время и IP SAN, сохраняет обычную
certificate/hostname validation и сверяет exact leaf hash до любых HTTP bytes,
включая `/auth`. Доверие действует для одного origin только в приложении;
OS/browser CA не устанавливается. Public certificate и authenticated identity
hash сохраняются в private local store, поэтому после restart нужен login, но
не повторный импорт/подтверждение сертификата. Изменение origin/leaf/authenticated
identity блокируется; автоматических rotation/rebinding нет. Seed TLS по-прежнему
получает enrollment через этот authenticated native file channel и теперь тоже
сверяет exact leaf pin.

Out-of-band native certificate с правильным IP SAN остаётся обязательным input.
[Официальный мастер настройки](https://support.netcraze.ru/giga/nc-1013/ru/13521-initial-setup-wizard.html)
описывает установку сертификата человеком, а не authenticated программный endpoint
первого доверия; такой endpoint здесь не выдуман. Простое скачивание неизвестного
server certificate или HTTP-диагностика не устанавливают доверие.
[Контракт Python TLS](https://docs.python.org/3.12/library/ssl.html#ssl.create_default_context)
описывает сохранённую стандартную validation. На pinned desktop Python 3.12
`VERIFY_X509_PARTIAL_CHAIN` делает явно подтверждённый exact leaf trust anchor,
включая CA-issued non-self-signed leaf, без импорта issuer. `CERT_REQUIRED`,
hostname/time checks и обязательный peer SHA до HTTP/auth сохраняются. Настоящие
локальные TLS regressions проверяют positive handshake, другой leaf, TLS-valid
sibling при доверенном issuer, несовпадение IP и истёкший leaf. Этот desktop
OpenSSL результат не доказывает native CrazeDNS upstream certificate acceptance. Доверие приложения не устанавливает
browser trust к финальной панели; authenticated fingerprint и явный browser
handoff остаются отдельными. У remote HTTPS/CrazeDNS отдельный owner.
Public GUI остаётся diagnostic до настоящего release provisioning и exact real
hardware acceptance, включая новую операцию.
