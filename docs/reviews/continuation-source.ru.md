# Сверка source и backlog — 2026-12-03

[English](continuation-source.md) · [Архитектура](../architecture/overview.ru.md) · [Roadmap](../roadmap.ru.md)

Это source review, а не release, аппаратный отчёт или разрешение работать с
роутером. Роутера/стенда нет. Датированный firmware ledger и исторические записи
сохраняют исходные pins, hashes, revisions и границы evidence.

| Область | Слитый source или текущее предложение | Оставшийся gate |
|---|---|---|
| Историческая/native совместимость | PR #56 сохраняет ограниченные наблюдения 5.1.6 без selectors. PR #57 принимает явный native syntax/transaction binding 5.1.8; default остаётся 5.1.5. | Свежие exact target/operation evidence; native selectors не предоставляют firmware-ledger, panel/Home или desktop acceptance. |
| JSON/runtime/native | Защищённый JSON vnext/flat, строгие pinned runtime stages, native reuse/delta/read-back/save и live-install handoffs реализованы. | Current executable, реальный selected-client DNS/HTTPS, ordinary network, rerun, reboot и recovery. |
| Desktop storage/trust | Слитый PR #68: точный reviewed unmount разделов с отдельной operation acceptance; scoped native TLS leaf/time/IP/identity enrollment, включая CA-issued leaf anchor. | Полный verified-unmount receipt/read-back; независимо полученный сертификат; signed seed/runtime provisioning и точное реальное железо. |
| Committed build source | Слитый PR #68: GUI/seed runtime, bootstrap и lock delivery используют canonical raw committed Git blobs, no replace refs и tracked-drift rejection. | Windows/Linux artifact/source proof сохраняет strict verifiers без нормализации переводов строк у consumers; это не target installation или аппаратная приёмка. |
| Optional remote panel | Слитый PR #66: защищённые consent/intent, read-only typed projection и source-import-bound helper closure с полным legacy panel rollback. | Нет executor, upstream CA/name/auth proof или external-origin activation; доступ остаётся configured=false. |
| Recovery test source | [POSIX synthetic lab](../hardware/canary-fault-harness.ru.md) отделена от [target-only adapter](../hardware/target-updater-fault.ru.md), связывающего reviewed plan/source/tuple/recovery/window/sealed inputs и одного owned child. | Hardware not_tested; нужны независимое plan approval и реальные target/service/physical-fault acceptance. |
| Delivery | [Offline runtime envelope producer](../release-preparation.ru.md) добавляет prepare/assemble/verify с независимыми public pins/внешней detached signature; seed provisioning отдельный. | Нет signer/private-key input или authority/publication; production custody/channel/package, hardware acceptance и пункт 7 открыты. |
| Manual upstream review | [Bounded metadata checker](../upstream-check.ru.md), только CLI/workflow_dispatch, сохраняет reviewed-subset/unverified semantics. | Нет schedule, auto pin/ledger/PR update, archive-byte verification или firmware/remote/hardware acceptance. |

В public backlog [#1](https://github.com/AlexMyln/netcraze-xray-routerkit/issues/1)
снят как legacy wizard; [#2](https://github.com/AlexMyln/netcraze-xray-routerkit/issues/2)
закрывает выполненную RU/EN документацию. Необязательные watchdog и ручные demo
иллюстрации остаются в [#3](https://github.com/AlexMyln/netcraze-xray-routerkit/issues/3) /
[#4](https://github.com/AlexMyln/netcraze-xray-routerkit/issues/4).
[#5](https://github.com/AlexMyln/netcraze-xray-routerkit/issues/5),
[#15](https://github.com/AlexMyln/netcraze-xray-routerkit/issues/15),
[#21](https://github.com/AlexMyln/netcraze-xray-routerkit/issues/21) и
[#16](https://github.com/AlexMyln/netcraze-xray-routerkit/issues/16) остаются открытыми
по оставшемуся full-flow/native/discovery/hardware объёму; отдельная brownfield
network/mesh matrix сохранена.

Owning contracts: [native evidence](../hardware/nc3812-netcrazeos-5.1.8.ru.md),
[desktop/seed](../architecture/native-seed.ru.md), [remote preparation](../panel-remote-access.ru.md), [панель](../panel.ru.md),
[fault lab](../hardware/canary-fault-harness.ru.md),
[firmware packet](../hardware/firmware-canary.ru.md) и
[восстановление](../restore.ru.md). Общие JSON/target/TLS/pin/signature/shared lock/
durable recovery и frozen control-v1 gates не меняются. Source/synthetic,
QEMU и CI не заполняют аппаратные cells и не создают production trust.
