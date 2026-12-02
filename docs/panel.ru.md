# Панель Entware: VPN и обновления

[English](panel.md) · [Архитектура](architecture/panel.ru.md) · [Обновления](update.ru.md)

Лёгкая панель на русском реализована в исходниках: Python stdlib и локальные
HTML/CSS/JavaScript. Два раздела — **VPN** и **Обновления**. На роутере не нужны
Node, framework или CDN. Нет raw JSON editor, консоли команд, RCI passthrough
или редактора путей. Это source/synthetic readiness, без production channel,
новой аппаратной приёмки и полной firmware matrix.

В шапке есть переключатель светлой/тёмной темы, доступный и до входа. Тёмная
палитра использует мягкие серо-синие поверхности. По умолчанию тема светлая;
браузер сохраняет выбор локально, включая перезагрузку страницы и повторный вход.

## Первая установка и доступ дома

Сначала завершите принятую установку RouterKit и [adoption пакетного
backend](update.ru.md). Активная проверенная generation должна содержать панель.
Уже adopted старую generation обновляют через подписанный пакетный backend;
обновление checkout само по себе новый код не активирует. Frozen control ABI 1
побайтово сохранён. Production trust/channel/package здесь не создаются.

На принятом target (root, arm64, буквальный USB EXT4 `/opt`):

```sh
routerkit panel setup --bind 192.168.1.1 --access home --yes
```

Укажите настоящий домашний IPv4 роутера; WAN и wildcard запрещены. Порт по
умолчанию 8443. Установка дважды скрыто запрашивает **новый отдельный пароль
панели**, 12–256 символов. Default password и хранения router-admin пароля нет.
Trusted Entware OpenSSL создаёт закрытую TLS identity, устанавливается собственный
S80 supervisor. Автозапуск Xray и расписание подписки не включаются. Компоненты,
DNS, Wi-Fi, policies, firewall, облако и проброс портов не меняются.

Результат содержит один понятный HTTPS LAN адрес и SHA-256 сертификата.
Домашний доступ работает без CrazeDNS/KeenDNS и интернет-DNS. До ввода пароля
получите публичный сертификат через существующий доверенный management path,
сверьте SHA-256 вне этого соединения и установите доверие на каждом клиенте.
Типовое место сертификата на target — `/opt/etc/routerkit/panel/server.crt`;
закрытый ключ остаётся на роутере. Browser certificate warnings не обходите.
Доверие сертификату — настоящий первоначальный handoff, а не HTTP fallback.
Продление/замена доверия сертификату пока требует защищённого обслуживания
оператором; автоматической PKI и UI восстановления учётной записи в v1 нет.

`routerkit panel status` показывает адрес и access handoff. Команда
`routerkit panel disable` останавливает только панель и выключает её S80 boot bit;
VPN и native assignments сохраняются. Распознанный S80 entry поддерживает
start/stop/restart/status. Его перезапуск не прерывает detached job.

## Повседневное управление VPN

- Проверка identity Xray, ownership loopback listeners и HTTPS напрямую/через
  каждый профиль; запуск, остановка и перезапуск. Остановка предупреждает о
  влиянии на назначенные устройства и сохраняет их assignments. Принятый
  autostart bit Xray не меняется.
- Импорт ограниченного JSON-файла или защищённой HTTPS-подписки в POST body.
  Сохраняются resolver/TLS/destination/JSON gates. HTML shortlink требует
  защищённого source-acquisition handoff; browser не становится fallback для
  конфигурации роутера.
- После чтения нужен явный выбор отдельного узла для **каждого установленного
  slot**. Отображаются code-owned labels узлов/slots, без исходных provider tags,
  UUID, Reality keys и source URLs. Принимаются legacy `vnext` и flat JSON.
  Существующие имена slots, порты, extra fragments и local manifest сохраняются.
  Панель не добавляет/удаляет slots неявно.
  Подтверждение передаёт opaque receipt конкретного чтения. Следующий inspect
  в любой вкладке/session/CLI делает прежний выбор устаревшим: прочитайте источник заново.
- Выбор изменяет только существующие outbounds через общий staged backend
  подписки. При действующем recurring source нужен HTTPS input; точные identity
  bindings меняются только по явному выбору. Enrollment источника не включает
  cron. Refresh/enable/disable — отдельные операции. Enable выполняет прежнюю
  немедленную проверку и обновляет совместимый copied worker. Static JSON сам
  обновляться не может.
- Добавление/удаление direct-исключений по суффиксу домена или repository service
  pack использует общий routing planner и staged apply. Extras участвуют в
  полной проверке конфигурации.

## Зарегистрированные устройства

Локальный adapter использует trusted Entware `ndmc`, ограниченный
`show running-config`, registered `known host` records и прежние semantic
Proxy/Policy planner + external transaction verifier. Inventory доступен только
после авторизации; принимаются только явный reference зарегистрированного
устройства и выбранный slot. Нет ndmc, формат регистрации неизвестен, семантика
конфликтует или saved checkpoint недоступен — ошибка/handoff, без fake success.

Для одного устройства backend читает state, вычисляет exact reuse/minimal delta,
получает `more startup-config`, проверяет свежий pre-state, выполняет только
planner commands, проверяет полный parser-visible state, сохраняет, проверяет
startup state и функциональный loopback HTTPS service. Остальные parsed
assignments и Default guard должны совпасть. Успешный return transport не
доказывает применение. Model/build acceptance ограничен прежним контрактом;
панель не объявляет поддержку всех firmware.

