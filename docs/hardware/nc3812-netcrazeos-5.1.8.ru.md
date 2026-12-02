# Hopper SE NC-3812: native syntax contract 5.1.8

Дата исторических наблюдений: **2026-10-17**, Europe/Samara. Независимое source review: **2026-12-03** относительно main `3837d65`. English: [nc3812-netcrazeos-5.1.8.md](nc3812-netcrazeos-5.1.8.md).

## Syntax contract и уровень доказательств

RouterKit принимает точный native syntax/transaction contract `nc3812-netcrazeos-5.1.8` в
native CLI, external planner/verifier, а также validators intent, receipt и
evidence для `live-install`. Контракт `nc3812-netcrazeos-5.1.5` сохранён и
остаётся значением по умолчанию для обратной совместимости. Для 5.1.8 нужно
явно выбрать новый контракт после проверки модели и firmware цели.
Автоопределения firmware, расширения на диапазон версий или подстановки
контракта 5.1.5 для другой firmware нет. Другие модели и не перечисленные
версии эти live adapters не поддерживают.

**Исходный PR сообщает о совместимости native-чтения на 5.1.8. Это review
не добавляет независимо воспроизводимую hardware write или runtime acceptance.**

Добавление syntax contract не превращает неизвестные runtime-факты в PASS, не разрешает изменения роутера и не закрывает
hardware matrix #16 или brownfield acceptance rerun #41. Доказательства
установки и reboot recovery от 2026-09-09 для 5.1.5 относятся к той firmware.

## Наблюдения существующей установки

Исходный аудит PR #57 сообщает о проверке публичного RouterKit main `084a42f`
и одного живого Hopper SE без изменений настроек, служб, firmware, назначений
или reboot. Этот исторический source ID не является revision установленного
runtime. В отчёте сказано, что полные owner-only снимки затем удалены. В PR нет
raw capture, его hash или установленной RouterKit revision. Таблица ниже
передаёт наблюдения того отчёта; source review от 2026-12-03 не может независимо
повторить аппаратные наблюдения.

| Проверка | Наблюдение | Граница доказательства |
| --- | --- | --- |
| Цель | Hopper SE NC-3812, stable 5.1.8, build `5.01.C.8.0-2`, `aarch64` | Живой ответ устройства |
| Связность | RMM отвечает; PPPoE, LAN и три native Proxy подняты/connected | Текущее состояние, без клиентской traffic acceptance |
| Накопитель | Внешний USB EXT4 смонтирован и используется OPKG; init path настроен как `/opt/etc/init.d/rc.unslung` | Literal `/opt` mount и целостность пакетов Entware через Linux shell не проверялись |
| Xray | Процесс `xray` запущен с `run -confdir /opt/etc/xray/configs` | Executable/hash, pinned semantic release и владение listeners не проверялись |
| Proxy | Три включённых SOCKS5 upstream без аутентификации на `127.0.0.1:1082`–`1084` | Native-конфигурация, не доказательство фактического bind Xray |
| Политики | Каждая из трёх policies разрешает только свой Proxy; live IPv4/IPv6 default routes ведут через него | Учтены явные negative permits для остальных global interfaces |
| Сохранение | Семантика Proxy/Policy/assignment, разобранная RouterKit, совпадает в running и saved configuration | Только чтение; новый save и reboot не выполнялись |
| Планирование | Существующие parser и semantic-reuse planner распознают три пары Proxy/Policy без записи | Ожидаемый endpoint manifest построен по native config; установленный runtime manifest не прочитан |
| DNS/клиент | Настроен unbound DoH; единственный клиент с явным VPN assignment был offline | DNS/HTTPS через этого клиента не проверены |

