# netcraze-xray-routerkit

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![CI](https://github.com/AlexMyln/netcraze-xray-routerkit/actions/workflows/ci.yml/badge.svg)](https://github.com/AlexMyln/netcraze-xray-routerkit/actions/workflows/ci.yml)

RouterKit устанавливает и обслуживает клиентские профили Xray на поддерживаемых роутерах семейства Netcraze/Keenetic. Xray работает в Entware на внешнем EXT4-накопителе, открывает SOCKS только на loopback, а выбранные клиенты подключаются через штатные Proxy-интерфейсы и политики доступа в интернет.

[English](README.md) · [Документация](docs/README.ru.md) · [История изменений](CHANGELOG.md)

## Что реализовано сейчас

| Область | Реализованный контракт |
|---|---|
| Платформа | Linux `aarch64`/`arm64`, предназначенный внешний EXT4-накопитель под literal `/opt`, доверенный Entware `opkg` |
| Артефакт Xray | Repository pin **v26.11.9**, точные SHA-256 архива и semantic version; см. [manifest](manifests/xray-artifacts.json) |
| Входные профили | JSON-only VLESS outbounds/config subscriptions; `vnext` и flat settings; TCP/`raw` и XHTTP, TLS/Reality |
| Результат генерации | Приватные JSON-фрагменты Xray и owner-only manifest локальных endpoint, содержимое которого не включает секреты |
| Профили | Один primary и до двух fallback на `127.0.0.1:1082–1084` |
| Обновление подписки | Отдельно включаемый HTTPS worker на роутере каждые два часа, с точными привязками по именам узлов |
| Установка | Проверка полного неопубликованного candidate, публикация configs/init, start/restart Xray, проверка runtime, затем healthcheck |
| Клиентский маршрут | Штатный Proxy → штатная policy → явно выбранный зарегистрированный клиент; одного SOCKS недостаточно |
| Обновления | Package updater backend с подписью и durable tuple recovery; лёгкая HTTPS VPN/update панель в исходниках; production channel и новая аппаратная приёмка отсутствуют |

[JSON-ввод и миграция](docs/json-profiles.ru.md) определяет full-config boundary, точные identity и экспорт установленного JSON за один переход. URI/text/Base64 и старый wizard удалены. Неподдерживаемые DNS/routing/proxy/file dependencies дают отказ; slots, loopback listeners и native bindings остаются под управлением RouterKit.

Hopper SE NC-3812: [точный native syntax contract 5.1.8 и датированные наблюдения чтением](docs/hardware/nc3812-netcrazeos-5.1.8.ru.md). Явный выбор не подтверждает текущие runtime, panel или desktop installation; default 5.1.5 сохранён.

## Выберите сценарий

- [Установка с нуля](docs/install-from-zero.ru.md): накопитель/Entware, runtime, выбранные клиенты и доказательство восстановления после reboot.
- [Guided setup](docs/guided-installer.ru.md): generation/plan на рабочей станции либо явный apply на целевом роутере.
- [Live-install runbook](docs/live-install-runbook.ru.md): ограниченная оркестрация runtime и штатной конфигурации, включая внешний MCP/RMM transport и именованные handoff.
- [Обновление подписки](docs/subscription-refresh.ru.md): включение, статус и отключение worker на установленном RouterKit.
- [Обслуживание и обновление](docs/update.ru.md), [восстановление](docs/restore.ru.md), [диагностика](docs/troubleshooting.ru.md).

## Быстрый старт

Выполняйте команды из доверенного checkout RouterKit. Обычный setup получает источник, выбирает узлы, записывает приватные generated-файлы и выполняет strict plan; установки на роутер нет:

```sh
python3 scripts/routerkit.py setup
```

По умолчанию ввод скрытый. Можно передать существующий owner-only файл либо **имя** выделенной environment variable, но не секретное значение в argv:

```sh
python3 scripts/routerkit.py setup --source-file /protected/path/source.secret
python3 scripts/routerkit.py setup --source-env ROUTERKIT_PROFILE_SOURCE
```

Источник может требовать HTTPS. Для просмотра setup без чтения источника, prompt, сети, workspace и запуска subprocess:

```sh
python3 scripts/routerkit.py setup --apply --bootstrap-apply --enable-autostart --dry-run
```

На подготовленном **целевом роутере**, от root при доступном Python, явно примените pinned bootstrap, установку конфигов и автозапуск:

```sh
python3 scripts/routerkit.py setup --apply --bootstrap-apply --enable-autostart
```

Не указывайте `--bootstrap-apply`, если подготовка binary не нужна. Install сам запускает/перезапускает Xray перед healthcheck; отдельный ручной start не требуется. Постоянный автозапуск включается только после healthcheck. `setup` не создаёт native policies и не назначает клиентов. Завершите [штатную маршрутизацию](docs/netcraze-ui.ru.md), прежде чем объявлять готовой установку для отдельных устройств.

Для работающего runtime с регулярной HTTPS-подпиской отдельно включите worker на роутере:

```sh
python3 scripts/routerkit.py subscription configure --yes
python3 scripts/routerkit.py subscription enable --yes
python3 scripts/routerkit.py subscription status
```

`configure` использует скрытый ввод. `enable` сначала выполняет одно немедленное проверенное обновление, затем устанавливает worker/расписание; требуется Entware cron. Обновление checkout само по себе не включает расписание и не обновляет уже скопированный worker.

## Проверка результата

На целевом роутере:

```sh
python3 scripts/routerkit.py healthcheck
python3 scripts/routerkit.py autostart --verify
```

Healthcheck определяет фактически настроенные 1–3 профиля. Ошибка identity процесса, внешний либо чужой listener на зарезервированном порту и обязательные HTTPS-ошибки direct/профилей дают ненулевой результат. Firewall output служит диагностикой. Отличие внешнего IP само по себе не доказывает нужную policy выбранного клиента: проверьте native assignment, доступный из policy DNS и реальный HTTPS с клиента.

Autostart verification проверяет настройки загрузки и текущий runtime; сама по себе reboot не доказывает. После разрешённой реальной перезагрузки подтвердите также management, WAN/default route/DNS, LAN/Wi-Fi, USB, `/opt`, Entware и восстановление Xray.

## Границы безопасности и восстановления

- Нет `xkeen -start`, TPROXY, REDIRECT, прозрачной firewall-маршрутизации или публичных SOCKS listeners.
- Не выбранные клиенты сохраняют согласованный обычный путь. Любое изменение Default требует явного scope и точного отчёта.
- Bootstrap, config install, autostart и subscription refresh имеют разные границы отката. Поздняя ошибка healthcheck не откатывает завершённый install автоматически.
- Install checkpoints приватные. Перехватываемая ошибка apply вызывает попытку проверенного восстановления configs/init/runtime; код `3` означает недоказанный откат. После неперехватываемого прерывания/потери питания install восстанавливается вручную.
- У subscription refresh есть собственный журнал одной предыдущей версии; восстановление выполняется при следующем worker run. Это не общий механизм recovery перед загрузкой.
- Агенты обязаны соблюдать [AGENTS.md](AGENTS.md), использовать planners/verifiers RouterKit и поддерживаемый native transport; Web UI не является автоматическим fallback.

См. [архитектуру и ограничения](docs/architecture/overview.ru.md) и [восстановление](docs/restore.ru.md).

## Доказательства совместимости

[Аудит платформ и прошивок](docs/hardware/platform-compatibility.ru.md) — датированное статическое исследование, а не текущий каталог и не blanket hardware support. Исторические доказательства установки NC-3812/NetcrazeOS 5.1.5 и подписки имеют собственные [границы приёмки](docs/architecture/overview.ru.md#доказательства-совместимости). Успешный offline suite и обновление документации не доказывают новые прошивки либо весь текущий checkout на оборудовании. [Матрица firmware evidence от 2026-12-01](docs/hardware/firmware-compatibility.ru.md) содержит source review 40 продуктов и отмечает 9 source candidates; это не аппаратно принятые конфигурации. Расширение точной аппаратной приёмки остаётся открытым. См. [текущий этап и следующую контролируемую проверку роутера](docs/reviews/2026-12-04-stage-freeze.ru.md).

## Публичный репозиторий

Не коммитьте и не прикладывайте реальные subscription URLs, VLESS exports, credentials, generated configs, startup configs, backups, device inventories или raw diagnostic logs. Храните их в защищённом локальном месте вне Git. Author и committer должны использовать GitHub noreply.

Перед публикацией:

```sh
python3 scripts/check_public_data.py
```

Guard проверяет reachable history, index и tracked working files. До добавления отдельно просмотрите untracked candidates; PASS не разрешает выгружать приватные артефакты. См. [SECURITY.md](SECURITY.md) и [защиту публичных данных](docs/public-data-hygiene.ru.md).

## Разработка

```sh
python3 -m unittest discover -s tests -v
python3 scripts/validate_routerkit_platform_compatibility.py
```

CI проверяет синтаксис, offline behavior и публичные данные. Отдельные compatibility tests сохраняют Python 3.8; полный suite выполняется в основном Python job. Hardware canary tools и исторические evidence перечислены в [документации](docs/README.ru.md).

Лицензия MIT. См. [CONTRIBUTING.md](CONTRIBUTING.md).

- [Entware VPN / updates panel](docs/panel.ru.md)

- [Графический preview Windows/Linux (6.1)](docs/desktop-installer.ru.md): нативный Qt-мастер и portable builds со synthetic proof; реальные router writes пока закрыты.
