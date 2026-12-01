# Обслуживание и обновление

[English](update.md) · [Архитектура и ограничения](architecture/overview.ru.md) · [Восстановление](restore.ru.md)

В этой версии нет общей команды `routerkit update` и панели. Repository code, Xray binary, установленные configs, autostart и скопированный subscription worker имеют отдельные lifecycles и границы отката. Git pull либо успешный bootstrap не равны завершённому обновлению всего комплекса.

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

`bootstrap` планирует repository pin. `bootstrap --apply` устанавливает/заменяет этот pin с architecture/opkg/HTTPS/hash/version/extraction gates и binary backup/rollback. Он не выбирает newest upstream, не останавливает/перезапускает существующий service, не проверяет прежние configs новым runtime и не выполняет end-to-end acceptance. После path replacement старый процесс может продолжать использовать прежний executable.

Не заменяйте binary path под непроверенным работающим процессом. До replacement спланируйте и докажите reviewed stop/epoch exit, сохраняя binary/config recovery tuple и management. Для работающего сервиса заранее спланируйте maintenance window и восстановление binary/config/runtime до replacement; см. [bootstrap contract](architecture/bootstrap-execution-model.ru.md) и [artifact pin](xray-artifact-pin.ru.md). Standalone binary success не равен завершённому обновлению. Будущий combined updater описан в [плане](roadmap.ru.md), это не доступная команда.

## Приёмка и откат

На target после намеченных runtime changes:

```sh
python3 scripts/routerkit.py healthcheck
python3 scripts/routerkit.py autostart --verify
python3 scripts/routerkit.py subscription status
```

Проверьте также native assignment выбранного клиента, доступные из policy DNS/domain HTTPS и обычную сеть. Reboot proof требует разрешённой реальной перезагрузки и всей recovery chain. Version output, curl/IP success и зелёные offline tests не заменяют эти gates.

Храните private checkpoint до принятия результата оператором. Выбирайте нужный слой [восстановления](restore.ru.md); нельзя восстанавливать whole startup config от другой модели. Новое заявление о hardware/firmware support требует собственного model/build/operation evidence.
