# Desktop adapter первой установки

[English](desktop-installer.md) · [Использование](../desktop-installer.ru.md)

## Владение и место выполнения

```text
Windows/Linux Qt widgets (без HTML/webview runtime)
 -> общий stage machine + private receipt
 -> NativeStages: typed native API + read-only Session reconnect
 -> authenticated USB/OPKG seed handoff (source; release/hardware GATED)
 -> отдельный supervised target process, не hook queue и не /opt на ПК
 -> TargetWorker: USB/root/arm64 + доверенные prerequisites
 -> signed package owner + exact source pin + verified tree
 -> общий JSON selection/generator/strict plan
 -> bootstrap/preflight/backup/install/health/autostart
 -> exact HTTPS bindings + adoption
 -> новый процесс active generation: native actions / panel setup
 -> certificate trust/fingerprint handoff -> браузер
```

GUI напрямую использует общий JSON/HTTPS parser. Target повторно проверяет payload
и явный выбор узлов; изменившийся HTTPS response требует новой selection.
`compile_selection` вызывает существующий generator, native операции — Home
actions. Нового диалекта Xray/import/routing нет. Desktop не импортирует frozen
control-v1 и не запускает target scripts. `first-install run|status|proof|retire` работает
только с фиксированным private target spool, без path/shell/CLI/RCI passthrough.

Worker проверяет стандартный signed envelope, exact commit, safe extraction и
file tree. Требуются literal USB EXT4 `/opt`, Linux arm64/root, доверенные
opkg/Python/OpenSSL/curl. Xray HTTPS/destination/hash/version/archive/rollback
остаются у bootstrap owner. После adoption native/panel требуют **новый процесс
из active verified generation**; старый seed не обходит Home.gate. Frozen control-v1
и panel guards не меняются.

Signed offline seed поставляет pinned Entware/Python/OpenSSL closure до входа в
Python worker. GUI проверяет полную capsule до destructive confirmation; native
OPKG activation и seed proof решают cold start без открытия обычной unadopted
панели. Preview manifest явно отмечает отсутствие release provisioning. Нет
`curl|sh`, unsigned moving installer, TOFU, fake runtime или Linux shell в `/a`.
У публичной сборки нет authority и write acceptance.

## Native evidence и gates

Первичные документы проверены 2026-12-01:

