# Документация

[English](README.md) · [README проекта](../README.ru.md)

Рабочие инструкции описывают текущее поведение репозитория. Команды изменения runtime выполняются в Entware shell целевого роутера, а не в `/opt` рабочей станции. Native MCP/RMM transport и выполнение runtime — разные возможности.

[Фиксация этапа от 2026-12-04](reviews/2026-12-04-stage-freeze.ru.md) описывает выполненную работу, оставшиеся ограничения и следующую контролируемую проверку на роутере. Дополнительные предложения отложены; этот указатель не разрешает операции на роутере.

| Задача | Инструкция |
|---|---|
| Понять компоненты и границы отката | [Архитектура и ограничения](architecture/overview.ru.md) |
| Подготовить новую установку | [Установка с нуля](install-from-zero.ru.md) |
| Сгенерировать, спланировать и применить configs | [Guided installer](guided-installer.ru.md) · [scope](installer-scope.ru.md) |
| Завершить ограниченную production-установку | [Live-install runbook](live-install-runbook.ru.md) |
| Подключить выбранные устройства | [Native Proxy/policies](netcraze-ui.ru.md) · [переключение пользователем](friend-instruction.ru.md) |
| Обновлять регулярный источник | [Subscription refresh](subscription-refresh.ru.md) |
| Обслуживать код, binary, configs и worker | [Обновления](update.ru.md) |
| Вернуть известное рабочее состояние | [Восстановление](restore.ru.md) |
| Разобрать ошибку этапа | [Диагностика](troubleshooting.ru.md) |
| Сохранить отдельные direct routes | [Локальная маршрутизация](local-routing.ru.md) |
| Безопасно публиковать | [Публичные данные](public-data-hygiene.ru.md) · [security policy](../SECURITY.md) |
| Работать внешним агентом | [Агентский контракт](../AGENTS.md) |
| Посмотреть будущие работы | [План](roadmap.ru.md) |
| Проверить exact firmware evidence и подготовить canary | [Матрица 2026-12-01](hardware/firmware-compatibility.ru.md) · [Acceptance packet](hardware/firmware-canary.ru.md) |
| Управлять VPN и обновлениями через панель | [Панель](panel.ru.md) · [подготовка optional remote-доступа](panel-remote-access.ru.md) |
| Подготовить offline release envelope | [Подготовка и проверка](release-preparation.ru.md) |
| Сверить upstream metadata | [Ручная проверка](upstream-check.ru.md) |
| Планировать изолированные проверки прерывания updater | [Target-only adapter](hardware/target-updater-fault.ru.md) · [synthetic lab](hardware/canary-fault-harness.ru.md) |

- [JSON-ввод и миграция установленного JSON](json-profiles.ru.md).

## Подробные модели

- [Bootstrap transaction](architecture/bootstrap-execution-model.ru.md) и [artifact pin](xray-artifact-pin.ru.md).
- [Autostart transaction](architecture/autostart-execution-model.ru.md).
- [Сетевая защита profile source](architecture/profile-source-network-security.ru.md).
- [Live-install orchestration](architecture/live-install-orchestration.ru.md).
- [Native planning](architecture/netcraze-policy-plan.ru.md) и [external transport](architecture/netcraze-external-transport.ru.md).
- [Device discovery](architecture/device-discovery.ru.md).

## Датированные исследования и доказательства

Это записи evidence и инструменты разработки, а не blanket support текущих прошивок:

- [Аудит платформ/прошивок](hardware/platform-compatibility.ru.md).
- [Postmortem установки NC-3812](postmortems/2026-09-09-nc3812-live-install.md).
- [Приёмка subscription refresh](hardware/subscription-refresh-acceptance-2026-10-31.md).
- [Hardware canary runbook](hardware/netcraze-hardware-canary.ru.md), [checklist](hardware/netcraze-canary-checklist.ru.md) и [readiness model](architecture/hardware-canary-readiness.ru.md).
- [Исследование device interface](research/device-discovery-interface.ru.md) и [native policy](research/netcraze-policy-interface.ru.md).

Static candidate, offline PASS, историческая установка, SOCKS probe на роутере и реальная приёмка выбранного клиента доказывают разное. В заявлении о поддержке сохраняйте дату, модель/build и ограничения этих доказательств.

- [Графический preview первой установки Windows/Linux (6.1)](desktop-installer.ru.md) и [архитектура](architecture/desktop-installer.ru.md).
- [Offline provisioning комплекта](install-bundle-provisioning.ru.md) и [пакет ревью PR #65 для координатора](reviews/first-install-6.1.ru.md).
