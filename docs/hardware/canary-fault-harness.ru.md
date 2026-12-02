# Изолированная fault-лаборатория и будущий аппаратный сценарий

[English](canary-fault-harness.md) · [Основной firmware packet](firmware-canary.ru.md)

Роутера для этой работы нет. Все аппаратные сценарии **не проверены**.
Source-only инструмент `tests/hardware/routerkit_canary.py` создаёт два разных
результата: offline аппаратный campaign и исполняемую synthetic process lab.
Они не разрешают записи, не создают hardware ledger rows и не дают release trust.

## Campaign использует существующий packet

Сформируйте точный packet через `scripts/routerkit_firmware_compatibility.py packet`
по основному runbook. Сохраните его вне Git в owner-only файле. Модель, channel,
display version, exact build и RouterKit revision берутся с выбранного изолированного
стенда; нельзя выдавать новую firmware за старый native contract. Неизвестная
ревизия остаётся unreviewed. Затем выберите одно ограниченное окно:

```sh
python3 tests/hardware/routerkit_canary.py campaign \
  --packet-file "$ROUTERKIT_CANARY_PACKET" --scenario clean-gui \
  --isolation dedicated-nonproduction-router --window-seconds 7200
```

Инструмент восстанавливает и проверяет основной packet его существующим ledger
и repository verifier, сохраняя gates каждой операции. Добавляются scenario check
IDs, `not_tested`/null evidence, окно не более двух часов и резерв cleanup 15 минут.
Ledger не копируется и не меняется. Одна команда планирует одно окно, а не
автоматический прогон всей матрицы. JSON campaign не является исполняемым synthetic
plan. Команд приёма hardware results или повышения их статуса до PASS нет.

| Сценарий | Наблюдения на будущем отдельно разрешённом стенде |
|---|---|
| `clean-gui` | Точное USB confirmation → authenticated seed/Entware → JSON vnext и flat → strict install/health/autostart → выбранный native client/read-back/save → свежая generation/LAN panel TLS → явная recurring subscription → controlled reboot и обычная сеть. |
| `rerun` | Тот же immutable scope, без повторного format, exact native reuse без save, без duplicate worker, unchanged subscription без restart, сохранность Default/невыбранных клиентов. |
| `package-roundtrip` | Check/plan не меняют `/opt`; изолированные test authority/artifacts; apply, повтор UNCHANGED, rollback tuple bytes/modes, сохранённый sequence floor и detached panel worker/fresh generation. |
| `package-precommit-boot` | Наблюдаемый durable `mutating`; прерывание только привязанного собственного worker в принятом окне; неизменённый frozen recovery до candidate import; предыдущий tuple; S00 не стартует Xray, S23 соблюдает принятый boot bit. |
| `package-committed-boot` | Наблюдаемый durable `committed`; ограниченное прерывание; forward completion и schedules; fresh generation без второй замены binary. |
| `subscription-recovery` | Protected HTTPS binding, changed/unchanged и scheduler cycle, отказ missing/ambiguous node, отдельный subscription journal восстанавливается до следующего fetch. |
| `config-failure` | Отказ full unpublished candidate; catchable apply failure/old tuple recovery; failed health оставляет autostart выключенным; exit 3 сохраняет checkpoint и management. Whole-install power-loss гарантии нет. |

В каждом окне сравните до/после WAN/PPPoE/default route/DNS, LAN/Wi-Fi, независимый
management, USB EXT4 `/opt`, trusted Entware, loopback ownership и трафик выбранного
и невыбранных клиентов. При ухудшении обычной сети или recovery access остановите
записи. Network monitor или host test sentinel не доказывают маршрутизацию реального
клиента. Remote HTTPS/CrazeDNS остаётся отдельным optional owning scope; этот
инструмент его не включает и не делает обязательным.

## Synthetic process lab

Нужен clean committed checkout и канонический owner-only родительский каталог вне
Git и `/opt`; избегайте symlink spelling вроде `/tmp` на macOS. Для каждого сценария
нужен новый каталог. Не запускайте как root. Единственный scope — synthetic файлы
и процесс, созданный этим запуском:

```sh
python3 tests/hardware/routerkit_canary.py prepare \
  --lab-root "$ROUTERKIT_LAB_RUN" --revision "$ROUTERKIT_REVIEWED_COMMIT" \
  --scenario update-precommit --isolation synthetic-process \
  --scope synthetic-files-owned-child-only
python3 tests/hardware/routerkit_canary.py run --lab-root "$ROUTERKIT_LAB_RUN"
python3 tests/hardware/routerkit_canary.py inspect --lab-root "$ROUTERKIT_LAB_RUN"
python3 tests/hardware/routerkit_canary.py recover --lab-root "$ROUTERKIT_LAB_RUN"
```

