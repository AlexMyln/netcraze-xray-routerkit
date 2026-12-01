# Установка с нуля

[English](install-from-zero.md) · [Документация](README.ru.md)

Это последовательность полной установки, включая выбранных клиентов. Ограниченный coordinator описан в [live-install](live-install-runbook.ru.md), правила агента — в [AGENTS.md](../AGENTS.md). RouterKit не является готовым образом роутера/USB.

## 1. Scope и recovery path

Подтвердите target model/build, выбранных клиентов/профили, management transport и разрешение на необходимые component install, подготовку storage и reboot. Один раз проверьте обычные WAN/default route/DNS, LAN/Wi-Fi и management. Сохраните относящийся к операции saved/startup-config, если transport его предоставляет; running snapshot не является сохранённым boot state.

Статическое [исследование платформ](hardware/platform-compatibility.ru.md) датировано. Историческое NC-3812/5.1.5 evidence не доказывает каждую модель и новую прошивку. Не обновляйте несвязанную firmware в ходе установки RouterKit.

## 2. Внешний накопитель и Entware

До destructive work однозначно определите внешний USB target. Подготавливайте EXT4 и активируйте официальный Entware/OPKG по vendor procedure для этой модели. Не используйте универсальные format commands, которые могут затронуть внутреннее хранилище.

Необходимый результат: поддерживаемый Linux `aarch64`/`arm64`, предназначенный внешний EXT4 volume read-write под **literal `/opt`**, доверенный `/opt/bin/opkg` либо `/opt/sbin/opkg`, доступный target-side Python и стабильный private management. Для запуска Python bootstrap RouterKit интерпретатор уже должен работать; package handling bootstrap не является процедурой активации Entware/Python.

Если цель — per-device VPN, заранее проверьте native **Proxy client** component. При наличии используйте typed vendor component tools. Когда требуемому компоненту нужен разрешённый reboot, согласуйте одну controlled перезагрузку после runtime/autostart, чтобы ею же доказать recovery chain. Не объявляйте установку завершённой без необходимого компонента.

## 3. Доверенный checkout

