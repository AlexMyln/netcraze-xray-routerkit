# Дополнительный native HTTPS / CrazeDNS доступ к панели

[English](panel-remote-access.md) · [Локальная панель](panel.ru.md) · [Архитектура](architecture/panel.ru.md)

В панели появилась явная форма **Доступ к панели извне** с тем же контрактом,
что у `routerkit panel action --request-file`. Она готовит защищённый
детерминированный исходный план. **Удалённый доступ не настраивается.** Локальные
HTTPS, отдельный пароль панели, сессии, CSRF и точные LAN Host/Origin сохраняются.
Нет включения облака, установки компонентов, проброса портов, изменений firewall,
native учётной записи, сохранения роутера или активации внешнего Origin.

## Порядок действий

1. Сначала завершите принятую LAN установку и доверие сертификату на клиенте.
   Для LAN не нужны CrazeDNS и интернет-домен.
2. Откройте **VPN → Доступ к панели извне → Подготовить доступ**. Укажите точный
   внешний HTTPS origin и имя native учётной записи роутера, без её пароля.
   Отдельно выберите облачный сервис, публикацию домена и authenticated native
   HTTPS web application. Все флажки изначально сняты.
3. Подтвердите **Сохранить запрос**. Сохраняется только owner-only намерение.
   Домен и native учётная запись не входят в статусы, job receipts и URL; они
   передаются только в аутентифицированном HTTPS POST с CSRF.
4. **Проверить условия** читает `show running-config` и `more startup-config`
   через существующий доверенный native транспорт, если он доступен. Сохраняются
   приватная предлагаемая проекция и точные блокеры, без исполняемых команд.
   Отсутствие транспорта/schema — capability handoff, а не разрешение на Web UI.
5. **Отменить запрос** удаляет только этот запрос и его приватный план. Это не
   отключает remote доступ другого владельца. Перед заменой отличающегося
   запроса нужна явная отмена; старый ID не может отменить новый запрос.

Вводится канонический HTTPS DNS origin без credentials/пути/query/fragment и
алиаса стандартного порта. Допустимые облачные HTTPS порты: 443 (не указывать),
5083, 5443, 8083, 8443, 65083. Это не утверждение о текущем listener роутера.
Левая DNS метка — предлагаемое имя native приложения; привязку базового CrazeDNS
домена ещё нужно доказать. Настройка static/custom domain не входит в этот
начальный контракт. Введённый URL не загружается, сканирования сети нет.

## Общий typed request

Desktop адаптер первой установки может передать то же стабильное действие после
принятой LAN настройки и свежего active-generation dispatch. Он обязан показать
три scope и получить отдельное подтверждение. Успешная диагностика не разрешает
native writes. В этом изменении desktop адаптер не меняется.

Общая синтетическая форма; реальные значения передавайте через owner-only
защищённый файл или POST панели, никогда через argv/логи/публичные артефакты:

```json
{
  "action": "remote.request",
  "params": {
    "external_origin": "https://panel.router.example",
    "native_user": "operator",
    "consent": {"cloud": true, "domain": true, "native_https": true},
    "confirm": true
  }
}
```

Безопасный результат содержит непрозрачный `request_id`. `remote.plan` принимает
только этот ID; `remote.forget` — ID и `confirm: true`. Нет действий/параметров
`remote.apply`, произвольных команд, путей, acceptance receipts, trust keys и
заголовков аутентификации. CLI и HTTP используют обычные target, active-generation,
shared writer lock, source-recovery и detached durable job guards.

Запрос хранится в общем приватном пути цели
`/opt/var/lib/routerkit/panel/remote-request.json`, предлагаемый план —
`/opt/var/lib/routerkit/panel/remote-plan.json`. Не публикуйте эти файлы.
Запрос связывается с точной active record, LAN origin и fingerprint публичного
TLS сертификата. Идентичный запрос переиспользует ID; отличающееся намерение
или binding — конфликт; план для другого поколения/сертификата устарел.
Откат package tuple не восстанавливает этот optional запрос, auth/access state.
Полный старый panel-v1 остаётся совместимым для apply/rollback. Проверенные
исходники panel/Home разбираются без исполнения: новое поколение с импортом
remote helper обязано включать этот helper. Неполная базовая панель или отсутствие
новой зависимости дают `PANEL_PACKAGE_HANDOFF` до cutover. Frozen supervisor ABI
остаётся прежним.

## Детерминированный исходный план и пределы проверки

