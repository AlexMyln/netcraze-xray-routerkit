# Проверка закреплённого Xray artifact

Проверено 2026-12-01 для scope Linux arm64/aarch64. Официальный latest-release API вернул `draft=false`, `prerelease=false`, publish time `2026-11-09T05:31:16Z` (release commit `676eaf6`). Это repository pin, а не target-side latest lookup.

| Поле | Проверенное значение |
| --- | --- |
| Официальный repository | `XTLS/Xray-core` |
| Stable release tag | `v26.11.9` |
| Официальный asset | `Xray-linux-arm64-v8a.zip` |
| Поддержанные `uname -m` | `aarch64`, `arm64` |
| SHA-256 | `64ed6858982a7f5eb85d88b811089063bd4f17561f4c8f44e0f1dc8e6f6430be` |

Доказательства:

- [официальный release v26.11.9](https://github.com/XTLS/Xray-core/releases/tag/v26.11.9);
- [immutable versioned asset](https://github.com/XTLS/Xray-core/releases/download/v26.11.9/Xray-linux-arm64-v8a.zip);
- [официальный checksum sidecar](https://github.com/XTLS/Xray-core/releases/download/v26.11.9/Xray-linux-arm64-v8a.zip.dgst).

В официальном `.dgst` SHA2-256 равен `64ed6858982a7f5eb85d88b811089063bd4f17561f4c8f44e0f1dc8e6f6430be`. Asset независимо скачан во временную директорию и проверен через `shasum -a 256`; вычисленное значение полностью совпало. После assertion временная директория удалена. Архив или распакованный binary в репозиторий не копировались.

Digest asset в официальном API также совпал с независимо вычисленным Linux archive hash. Только для локальной synthetic config validation отдельно проверены официальный `Xray-macos-arm64-v8a.zip` и sidecar: SHA-256 `233f0c66681cd0726f81a6b2b6ed6a5710869e312047b522e46ed53035bebd26`. Точная semantic version и 22 generated config cases (18 комбинаций vnext/flat × TCP/raw/XHTTP × none/TLS/Reality и четыре nested XHTTP download variants) прошли `run -test` на Darwin arm64. Это host syntax/semantic evidence, а не приёмка Linux router, reboot, firmware либо реального клиента. Binary/archives/helper output не публикуются.

## Runtime trust и bounds

`routerkit bootstrap --apply` использует reviewed repository manifest, а не runtime `.dgst` sidecar, как trust input. Принимается только точный `linux-arm64` `download_url`; до 128 MiB stream-загружается через proxy-free HTTPS, а вычисленный SHA-256 однозначно сравнивается с manifest до extraction. Каждый DNS answer и redirect hop проверяется отдельно; signed redirect queries не попадают в result или errors.

После checksum verification bounded Python ZIP handling читает только один root member, нормализующийся в `xray` (не более 96 MiB, 128 archive entries и ratio 200:1). Candidate запускается в sanitized environment и обязан вернуть точную semantic version `Xray 26.11.9`, возможно с распознанным официальным banner/build metadata; произвольный prefix matching запрещён. Только затем возможны verified backup и atomic replacement. Retained receipt записывает release, manifest archive hash, installed binary hash/version и optional verified rollback backup; одна version string без matching receipt/hash provenance не включает idempotent fast path.

## Обновление pin

1. Найти текущий non-draft, non-prerelease release только через официальный GitHub releases/API.
2. Выбрать только подтверждённую и протестированную architecture.
3. Скачать versioned asset и `.dgst` из `github.com/XTLS/Xray-core/releases/download/<tag>/` во временную директорию.
4. Взять SHA-256 из официального sidecar и независимо вычислить hash архива.
5. Остановиться при любом несовпадении.
6. Обновить manifest, обе документации, fixtures и tests.
7. Запустить полный offline test/safety suite и удалить временные downloads.
8. Провести изменение через reviewed pull request.

Изменение pin — supply-chain change. Обязательны reviewed PR и повторная независимая проверка. Запрещены `/latest/`, branch archives, сторонние mirrors и checksum с непроверенных страниц.