Исходный отчёт сообщает о 81 успешном focused software test. Тесты не выполняли запись
на роутер. Сохранённый
[native fixture](../../tests/fixtures/netcraze/nc3812-5.1.8-native.txt) содержит
синтетическую реконструкцию описанного синтаксиса Proxy/Policy. Descriptions и
locally administered MAC — примеры. LF/CRLF тесты строят две сериализации одного
примера, а не независимые running/saved captures. Fixture не имеет firmware
provenance и не предоставляет runtime authority.
Regression tests проверяют LF/CRLF parsing, semantic reuse, NOOP verification,
оба контракта и отклонение неизвестных либо несовпадающих контрактов.

## Историческое сообщение оператора о reboot

После read-only аудита оператор сообщил, что перезагрузка проверена.
Это подтверждение оператора для существующей установки 5.1.8. При работе
с репозиторием перезагрузка и другие действия на роутере не выполнялись;
новые target-side доказательства после reboot не собирались. Для отдельных
проверок runtime, трафика и rollback ниже сохраняются указанные требования
к доказательствам.

## Выбор контракта

Офлайн-план orchestration для 5.1.8 не обращается к роутеру:

```sh
python3 scripts/routerkit.py live-install plan \
  --transport external \
  --hardware-contract nc3812-netcrazeos-5.1.8 \
  --selected-device-mac 02:00:00:00:00:01 \
  --profile-slot 1
```

MAC в примере синтетический. Standalone native и external tools используют
`--contract nc3812-netcrazeos-5.1.8`. Native apply по-прежнему требует явный
`--contract`; external plan без этого параметра сохраняет default 5.1.5.
External verify использует контракт packet; если указан `--contract`, он обязан
совпадать. При resume нельзя менять firmware contract receipt. Evidence и
transaction одного контракта не принимаются для receipt другого контракта.
После смены firmware нужен новый scope со свежим evidence.

## Что ещё требуется для полной acceptance

Нужны свежие target-side доказательства literal external EXT4 `/opt`, Entware,
точной pinned версии и идентичности Xray, фактических loopback-only listeners
с проверкой владельца, установленного endpoint manifest, autostart и recovery
после отдельно разрешённого reboot. Native write/save/rollback требуют своей
авторизованной live-проверки: software tests её не заменяют. Итоговая клиентская
acceptance по-прежнему требует selected assignment и реальных domain DNS/HTTPS
через выбранную policy.

Runtime-adoption, protected-DNS, read-before-write, fresh readback, verified
save и rollback gates сохранены. Поддержка добавлена офлайн; на Hopper SE
никаких действий не выполняется.

## Текущие consumers и независимые gates

Этот identifier выбирает общий native parsing/planning и связывает fingerprints
intent, receipt, evidence и transaction. Он не определяет и не аутентифицирует
model/channel/display/exact build. Orchestrator должен установить реальный
целевой tuple; переданное вызывающим имя контракта не является hardware evidence.

[Ledger 2026-12-01](firmware-compatibility.ru.md) остаётся закреплённым за runtime
`137b4a80acfab48b7ce9687633980ef14f15f96f`, с `hardware=[]`. Его legacy native
identity gate остаётся 5.1.5. Запрос ledger для 5.1.8 сохраняет незакрытый exact
native contract gate и не разрешает writes. Это датированное review другой
revision, а не текущий syntax allowlist. Не переписывайте hashes, revision или
исторический platform manifest ради видимости приёмки этого PR.

Home/panel используют общий semantic parser/planner и legacy default identifier
transaction; они не выбирают и не доказывают новый firmware contract. Их target,
active-generation, readback/save и shared-lock gates сохранены. Этот PR не
добавляет panel firmware detection, origin enrollment или remote HTTPS.
`native_identity` разбирает только identity зарегистрированного клиента.
Desktop adapter использует отдельные signed seed, точный native firmware tuple
и per-operation hardware acceptance. Добавление identifier не разрешает его
component/media/upload/OPKG writes. Trust keys, package/channel authority и
изменения frozen control-v1 bytes/ABI отсутствуют.

Текущие JSON-only input, Xray **26.11.9**, subscription worker, package updater,
panel и desktop acceptance отделены от наблюдений 2026-10-17.
См. [независимый review packet](../reviews/pr57-native-contract.ru.md).
