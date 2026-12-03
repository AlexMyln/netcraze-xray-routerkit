# Исходный адаптер fault-тестов updater на изолированном target

[English](target-updater-fault.md) · [Synthetic лаборатория](canary-fault-harness.ru.md) · [Контракт транзакции](../architecture/update-transaction.ru.md)

`tests/hardware/routerkit_target_fault.py` и `routerkit_target_worker.py` — отдельно
проверяемый **target-only исходный адаптер**. Роутера при разработке не было;
аппаратная приёмка остаётся **not_tested**. Это не установленная функция продукта,
не native/seed executor, не provisioning authority и не аппаратный результат.
Для эксперимента на рабочей станции остаётся существующая synthetic лаборатория.

## Область и внешнее ревью

Единственная операция — обычный signed offline `update apply` на уже принятом и
adopted изолированном runtime с остановкой в durable `mutating` либо `committed`
и SIGKILL созданного этой попыткой worker. `mutating` наблюдается до quiesce и
остановки сервиса; `committed` — после health/epoch проверки нового runtime, до
восстановления расписаний. Это контролируемое прерывание процесса, **не** физическое
отключение питания/USB и не проверка порядка загрузки.

Entrypoint отвергает не-Linux, не-arm64 и не-root до доступа к `/opt` и создания
receipts. Нет passthrough root/executable/command/PID/transport/service/native/test
или окружения. Обязательны literal `/opt`, внешний writable EXT4 USB с точной
identity, trusted opkg/Python/OpenSSL/curl, установленные frozen bytes/entrypoints,
принятые active tree/binary/storage, подпись metadata, точные package/Xray pins,
sequence floor и общий writer lock. Нельзя создавать trust, выполнять adoption,
устанавливать prerequisites или подставлять чужой firmware label ради прохождения
адаптера. Для недостающих условий нужен отдельно разрешённый owning workflow.

Перед target-вызовом независимый reviewer должен проверить точные приватные байты
плана и вернуть их SHA-256 через доверенный канал ревью оператора. Хеш плана —
**привязка к решению оператора**, не подпись. Адаптер не создаёт и не удостоверяет
это внешнее разрешение. Самостоятельно вычисленный хеш, совпавший campaign packet,
synthetic receipt или source PASS не доказывает изоляцию, независимое восстановление
или текущую аппаратную приёмку. Эта работа не поставляет реального reviewed target
plan/evidence. Пока их нет, handoff: выбрать один изолированный target/USB и
независимый recovery path, проверить точные lab source и adopted runtime,
подготовить isolated signed inputs под существующим принятым trust, затем приватно
проверить план/окно. Native/component/seed/firmware/network/power/reboot операции
этим не разрешаются.

## Приватный неизменяемый план

Каждой попытке нужен новый canonical owner-only каталог вне checkout и `/opt`,
на независимо восстанавливаемом приватном хранилище. Режим каталога 0700;
input/receipt файлы — 0600, regular, владелец вызывающий root, без symlink/hardlink.
План привязан к device/inode каталога. Здесь могут находиться чувствительные
артефакты; каталог и raw output нельзя публиковать. Данные ограничены по размеру,
повторные JSON keys запрещены, receipts не перезаписываются. Адаптер создаёт
кандидат; точный план разрешает только внешнее ревью. Исполняемые sealed-копии
имеют режим 0400 в приватном каталоге 0700.

Точные поля `plan.json` определяет owning `validate_plan`:

| Поле | Проверяемое значение |
|---|---|
| `schema` | `routerkit.target-fault-plan.v1` |
| `source` | Точный `source_identity(reviewed_commit)` из clean full committed checkout на target: raw Git blobs без replace refs, все Python-файлы `scripts/` и `tests/hardware/`, aggregate closure, хеш двух файлов адаптера, Python/host identity и frozen ABI/hash. Не даёт authority. |
| `scope` | `one-isolated-target-signed-package-owned-child-sigkill` |
| `isolation` | `dedicated-nonproduction-router-expendable-usb` |
| `target` | Точный `storage` из owning target guard (`device`, `major`, `minor`, EXT4 `filesystem_id`), `boot_epoch` frozen `boot_identity()`, `active_sha256` принятых байтов `active.json` и `tuple_sha256` owning snapshot (все существующие tuple hashes/modes, включая protected JSON/configs). Identity runtime не является firmware acceptance row. |
| `recovery` | SHA-256 canonical encoded `target`, SHA-256 приватного `recovery-evidence.json`, literal true `independent_management_verified`/`restore_path_verified`, отдельно проверенные reviewer. Это его attestations, не сетевые проверки адаптера. |
| `phase` | Только `mutating` либо `committed`. |
| `window` | Integer Unix `start`/`end`, разница 1800–7200 секунд. Mutation/interruption сохраняет 900 секунд на cleanup плюс bounded deadline worker 240 секунд. Автопродления нет. |
| `nonce` | Новый lowercase hex nonce из 64 символов для одной попытки. |
| `root_identity` | Два integer: device/inode receipt каталога. |
| `inputs` | Точные хеши фиксированных `metadata.json`, `signature.bin`, `package.tar`, `xray.zip`. Настоящий updater всё равно проверяет подписи, metadata, полный package, archive/version и sequence; эти хеши не заменяют его gates. |

`source_identity` — read-only source helper, не установленный CLI и не target
preflight. Reviewer независимо сверяет lab source и active generation closure;
принятую generation выбирает frozen owner, а не переданный candidate path.
Production/private signing material не принимается. Входом служат только отдельно
подготовленные isolated signed файлы.

Сначала получить read-only snapshot в новый защищённый файл вне `/opt`/Git:

```sh
/opt/bin/python3 -I -B tests/hardware/routerkit_target_fault.py snapshot \
  --revision "$ROUTERKIT_REVIEWED_COMMIT" \
  --output-file "$ROUTERKIT_TARGET_SNAPSHOT"
```

Owning frozen read-only dispatch/tree proof предшествует импорту точного
проверенного installed snapshot owner. Recovery не выполняется, `/opt` не
записывается. Reviewer использует приватный `target_sha256` для привязки независимо
проверенного recovery evidence. Точные поля `recovery-evidence.json`: `schema` =
`routerkit.target-recovery-review.v1`, `target_sha256`,
`management_evidence_sha256`, `checkpoint_sha256` и literal true
`independent_management_verified`/`restore_path_verified`. Два evidence hash
относятся к независимо проверенным приватным management/checkpoint материалам;
адаптер не создаёт и не удостоверяет эти внешние факты.

Затем подготовить кандидат с четырьмя фиксированными файлами из private inputs:

```sh
/opt/bin/python3 -I -B tests/hardware/routerkit_target_fault.py prepare \
  --run-root "$ROUTERKIT_TARGET_FAULT_RUN" \
  --revision "$ROUTERKIT_REVIEWED_COMMIT" --phase mutating \
  --window-start "$ROUTERKIT_WINDOW_START_UNIX" --window-seconds 3600 \
  --inputs-directory "$ROUTERKIT_ISOLATED_INPUTS" \
  --recovery-evidence-file "$ROUTERKIT_RECOVERY_EVIDENCE"
```

`prepare` повторно проверяет target/source/tuple и recovery binding, копирует
private inputs и детерминированно фиксирует device/inode/hashes/scope/window;
случаен только nonce новой попытки. Пишется private candidate, не `/opt`, acceptance,
trust key или permission receipt. Recovery и импорт candidate не выполняются.
Результирующий план нужно проверить и отдельно вернуть его точный hash.

После ревью, на этом точном target в согласованном окне:

```sh
/opt/bin/python3 -I -B tests/hardware/routerkit_target_fault.py run \
  --run-root "$ROUTERKIT_TARGET_FAULT_RUN" \
  --reviewed-plan-sha256 "$ROUTERKIT_REVIEWED_PLAN_SHA256"
/opt/bin/python3 -I -B tests/hardware/routerkit_target_fault.py inspect \
  --run-root "$ROUTERKIT_TARGET_FAULT_RUN" \
  --reviewed-plan-sha256 "$ROUTERKIT_REVIEWED_PLAN_SHA256"
/opt/bin/python3 -I -B tests/hardware/routerkit_target_fault.py recover \
  --run-root "$ROUTERKIT_TARGET_FAULT_RUN" \
  --reviewed-plan-sha256 "$ROUTERKIT_REVIEWED_PLAN_SHA256"
```

