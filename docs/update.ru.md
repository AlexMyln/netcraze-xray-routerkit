# Обслуживание и обновление

[English](update.md) · [Архитектура и ограничения](architecture/overview.ru.md) · [Восстановление](restore.ru.md)

`routerkit update check|plan|apply|status|rollback` использует единый
детерминированный package backend. Это source/CI functionality: production trust
key, подписанный канал и production package этим изменением не публикуются.
[Лёгкая VPN/update панель](panel.ru.md) реализована в исходниках и использует этот же backend. Честный default — `TRUST_NOT_CONFIGURED`.

## Путь package update

На принятой существующей установке однократный `python3 scripts/routerkit.py
update adopt --device /dev/sda1 --yes` устанавливает frozen entrypoints из
reviewed source. Замените пример partition явно определённым внешним USB target.
Adoption требует текущий pinned Xray, совместимый installed JSON и проверенный
работающий runtime. Это не установка Xray с нуля: сначала выполняется обычный
setup. До подписанного пакета записываются local version/sequence zero. Adoption
проверяет hash/extraction pinned ZIP и сравнивает hash извлечённого Xray с
установленным executable до публикации active state/entrypoints. Одного exact
version/banner недостаточно: другой binary даёт
`INSTALLED_XRAY_ARTIFACT_MISMATCH`. `--xray-archive` принимает prestaged pinned
ZIP с теми же gates. Эта проверка не заменяет и не перезапускает сервис.
Нужны trusted Entware Python, curl, opkg и OpenSSL с Ed25519 `pkeyutl -rawin`.
Prerequisites устанавливаются отдельно; updater не заменяет свой interpreter
и не устанавливает пакеты скрыто внутри транзакции.

После явного out-of-band provisioning authority обычное обновление на роутере
не требует Git и source checkout:

```sh
routerkit update check
routerkit update plan
routerkit update apply
routerkit update status
routerkit update rollback --yes
```

Apply/rollback запрашивают одно подтверждение; `--yes` — уже разрешённый вызов.
Все результаты — secret-safe JSON `routerkit.update-status.v1`. Check/plan пишут
только temporary acquisition files и не исполняют candidate code. На workstation
`--trust-file` выбирает явно доверенный public anchor; apply использует только
установленный trust record цели. `--metadata-file`, `--signature-file`,
`--package-file`, `--xray-archive` дают prestaged input с теми же signature/hash
проверками. Нет доверия соседнему checksum и выбора arbitrary upstream latest.

См. [layout, schema подписи, lock, durability и recovery](architecture/update-transaction.ru.md).
`JSON_SOURCE_HANDOFF` требует защищённый совместимый JSON source/exact bindings
до cutover. `UNPROVEN` / exit 3 сохраняет private checkpoint; используйте stable
recovery, а не частичный ручной restore. Native assignments, Default, DNS, Wi-Fi
и firewall не меняются. Выключенные autostart/cron остаются выключенными.
Новая аппаратная приёмка и reboot proof всё ещё необходимы.

## Сборка unsigned пакета для review

Из чистого reviewed checkout выберите числовую version, monotonic sequence,
expiry epoch и будущий точный release-asset URL. Выполните `python3
scripts/routerkit_package.py --output <private-temporary-directory> --version
<version> --sequence <sequence> --expires <epoch> --package-url <url>`.
Builder создаёт deterministic `routerkit.tar` и unsigned `release.json`,
сканируя public runtime content. Внешняя authority подписывает точные metadata
bytes Ed25519 и публикует package/metadata/signature только на следующем release
этапе. Build не создаёт private key/trust, не публикует assets и не включает
unattended apply. Source/CI, настоящее опубликованное доверие и hardware
acceptance остаются отдельными gates.

## Прежние операции с отдельными слоями

У команд ниже сохраняются более узкие lifecycles. Checkout refresh и standalone
binary bootstrap не означают завершённую package transaction.


Перед переходом установленного vnext/скопированного worker на эту ревизию см. [JSON-only миграцию](json-profiles.ru.md). Export сохраняет slots/ports; recurring refresh требует настоящий JSON source. Режима совместимости URI/text/Base64 нет.

## До изменения установленного RouterKit

Один раз установите принятые model/build, literal target `/opt`, management/recovery path, текущие code/artifact, настроенные slots/ports, direct overrides, native policy/client scope, autostart и subscription state. Сохраните нужный saved router config и private runtime checkpoint. Используйте доказанные данные повторно, пока состояние не изменилось.

