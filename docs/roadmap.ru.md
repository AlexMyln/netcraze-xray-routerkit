# Следующие этапы

[English](roadmap.md) · [Текущая архитектура](architecture/overview.ru.md)

Это план, а не перечень доступных команд. Обновление документации не реализует перечисленные возможности и не разрешает доступ к роутеру.

1. **Закрыть текущую корректность.** Исправления subscription worker, общего high-FD verifier, честного healthcheck и staged config install слиты. Offline/CI evidence отделено от аппаратной приёмки.
2. **Синхронизировать документацию.** Поддерживать RU/EN инструкции, текущую архитектуру, границы обслуживания/восстановления и агентский контракт в соответствии с кодом.
3. **Pinned Xray и JSON-only ввод реализованы в source.** Pin v26.11.9 проверен 2026-12-01. Обе формы vnext/flat, сохранение поддерживаемого JSON transport, точные identity и [миграция установленного JSON](json-profiles.ru.md) имеют offline/synthetic coverage. Новая router acceptance/release остаётся отдельной.
4. **Package updater реализован в исходниках.** Ed25519 metadata, полный candidate, общий writer lock, frozen recovery ABI и one-tuple rollback реализованы; см. [контракт транзакции](architecture/update-transaction.ru.md). Production authority/channel publication и аппаратная power-loss/reboot приёмка остаются отдельными gates.
5. **Лёгкая панель Entware реализована в исходниках.** [VPN и Обновления](panel.ru.md) используют общий CLI backend, HTTPS/auth и detached jobs. Реализованы native selected-device planning/read-back/save, явный JSON/source selection, direct-исключения и package recovery с synthetic tests/browser QA. Доверие сертификату и недоказанный native remote HTTPS setup — явные handoffs; аппаратная приёмка отдельная.
6. **Firmware source matrix реализована; hardware gate открыт.** [Матрица 2026-12-01](hardware/firmware-compatibility.ru.md) включает 40 изделий, девять arm64/USB кандидатов, Main/Preview/Dev и доступные LTS архивы с exact identity/unknowns. Доступны strict ledger/extractor и [ограниченный canary packet](hardware/firmware-canary.ru.md). Изолированного canary нет; current install/update/subscription/native/panel/reboot/rollback support аппаратно не подтверждён. Историческое evidence 5.1.5 не является blanket support.
6.1. **Графическая первая установка Windows/Linux — source/synthetic preview.** [Qt-мастер](desktop-installer.ru.md), private receipts и общий target worker связаны через [typed native API, signed offline seed и target TLS jobs](architecture/native-seed.ru.md). Read-only reconnect, fresh-process/window resume и полный native/seed synthetic end-to-end реализованы. Production seed/runtime provisioning и точная аппаратная приёмка остаются gated; запись через публичный GUI закрыта.
   [Offline provisioning tooling](install-bundle-provisioning.ru.md) добавляет purpose-bound requests для внешней подписи, exact seed reconstruction, atomic assemble/verify и packaging boundary. Synthetic signers временные/private; production keys и acceptance не создаются.
7. **Выпустить и сопровождать.** Опубликовать проверенный пакет, acceptance evidence и обновлённые инструкции; добавить периодическую проверку Xray/NetcrazeOS с рассмотрением изменений совместимости. Этот документ не создаёт регулярную задачу.

Source панель/backend не публикуют trusted production package и не предоставляют blanket NetcrazeOS support. См. [обслуживание](update.ru.md).
