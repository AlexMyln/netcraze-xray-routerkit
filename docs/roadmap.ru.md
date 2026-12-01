# Следующие этапы

[English](roadmap.md) · [Текущая архитектура](architecture/overview.ru.md)

Это план, а не перечень доступных команд. Обновление документации не реализует перечисленные возможности и не разрешает доступ к роутеру.

1. **Закрыть текущую корректность.** Исправления subscription worker, общего high-FD verifier, честного healthcheck и staged config install слиты. Offline/CI evidence отделено от аппаратной приёмки.
2. **Синхронизировать документацию.** Поддерживать RU/EN инструкции, текущую архитектуру, границы обслуживания/восстановления и агентский контракт в соответствии с кодом.
3. **Pinned Xray и JSON-only ввод реализованы в source.** Pin v26.11.9 проверен 2026-12-01. Обе формы vnext/flat, сохранение поддерживаемого JSON transport, точные identity и [миграция установленного JSON](json-profiles.ru.md) имеют offline/synthetic coverage. Новая router acceptance/release остаётся отдельной.
4. **Package updater реализован в исходниках.** Ed25519 metadata, полный candidate, общий writer lock, frozen recovery ABI и one-tuple rollback реализованы; см. [контракт транзакции](architecture/update-transaction.ru.md). Production authority/channel publication и аппаратная power-loss/reboot приёмка остаются отдельными gates.
5. **Добавить лёгкую панель Entware.** Использовать общий детерминированный backend с CLI. Повседневный сценарий — «Доступно обновление → Обновить → Готово», без SSH, Git и ручного копирования. Интеграция в заводскую firmware UI не предполагается доказанной. Нужны авторизация, защита запросов и secret-safe status.
6. **Построить матрицу NetcrazeOS.** Подтвердить предварительную историческую нижнюю границу 5.1.5; на этом этапе собрать следующие releases и активные tracks на поддерживаемом оборудовании. Проверить install/update/subscription/native Proxy-Policy/reboot/rollback. Публиковать только проверенные комбинации model/build/operation.
7. **Выпустить и сопровождать.** Опубликовать проверенный пакет, acceptance evidence и обновлённые инструкции; добавить периодическую проверку Xray/NetcrazeOS с рассмотрением изменений совместимости. Этот документ не создаёт регулярную задачу.

Backend не публикует trusted production package и не предоставляет панель Entware или blanket NetcrazeOS support. См. [обслуживание](update.ru.md).
