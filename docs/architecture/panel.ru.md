# Панель, общие операции и жизненный цикл

[English](panel.md) · [Эксплуатация](../panel.ru.md)

```text
HTTPS client + отдельный пароль панели
  -> bounded HTTP allowlist + session/Host/Origin/CSRF
  -> private durable request + idempotency receipt
  -> detached /opt/bin/routerkit panel job <opaque id>
  -> frozen control-v1 recovery + verified active generation dispatch
  -> общий Home action + shared writer lock
  -> прежние runtime/subscription/routing/native/update owners
  -> безопасный durable completion receipt

S80 -> installed-once panel-v1 supervisor (только stdlib)
    -> frozen control recovery -> verified generation
    -> guarded CLI panel serve (без долгого writer lock)
    -> generation changed -> stop HTTP child -> новый guarded CLI process
```

## HTTP trust boundary

Production setup/serve требуют accepted буквальный `/opt` USB EXT4/root/arm64
runtime. Setup привязывает один явный RFC1918/loopback IPv4 и TLS port, без
wildcard/WAN. Доверие клиента отдельному сертификату настраивается вне этого
соединения. Native router authentication не имитируется.

Используются Python stdlib HTTP/TLS, PBKDF2-HMAC-SHA256 (600 000 iterations,
случайная salt 32 bytes), constant-time comparison, случайные session/CSRF tokens
по 256 bit. Сохраняются только hashes session identifiers. Session действует час
и переживает замену daemon; logout её инвалидирует. Cookie: `__Host-`, Secure,
HttpOnly, SameSite=Strict, Path=/, без Domain. Пароль, TLS key и session state —
owner-only. Reset/renewal выполняет оператор; второго unauthenticated provisioning
endpoint нет.

Host обязан точно совпасть с configured authority и port. Если Origin передан,
он должен совпасть с HTTPS origin; POST всегда требует Origin, точный JSON
content type, Content-Length и после входа CSRF token session. Cross-site Fetch
Metadata отвергается. Forwarded auth/host headers не дают identity. CORS permission
нет. GET read-only, методы и static paths фиксированы. Query strings, percent
paths, traversal, неоднозначная длина, Transfer-Encoding, неизвестные keys/actions
и произвольные device identities запрещены. UI использует textContent/DOM, а не
provider HTML. CSP разрешает только local script/style/connect и запрещает
frames/base/default. Responses: no-store, nosniff, no-referrer, HSTS.

Limits: 8 active connections, backlog 8, idle socket timeout 8 секунд,
absolute connection lifetime 15 секунд с TLS/headers/body, headers 16 KiB суммарно
и 8 KiB на строку, JSON body 2 MiB, 240 requests/minute суммарно, 5 login
attempts/minute на peer и 30 суммарно, максимум 256 peer rate records, 16 sessions,
32 retained jobs. У helpers сохраняются прежние bounded timeouts. Disconnect
HTTP не владеет process group mutation. Raw request/source/config, helper
stdout/stderr, exception text и inventory не логируются. Ошибки — фиксированные
uppercase codes.

## Jobs, locks и recovery

`routerkit panel action --request-file <owner-only JSON>` и HTTP adapter вызывают
`Home.execute` с одним exact action/parameter allowlist. CLI также проходит
target/recovery/active-generation guards. Операции: runtime/health, source
inspect/selection, subscription schedule, direct routing, выбранное устройство
assign/normal, update check/apply/rollback. Второй реализации Xray/source/native/
updater semantics в HTTP нет.

Submission сохраняет private request и safe receipt с hash запроса и 128-bit
request id. Повтор id возвращает ту же job; изменение запроса конфликтует.
Одновременно допускается одна queued/running panel job. Launch идёт **после**
освобождения writer flock, чтобы frozen child dispatch не столкнулся с lock
родителя. Worker получает новую process session, однократно claim под общим
lock и выполняется в main thread. Same-process library writers nest; bypass
flag/inherited-lock exception нет.

Во время обслуживания web daemon не удерживает shared lock. Одновременные
static assets используют read-only active-tree/journal checks; mutations снова
берут общий lock и отказываются при pending package journal. Consistent state
read выполняется под ограниченным lock; BUSY честно возвращается. Старый daemon
после смены generation отвергает requests до замены supervisor. Supervisor до
recovery импортирует только installed frozen control и запускает свежий guarded
process; active-generation Python imports в нём не кешируются. PID/epoch/точный
executable argv и отдельный lock исключают duplicate supervisors. Bootstrap
устанавливается однократно, вне package tuple ABI 1.

Safe receipts и sessions живут вне releases. Неизвестное завершение после
process death/power loss требует проверки и не replay. Прежний package
before/after recovery завершается до следующих target imports. Apply/rollback
проверяют полный panel package и точные stable-bootstrap bytes. Старая #62
adoption без панели остаётся допустимой; удаление установленной панели требует
named handoff. Auth/sessions/jobs, native ordinary-path receipts, S80 mode и TLS
identity сохраняются вне frozen package tuple. Обновление не сбрасывает их и
не заменяет control-v1.

Явное source rebinding дополнительно journal-ит previous/new outbound и source
bytes до публикации. Catchable failure/следующий panel startup восстанавливают
прежнюю точную пару и проверяют local runtime. Независимый current writer/copied
worker и updater отказываются при pending source state. Private same-thread
recovery context внутренний, без environment/CLI skip switch. Совместимый copied
worker поступает через accepted adoption/package publication; обновление checkout
не обновляет уже скопированный worker. Этот journal не заменяет package tuple
recovery или native checkpoint.

Native transactions используют прежние planner/external verifier; общий native
action module лишь добавляет восстановление ordinary path. Saved checkpoint,
полный parser-visible readback, сохранение других клиентов и save gates действуют
в обе стороны. Interrupted native transaction — конкретный recovery handoff,
без replay или целиком startup restore. Functional HTTPS проверяет локальный
профиль роутера, а не реальный LAN client. Client/reboot/power-loss acceptance
по-прежнему требует железа.

## Evidence и пределы

Test-only preview вне package allowlist использует synthetic adapters. Browser
QA assets/interactions идёт через loopback HTTP, без изменения доверия browser/OS
сертификатам. В production нет HTTP fallback или preview switch. Отдельные
настоящие TLS HTTP tests проверяют auth/request boundary. Проверяются fresh-process
dispatch после commit, precommit/committed recovery/rollback, private jobs после
HTTP lifetime, competing writers, safe errors, source selection, selected native
read-back/save/rollback. Это source/synthetic proofs, не установка роутера и не
firmware matrix.

Remote native HTTPS access остаётся typed capability handoff из
[эксплуатации](../panel.ru.md). Exact LAN Host/Origin не расширяется произвольным
cloud domain. Authority/channel/key не публикуются.