Повторите в новых roots для `update-prepared` и `update-committed`.
`update-rollback` выполняет настоящий updater tuple execute/rollback с synthetic
services и завершается в `run`, без `recover`. Он не проверяет подписи/adoption
пакета или UNCHANGED в apply; эти контракты проверяют существующие updater tests.
Нет hardware, SSH, RMM, RCI, shell, PID, executable, command, environment или
target-root passthrough.

Lab build identity содержит exact Git HEAD, проверку clean tracked/untracked source,
все Python-файлы `scripts/` и `tests/hardware/`, общий closure hash, fixed adapter ID
Python version/host platform и frozen ABI. Другая ревизия, worker, closure, root inode, scope или synthetic target
binding блокирует исполнение до run intent. Каждый child повторно проверяет
identity до работы. Product flag не устанавливается.

Фиксированный child вызывает настоящий `routerkit_update.execute`, который сам
создаёт и меняет journal. Source-test adapter сначала вызывает исходный journal
publisher, затем останавливается после fsync; parent независимо проверяет journal
и current tuple owning validators и сравнивает phase/hash через private inherited
socket. Только после этого fsync-ит interruption intent и посылает SIGKILL своему
unreaped direct `Popen` child. Нет подключения к PID, kill process group или
редактирования journal ради нужной фазы. Cleanup при timeout/error также убирает
только собственного child и не заявляет успешное фазовое прерывание.

`recover` создаёт новый процесс с byte-identical frozen control copy и заменённой
только synthetic service boundary. `recover(boot=True)` обязан вернуть предыдущий
полный tuple для prepared/mutating или завершить forward для committed, без
candidate code и старта сервиса. Ещё один новый процесс проверяет recovery no-op
и отсутствие повторной замены binary. Проверяются все tuple hashes/modes,
выключенный autostart, schedule, protected JSON, extra fragment, sequence floor и
synthetic native/network sentinel. Sentinels доказывают только сохранность файлов
теста.

## Receipts, прерывание и границы

Новый каталог и receipts имеют 0700/0600, owner-only, без symlinks/hard links и
перезаписи. Durable run/recovery intents идут до dispatch; per-root lock исключает
второй orchestrator. Root identity и nonce связывают child handshake. Вредоносный
код того же пользователя и host compromise вне trust boundary лаборатории;
receipt hashes не являются подписями. Root хранится privately на локальном диске,
вне cloud sync, public artifacts и Git; production sources/configs не являются input.

При смерти parent используйте `inspect`. Run/recovery intent без доказанного
completion даёт `UNKNOWN_*_OUTCOME_NO_REPLAY`: нельзя перезапускать, удалять receipts,
править journals или убивать сохранённый PID. Сохраните evidence и расследуйте
приватно. Lab не возобновляет unknown live child или power-loss outcome. Interrupted
receipt с неизменённым pending journal разрешает один явный fresh-process recovery.
При ошибке intent/checkpoint сохраняется. Public output содержит fixed statuses/guard
codes, без private paths, source values, credentials и raw worker errors.

`SYNTHETIC_PASS` доказывает process interruption/recovery в каталоге host filesystem.
Это не USB durability, power loss устройства, реальный S00/S23 boot order, arm64,
Entware, Xray traffic, GUI provisioning, native policy, panel или subscription
acceptance. Во всех результатах hardware validation false. В stock CLI по-прежнему
нет deterministic phase-pause API. Для настоящего стенда нужен отдельно reviewed
target-only instrumented build с exact source/adapter hash, доказанным собственным
target worker, isolated scope/window, observed durable phase и independent management.
В этом изменении такого target executor нет. Нельзя включать hardware faults через
production env switch или изменение frozen control-v1. Все product/security/target/
TLS/signature/lock/recovery gates сохраняются.

Lab целиком в `tests/hardware/`, который исключён текущими runtime package и portable
GUI payload allowlists. Эту границу защищают regression tests. Изменений desktop,
seed или panel owners этот harness не требует.

Git object reads игнорируют replace refs. Terminal completion receipt имеет строгую
схему и ожидаемый result, связанный hash всего plan; пустой, обрезанный, чужой или
неверно типизированный receipt блокирует terminal hint и не разрешает replay.
