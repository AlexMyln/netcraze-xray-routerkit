# Восстановление

[English](restore.md) · [Архитектура/границы отката](architecture/overview.ru.md)

Сохраните последний доказанный management/network path и private checkpoint. Ошибка команды не доказывает отсутствие изменений. До следующей write определите failed stage и результат его recovery. Нельзя публиковать checkpoints, subscription journal, configs или raw helper output.

Для adopted package transaction используйте `routerkit update rollback --yes` с retained tuple. При повреждении active code либо pending journal выполните на принятой цели `/opt/bin/python3 -I -B /opt/lib/routerkit/control-v1/routerkit_control.py boot`: он восстановит coherent state до guarded startup, но сам не запустит Xray. При exit 3 сохраняйте journal/checkpoint; не смешивайте ручное layer-specific recovery ниже с pending package journal. См. [порядок и ограничения](architecture/update-transaction.ru.md).

## Выберите слой восстановления

| Слой | Checkpoint / recovery | Граница |
|---|---|---|
| Native router state | Принятый saved/startup-config либо rollback intent native transaction RouterKit | Proxy/policies/assignments, не файлы Entware/Xray |
| Xray binary bootstrap | Проверенная hash-addressed backup под `/opt/var/lib/routerkit/backups/` | Только binary; добавленные packages могут остаться |
| Config install | `/opt/backups/xray-routerkit-install-*` | Прежний полный config directory, копии init и исходные modes в `manifest.json` |
| Subscription refresh | `/opt/var/lib/routerkit/subscription/pending.json` | Одна предыдущая outbound generation, не вся установка |
| Общий Entware backup | Private `final-netcraze-xray-*` directory/archive под `/opt/backups/` | Только собранные файлы; наличие source подписки, worker, journal и binary не предполагается |

Checkpoints не взаимозаменяемы. Нельзя восстанавливать whole startup-config от другой модели. Running-config snapshot не доказывает boot state. Для router state предпочтителен поддерживаемый native transport; browser restore — явный выбор человека/last resort, а не автоматический fallback агента.

## Перехватываемая ошибка install и код 3

Installer проверяет staging до публикации. При caught publication/start failure он пытается вернуть configs/init modes и ранее проверенный runtime. Даже доказанный локальный откат требует обычной service acceptance: недоступность прежнего upstream восстановлением файлов не исправляется.

Код `3` / `UNPROVEN` означает недоказанный cleanup/recovery, включая неудачный start без пригодного PID receipt. Сам по себе успешный return `stop` недостаточен. Сохраните выведенный checkpoint, process/epoch evidence и рабочий management. До замены файлов либо нового start докажите, какой Xray process остался и сохранились ли reserved listeners.

Последующий failed healthcheck не запускает rollback installer: configs уже могут быть опубликованы и работать, а autostart остаётся выключенным. Не включайте его, чтобы скрыть отказ.

## Subscription recovery

Если нужно вмешательство оператора, отключите расписание через распознанный worker. Disable удаляет только своё cron entry, сохраняя текущий config и protected source.

```sh
/opt/bin/python3 /opt/lib/routerkit/subscription/routerkit-subscription.py disable --yes
```

Следующий worker `run` сначала восстанавливает pending journal, затем получает source и пробует refresh. Это mutating/network command, а не запрос статуса:

```sh
/opt/bin/python3 /opt/lib/routerkit/subscription/routerkit-subscription.py status
/opt/bin/python3 /opt/lib/routerkit/subscription/routerkit-subscription.py run
```

Recovery отвергает неизвестный outbound drift. Не удаляйте/правьте journal либо source ради принудительного refresh: они могут содержать секреты и единственную предыдущую версию. См. [подробности подписки](subscription-refresh.ru.md). Удаление/переименование source node требует явных bindings, а не выбора по порядку.

## Ручное восстановление configs после прерывания

Общего автоматического boot recovery install нет. В зависимости от момента прерывания checkpoint может содержать `configs` (прежний каталог), `candidate` (неопубликованный input) либо `rejected-configs` (отклонённое новое состояние). Сверьте `manifest.json` и фактические paths; не считайте каждый каталог прежним рабочим состоянием.

Используйте доверенный checkpoint этой установки и принятые binary/launcher. Для восстановления существующего сервиса:

1. Определите точные прежние configs, binary/launcher versions и protected direct-routing state. Config checkpoint не сохраняет всё persistent routing/subscription/native state.
2. Безопасно остановите через проверенный launcher; докажите завершение точного process epoch и отсутствие reserved listeners. При неясном receipt/ownership прекратите recovery attempt и сохраните evidence.
3. Скопируйте **содержимое** проверенного полного config directory в новый private staging на `/opt`, включая дополнительные user fragments. Не создавайте вложенные `configs/configs` либо `xray/xray`.
4. До active writes проверьте полный candidate принятым binary. Stdout/stderr сохраняйте в private file, не вставляйте в публичный issue.
5. Сохраните текущий active directory как отдельный private recovery checkpoint. Публикуйте проверенный полный каталог same-filesystem renames; при отказе верните прежний path до start. Не смешивайте с ним неизвестные fragments.
6. Пока возвращаете проверенные init files/modes по принятому recovery plan, оставьте boot execution выключенным. Запустите вручную, потребуйте process/loopback ownership и HTTPS health, затем при необходимости явно включите autostart. При ошибке сохраните оба каталога и точно сообщите observed state; не заявляйте автоматический whole-system rollback.
7. Проверьте native routing клиентов и обычную сеть. Включайте subscription только при соответствии её сохранённых source/bindings и direct state восстановленным профилям.

Ниже только подготовка. Замените `REVIEWED` выбранным доверенным checkpoint; блок ничего не останавливает, не публикует, не запускает и не включает:

```sh
set -eu
umask 077
CHECKPOINT=/opt/backups/xray-routerkit-install-REVIEWED
RESTORE_DIR="$(mktemp -d /opt/backups/routerkit-restore-stage.XXXXXX)"
test -d "$CHECKPOINT/configs"
test ! -L "$CHECKPOINT/configs"
cp -a "$CHECKPOINT/configs/." "$RESTORE_DIR/"
for f in 03_inbounds.json 04_outbounds.json 05_routing.json; do
    test -f "$RESTORE_DIR/$f"
    test ! -L "$RESTORE_DIR/$f"
done
chmod 600 "$RESTORE_DIR/"*.json
/opt/sbin/xray run -test -confdir "$RESTORE_DIR" > "$RESTORE_DIR/validation.log" 2>&1
```

Ошибка test не меняет active configs. Существующие managed direct rules полного checkpoint должны соответствовать protected routing state. Нельзя вслепую передавать полный snapshot как свежесгенерированный input installer: его reconcile ожидает generated base document, а active extra fragments он сохраняет, не восстанавливая произвольные extra files из input.

Для общего архива до извлечения выбранного содержимого в staging приватно проверьте origin, paths, file types и permissions; отклоните traversal, links и неожиданные executable files. Не извлекайте непроверенный архив непосредственно поверх `/opt`.