Перед первым назначением сохраняется обычный путь: текущая non-Proxy policy с
её интерфейсами либо текущий Default guard. «Обычный путь» возвращает именно этот
выбор; это не обещание, что независимо настроенный Default полностью direct.
Неизвестный/Proxy прежний путь требует явного выбора оператором. Возврат
отказывается перетирать более позднее operator assignment или drift обычного
пути. Сегмент целиком не назначается.

Catchable native failure применяет exact reverse delta, проверяет read-back и
сохраняет только доказанный rollback. Прерванная/неподтверждённая native
transaction сохраняет закрытый checkpoint и блокирует новые native writes:
`NATIVE_RECOVERY_HANDOFF`. Оператор должен сравнить saved/running state и
разрешить записанную delta. Целиком config от другой модели не восстанавливают.

## Обновления и восстановление

При явно настроенном trusted channel обычный путь — **Доступно обновление →
Обновить → Готово**. Панель вызывает общий `update check/apply/rollback`.
Signature/archive/hash/version/root/USB/prerequisite guards, общий flock и
полный tuple recovery сохранены. Без authority показано **Канал обновлений не
настроен**, кнопка отключена. Панель не создаёт ключ, не доверяет upstream latest
и не сообщает о несостоявшемся обновлении.

Job сохраняется на диске и отделён от HTTP request. Reload, logout, истечение
session и самообновление панели не отменяют и не повторяют apply. После commit
стабильный supervisor запускает новую accepted generation через frozen recovery
dispatch. Sessions и безопасные receipts сохраняются. Потерянное подтверждение
завершения честно требует проверки, без автоматического повтора.

Кнопка восстановления доступна только для **одного retained package tuple**:
код/Xray/config/source/overrides/принятые schedules на момент обновления. Более
поздние настройки внутри этой границы могут быть заменены. Native assignments
и auth/access панели вне tuple. Config/source/routing operations имеют свои
более узкие recovery contracts; это не универсальная отмена последнего клика.
Rollback к пакету без панели возвращает `PANEL_PACKAGE_HANDOFF` до mutation;
намеренное удаление панели требует reviewed CLI maintenance handoff. Неизвестный
recovery/drift сохраняется и fail closed.

Импорт требует работающий подтверждённый local runtime: сначала запустите VPN,
если он остановлен. Отказ до journal не меняет config/source и не запускает VPN.
Если worker импорта погиб, живая панель фиксирует прерывание без повторного apply
и предлагает **Восстановить импорт**. После явного подтверждения возвращаются
прежние профили/источник, VPN перезапускается и проверяется. Затем доступны
обычные действия; SSH или ручное удаление journal не нужны. GET ничего не
восстанавливает. Обычный restart панели также восстанавливает journal до serve.

## Дополнительный доступ извне

`--access remote-handoff` сохраняет явное предпочтение и возвращает typed handoff
`native_authenticated_https_web_application`. Домашняя панель работает.
**Удалённый доступ не настроен.** WAN/cloud writes отсутствуют.

См. [firmware matrix 2026-12-01](hardware/firmware-compatibility.ru.md) и
[ограниченный remote capability test](hardware/firmware-canary.ru.md#remote-capability-probe),
включая cloud firmware restriction с 2026-11-19. LAN setup от этого optional
remote пути не зависит.

Официальная документация подтверждает [HTTPS web application proxying
CrazeDNS](https://support.netcraze.ru/giga/nc-1013/ru/15884-remote-access-to-home-network-resources-with-dns.html),
условие режима Роутер и дополнительный слой native authorization. В [каталоге
компонентов](https://support.netcraze.ru/air/nc-1613/ru/16327-os-component-description.html)
«Агент облачных служб и CrazeDNS» отделён от «Клиент прокси»: последний нужен для
VPN client routing, а не web access. [Официальный CLI
reference](https://docs.help.keenetic.com/cli/4.0/en/cli_manual_kn-1011.pdf)
описывает `ip http proxy` domain/auth/security-level/preserve-host/upstream
HTTP/HTTPS, `known host` и `more`. Эти published capabilities не доказывают
точное поведение Entware TLS upstream/auth/Host/Origin на каждом Netcraze build.

Оставшийся handoff требует evidence режима/компонентов, согласия на облако и
домен, доказанного TLS upstream trust к Entware, exact external Host/Origin
enrollment, native read-back и verified save. Эта версия отвергает ненастроенные
external hosts/origins и не доверяет forwarded identity headers. На имеющихся
данных безопасно автоматизировать remote path нельзя; вымышленного native-auth
delegation и fallback в router Web UI нет. Firmware matrix и production
publication остаются отдельными этапами.

Установленный accepted endpoint manifest обязателен для точных slots. Если он ещё не сохранён на target, передайте setup `--endpoint-manifest-file` с прежним защищённым generated manifest. Он проверяется против активных listener ports и сохраняется как общий protected manifest. Порядок inbounds JSON не используется как источник slot identity.

Для pre-existing VPN assignment без сохранённого ordinary path диалог явно предлагает основную политику как путь возврата; только подтверждение такого выбора разрешает изменение. Exact NOOP не требует угадывать прежний путь. Несовпадение parser-visible saved/running policies до write возвращает `STARTUP_STATE_DRIFT`, без persistence чужих несохранённых изменений.

[Desktop preview первой установки](desktop-installer.ru.md) выполняет cold-start мастер на ПК. Он не обходит working-runtime/adoption gate панели. Native seed delivery и первичное доверие сертификату остаются явными acceptance gaps.


[Дополнительный remote запрос и read-only план](panel-remote-access.ru.md) используют общий
authenticated allowlist и защищённое намерение. UI явно выбирает cloud/domain/
native HTTPS scope. Native writes/save и активация внешнего Origin заблокированы
до точной firmware, upstream CA/name и native auth/browser приёмки. Совпадение
исходной проекции никогда не разрешает save.