Используйте проверенный release/commit из [публичного репозитория](https://github.com/AlexMyln/netcraze-xray-routerkit). Зафиксируйте commit локально. Через принятый management path передавайте только public code; profile sources и generated artifacts — отдельно защищённым вводом/transfer.

Рабочая станция может выполнять generation/plan. Bootstrap/install/autostart/subscription writes реально выполняются на target. Native-only RMM не предоставляет Entware shell; используйте точный runtime handoff из live runbook, а не `/opt` рабочей станции.

## 4. Generation, validation, install и autostart

В Entware shell target из checkout используйте скрытый ввод source:

```sh
python3 scripts/routerkit.py setup --apply --bootstrap-apply --enable-autostart
```

Не указывайте `--bootstrap-apply`, если binary preparation не нужна. Pin задаётся repository manifest, а не непроверенной загрузкой upstream «latest». Сохраняются gates architecture, trusted `opkg`, HTTPS/TLS/destination, archive SHA-256, точного semantic release, safe extraction и binary rollback. Официальный version banner/build metadata допустим только при точном semantic release.

Альтернатива — protected source file или **имя** выделенной переменной `ROUTERKIT_*`. Значение subscription/VLESS нельзя помещать в argv, чат, Git или отчёт. Текущий input — [JSON-only VLESS outbounds/config subscriptions](json-profiles.ru.md), vnext/flat и поддерживаемые TCP/raw/XHTTP settings; прежний URI/text/Base64 payload отклоняется. Для HTML landing page провайдера используйте защищённое subscription action, затем передайте настоящий source в RouterKit resolver.

[Guided flow](guided-installer.ru.md) приватно генерирует, выполняет strict plan и подтверждение apply. Затем идут явный bootstrap при необходимости, preflight/backup, проверка полного candidate с direct overrides, install, start/restart Xray, проверка owned loopback listeners, healthcheck и autostart enable. Отдельный manual first start не нужен. Сохраните выведенные private backup/checkpoint paths; содержимое нельзя публиковать.

Ожидаемые endpoints: `127.0.0.1:1082` и optional `1083`/`1084`. Healthcheck требует фактически настроенный набор, отвергает чужой ownership/exposure и обязательные HTTPS failures. При отказе используйте [восстановление](restore.ru.md); код `3` означает недоказанный откат.

## 5. Регулярное обновление подписки, если применимо

Для регулярного HTTPS source подготовьте доверенный Entware cron в принятом scope, затем:

```sh
python3 scripts/routerkit.py subscription configure --yes
python3 scripts/routerkit.py subscription enable --yes
python3 scripts/routerkit.py subscription status
```

Это отдельно от setup и Xray autostart. Configure сохраняет точные source-name bindings; enable проверяет настоящее немедленное обновление до установки worker и двухчасового расписания. Статический JSON export обновляться не может. См. [инструкцию подписки](subscription-refresh.ru.md).

## 6. Доказать разрешённый reboot

До reboot сохраните только необходимые recovery state и saved configuration. При наличии используйте typed management operation. После возврата подтвердите management, обычные WAN/default route/DNS, LAN/Wi-Fi, предназначенный внешний EXT4 mount `/opt`, Entware, Xray, настроенные loopback listeners и autostart. Для включённой подписки проверьте также cron startup/running state и job.

```sh
python3 scripts/routerkit.py healthcheck
python3 scripts/routerkit.py autostart --verify
python3 scripts/routerkit.py subscription status
```

Эти read-only checks не перезагружают роутер и не заменяют наблюдение реального reboot. Запрещённый reboot остаётся явным ограничением приёмки.

## 7. Только выбранные клиенты через native objects

Используйте protected endpoint manifest генератора и свежий относящийся к операции native snapshot. Planner RouterKit определяет точные equivalents/conflicts и минимальную недостающую delta:

```text
один loopback SOCKS endpoint
  -> один native Proxy interface
  -> одна native Internet-access policy только с этим Proxy
  -> выбранный оператором зарегистрированный клиент
```

Предпочитайте точные typed vendor tools; иначе доставляйте RouterKit-resolved commands через поддерживаемый native CLI/RCI. Прочитайте intended state обратно, проверьте RouterKit verifier и сохраняйте только доказанный running config. При возможности проверьте saved state. External native transport официального MCP/RMM поддерживается и без arbitrary Entware shell.

Не придумывайте iptables marks, TPROXY, REDIRECT, ручное редактирование router config или browser fallback. [Native guide](netcraze-ui.ru.md) также описывает выбранный человеком UI path. Без явного scope нельзя назначать целый segment либо всех клиентов. Не выбранным сохраните согласованный обычный путь; разрешённое изменение Default fallback отразите точно.

## 8. Финальная приёмка и передача пользователю

Докажите assignment выбранного клиента, доступный из его policy DNS и настоящий domain HTTPS. Router-side SOCKS либо IP-only probe не заменяют client acceptance. Подтвердите сохранность обычной сети/management. Отсутствие client probe capability — именованный pending handoff, а не PASS.

Передайте [инструкцию переключения](friend-instruction.ru.md) с фактически принятыми policy names. Храните private startup-config, runtime checkpoints и subscription state вне Git. Устанавливайте только public SSH key оператора; сначала докажите отдельный key login и лишь затем при разрешении безопасно отключайте password authentication. Иначе сохраните рабочий доступ и follow-up.

В отчёте укажите code/artifact, runtime/reboot evidence, выбранные policies/clients, обычный/Default path и реальные ограничения. Разделяйте service failure и tooling defect; один auxiliary false-negative не является причиной переустановки работающего сервиса.

[Графический preview Windows/Linux (6.1)](desktop-installer.ru.md) реализует source/synthetic мастер и portable builds. Реальные USB/component/upload/Entware writes закрыты gates; preview пока не заменяет принятую подготовку target ниже.
