# Guided installer

[English](guided-installer.md) · [Документация](README.ru.md) · [Scope](installer-scope.ru.md)

`setup` объединяет защищённый ввод профилей, private generation, strict plan и явный target-side apply. Для полной установки с native client routing используйте [live-install runbook](live-install-runbook.ru.md). Здесь описаны существующие команды, а не будущие updater/панель.

## Где выполняются команды

На рабочей станции допустимы локальные generation/plan, абстрактный setup dry-run и offline native planning. Настоящий HTTPS source может обращаться к сети при обычном setup/profile-source parsing.

Mutable runtime commands выполняются от root в Entware/Linux shell целевого роутера: поддерживаемая `aarch64`/`arm64`, предназначенный внешний EXT4 device под literal `/opt` read-write, доверенный `/opt`-scoped `opkg` и уже доступный Python. Bootstrap не форматирует USB и не активирует Entware. Предварительные условия — в [установке с нуля](install-from-zero.ru.md).

Официальный MCP/RMM может доставлять native commands без arbitrary shell. Эта возможность не выполняет Linux/Entware helpers на роутере; см. [runtime locus и transport](architecture/overview.ru.md#runtime-locus-и-native-transport).

## Просмотр без source и writes

```sh
python3 scripts/routerkit.py setup --apply --bootstrap-apply --enable-autostart --dry-run
```

Setup dry-run не читает source/environment value/reuse file, не задаёт вопросов, не выполняет DNS/HTTPS, не создаёт workspace и не запускает subprocess. Standalone `profile-source --dry-run`, напротив, запрещает write, но может получить HTTPS. Read-only bootstrap planner проверяет локальный inventory и manifest без download/install.

## Generation и plan

```sh
python3 scripts/routerkit.py setup
python3 scripts/routerkit.py setup --source-file /protected/path/source.secret
python3 scripts/routerkit.py setup --source-env ROUTERKIT_PROFILE_SOURCE --primary-index 1
```

Выберите одну команду, не все три. По умолчанию ввод скрытый. Файл должен быть regular, owner-only, без symlink/hardlink. Setup принимает только имя выделенной переменной `ROUTERKIT_*`; заполните её защищённым способом, не записывая секрет прямо в shell history. Её значение удаляется из environment последующих setup children.

Текущий ввод — VLESS Reality/TCP (`raw` нормализуется в TCP), текстовые/Base64-подписки либо VLESS-ссылки в JSON-строках. Это не импорт полного Xray JSON. Ограниченный HTTPS resolver проверяет TLS, destination/SSRF policy и redirects; HTML/JavaScript не выполняется. Для допустимой landing page может понадобиться защищённый subscription acquisition flow из [AGENTS.md](../AGENTS.md), после чего настоящий source снова проходит RouterKit validation.

Выберите primary и до двух fallback. Code-owned slots используют loopback ports 1082–1084. Setup создаёт private workspace, скрывает generator output, удаляет временные выбранные profiles после generation и выполняет strict plan. Generated fragments и endpoint manifest остаются в приватном generated directory. Configs равнозначны credentials: не прикладывайте их к issue.

Сохраняются явные advanced compatibility modes:

```sh
python3 scripts/routerkit.py setup --reuse-profiles /protected/path/profiles.json
python3 scripts/routerkit.py setup --legacy-wizard
```

Reuse проверяет/копирует input приватно, не изменяя оригинал. `--profiles` и `--force-wizard` — deprecated aliases. Старый `./profiles.json` никогда не подхватывается молча. Legacy wizard и VLESS formats остаются compatibility paths до реального внедрения запланированного JSON-only.

## Apply на целевом роутере

Для установленного binary:

```sh
python3 scripts/routerkit.py setup --apply --enable-autostart
```

Чтобы явно включить подготовку repository-pinned binary:

```sh
python3 scripts/routerkit.py setup --apply --bootstrap-apply --enable-autostart
```

Pipeline:

1. acquire/select, private generation, cleanup временного workspace;
2. strict install plan;
3. одно setup apply confirmation (`--yes` подавляет только этот prompt);
4. optional explicit pinned bootstrap;
5. preflight и private backup;
6. проверка полного candidate и установка configs/init, затем проверенный start/restart runtime и строгая ownership verification;
7. обязательный healthcheck;
8. optional explicit autostart transaction.

При ошибке выполнение прекращается. Для первой установки отдельный manual start до healthcheck не нужен. Installer определяет настроенные 1–3 профиля и проверяет реального владельца процесса/слушателей. До explicit autostart enable init scripts остаются non-executable для загрузки.

Install включает дополнительные существующие fragments в полный candidate и применяет там сохранённые direct-routing overrides до активных writes. Ошибка checksum, architecture, version или ownership не разрешает ослаблять gate. Откат ограничен этапом: поздний healthcheck failure не отменяет завершённый install. См. [восстановление](restore.ru.md).

## Установка уже сгенерированных configs

```sh
python3 scripts/routerkit.py install --generated generated
python3 scripts/routerkit.py install --generated generated --apply --enable-autostart
```

Первая команда планирует; вторая применяет на роутере. Generated directory должен быть проверенным private input, а не production archive в Git. Advanced flags `--skip-preflight`, `--skip-backup`, `--skip-healthcheck` не обходят target gate installer. `--enable-autostart` несовместим с `--skip-healthcheck`.

## Автозапуск и подписка раздельные

```sh
python3 scripts/routerkit.py autostart --verify
python3 scripts/routerkit.py autostart --enable --apply
python3 scripts/routerkit.py autostart --disable --apply
```

При standalone enable вне setup/install сначала выполните успешный healthcheck: autostart helper сам проверяет local runtime, а не HTTPS. Enable проверяет template, init conflicts, process epoch, executable/cmdline и owned loopback listeners до включения `S23xray-direct`; `S24xray` остаётся выключенным. Уже включённое и проверенное состояние — no-op. Disable отменяет загрузочный запуск, но не останавливает Xray. После разрешённого реального reboot проверяется вся storage/network/runtime chain.

Setup использует статически выбранные узлы. Регулярный HTTPS refresh включается отдельно:

```sh
python3 scripts/routerkit.py subscription configure --yes
python3 scripts/routerkit.py subscription enable --yes
python3 scripts/routerkit.py subscription status
```

Entware cron, точные node bindings и обновление скопированного worker описаны в [subscription setup/recovery](subscription-refresh.ru.md).

## Native routing и финальная приёмка

`setup --discover-devices` и `--plan-netcraze` — optional protected-inventory/offline preview paths; native changes они не применяют. Standalone `netcraze-plan`/simulation тоже является plan, а не live write. Native execution использует local adapter RouterKit либо protected external transaction с точными snapshot/read-back/save gates. Применяйте [live-install](live-install-runbook.ru.md), а не придуманные агентом policy или browser fallback.

Endpoint manifest задаёт по одному native Proxy и native policy на нужный профиль. Назначаются только выбранные зарегистрированные клиенты; остальные сохраняют согласованный обычный путь. Проверьте DNS и реальный HTTPS с выбранного клиента. Router-side SOCKS health не доказывает этот финальный этап.

## Диагностика и подробные контракты

```sh
python3 scripts/routerkit.py healthcheck
python3 scripts/routerkit.py autostart --verify
```

Raw preflight/firewall/process/Xray output храните приватно. Healthcheck показывает безопасные summaries и даёт ненулевой результат при обязательной runtime/direct/profile HTTPS ошибке; optional firewall summaries служат диагностикой.

- [Архитектура/границы отката](architecture/overview.ru.md)
- [Сетевая защита profile source](architecture/profile-source-network-security.ru.md)
- [Bootstrap transaction](architecture/bootstrap-execution-model.ru.md) и [artifact pin](xray-artifact-pin.ru.md)
- [Autostart transaction](architecture/autostart-execution-model.ru.md)
- [Обновления](update.ru.md) · [Диагностика](troubleshooting.ru.md)
