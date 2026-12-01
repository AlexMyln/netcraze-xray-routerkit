# PR #65: пакет для ревью координатора

[English](first-install-6.1.md) · [PR #65](https://github.com/AlexMyln/netcraze-xray-routerkit/pull/65)

Документ начат как карта исходников и авторских проверок. Ниже зафиксированы
независимое ревью координатора и исправления. Scope — Windows/Linux source/
synthetic preview первой установки. Production trust, новая full-GUI hardware
acceptance и release остаются вне работы; ревью исходников не открывает эти gates.

Принятый base — `137b4a80acfab48b7ce9687633980ef14f15f96f`. Точный head,
соответствующие checks и digests artifacts находятся в описании PR. Не используйте
transient merge ref GitHub. История/patch PR #64 не включены; 16 пользовательских
копий остаются untracked и не являются source/build inputs.

## Карта owners

| Граница ревью | Код и доказательство |
|---|---|
| GUI/source | `desktop/routerkit_installer/gui.py`, `source.py`, `core.py`: скрытый ввод, exact 1–3 selection, immutable scope и явная очистка USB. Network reads списка клиентов выполняются worker task, не Qt UI thread. `tests/installer/test_native_gui.py` нажимает настоящие controls. |
| Native identity/USB/writes | `native.py`, `native_schema.py`, `native_install.py`, `native_stages.py`: fixed typed operations, точный target/USB, startup checkpoint, readback/save и no-replay status. Один явно synthetic firmware tuple не является матрицей совместимости. |
| Reconnect/private receipts | `reconnect.py`, `private.py`, `core.py`: пароль только в памяти, новый login после process restart, exact identity, отдельные private native/stage/core locks. Mutation transport не повторяет. |
| Seed/provisioning | `provisioning.py`, `desktop/packaging/provision.py`, `scripts/routerkit_seed.py`: независимые pins, purpose signature, полное installer/IPK/bootstrap/runtime reconstruction. Pins сохраняются при повторном чтении и post-copy проверке builder. |
| Target execution | `desktop/seed/*`, `scripts/routerkit_first_install.py`, `routerkit_seed_service.py`, `routerkit_seed_http.py`: detached bounded jobs, буквальный intended USB EXT4 `/opt`, root/arm64/trusted prerequisites, fresh accepted-generation dispatch после adoption. |
| Общая семантика | Profile/source/generator/strict-plan/bootstrap/install/health/autostart/subscription/update/Home/native owners остаются общими. `routerkit_package_schema.py`, `routerkit_native_identity.py`, `routerkit_http_bounds.py` — shared helpers, не другая модель поведения. |
| Публичные ошибки | `routerkit_first_install_protocol.py` задаёт fixed error catalog для seed HTTP и desktop. Неизвестный response text не попадает в GUI error. Private input/receipt не является public report. |
| Packaging | `desktop/packaging/build.py`, `archive.py`, `smoke.py`, pinned wheel closure и workflow: tests/private keys/receipts/generated configs не включаются. Default preview отвергает authority directory и проверяет шесть bootstrap pins. |

Frozen control-v1 не изменён. Xray pin, HTTPS/destination/hash/exact-version/
extraction gates и copied subscription-worker contract остаются у прежних owners.
GUI/seed PASS не разрешает выполнять `/opt` на ПК, открывать unadopted Home или
менять Default/всех клиентов.

## Авторские исправления после `4ba18fb`

| Подтверждённая проблема | Исправление и regression |
|---|---|
| После проверки независимого authority доверие повторно читалось из candidate | `load_bundle(expected_authority=...)` закрепляет те же pins. Builder повторно проверяет скопированное authority и exact verified metadata/archive до своего manifest. Тест заменяет signer между reads вторым ephemeral signer; проверка отклоняет подмену. Hardware rows не создаются. |
| Между existence check и `os.rename` мог появиться пустой output | Native exclusive publish: Windows move без replace, Linux `renameat2` NOREPLACE, macOS development `renamex_np` EXCL. Unsupported filesystem даёт fail closed. Тест создаёт пустой directory непосредственно перед publish и доказывает сохранение его identity/content. |
| Не проверялся Windows junction у input root | Проверяются root reparse attributes; Windows CI создаёт настоящий NTFS junction и проверяет отказ. POSIX symlink test отдельный. |
| Error response seed мог передать произвольный текст в GUI | Общий fixed error catalog на server/client. Unknown string/object заменяется безопасным marker; `BUSY` и известные target gates сохраняются. |
| Список клиентов читался сетью в GUI callback | Network reads перенесены в worker. Qt regression проверяет другой thread. Completed handoff в новом окне сохраняет правильный synthetic/provisioned banner. |

Это авторские проверки, отдельно от независимого ревью ниже.

## Независимое ревью координатора: 2026-12-02

Проверены изменения от принятого base до `1af4159` и последующие исправления.
Перед слиянием устранены следующие замечания:

| Замечание | Исправление и доказательство |
|---|---|
| Закреплённый init-скрипт cron подключал `rc.func`, которого не было в seed и установленной closure | Восстановлена точная закреплённая служебная зависимость и добавлена проверка на реальном vendor closure. Одни QEMU-проверки версий эту зависимость не проверяли. |
| Пустое отключённое состояние OPKG разрешало форматирование, но отклонялось при активации | Обе стадии используют одну строгую проверку unconfigured state. Полный format/upload/activate regression воспроизвёл старый отказ; неизвестные поля, существующий путь и числовой `no` отклоняются до форматирования. |
| Builder GUI/seed помечал dirty tracked-исходники коммитом HEAD | Сборка требует закоммиченных tracked-исходников и повторно проверяет их перед завершением. Настоящий временный Git repository проверяет отказ для staged/unstaged и сохранение/исключение пользовательских untracked-файлов. |
| Некорректный MAC выходил за общий inventory error contract | Перехватывается исключение владельца MAC validator и возвращается фиксированный inventory gate; malformed, multicast, zero и broadcast по-прежнему отклоняются. |

Исходный head прошёл независимый полный прогон: 1123 теста, два платформенных
пропуска. Финальные regression tests и Windows/Linux build/seed checks указаны
для точного head в PR. Frozen control-v1 не изменён. Все 16 пользовательских
копий остаются untracked и исключены из исходников/artifacts.

Решение относится только к source/synthetic preview; слияние требует успешных
финальных проверок. Production trust, hardware support rows и release не одобрены.

## Границы recovery

| Этап с неизвестным исходом | Допустимое продолжение |
|---|---|
| Components/commit | Exact queued/preserved catalog/build; после reboot — identity, uptime/catalog и ordinary network. Unrelated firmware не commit-ится. |
| Format USB | Тот же disk serial/port/size и новый EXT4/SWAP UUID. Missing/no-op/ambiguous outcome останавливает запись, повторного initialize нет. Format необратим. |
| Upload/OPKG | Чтение двух fixed archives, затем running/saved OPKG. Changed/partial upload или совпадение только одного config не разрешают persistence/replay. |
| Runtime job | Query принятого id/action/digest; live job опрашивается, unknown/dead останавливает продолжение. Нет новой whole-install power-loss transaction поверх существующих recovery owners. |
| Финальный reboot | Сначала verified/saved normal initrc, затем changed boot identity, intended device/UUID, runtime/autostart и ordinary network recovery. Unknown response не разрешает второй reboot. |
| Native/panel | Fresh active-generation owners планируют/read back/save только выбранных клиентов. Completion требует Home/runtime proof и completed panel job. Desktop сохраняет handoff до retirement; native completion receipt поддерживает новый процесс после него. |

Certificate trust явный и scoped: браузер не обходит TLS warning и не получает
скрытый global CA. Смена адреса после upload требует re-enrollment review.
Временный enrollment ограничен lifetime; expiry/unknown не разрешает reset.
LAN panel не зависит от CrazeDNS; автоматический remote HTTPS — отдельный handoff.

## Повторить без оборудования

Используйте hash-pinned desktop dependencies. `PYTHONPATH=desktop:scripts` для
Linux/macOS development; `desktop;scripts` для Windows. Logs/work products private,
signers только ephemeral test keys, не production authorities.

```sh
python -m unittest tests.installer.test_bundle_tooling -v
python desktop/packaging/test.py
python -m unittest discover -s tests -p 'test_*.py' -q
git diff 137b4a80acfab48b7ce9687633980ef14f15f96f HEAD -- scripts/routerkit_control.py
python scripts/check_public_data.py
```

Linux GUI использует Xvfb в CI, macOS offscreen — только dev evidence. Workflow
строит реальный candidate из 51 пакета и выполняет ARM64 Python/SSL, OpenSSL,
curl, opkg, detach через QEMU. До upload проверяется состав artifacts; затем
отдельно проверяются digests/manifests/bootstrap pins и PE/ELF identities.
Точные результаты относятся к head из PR, а не к этой стабильной карте.

## Что не доказано

Роутера/стенда нет и подключений к ним не было. Новая full-GUI hardware acceptance
равна нулю; исторический runtime evidence не доказывает новый pipeline.
Kernel/NDM/USB/Xray effects и eligibility в lab synthetic. QEMU не выполняет
target install hook/postinst и не доказывает mount/USB/NDM/traffic/reboot recovery.
Production key custody/channel/publication не provisioned. Ветка binary с real
hardware acceptance закрыта и не испытывалась: tests не создают фиктивное
acceptance ради неё. Windows preview без Authenticode/AV approval.

Ограничения допускают слияние проверенного source preview после успешных
проверок, но не production install/release claim. Аппаратная приёмка остаётся
открытой до появления роутера.
