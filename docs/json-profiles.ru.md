# JSON-профили и миграция

[English](json-profiles.md) · [Архитектура](architecture/overview.ru.md) · [Обслуживание](update.ru.md)

RouterKit сразу принимает только JSON, без переключателя режима. VLESS URI,
текстовые подписки, Base64 (включая Base64 JSON), JSON-строки со ссылками и старый
wizard отклоняются. HTTPS source по-прежнему проходит ограниченный resolver с
TLS/destination/SSRF/redirect проверками. URL со старым VLESS-текстом выявляется
до применения configs или enrollment подписки. Автоконверсии и fallback нет.

## Контракт импорта

Принимается VLESS outbound object, Xray config с `outbounds` либо массив таких
документов (JSON-подписка). Каждому VLESS outbound нужен непустой `tag`. Для config
ровно с одним VLESS outbound можно задать `remarks` как устойчивую identity;
иначе identity — точный outbound tag. Во всём source identity и семантически
одинаковые узлы должны быть уникальны. Повторные JSON keys, отсутствие identity,
неподдерживаемая запись или неоднозначность отклоняют весь source. Parser не
отфильтровывает неподходящие записи молча.
Структурные keys, читаемые importer, требуют canonical spelling. Известные
зависимости отклоняются независимо от регистра key; case-equivalent keys в
структурном object неоднозначны при любом порядке. Имена HTTP headers остаются
данными, их spelling и значения сохраняются.

Обе JSON-формы settings поддерживаются одновременно:

- Прежняя `settings.vnext`: ровно один server и один user.
- Плоская `settings`: `address`, `port`, `id`, `encryption` и optional user settings.

Область поддержки: VLESS с UUID, TCP/`raw` или XHTTP, security `none`, TLS либо
Reality. Vision flow требует TCP/`raw` с TLS/Reality. Поддерживаемые settings и
полные transport/security objects копируются как JSON без пересборки через URI
model. Сохраняются TLS/Reality options, XHTTP `extra`/`xmux`/независимые download
settings и локальные sockopt/mux без внешних зависимостей. Reality `publicKey` и
новое имя `password` принимаются по отдельности; оба сразу неоднозначны.
Генератор меняет только tag на локальный `vless-<profile>`, сохраняя `raw` в config.
Полный candidate обязан пройти Xray `run -test` перед install/refresh: structural
import PASS не означает аппаратную поддержку каждой option.

Невоспроизводимые зависимости отклоняются явно:

| Input | Граница |
|---|---|
| Непустые source inbounds/routing | Отказ; экспортируйте независимые outbounds. Loopback SOCKS и routing создаёт RouterKit. |
| Непустой source DNS, API, policy, reverse, observatory, balancers и прочие config sections | Отказ; граф зависимостей не импортируется. Upstream hostnames разрешаются принятой средой target. |
| Иные outbound protocols, proxy chains/dialerProxy, reverse, sendThrough, routing marks/interfaces/tproxy | Отказ, в том числе во вложенных XHTTP download settings. |
| Certificate/key files, TLS key logging и известные файловые зависимости | Отказ; source-specific файлы на target не подготавливаются. |
| Неизвестные top-level outbound/stream fields, смешанные settings forms, конфликт transport/security | Отказ. |
| Точные RouterKit builtins `direct/freedom` и `block/blackhole` | Создаются заново; изменённые/переименованные builtin outbounds отклоняются. |
| Logging | Допустимы отсутствие/пустой object либо `loglevel: warning/none` как неактивные metadata. Source log paths не применяются. |

RouterKit управляет 1–3 slots, локальными names/ports, loopback-only listeners,
direct overrides и native bindings. Import не назначает клиентов, не применяет
source default routing и не меняет native policies. Persistent direct overrides
и дополнительные установленные fragments сохраняют прежнюю полную staged
validation и границы recovery.

## Защищённый выбор и генерация

