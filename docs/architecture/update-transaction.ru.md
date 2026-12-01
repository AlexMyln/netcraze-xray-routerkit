# Транзакция обновления пакета RouterKit (control ABI 1)

[English](update-transaction.md) · [Эксплуатация](../update.ru.md)

Это функциональность исходников/CI. Изменение не создаёт production release
authority, доверенный канал или опубликованный пакет и не добавляет аппаратную
приёмку/reboot proof. Панель Entware и firmware matrix остаются отдельными этапами.

## Layout и доверие

- `/opt/lib/routerkit/control-v1/routerkit_control.py` — неизменяемый stdlib-only
  recovery/dispatch. Adoption устанавливает его один раз; пакет обязан содержать
  те же байты. Смена ABI требует отдельного reviewed adoption, не self-update.
- `/opt/lib/routerkit/releases/<content digest>` — полное неизменяемое runtime
  code, templates, pin Xray и service packs direct-правил. Python не пишет
  bytecode; active record содержит hash, размер и mode каждого файла.
- `/opt/bin/routerkit`, `S00routerkit-recover`, guarded `S23xray-direct` —
  стабильные entrypoints. S00 выполняет recovery до S10cron/S23. Service и copied
  worker также проходят guard; pending recovery failure блокирует исполнение
  candidate. Аудит/тесты checkout не становятся аппаратной приёмкой на роутере.
- `/opt/var/lib/routerkit/update` — active record, один приватный tuple,
  write-ahead journal, rollback receipt и monotonic sequence floor. Это приватное
  состояние цели, не release assets. Не более трёх code generations: два принятых
  и candidate. Неизвестные остатки требуют именованного handoff.
- `/opt/etc/routerkit/update-trust.json` — owner-only authority, установленная
  явно по независимому доверенному пути. Ключи, trust/channel не создаются сами.

Строгий `routerkit.release.v1` подписывает точные JSON bytes Ed25519 и связывает
repository, числовую версию пакета, sequence, expiry, полный source commit,
compatibility ABI/schema/architecture, точные URL/размер/hash пакета, hashes всех
файлов и полный reviewed manifest Xray. Пакет — воспроизводимый uncompressed
USTAR, максимум 16 MiB / 256 regular files / 4 MiB на файл. Traversal, links,
sparse, duplicate/unknown members, PAX, лишние файлы, неверные hashes и смена
control ABI отклоняются. Xray сохраняет bounded ZIP extraction, точный archive
hash и semantic release check со стандартным официальным banner.