| Возможность | Первичный источник | Следствие |
|---|---|---|
| Format USB | [Vendor storage guide](https://support.netcraze.ru/giga/nc-1013/ru/100924-formatting-and-checking-a-file-system-on-a-usb-drive.html) | В OS 5.1 есть native storage management с filesystem utilities. Полной HTTP schema здесь нет. |
| Entware/ISA | [NC-3812 guide](https://support.netcraze.ru/hopper-se/nc-3812/ru/20980-installing-the-entware-repository-on-a-usb-drive.html) | Указан aarch64 installer; его bytes/dependency closure требуют authenticated pins. |
| OPKG mount/extract/initrc | [Компонент OPKG](https://support.netcraze.ru/giga/nc-1012/ru/42407-opkg-component-description.html) | `/opt`, extraction/initrc документированы; долгие jobs нужно отделять: hooks ограничены очередью/24 секундами, extraction — 120 секундами. |
| File manager | [Vendor file guide](https://support.netcraze.ru/hopper-se/nc-3812/ru/18486-accessing-files-on-a-usb-drive-remotely-from-the-internet.html) | Human upload/folder не доказывают точный authenticated HTTP upload contract. |
| Proxy client | [Vendor Proxy](https://support.netcraze.ru/giga/nc-1012/ru/49443-proxy-client.html) | Prerequisite определяется рано; native ids/readback/reboot требуют точного evidence. |
| Native CLI | [Vendor CLI](https://support.netcraze.ru/ultra/nc-1812/ru/18480-command-line-interface--cli-.html) | NDM CLI не является Linux/Entware shell; browser fallback отсутствует. |

Challenge/cookie `/auth` adapter проверяется explicit synthetic fixtures. Формула
challenge/MD5/SHA256 видна также в [исходном client code](https://github.com/vladpi/keenetic-routes/blob/master/keenetic/client.go).
Это первичный источник реализации данного клиента, **не vendor certification
и не hardware proof конкретного Netcraze build**. Документы выше не задают всех
auth/media/upload HTTP schemas. Неизвестные формы дают fixed diagnostics.
Публичный diagnostic flow использует только auth/version; candidate read paths
не дают write capability. Synthetic firmware labels не становятся compatibility.

Минимальная будущая зависимость firmware — exact `(model, display, build, channel,
ISA, RouterKit revision, operation)` decision. Ledger/canary из отдельного PR #64
подключается после независимого review/merge. Код/история этого pending patch не
копировались. Пустая hardware ledger не превращается в поддержку оборудования
из-за CI/synthetic PASS или исторической записи 5.1.5.

## Stage machine и durable state

Checkpoint → components → **selected USB format** → bundle upload → Entware
`/opt` → runtime/adoption → controlled reboot/recovery → selected native clients
→ panel. Если prerequisite component требует ранний reboot для подготовки USB,
его выполняет typed component job; он не заменяет финальную проверку runtime.

Перед операцией проверяются WAN/route/DNS/LAN/Wi-Fi/management, точные router/build/
ISA и USB id/serial/port/size. Internal/system/ambiguous/in-use/existing `/opt`
не форматируются. Неиспользуемый auto-mounted USB допускается только через явный
план разделов/UUID и отдельно accepted операцию `storage-unmount` из
[native-контракта](native-seed.ru.md). Перед initialization все разделы должны
быть подтверждённо unmounted; скрытого стирания mounted volume нет. Confirmation явный, без prechecked checkbox, со свежим inventory.
Saved/startup checkpoint предшествует записи; running snapshot не заменяет его.
Source digest, cron opt-in и device scope фиксируются до первой записи и не
меняются скрыто после restart GUI.

Opaque operation id/request digest fsync-ятся **до** submit. Pending операция
только опрашивается; её id/stage/digest должны совпасть, затем typed verifier
читает результат. Отсутствующий receipt, умерший running процесс, неизвестный
результат, silent no-op или смена binding блокируют продолжение. Cancel действует
между этапами. Target job не зависит от открытого desktop socket. Worker также
claim-ит один раз под shared lock и оставляет running receipt при неизвестном
завершении.

`NativeStages` реализует точные no-replay status queries, fresh identity/storage/
network reads, verified save, component reboot и финальное boot recovery.
`Session` переподключает только чтение; POST не повторяется. Native SDK и stage
journals используют отдельные private locks под core writer lock, без рекурсивного
захвата. Потерянный native receipt блокирует запись. Exact schemas и открытые
gates описаны в [native contract](native-seed.ru.md).

Target job не удерживает common lock при запуске panel supervisor; runtime/native
сохраняют собственные lock/recovery owners. Новая whole-install transaction не
обещается. Health failure сохраняет install/checkpoint с не включённым autostart.
Native/package/source/format имеют разные rollback scopes; при unknown recovery
сохраняются management/private state. Повреждение hardware/filesystem не чинится
receipt-файлами.

## Trust, упаковка и границы доказательств

Qt использует светлую/мягкую slate тему, native controls и скрытый ввод. Нет
webview, CORS/LAN bypass, отключения TLS, global CA install или remote scripts.
LAN HTTP — отдельное согласие только на native diagnostics; source туда не
передаётся. HTTPS проверяет certificate/hostname, либо использует явно выбранный
trusted certificate, явно подтверждённый для одного origin. Private trust
сохраняет leaf hash и authenticated target identity после restart; см.
[native-доверие](native-seed.ru.md#auto-mounted-usb-и-первое-native-tls-доверие-source-continuation).

Build closure закреплён версиями **и SHA-256 wheels**, включая transitive deps.
Каждый native runner собирает свой executable. Packaging берёт `git ls-files` и
строгий public allowlist, исключая untracked copies/tests/configs/receipts/keys/
backups/Git history/temp evidence. Data payload и embedded module TOC проверяются
до upload. Manifest содержит public hashes/source commit, а release authority/
seed/signed package явно отсутствуют. Preview unsigned; permanent keys не создаются.

Synthetic transport/OS fixtures находятся только в tests. Публичный executable
не принимает test/skip-target/skip-lock/insecure/download switch. Qt source tests
внедряют transport через Python constructor, нажимают реальные controls, используют
socket server и отдельный worker process для реальных JSON/strict plan, применяют
и проверяют общий native delta в synthetic state и передают управление существующим
panel assets. Это не Xray traffic/USB format/Entware boot/production panel setup
и не hardware acceptance. Owning suite отдельно проверяет соответствующие source
контракты с указанными OS fixtures. Packaged smoke открывает/закрывает native window.

## Продолжение native/seed

[Контракт native API/offline seed](native-seed.ru.md) описывает typed primitives,
проверку подписи, сборщик offline closure и target TLS job service. Публичный GUI
остаётся диагностическим из-за отсутствия provisioning и аппаратной приёмки.
Source GUI использует полный native stage adapter, только когда отдельно
provisioned v2 комплект проходит все gates. Synthetic Qt/TLS tests проходят тот
же adapter, включая новое окно во время job и completion после seed retirement;
публичного test-mode selector нет.
