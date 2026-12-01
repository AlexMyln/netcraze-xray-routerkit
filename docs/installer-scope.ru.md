# Область работы установщика

[English](installer-scope.md) · [Guided installer](guided-installer.ru.md)

Текущий guided setup подготавливает Xray profiles и явно применяет runtime changes. Полная установка для выбранных устройств — отдельный ограниченный scope `live-install`; он может остановиться на именованном transport/operator handoff.

## Необходимое состояние target

- Поддерживаемый architecture/storage path из датированного [аудита совместимости](hardware/platform-compatibility.ru.md), с проверкой target model/build для разрешённой операции.
- Предназначенный внешний EXT4-накопитель read-write под literal `/opt`; обычного каталога недостаточно.
- Официально активированный Entware, доверенный `/opt`-scoped `opkg`, Python и разрешённый shell-capable transport на роутере.
- Рабочая обычная сеть и доступный recovery path.
- Native Proxy client component, если требуется per-device routing.

Static candidate не является аппаратной приёмкой. Native-only MCP/RMM не запускает Entware helpers; `--transport external` не превращает `/opt` рабочей станции в target.

## Реализованные границы

| Операция | Scope |
|---|---|
| `setup` | Проверка source/reuse, явный выбор, private generation, strict plan |
| `setup --apply` | Подтверждённые preflight → backup → staged configs/init → runtime start/verification → healthcheck |
| `--bootstrap-apply` вместе с setup apply | Дополнительная pinned binary/package transaction до preflight |
| `--enable-autostart` вместе с apply | Дополнительная проверенная enable transaction только после успешного healthcheck |
| `subscription configure/enable` | Отдельный opt-in HTTPS source, точные bindings, скопированный worker и cron |
| Discovery/native plan/simulation | Защищённый input и детерминированное no-write planning |
| `live-install` | Runtime locus, native transport/evidence, typed prerequisite/reboot handoffs, финальные gates выбранного клиента |

Installer сохраняет дополнительные fragments и persistent direct overrides в полном candidate. Публикация configs/init идёт после validation. Target architecture/root/storage gate выполняется до первой lock/checkpoint write даже при пропуске внешнего preflight. Install и subscription используют общий worker lock; общего lock всех команд RouterKit пока нет.

## Отдельные prerequisites и будущие работы

Setup не форматирует накопитель, не активирует Entware, не устанавливает firmware/components, не создаёт native policies, не назначает клиентов, не выполняет reboot и не доказывает client traffic. Prerequisites полной установки разрешаются через принятый native management flow в [live-install](live-install-runbook.ru.md).

RouterKit не заменяет native mechanism прозрачными firewall rules или неявными browser clicks. Web UI instructions — явный выбор человека, а не автоматический fallback агента. Изменение Default и назначения целого segment требуют явного scope.

Общий updater RouterKit/Xray и панель остаются [планом](roadmap.ru.md). JSON-only ввод и [миграция установленного JSON](json-profiles.ru.md) реализованы с ограниченной границей импорта. Границы отката binary, configs, subscription и autostart раздельные. Packages могут остаться; поздняя ошибка healthcheck не отменяет установленный candidate. См. [архитектуру](architecture/overview.ru.md) и [восстановление](restore.ru.md).