Исходный parser проецирует документированные native группы команд HTTP proxy,
право `http-proxy` выбранного пользователя и digest остальных native настроек.
Отсутствующее приложение предлагает `create`; точные HTTPS/auth/public/
preserve-host/preserve-origin — `reuse`; другие настройки того же имени —
`conflict`. Неизвестные свойства не позволяют точное reuse. Отсутствующее право
пользователя — блокер, не неявная выдача: native tag `http-proxy` не ограничен
одним приложением. Различие running/startup блокирует предлагаемую операцию.
Raw конфигурация и credentials не копируются в публичные receipts. Проекция
защищает остальные приложения и настройки от незамеченных изменений.

Приватный packet содержит typed desired properties, expected projection,
требования checkpoint/readback/save/rollback и конкретные блокеры.
`commands` и `rollback_commands` пусты; `configured`,
`native_mutation_authorized`, `save_authorized`, `origin_enrollment_active`
всегда false. Offline verifier сравнивает pre/running/saved/rollback проекции
и сохранность остальных настроек; даже `PROJECTION_MATCH` не разрешает save
или native операцию. Это проверяемая подготовка исходников, не native executor
и не аппаратный acceptance receipt.

Перед реализацией executor/enrollment нужны отдельно проверенный точный контракт
операции и изолированный canary для следующих блокеров:

- Точные модель/channel/display/build и ревизия RouterKit; режим «Роутер»,
  компонент облачных служб/CrazeDNS, текущая облачная доступность, выбранные
  domain/certificate/HTTPS listener.
- Доступ native proxy к Entware TLS listener на самом роутере и реальная
  проверка **CA и hostname**. Нужны trusted success и отказ при неверных CA,
  имени и недоверенном/self-signed сертификате. `upstream https` не доказывает
  доверие; успешный TLS probe с компьютера не доказывает проверки native proxy.
- Сохранение точных внешних Host/Origin и парное enrollment в панели.
  Принудительная подмена Origin неприемлема: она может стереть браузерное CSRF
  evidence. В этой версии внешние origins не активируются даже после reuse.
- Native авторизация до доступа к upstream; отдельные login POST панели, secure
  host-only cookies, CSRF, logout/session expiry и отказы без аутентификации.
  Forwarded identity/host/proto не дают identity или origin authority.
- Свежий checkpoint/prestate, минимальный native delta, точный running read-back,
  save только после проверки, saved read-back, внешний functional HTTPS и
  независимое восстановление LAN. Catchable failure требует проверенного reverse
  delta; unknown outcome запрещает replay. Текущий код не делает этих writes.

Роутера и remote login acceptance для этого изменения нет. Используйте
[точную датированную firmware matrix](hardware/firmware-compatibility.ru.md) и
[ограниченный remote probe](hardware/firmware-canary.ru.md). Source/synthetic PASS
не заполняют аппаратные ячейки и не создают production trust.

## Проверка первичных источников (2026-12-03)

[CLI NC-3812 5.1](https://files.support.netcraze.ru/Download/CLI/5.1/RU/cli_manual_nc-3812.pdf),
стр. 394–404 и 664–665, документирует native `auth` (по умолчанию **выключен**),
`domain ndns`, `upstream https`, `preserve-host`, `preserve-origin`, `force-host`,
`force-origin` и read-only `show ip http proxy`. Вход `ip http proxy NAME`
может создать объект и не является discovery. `security-level public` разрешает
public/private/protected интерфейсы, по умолчанию private; сам по себе он не
обеспечивает TLS и native auth. В опубликованном upstream синтаксисе нет
подтверждённого контракта CA-enrollment/hostname verification.

[Руководство web applications](https://support.netcraze.ru/giga/nc-1013/ru/15884-remote-access-to-home-network-resources-with-dns.html)
требует режим «Роутер» и отделяет этот путь от VPN Proxy client.
[CrazeDNS guide](https://support.netcraze.ru/giga/nc-1013/ru/15882-dns-service.html)
документирует облачный компонент, внешние HTTPS порты и публичную TLS identity
на роутере. Это browser-to-router TLS, а не доверие native-to-Entware.
[Native authorization guide](https://support.netcraze.ru/giga/nc-1013/ru/19558-password-protected-remote-access-to-a-device-with-open-web-ui-via-dns.html)
прямо допускает двойную авторизацию для приложения с собственным входом,
но не описывает delegated identity header или обмен сессией панели.

[Ограничение облака с 2026-11-19](https://blog.netcraze.ru/ndms-and-crazedns-update-2026/)
называет Main 5.1.9, LTS 4.3.10 и Preview 5.2 Beta 4 как версии восстановления.
Это не exact-build acceptance allowlist, не обещание для каждого Dev build и
не разрешение на direct-mode exposure. Здесь нет выдуманной CA команды,
auth delegation, HTTP upstream, TLS bypass или browser configuration fallback.