Обслуживание не разрешает несвязанные изменения firmware, DNS, Wi-Fi, Default policy или client assignment. Используйте проверенный release/commit и его manifest. Выбор нового upstream Xray относится к reviewed implementation/compatibility work, а не к загрузке «latest» на target.

## Repository code

В чистом checkout проверьте branch, commit и локальные изменения:

```sh
git status --short --branch
git rev-parse HEAD
```

Получите/проверьте нужный release либо branch штатным repository workflow, сохраняя все local/ignored/private материалы. Для уже проверенного обновления `main` в подходящем чистом main checkout:

```sh
git pull --ff-only origin main
```

Не используйте reset/clean для удаления неизвестных edits и не переносите private source/config/archive в публичное дерево. Checkout refresh не устанавливает configs, не заменяет Xray, не включает autostart и не обновляет установленный worker bundle. Принятый code передаётся на target через разрешённый transport.

## Subscription source и скопированный worker

Чтобы обновить server parameters из сохранённого HTTPS source, на target:

```sh
python3 scripts/routerkit.py subscription run
python3 scripts/routerkit.py subscription status
```

После доставки проверенного совместимого checkout обновите копию worker:

```sh
python3 scripts/routerkit.py subscription enable --yes
```

Команда выполняет настоящее немедленное refresh/verification до копирования самодостаточного bundle и включения fixed schedule. Это не check-only и не общая release transaction RouterKit. Сохраняйте protected source и точные bindings. Явный configure нужен при реальном изменении source либо выбранных node identities; нельзя угадывать узлы по порядку. См. [подписку](subscription-refresh.ru.md).

## Повторная генерация configs

Используйте protected source/reuse и сохраняйте intended slots/ports. Сначала strict plan:

```sh
python3 scripts/routerkit.py setup --source-file /protected/path/source.secret
python3 scripts/routerkit.py install --generated generated
```

На target после принятия плана:

```sh
python3 scripts/routerkit.py install --generated generated --apply --enable-autostart
```

Installer сохраняет дополнительные existing fragments, применяет persistent direct overrides в staging, проверяет полный candidate, публикует configs/init и проверяет новый runtime. Native objects/assignments не меняются. Если endpoint set изменился, native planning/verification является отдельным явным этапом. Source bindings подписки должны по-прежнему соответствовать выбранным профилям.

При ошибке проверьте названный этап и checkpoint. Completed install с failed healthcheck — изменённая установка, требующая recovery/диагностики, а не доказанный автоматический откат. При failed traffic checks не включайте autostart.

## Xray binary

Adopted runtime отклоняет standalone `bootstrap --apply`: используйте package transaction, сохраняющую принятый binary/code record.


`bootstrap` планирует repository pin. `bootstrap --apply` устанавливает/заменяет этот pin с architecture/opkg/HTTPS/hash/version/extraction gates и binary backup/rollback. Он не выбирает newest upstream, не останавливает/перезапускает существующий service, не проверяет прежние configs новым runtime и не выполняет end-to-end acceptance. После path replacement старый процесс может продолжать использовать прежний executable.

Не заменяйте binary path под непроверенным работающим процессом. До replacement спланируйте и докажите reviewed stop/epoch exit, сохраняя binary/config recovery tuple и management. Для работающего сервиса заранее спланируйте maintenance window и восстановление binary/config/runtime до replacement; см. [bootstrap contract](architecture/bootstrap-execution-model.ru.md) и [artifact pin](xray-artifact-pin.ru.md). Standalone binary success не равен завершённому обновлению. Guarded package path описан выше; standalone bootstrap сохраняет свою узкую границу.

## Приёмка и откат

На target после намеченных runtime changes:

```sh
python3 scripts/routerkit.py healthcheck
python3 scripts/routerkit.py autostart --verify
python3 scripts/routerkit.py subscription status
```

Проверьте также native assignment выбранного клиента, доступные из policy DNS/domain HTTPS и обычную сеть. Reboot proof требует разрешённой реальной перезагрузки и всей recovery chain. Version output, curl/IP success и зелёные offline tests не заменяют эти gates.

Храните private checkpoint до принятия результата оператором. Выбирайте нужный слой [восстановления](restore.ru.md); нельзя восстанавливать whole startup config от другой модели. Новое заявление о hardware/firmware support требует собственного model/build/operation evidence.
