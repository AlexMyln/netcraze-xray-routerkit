# Native API и offline seed: контракт исходников

[English](native-seed.md) · [Архитектура GUI](desktop-installer.ru.md)

Продолжение 6.1 добавляет typed native operations, сборщик offline seed,
Ed25519-проверку с отдельным назначением подписи и узкий target first-run сервис.
Публичный GUI по-прежнему выполняет на настоящем роутере **только диагностику**.
Production authority, runtime capsule, точная аппаратная приёмка и полный native
stage adapter не provisioned. Это ещё не готовый production installer.

## Первичные доказательства на 2026-12-01

Точные URL, размеры, SHA-256 и страницы перечислены в [английском контракте](native-seed.md#primary-evidence-inspected-as-data-on-2026-12-01).
Изучены официальный CLI manual NC-3812 5.1, SquashFS официальной 5.1.9
`5.01.C.9.0-3` и её web client как данные, документация OPKG и официальный
Entware ARM64 installer. Код прошивки на Mac не выполнялся. Наблюдение схемы
не является проверкой поведения на железе; unreviewed patch матрицы не импортирован.
Serial/ISA normalization и полный network/boot snapshot ещё требуют доказательства.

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

## Seed и доверие

`manifests/entware-seed.json` фиксирует snapshot каталогов и полную closure из
51 пакета с versions/sizes/SHA-256 и единственным явным virtual provider.
Сборщик проверяет IPK control identity/dependencies, data paths/links/modes.
Текущий BusyBox IPK имеет setuid и исключён; начальный закреплённый BusyBox
получает обычный executable mode. Vendor installer, HTTP feeds, dropbear,
известные пароли и изменения SSH не включены. На target используется только
offline opkg с локальной closure, без update/сетевого resolver. Cron schedule
не создаётся; recurring subscription остаётся явным opt-in существующего owner.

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
save; полная интеграция native/network стадий пока gated. Завершение панели
подтверждается completed job и обычным Home gate; наличие config файла не
отключает first-run канал. После явного handoff capability и boot hook выключаются.

## Границы проверки

Windows/Linux tests проверяют native TLS wire, подписи/pins/closure/archives,
selected USB, component/noop/catalog guards, повреждение upload, fresh-process
resume и private detached jobs. Qt сохраняет полный synthetic wizard path.
Linux CI дополнительно собирает реальную pinned closure и запускает ARM64
Python/SSL, OpenSSL, curl, opkg и detach primitive через QEMU userspace.
Это не запуск install hook, не проверка package postinst, USB/mount/NDM/reboot и
не аппаратная приёмка. Unsigned Entware seed binary не публикуется в artifacts.

Открыты exact native identity/network/boot/media acceptance, автоматический
reconnect и полный GUI stage adapter, отдельная provisioning цепочка доверия
seed/runtime и canary на оборудовании. Исходники/fixtures пригодны для ревью,
но публичный app сохраняет gates. Merge, production release и пункт 7 не запускались.