Используйте hidden input, owner-only файл либо имя выделенной `ROUTERKIT_*`
переменной. Listing, selection, errors и repr не печатают source labels,
credentials или URL. Номера первоначального выбора определяйте при локальном
просмотре защищённого source. Явные initial indexes преобразуются в полные
приватные JSON outbounds, а не в recurring bindings.

```sh
python3 scripts/routerkit.py setup --source-file /protected/path/source.secret
python3 scripts/routerkit.py profile-source --source-file /protected/path/source.secret --list
```

Приватный input генератора имеет `schema: routerkit.profiles.v2`. Профиль содержит
`name`, `port` и либо inline `outbound`, либо один защищённый JSON source
(`subscription_file`, `subscription_url_env`, `subscription_url`) с
`select: {"tag": "<точная JSON identity>"}`. В [synthetic example](../examples/profiles.example.json)
используются выделенные имена environment. Input files должны быть owner-only
regular files; значения URL/environment нельзя передавать через argv.
Fuzzy selectors и неявный выбор по порядку source удалены. `setup --reuse-profiles`
принимает новую schema, а не прежнюю URI-обёртку profiles.

## Установленные системы: один переход JSON

Прежние vnext или flat JSON экспортируются сразу в новый тракт. Предварительный
режим совместимости не нужен. Это config migration primitive для будущего
updater, а не общий updater либо boot recovery.

1. Сохраните принятые private binary/config/init checkpoint, saved native config
   и management path. Зафиксируйте slots/ports/direct overrides. Если старый
   copied worker запланирован, выключите его schedule прежним принятым кодом
   до maintenance transition.
2. Экспортируйте установленный JSON без active writes на target либо из
   защищённой offline-копии двух RouterKit fragments:

   ```sh
   python3 scripts/routerkit.py migrate-profiles --config-dir /opt/etc/xray/configs --output /protected/path/profiles.json
   python3 scripts/routerkit.py setup --reuse-profiles /protected/path/profiles.json
   ```

   Нужен точный установленный RouterKit profile set и builtins; custom inbound settings требуют явного review. Экспорт сохраняет names,
   порядок slots, local ports и поддерживаемый исходный JSON даже при перестановке
   outbounds. Non-loopback/неоднозначное состояние отклоняется. Выход owner-only;
   существующий файл экспорта не перезаписывается.
3. Просмотрите strict plan. Выполняйте отдельную [процедуру обслуживания binary/config](update.ru.md)
   для нового repository pin: докажите exit старого процесса, подготовьте pinned
   binary, проверьте полный candidate до apply, затем runtime/HTTPS до autostart.
   Export не заменяет binary, не применяет configs, не меняет native bindings и
   не расширяет hardware support. Installer сохраняет persistent direct overrides;
   ручная правка routing сама по себе не является persistent override.
4. Для recurring refresh получите **настоящий JSON HTTPS source**, затем явно
   настройте точные identity bindings и обновите copied bundle:

   ```sh
   python3 scripts/routerkit.py subscription configure --yes
   python3 scripts/routerkit.py subscription enable --yes
   ```

   Enrollment сравнивает полный поддерживаемый JSON, нормализуя vnext/flat,
   UUID/DNS case, TCP/raw и Reality publicKey/password aliases только для сравнения,
   сохраняя прежнее ограниченное исключение server-port drift. Сравнение Reality
   aliases применяется и к поддерживаемым XHTTP download streams.
   Другие намеренные изменения требуют явного защищённого generated selection.
   Refresh использует сохранённые точные identity, никогда порядок или fuzzy
   names. Missing/duplicate identity дают отказ до apply. Статический JSON export
   не становится recurring source. Checkout refresh не заменяет copied worker.
   Неудачный JSON enrollment сохраняет active config и прежние source/bindings;
   оставьте старый schedule выключенным до успешного enable JSON worker.

Новый pin/import тракт проверен offline/synthetic и host-platform config tests.
Новой приёмки Linux-роутера, firmware, reboot или реального клиента нет.
Исторические hardware records относятся только к своей исходной ревизии.
