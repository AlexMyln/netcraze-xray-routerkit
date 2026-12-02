# Offline provisioning установочного комплекта (6.1)

[English](install-bundle-provisioning.md) · [Native/seed contract](architecture/native-seed.ru.md)

Это tooling сопровождающего проекта, не дополнительный шаг конечного
пользователя. Он готовит и проверяет app data для Windows/Linux packaging.
Tool не создаёт authority, не принимает приватный ключ, не связывается с signer
или роутером, не публикует channel/release и не создаёт hardware acceptance.
Публичные CI artifacts остаются диагностическими preview без authority/seed.

Нужны Python 3.12 и hash-pinned зависимости `desktop/requirements.lock`.
Provisioning выполняется offline на Windows/Linux; реальный Entware candidate
по-прежнему строит отдельный Linux seed-builder.

## Независимые доверенные входы

- Data root соответствующего приложения (`_internal` portable-сборки): manifest,
  полный `public-runtime` и `seed-bootstrap`. Bootstrap hashes связаны с тем же
  source commit. Подлинность самого приложения/source подтверждается отдельно.
- Candidate `seed.tar.gz` с уже отдельно подписанной стандартной runtime capsule.
  Общие owners проверяют signature, fingerprint, expiry/sequence, exact source,
  Xray/control и file tree.
- Оригинальный Entware installer с точным hash/size из lock. Сетевого fallback
  нет. Каждый seed entry воспроизводится из pinned installer/IPKs, проверенных
  bootstrap/source и capsule. Gzip header может различаться между ОС; extracted
  entries совпадают точно, исходные archive bytes покрываются подписью.
- Независимый public-pin JSON `routerkit.seed-authority.v1`: `source_commit`
  (40 hex), `lock_sha256`/`runtime_fingerprint` (64 hex), `keys` — bounded key ids
  и 32-byte Ed25519 public keys в hex. Поля приватного ключа нет. Копия pin-файла
  из выбранного комплекта не доказывает доверие к нему.
- Exact `routerkit.native-contract.v1` с явными firmware/role ids и reviewed
  acceptance array. Пустой `[]` разрешает prepare/verify, но не установку.
  Непустые строки должны уже описывать принятую аппаратную проверку точной
  операции. Tool не измеряет hardware и не повышает synthetic evidence; вход
  проверяет независимый reviewer/signer перед подписью.

Hashes доказывают согласованность входов, не их происхождение. Эта работа не
provision-ит production signing/channel и не решает доверие management transport.

## Prepare → внешняя подпись → assemble → verify

Работайте из репозитория, private workspace размещайте вне него. Output parent
должен уже быть private (POSIX owner-only; Windows owner/SYSTEM DACL), каждый
output — новый каталог. Имена ниже обозначают локальные public inputs и private
work products, не credentials. Те же команды Python принимают Windows paths.

```sh
python desktop/packaging/provision.py prepare \
  --application-root app-data --authority independent-public-pins.json \
  --seed candidate/seed.tar.gz --installer cache/original-installer.tar.gz \
  --native-contract reviewed-native-contract.json --acceptance reviewed-acceptance.json \
  --key-id reviewed-key-id --output private-work/signing-request
```

До записи проверяется полный комплект. Результат: `seed.json`, `seed.tar.gz`,
`installer.tar.gz`, `request.json` и **`signing-input.bin`**. Последний содержит
точные bytes существующего seed-purpose domain и canonical metadata. Request
связывает source, hashes payload и независимого authority. Любое изменение требует
нового request/signature.
Независимый authority остаётся pinned при всех последующих reads. Builder
повторно проверяет скопированный authority и exact verified metadata/archive до
своего manifest: повторное чтение candidate не выбирает нового signer.

Внешний signer после review подписывает точные bytes `signing-input.bin` обычным
Ed25519 и возвращает только raw detached signature длиной 64 bytes. Digest,
bare metadata, Base64/text или другой purpose не принимаются. Хранение ключа и
вызов signer находятся вне tooling; не передавайте приватные ключи, VPN sources
или router credentials в argv/logs. Production-ключи здесь не создаются.

```sh
python desktop/packaging/provision.py assemble \
  --application-root app-data --authority independent-public-pins.json \
  --request private-work/signing-request --signature external-signature.sig \
  --output private-work/verified-app-data

python desktop/packaging/provision.py verify \
  --application-root app-data --authority independent-public-pins.json \
  --bundle private-work/verified-app-data --installer cache/original-installer.tar.gz
```

Assemble повторно проверяет подпись/pins/полное содержимое и атомарно публикует
private data root. Копируются только проверенные фиксированные файлы. Лишние
файлы, links/reparse points и изменённый manifest отклоняются. Обработанная ошибка
не оставляет опубликованного partial output; существующий output не перезаписывается.
Проверяйте его через `verify` либо выбирайте новый каталог. Файлы fsync-ятся,
POSIX directories синхронизируются; автоматическое восстановление после отказа
файловой системы/питания не обещается. CLI выводит fixed results/counts/public
source commit, без raw inputs, private paths и traceback.

Publish использует native exclusive same-volume rename/move, даже если пустой
output появляется одновременно. Без поддержки platform/filesystem возвращается
`PROVISION_ATOMIC_PUBLISH_UNAVAILABLE`; fallback с заменой каталога отсутствует.
Windows junction/reparse input root отклоняется так же, как child links.

В root находятся app manifest, public runtime, bootstrap source,
`provisioning/seed-authority.json` и три фиксированных bundle-файла. Приватного
signing key нет. `install_eligible: false` остаётся, пока **каждая** необходимая
операция не имеет exact hardware acceptance. Подпись сама по себе запись не разрешает.

## Граница packaging

Build-only входы для отдельно provisioned release:

```sh
python desktop/packaging/build.py --output app-dist \
  --provisioned-data private-work/verified-app-data \
  --authority independent-public-pins.json --installer cache/original-installer.tar.gz
```

Три входа обязательны вместе. Builder сравнивает их со своим exact source/app data
и отклоняет пустое/неполное acceptance **до копирования authority и запуска
PyInstaller**. Skip gate и synthetic build switch отсутствуют. Ветка сборки с
аппаратным acceptance без настоящей приёмки не испытывается и не выпускается.
Production authorities по-прежнему отсутствуют.

Default build включает только public bootstrap source/hashes, без keys/seed;
audit отвергает authority directory в unprovisioned preview. GUI берёт доверие
только из application root, не из выбранной пользователем папки. OS signing,
публикация release и hardware canary — отдельные этапы. OS root CA не меняется.

## Synthetic-проверка

```sh
python -m unittest tests.installer.test_bundle_tooling -v
```

`PYTHONPATH` — `desktop:scripts` на Linux, `desktop;scripts` на Windows.
Реальные CLI subprocess проходят prepare/assemble/verify. Только tests создают
ephemeral keys в private temp; приватные signing keys остаются в памяти, authority
не попадает в публикуемый executable. Hardware array остаётся пустым. Test-only
eligibility boundary позволяет этому же tool-produced комплекту пройти
native/seed/Qt end-to-end; публичный verifier установку запрещает. CI обеих ОС
проверяет corruption, purpose/key/source/lock, bootstrap/loader, extra files,
private output/cleanup и отказ packaging. Это source proof, не USB/NDM/Entware
boot/Xray traffic на оборудовании.