Это команды будущего reviewed стенда, а не разрешение запускать их сейчас на
рабочей станции или production роутере. В адаптере нет download/remote transport;
фиксированный updater получает все четыре локальных offline input файла.

## Owning исполнение и восстановление

Parent завершает bounded target/preflight под product lock, отпускает его,
создаёт exclusive hash-checked 0400 `sealed/` копии проверенных inputs, надёжно
сохраняет `run-intent.json`, затем запускает один фиксированный
`/opt/bin/python3` worker с inherited private socket. Child повторно проверяет
план/sealed inputs/target под своим product lock. Owning updater открывает только
эти фиксированные копии: подмена original после preflight не выбирает другой
валидно подписанный package. Same-root malicious modification остаётся вне
trust boundary. Child вызывает настоящий неизменённый frozen
`dispatch`: target guard → locked frozen recovery → active tree/storage proof.
Отдельно pinned lab wrapper удерживает только точный ожидаемый exec handoff,
восстанавливает `os.execve`, проверяет interpreter/argv/environment и вызывает
публичный updater `main(apply)` выбранной принятой generation. Каждый installed
Python owner/dependency должен совпадать с отдельно проверенным lab source closure;
весь current tuple сверяется с планом до dispatch и под lock child. С updater делится
один экземпляр pinned `routerkit_control`, включая `_HELD`; нет inherited lock FD,
BUSY bypass или собственной реализации recovery.

Только lab child оборачивает `control.publish`: сначала настоящий publisher
(file/parent-directory fsync), затем owning journal/current-tuple validation и
сообщение о выбранной фазе. Journal не подделывается; services/synthetic runtime
не подменяются. Parent независимо читает phase/journal/sequence-floor hashes и
before-active binding, сверяет private handshake со своим direct `Popen` child,
nonce и Linux epoch, fsync intent, повторно проверяет identity и посылает SIGKILL
этому ещё не reaped child. Нет attach к сохранённому PID, `killpg` или чужому
процессу. При ошибке сигнал cleanup также требует отдельный durable unknown/no-replay
intent и открытое окно; иначе закрывается только protocol channel. Reap допускается
только для всё ещё идентифицированного child, без заявления успешного fault-теста.

`recover` требует точный доказанный interrupted journal и новый one-shot intent.
Новый worker вызывает неизменённый frozen `recover(boot=True)` до импорта generation,
проверяет все tuple bytes/modes и accepted tree; ещё один новый worker доказывает
no-op recovery. Sequence-floor hash должен сохраниться. Это останавливает реальный
Xray и восстанавливает schedules/init modes из journal; Xray намеренно не стартует.
Итоговый статус `FROZEN_RECOVERY_COMPLETE_SERVICE_START_HANDOFF` требует последующего
owning разрешённого service/start и live health/client/ordinary-network workflow.
Это не доказывает работу S00/S23 или физической перезагрузки.

## Неизвестный результат и оставшиеся gates

Незавершённый input sealing также запрещает replay. Intent без доказанного завершения — `UNKNOWN_*_OUTCOME_NO_REPLAY`. Пропущенная фаза,
завершившийся child, timeout, EOF, другая identity, повреждённый journal/receipt
требует сохранить evidence и остановиться. Read-only `inspect` допускает истёкшее
окно; mutation требует исходное открытое окно и тот же boot. Нельзя удалять receipts,
повторять update, убивать сохранённый PID, продлевать окно или править journal ради
recovery. После boot/storage/source drift либо unknown outcome передать сохранённые
материалы reviewer и owning frozen recovery procedure; адаптер не продолжает
неизвестного child. Receipt hash не подпись; злонамеренная same-root модификация и
host compromise находятся за пределами доверия этого source tool.

Выход всегда сохраняет hardware validation/physical faults/production authority
false. Target execution не испытан. Всё ещё нужны точное изолированное железо,
внешнее ревью plan/isolation/recovery, принятые signed artifacts/runtime, реальное
наблюдение target phase, client traffic, USB durability, power-loss, boot и service
recovery. Hardware ledger не записывается. Runtime-package и portable GUI allowlists
исключают эти test tools. Regression tests проверяют исключение, frozen bytes,
invalid plans/ownership, настоящий process journal interruption/recovery, unknown
no-replay и реальный frozen dispatch до signature rejection updater.
