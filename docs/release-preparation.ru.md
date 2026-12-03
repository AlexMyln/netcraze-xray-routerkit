# Подготовка runtime release offline

`tools/release/envelope.py` — служебный POSIX-инструмент. Он исключён из runtime
пакетов и portable GUI. Результат — проверяемый source candidate; инструмент не
создаёт release, channel, authority или аппаратную приёмку, не подписывает, не
принимает private key, не обращается к сети и не исполняет target code.

Нужны независимо проверенные clone исходников и публичный update-trust файл.
Входы — обычные owner-only файлы 0600, outputs — новые каталоги внутри уже
существующего приватного каталога 0700. Symlink, hardlink и широкие права
отклоняются. Публикация локального результата атомарна и не заменяет существующий
output. Полный inventory candidate и скопированного output должен точно совпадать
с ожидаемым, включая приватные режимы файлов/каталогов; лишние файлы, каталоги
и links отклоняются. До публикации скопированные подпись, trust и application
заново связываются с проверенными независимыми входами. Канонизируются только
собственные временные пути инструмента; пользовательские aliases запрещены.
Ошибки аргументов возвращают фиксированный код без вывода исходных значений
и путей. Destination и временные каталоги внутри `/opt`, включая aliases,
отклоняются до создания файлов; выбранный безопасный temporary parent действует
также для вложенных client verifiers. Ошибка возвращает ненулевой код; отсутствие output означает отсутствие
завершённого результата. После прерывания сначала проверить состояние и для
повтора выбрать новый путь.

Каждая команда требует независимые ожидаемые значения:

```sh
python3 tools/release/envelope.py prepare \
  --source SOURCE --source-commit COMMIT --trust PUBLIC_TRUST \
  --version VERSION --sequence SEQUENCE --expires UNIX_EXPIRY \
  --package-url EXACT_GITHUB_RELEASE_URL --output NEW_REQUEST
```

HEAD должен точно совпадать с COMMIT; tracked drift проверяется до и после
чтения. Неизвестные untracked файлы исключены. Используются raw committed Git
blobs с отключёнными replacement objects, в том числе при чистом CRLF checkout.
Порядок, режимы и metadata архива задаёт существующий package builder. Реальный
клиент проверяет подпись, unpack, frozen control bytes, worker entrypoint,
Xray manifest и panel dependency closure.

Проверить `release.json`, `routerkit.tar`, `request.json` и `application/`.
`signing-input.bin` — точно bytes release.json согласно действующему runtime
клиенту. Внешний Ed25519 signer возвращает detached подпись ровно 64 bytes.
У seed другой purpose и signing input; смешивать их нельзя. Request связан с
независимым update trust, но сам authority не предоставляет.

`assemble` принимает те же независимые значения и `--candidate NEW_REQUEST
--signature EXTERNAL_SIGNATURE --output NEW_BUNDLE`. `verify` принимает те же
значения и `--candidate NEW_BUNDLE`. Они заново восстанавливают точные bytes
metadata/archive/application из Git и используют настоящие client validators
подписи и архива. Expiry и независимый minimum sequence действуют при каждом
запуске. Candidate code не импортируется и не исполняется.

В assembled root находятся `trust.json`, `release.json`, `release.sig` и
`routerkit.tar` для capsule существующего seed builder. `application/` содержит
точные committed runtime, Entware lock, bootstrap и digest dependency lock для
[существующего seed provisioning](install-bundle-provisioning.md). Там нужны
независимые seed authority pins, включая runtime fingerprint и source commit.
Именно тот workflow восстанавливает и проверяет полный seed/installer/IPK
closure; новый инструмент его не дублирует и зависимости не скачивает.
Application manifest содержит пустую hardware acceptance и не содержит production
provisioning authority. Offline PASS с пустой acceptance не разрешает native
operations или production desktop build. Кандидаты остаются приватными до
отдельно разрешённого release review и publication.
