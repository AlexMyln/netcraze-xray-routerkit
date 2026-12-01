# Диагностика

[English](troubleshooting.md) · [Восстановление](restore.ru.md) · [Архитектура](architecture/overview.ru.md)

Target checks выполняются только в Entware shell роутера через принятый management path. Configs, journals, raw preflight/firewall/process output и Xray logs храните приватно. Передавайте обезличенный stage/result, а не terminal dump. Не повторяйте пройденный этап без относящегося к нему drift.

## Начните с безопасного статуса

```sh
python3 scripts/routerkit.py healthcheck
python3 scripts/routerkit.py autostart --verify
python3 scripts/routerkit.py subscription status
```

Healthcheck read-only и обращается к сети. Неверный набор configured profiles, ошибка process/listener ownership либо обязательный direct/profile HTTPS failure дают ненулевой результат. Firewall summaries информационные. Проверяются только настроенные профили; `PORTS` не может скрыть профиль. Не выбранный второй/третий профиль не является missing-listener error.

Autostart verify дополнительно требует проверенный enabled init state. Поэтому вручную работающий здоровый service с намеренно выключенным autostart может пройти healthcheck и не пройти autostart verify; сообщайте эти состояния раздельно.

## Ошибка install либо healthcheck

Определите точный этап. Rejected staging не меняет active configs. При publication/start failure выполняется попытка отката; код `3` / `UNPROVEN` требует ручного доказательства recovery. Ошибка healthcheck после completed install не отменяет его автоматически. Сохраните private checkpoint и не включайте autostart до PASS health.

Только для приватной диагностики configs:

```sh
set -eu
umask 077
DIAGNOSTIC_DIR="$(mktemp -d /opt/backups/routerkit-diagnostic.XXXXXX)"
/opt/sbin/xray run -test -confdir /opt/etc/xray/configs > "$DIAGNOSTIC_DIR/xray-test.log" 2>&1
```

Test может записать секретный helper output локально; он не чинит и не запускает Xray. Изучайте файл приватно. Его и `/opt/var/log/xray-direct.log` нельзя вставлять в публичный отчёт. См. [восстановление по слоям](restore.ru.md).

## Ошибка runtime либо listener ownership

Проверьте PID receipt, ожидаемый executable и точный `run -confdir`, стабильный epoch и kernel listener ownership через разрешённую ограниченную диагностику. Одного PID или успешного init return недостаточно. Общий scanner уже используется core/autostart/worker и принимает до 4096 descriptors; превышение bound либо недоступное evidence дают fail closed. Не возвращайте исторический CLI shim или permissive ownership test.

Если listener RouterKit открыт вне `127.0.0.1`, остановите доказанный процесс RouterKit проверенным launcher и восстановите validated loopback-only candidate. Не убивайте чужой listener вслепую, не открывайте SOCKS на LAN/WAN и не добавляйте transparent firewall routing в качестве исправления.

## Ошибка HTTPS

- Direct HTTPS failure: через принятый transport проверьте обычные WAN/default route/DNS/TLS и доступность probe destination.
- Отказ одного SOCKS profile: приватно проверьте retained source, поддерживаемые node parameters и upstream. Переименование/удаление source node требует явного исправления bindings.
- Все SOCKS profiles не работают при PASS runtime ownership: проверьте source/egress/DNS reachability; presence listener не доказывает здоровье сервиса.

Нельзя отключать TLS verification и обходить destination policy. Восстановленный старый outbound всё ещё может указывать на удалённый провайдером upstream.

## Подписка не обновилась

Проверьте `configured`, `enabled`, `scheduler_running`, `pending_recovery`, timestamps и result. Cron file не равен работающему scheduler. Fixed job использует время роутера; перед ожиданием tick проверьте его часы. Статический JSON export обновляться не может. Эта ревизия принимает JSON-only с явной [границей импорта и миграцией](json-profiles.ru.md); старый URI/text/Base64 payload отклоняется до apply.

Installed bundle независим от Git checkout. Для его обновления доставьте проверенный совместимый checkout и явно повторите `subscription enable --yes`; команда выполняет немедленный настоящий refresh. Не удаляйте journal/source и не перепривязывайте по порядку узлов. См. [подписку](subscription-refresh.ru.md).

## SOCKS на роутере работает, маршрут клиента неверен

Проверьте accepted native policy выбранного зарегистрированного клиента, единственный соответствующий Proxy path и смену identity из-за private/random MAC. Проверьте доступный из policy DNS: resolver, связанный только с direct PPPoE, может быть недоступен Proxy-only policy. Используйте deterministic native planner/read-back flow; не меняйте DNS либо Default наугад.

Подтвердите настоящий domain DNS и HTTPS с клиента и при наличии policy sessions/counters. Отличие IP — только дополнительное evidence. Намеренные direct-routing overrides могут оставлять отдельные destinations прямыми.

## После reboot

Подтвердите management, обычную сеть, предназначенный USB, literal `/opt`, Entware, Xray и configured listeners. Для включённого autostart ожидается executable reviewed `S23xray-direct` и non-executable `S24xray`; отсутствие S24 допустимо. Не чините failed mount записью runtime files в `/opt` на внутреннем storage.

После восстановления prerequisites можно явно использовать reviewed manual start для диагностики, затем healthcheck и autostart verification. Это само по себе не доказывает следующую перезагрузку. При включённом refresh отдельно проверьте cron startup. Не требуйте возвращения оператора в LAN, если RMM даёт необходимый transport.

## Неожиданные firewall markers

RouterKit не создаёт TPROXY/REDIRECT/xkeen rules. Приватно изучите существующие rules и их владельца, сохраните обычное соединение и удаляйте только явно понятный конфликт. Нельзя вызывать `xkeen -start` либо стирать весь firewall. Диагностический marker не разрешает расширять scope установки.