Trust record имеет ровно `schema: routerkit.update-trust.v1`, `public_key_der`
(hex 44-byte Ed25519 SubjectPublicKeyInfo), его SHA-256 `fingerprint`,
`metadata_url` и положительный `minimum_sequence`. URL — точный HTTPS GitHub
release asset этого repository; detached signature лежит по URL плюс `.sig`.
Проверку выполняет готовый [OpenSSL pkeyutl](https://docs.openssl.org/3.1/man1/openssl-pkeyutl/)
с `-verify -pubin -keyform DER -rawin`. Самописной криптографии нет.
Нужны доверенные `/opt` Python/curl/OpenSSL/opkg. В официальном
[arm64-каталоге Entware](https://bin.entware.net/aarch64-k3.10/) есть `openssl-util`;
prerequisites устанавливают отдельно по принятому Entware пути. Updater не
заменяет Python/OpenSSL и не устанавливает пакеты внутри транзакции. Добавленные
prerequisites остаются аддитивными, их автоматический откат не обещается.
Для expiry нужны корректные часы. Minimum sequence и сохраняемый floor блокируют
replay после rollback. Смена ключа — явная provisioning операция, не ответ канала.

Check/plan работают и на workstation с temporary files и переданным public trust
record. Они не исполняют target code и не пишут `/opt`. Загрузки используют
существующие bounded TLS/address/SSRF/pinned-peer/destination/redirect gates.
Proxy environment, upstream latest и соседний unsigned checksum не дают доверия.

## State machine и порядок writes

```text
check/signature -> bounded package verification -> target prerequisites
 -> stage code + pinned Xray + полный текущий config
 -> exact version нового Xray + полный run -test + JSON/source compatibility
 -> reserve checkpoint/restore space -> checkpoint/fsync -> journal(prepared)/fsync
 -> journal(mutating)/fsync -> suspend принятых cron/init boot modes
 -> stop и доказательство выхода точного old epoch
 -> publish code pointer/binary/config/init/совместимого worker
 -> new executable/epoch + loopback ownership + direct/все profile HTTPS
 -> journal(committed)/fsync -> восстановить init/cron modes + проверить scheduler
 -> durable rollback receipt -> удалить journal
```

Одно подтверждение относится ко всей транзакции; `--yes` — уже разрешённый вызов.
Writes требуют root Linux arm64, literal read-write external USB EXT4 `/opt`,
принятую device/filesystem identity, trusted `/opt` prerequisites и общий
nonblocking flock. Перед каждым write проверяется backing device. Это прежний
subscription lock inode: старые workers тоже исключают update. Текущие install,
bootstrap, routing, subscription и autostart используют его. Вложенные helpers
одного процесса допустимы; публичного skip-lock/env bypass или inherited-FD
исключения нет.
После recovery/проверки generation subscription dispatch исполняет внутреннюю
реализацию напрямую, завершая цепочку CLI/worker. Enable проверяет copied bundle
отдельным read-only helper в свежем процессе при сохранённом writer lock
родителя. Recovery инспектирует старый accepted bundle через его существующий
read-only API и не требует нового copied helper в before-tuple.
Raw service вызывается owning helper под lock, без вложенного CLI deadlock. Pending journal блокирует другие writers.

Blobs fsync предшествует journal. Каждая публикация создаёт exclusive private
временный файл, сбрасывает content/mode, делает rename и fsync parent. Все blobs
и checkpoint directory долговечны до journal, разрешающего active mutations.
Journal содержит before/after hashes и modes. Recovery принимает только одну из
записанных форм или строго определённые quiescent init/cron states. Drift,
небезопасные пути, повреждённые blobs, нечитаемая process identity и недоказанный
stop сохраняют checkpoint и дают `UNPROVEN` / exit 3. Multi-path writes имеют
recovery semantics, не являются atomic.

Tuple сохраняет полный config, extras/local manifest при наличии, source/exact
bindings, routing overrides, binary, active code record, init modes, совместимый
copied worker и принятые cron bytes. Обновление не перегенерирует configs/endpoints
и не меняет native state. Источник без совместимого JSON/exact bindings даёт
`JSON_SOURCE_HANDOFF` до cutover. Нет URI conversion, угадывания credentials или
скрытого enrollment. Native Proxy/Policy/client assignments, Default, DNS, Wi-Fi
и firewall отсутствуют в write allowlist.

## Recovery и ограничения

До durable commit recovery останавливает принятые old/new executable epochs,
восстанавливает прежний tuple, проверяет все code hashes и лишь потом запускает
и проверяет старый runtime. После commit восстанавливает принятый новый tuple
вперёд, включая расписание. После запуска recovered процесса binary path снова
не заменяется. Nonboot recovery доказывает локальный runtime/listeners/scheduler;
работу прежнего upstream гарантировать нельзя. Boot recovery восстанавливает
state без запуска Xray; guarded S23 позднее соблюдает прежний autostart bit.
Выключенные autostart и расписание остаются выключенными.

SIGINT/TERM/HUP запускают recovery после cleanup process group helper. Stable
recovery также завершает доказанные orphan launcher epochs/groups до остановки
Xray; известные stale locks удаляются после ownership/boot proof. SIGKILL
и power loss обрабатывает новый стабильный процесс только по durable state.
Должны оставаться доступны stable control plane, trusted interpreter, читаемый
USB и management path. Hardware/filesystem corruption протокол не исправляет.
При UNPROVEN не удаляйте journal и не восстанавливайте отдельные файлы в обход
транзакции. Порядок Entware S00/S10/S23 и USB reboot behaviour требуют настоящей
приёмки для конкретного model/build.

Явный rollback восстанавливает один retained tuple. Подготовка следующего update
удаляет прежнюю rollback generation, но не снижает sequence floor. Отказ при
подготовке candidate оставляет принятый runtime; неизвестные staging остатки
дают handoff, а не рекурсивное удаление чужих файлов. Это package updater,
не firmware installer и не unattended apply.

[VPN/update панель](../panel.ru.md) использует этот же backend без изменения control-v1. Auth/access state и stable supervisor панели вне frozen tuple ABI 1; package apply/rollback проверяют их совместимость до mutation.
