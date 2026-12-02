"""Native Qt wizard. Public entrypoint has no preview/insecure/console switch."""
import os
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal, QUrl, QStandardPaths
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog,
    QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMainWindow, QPushButton, QProgressBar, QScrollArea, QStackedWidget, QTextEdit, QVBoxLayout, QWidget)

from . import VERSION
from .core import Installer, STAGES
from .errors import InstallError, require
from .gateway import default_gateway
from .native import Native, address as native_address
from .native_tls import Certificate, Trust, origin as tls_origin
from .native_install import NativeInstall  # Bundle the typed source adapter; eligibility still fails closed.
from .seed_channel import SeedChannel
from .native_stages import NativeStages
from .provisioning import load_bundle
from .private import Store
from .source import Source

LABELS = {"checkpoint": "Сохраняем исходные настройки", "components": "Проверяем компоненты",
    "reboot": "Ожидаем возвращения роутера", "format": "Готовим выбранный USB",
    "upload": "Проверяем и передаём комплект", "activate": "Проверяем Entware и /opt",
    "runtime": "Устанавливаем RouterKit и проверяем VPN", "native": "Применяем выбранные устройства",
    "panel": "Готовим защищённую панель", "complete": "Мастер готов"}
ERRORS = {
    "TLS_ENROLLMENT_CONFIRMATION_REQUIRED": "Сверьте SHA-256 сертификата независимым доверенным способом и подтвердите доверие только указанному адресу.",
    "TLS_CERTIFICATE_HOST_MISMATCH": "Сертификат не содержит IP-адрес роутера в SAN. Нужен корректный сертификат; проверка имени не отключается.",
    "TLS_CERTIFICATE_EXPIRED": "Срок действия сертификата ещё не начался или уже истёк. Проверьте время и получите действующий сертификат.",
    "TLS_CERTIFICATE_INVALID": "Нужен один публичный PEM/DER-сертификат, полученный доверенным способом, без приватного ключа и цепочки.",
    "TLS_CERTIFICATE_VERIFICATION_FAILED": "TLS не подтвердил сертификат или адрес. Получите сертификат доверенным способом; автоматическое принятие неизвестного сертификата запрещено.",
    "TLS_ENROLLMENT_ORIGIN_CHANGED": "Адрес отличается от сохранённого TLS-доверия. Автоматический перенос доверия запрещён.",
    "TLS_ENROLLMENT_CERTIFICATE_CHANGED": "Сертификат изменился. Нужна отдельная проверка нового доверия; сохранённый сертификат не заменён.",
    "TLS_ENROLLMENT_TARGET_CHANGED": "Authenticated identity роутера отличается от сохранённого TLS-доверия. Продолжение остановлено.",
    "CONFIRMED_USB_PLAN_CHANGED": "Разделы или UUID USB отличаются от подтверждённого плана. Дальнейшие записи остановлены.",
    "MOUNTED_STORAGE_HANDOFF": "USB используется приложением либо его состояние не подтверждено. Автоматическое отключение и форматирование запрещены.",
    "LOCAL_HTTP_CONFIRMATION_REQUIRED": "Для HTTP подтвердите, что используете доверенную домашнюю сеть.",
    "ROUTER_ADDRESS_INVALID": "Введите локальный IPv4-адрес роутера с https:// или http://.",
    "AUTH_REJECTED": "Роутер не принял имя пользователя или пароль.",
    "AUTH_SCHEMA_UNPROVEN": "Роутер использует неподтверждённую схему входа. Изменения не выполнялись.",
    "NATIVE_CONNECTION_FAILED": "Нет защищённого соединения. Проверьте адрес, сеть и доверие сертификату.",
    "SOURCE_INVALID": "Не удалось проверить источник. Нужен независимый VLESS JSON или HTTPS-подписка с JSON.",
    "SOURCE_SELECTION_REQUIRED": "Выберите от одного до трёх разных узлов.",
    "SOURCE_REENTRY_REQUIRED": "Введите источник повторно. Секреты на компьютере не сохраняются.",
    "STORAGE_CONFIRMATION_REQUIRED": "Подтвердите выбранный USB, удаление данных и возможную перезагрузку.",
    "EXISTING_INSTALLATION_HANDOFF": "Обнаружена существующая установка. Форматирование запрещено; используйте её панель или восстановление.",
    "TARGET_OR_USB_CHANGED": "Роутер или USB изменился. Установка остановлена до проверки устройства.",
    "OPERATION_OUTCOME_UNKNOWN": "Результат операции неизвестен. Сохранён чекпоинт; повторная запись запрещена до проверки.",
    "OPERATION_STILL_RUNNING": "Операция продолжает работать на роутере. Нажмите «Продолжить» для проверки результата.",
    "CANCELLED_AT_SAFE_BOUNDARY": "Остановлено после завершения текущей операции. Можно безопасно продолжить.",
    "SESSION_EXPIRED": "Сессия роутера истекла. Войдите снова, затем продолжите проверку состояния.",
    "NATIVE_UNAVAILABLE": "Роутер ещё возвращается в сеть. Состояние сохранено; продолжите проверку после восстановления связи.",
    "NATIVE_REAUTHENTICATION_REQUIRED": "Войдите в роутер повторно. Пароль предыдущего сеанса не сохранялся.",
    "ORDINARY_NETWORK_UNHEALTHY": "Обычная сеть ещё не восстановлена. Дальнейшие записи остановлены; сохранённое состояние можно проверить повторно.",
    "EXACT_FIRMWARE_ACCEPTANCE_REQUIRED": "Для этой точной модели и сборки нет принятого native-контракта. Изменения не разрешены.",
    "SEED_ADDRESS_REENROLLMENT_REQUIRED": "После передачи комплекта изменился адрес роутера. Нужно проверить привязку seed; автоматическая повторная установка запрещена.",
    "SEED_HANDOFF_REVIEW_REQUIRED": "Панель подготовлена, но завершение временного установщика ещё не подтверждено. Состояние сохранено для повторной проверки.",
    "CONFIRMED_INSTALL_BUNDLE_CHANGED": "Комплект отличается от подтверждённого сеанса. Выберите исходный проверенный комплект для продолжения.",
    "PANEL_PASSWORD_REQUIRED": "Задайте отдельный пароль панели: от 12 до 256 символов.",
}


class Task(QThread):
    done = Signal(object)
    failed = Signal(str)
    stage = Signal(str)

    def __init__(self, function, parent=None):
        super().__init__(parent)
        self.function = function

    def run(self):
        try:
            self.done.emit(self.function(self.stage.emit))
        except InstallError as error:
            self.failed.emit(error.code)
        except Exception:
            # Raw exceptions may carry credentials, paths or router output.
            self.failed.emit("INSTALLER_FAILED")
        finally:
            self.function = None


class Wizard(QMainWindow):
    def __init__(self, *, store=None, transport_factory=Native, opener=QDesktopServices.openUrl,
                 provisioning_loader=load_bundle, stage_factory=NativeStages):
        super().__init__()
        self.setWindowTitle("RouterKit Installer")
        self.setMinimumSize(760, 620)
        self.resize(940, 740)
        self.factory, self.opener = transport_factory, opener
        self.provisioning_loader, self.stage_factory = provisioning_loader, stage_factory
        self.bundle_directory = None
        if store is None:
            base = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
            store = Store(base / "first-install")
        self.store, self.source = store, Source()
        self.tls_trust = Trust(store.directory / 'native-tls')
        self.storage_plan_value = None
        self.storage_ready = False
        self.transport = self.engine = self.task = None
        self.discovered = self.candidate = self.report = None
        outer = QWidget()
        layout = QVBoxLayout(outer)
        layout.setContentsMargins(34, 24, 34, 24)
        layout.setSpacing(18)
        header = QHBoxLayout()
        brand = QLabel("RouterKit")
        brand.setObjectName("brand")
        header.addWidget(brand)
        header.addStretch()
        self.theme = QPushButton("Тёмная тема")
        self.theme.setObjectName("theme")
        self.theme.clicked.connect(self.toggle_theme)
        header.addWidget(self.theme)
        layout.addLayout(header)
        self.notice = QLabel("Первая установка · Preview " + VERSION + "\nЗапись на реальный роутер пока закрыта: требуется проверенный native-контракт и выпуск комплекта.")
        self.notice.setObjectName("notice")
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)
        self.steps = QLabel("01  Роутер     02  USB     03  VPN     04  Установка")
        self.steps.setObjectName("steps")
        layout.addWidget(self.steps)
        self.pages = QStackedWidget()
        layout.addWidget(self.pages, 1)
        self.error = QLabel("")
        self.error.setTextFormat(Qt.PlainText)
        self.error.setWordWrap(True)
        self.error.setObjectName("error")
        layout.addWidget(self.error)
        footer = QLabel("Без облачной отправки данных · Пароль роутера хранится только в памяти")
        footer.setObjectName("footer")
        layout.addWidget(footer)
        self.setCentralWidget(outer)
        self.login_page()
        self.storage_page()
        self.source_page()
        self.progress_page()
        self.finish_page()
        self.dark = False
        self.palette()

    def page(self, title, subtitle):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(14)
        heading = QLabel(title)
        heading.setObjectName("heading")
        layout.addWidget(heading)
        note = QLabel(subtitle)
        note.setWordWrap(True)
        note.setObjectName("subtitle")
        layout.addWidget(note)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(page)
        self.pages.addWidget(scroll)
        return layout

    def button(self, text, name, action, layout):
        button = QPushButton(text)
        button.setObjectName(name)
        button.setMinimumHeight(42)
        button.clicked.connect(action)
        layout.addWidget(button)
        return button

    def login_page(self):
        layout = self.page("Подключимся к вашему роутеру", "Подключите новую флешку к роутеру. Компьютер должен находиться в его домашней сети.")
        form = QFormLayout()
        form.setSpacing(14)
        self.address = QLineEdit(default_gateway())
        self.address.setObjectName("address")
        self.address.setPlaceholderText("https://192.168.1.1")
        self.login = QLineEdit("admin")
        self.login.setObjectName("login")
        self.password = QLineEdit()
        self.password.setObjectName("router-password")
        self.password.setEchoMode(QLineEdit.Password)
        form.addRow("Адрес роутера", self.address)
        form.addRow("Имя пользователя", self.login)
        form.addRow("Пароль роутера", self.password)
        layout.addLayout(form)
        self.http = QCheckBox("Разрешаю вход по HTTP в доверенной локальной сети (соединение не зашифровано)")
        self.http.setObjectName("local-http")
        layout.addWidget(self.http)
        self.certificate = None
        self.button("Выбрать сертификат для HTTPS…", "certificate", self.choose_certificate, layout)
        self.certificate_note = QLabel("Для первого HTTPS-входа выберите сертификат, полученный независимым доверенным способом. При повторном входе используется сохранённое доверие адреса. Предупреждения браузера не обходите.")
        self.certificate_note.setTextFormat(Qt.PlainText)
        self.certificate_note.setWordWrap(True)
        layout.addWidget(self.certificate_note)
        self.certificate_confirm = QCheckBox("Я независимо сверил(а) SHA-256. Доверять только этому адресу в RouterKit.")
        self.certificate_confirm.setObjectName('tls-confirmation')
        self.certificate_confirm.setVisible(False)
        layout.addWidget(self.certificate_confirm)
        self.button("Выбрать установочный комплект…", "install-bundle", self.choose_bundle, layout)
        layout.addStretch()
        self.connect_button = self.button("Подключиться", "connect", self.connect_router, layout)

    def choose_certificate(self):
        path, _ = QFileDialog.getOpenFileName(self, "Сертификат, полученный доверенным способом", "", "Certificate (*.crt *.cer *.pem *.der)")
        if path:
            try:
                self.review_certificate(Certificate.read(self.address.text(), path))
            except InstallError as error:
                self.failed(error.code)

    def review_certificate(self, certificate):
        self.certificate = certificate
        self.certificate_confirm.setChecked(False)
        self.certificate_confirm.setVisible(True)
        self.certificate_note.setText("Доверие только для " + certificate.origin + "\nSHA-256: " + certificate.sha256
            + "\nДействует до: " + certificate.expires + "\nСистемное и браузерное доверие не изменяются.")

    def choose_bundle(self):
        directory = QFileDialog.getExistingDirectory(self, "Проверенный установочный комплект RouterKit")
        if directory:
            self.bundle_directory = Path(directory)
            self.error.setText("Комплект выбран. Подпись, версии, полный состав и доверие приложения будут проверены до подтверждения USB. Ключи из выбранной папки не принимаются.")

    def storage_page(self):
        layout = self.page("Выберите флешку для RouterKit", "Будут удалены все данные только на выбранном внешнем USB. Форматирование необратимо.")
        self.target_label = QLabel()
        self.target_label.setTextFormat(Qt.PlainText)
        self.target_label.setWordWrap(True)
        layout.addWidget(self.target_label)
        self.disks = QComboBox()
        self.disks.setObjectName("disks")
        self.disks.addItem("Выберите накопитель", None)
        layout.addWidget(self.disks)
        self.disks.currentIndexChanged.connect(self.update_storage_plan)
        self.storage_plan_label = QTextEdit()
        self.storage_plan_label.setPlainText('Выберите USB, чтобы проверить и показать точный план.')
        self.storage_plan_label.setReadOnly(True)
        self.storage_plan_label.setAcceptRichText(False)
        self.storage_plan_label.setFixedHeight(145)
        self.storage_plan_label.setObjectName('storage-plan')
        layout.addWidget(self.storage_plan_label)
        self.erase = QCheckBox("Я проверил(а) модель, размер и USB-порт. Разрешаю стереть выбранную флешку.")
        self.erase.setObjectName("erase")
        layout.addWidget(self.erase)
        self.reboot = QCheckBox("Разрешаю необходимые компоненты и управляемую перезагрузку. Интернет временно прервётся.")
        self.reboot.setObjectName("reboot")
        layout.addWidget(self.reboot)
        layout.addStretch()
        self.confirm_storage_button = self.button("Подтвердить USB и перейти к VPN", "confirm-storage", self.confirm_storage, layout)

    def update_storage_plan(self):
        self.storage_plan_value, self.storage_ready = None, False
        self.erase.setChecked(False)
        disk_id = self.disks.currentData()
        if not disk_id or self.discovered is None:
            return
        def ready(plan):
            self.storage_plan_value, self.storage_ready = plan, True
            disk = next(d for d in self.discovered['disks'] if d['id'] == disk_id)
            text = ("Роутер: %s · сборка %s\nUSB: %s · %s байт · порт %s\n" %
                    (self.discovered['target']['display'], self.discovered['target']['build'], disk['serial'], disk['bytes'], disk['port']))
            if plan is not None:
                text += '\n'.join(p['id'] + ' · ' + p['fstype'] + ' · UUID ' + p['uuid'] + ' · ' + p['state'] for p in plan['partitions'])
                if any(p['state'] == 'MOUNTED' for p in plan['partitions']):
                    text += '\nОтключить перечисленные разделы и проверить, что они отключены. '
            self.storage_plan_label.setPlainText(text + '\nУдалить всю таблицу разделов и все данные. Создать SWAP + EXT4 для RouterKit. Резервная копия настроек не восстанавливает данные USB.')
        self.run_task(lambda _: self.engine.storage_plan(self.discovered, disk_id), ready)

    def source_page(self):
        layout = self.page("Добавьте ваш VPN", "Источник проверяет общий importer RouterKit. Выберите 1–3 узла; каждый станет отдельным профилем.")
        layout.setSpacing(10)
        source_row = QHBoxLayout()
        self.kind = QComboBox()
        self.kind.addItems(["JSON", "HTTPS-подписка"])
        self.kind.setObjectName("source-kind")
        source_row.addWidget(self.kind)
        self.source_input = QLineEdit()
        self.source_input.setObjectName("source")
        self.source_input.setEchoMode(QLineEdit.Password)
        self.source_input.setMaxLength(1024 * 1024)
        self.source_input.setPlaceholderText("Вставьте JSON или защищённый HTTPS-источник")
        source_row.addWidget(self.source_input, 1)
        self.button("Проверить", "inspect-source", self.inspect_source, source_row)
        layout.addLayout(source_row)
        choices_row = QHBoxLayout()
        nodes_column, devices_column = QVBoxLayout(), QVBoxLayout()
        nodes_column.addWidget(QLabel("Узлы для профилей:"))
        self.nodes = QListWidget()
        self.nodes.setObjectName("nodes")
        self.nodes.setMaximumHeight(110)
        nodes_column.addWidget(self.nodes)
        self.recurring = QCheckBox("Включить обновление HTTPS-подписки каждые два часа")
        self.recurring.setObjectName("recurring")
        self.devices = QListWidget()
        self.devices.setObjectName("devices")
        self.devices.setMaximumHeight(80)
        devices_note = QLabel("Устройства через первый профиль\n(выбор необязателен):")
        devices_column.addWidget(devices_note)
        devices_column.addWidget(self.devices)
        choices_row.addLayout(nodes_column, 1)
        choices_row.addLayout(devices_column, 1)
        layout.addLayout(choices_row)
        layout.addWidget(self.recurring)
        self.panel_password = QLineEdit()
        self.panel_password.setObjectName("panel-password")
        self.panel_password.setEchoMode(QLineEdit.Password)
        self.panel_password.setMaxLength(256)
        self.panel_password.setPlaceholderText("Новый отдельный пароль панели · минимум 12 символов")
        layout.addWidget(self.panel_password)
        self.apply_button = self.button("Установить RouterKit", "install", self.install, layout)

    def progress_page(self):
        layout = self.page("Готовим RouterKit", "При потере связи установка не повторяет неизвестные записи. Чекпоинт и результат остаются для продолжения.")
        self.stage_label = QLabel()
        self.stage_label.setObjectName("stage")
        layout.addWidget(self.stage_label)
        self.progress = QProgressBar()
        self.progress.setRange(0, len(STAGES))
        layout.addWidget(self.progress)
        self.stage_list = QLabel()
        self.stage_list.setWordWrap(True)
        layout.addWidget(self.stage_list)
        layout.addStretch()
        self.cancel_button = self.button("Остановить после текущей операции", "cancel-install", self.cancel_install, layout)
        self.resume_button = self.button("Продолжить / проверить результат", "resume", self.install, layout)

    def finish_page(self):
        layout = self.page("RouterKit готов к следующему шагу", "Результат ниже относится только к реально выполненным стадиям.")
        self.final_text = QLabel()
        self.final_text.setObjectName("final")
        self.final_text.setWordWrap(True)
        self.final_text.setTextFormat(Qt.PlainText)
        layout.addWidget(self.final_text)
        self.trust = QLabel("HTTPS-сертификат панели нужно сверить с этим отпечатком через доверенное подключение. Системное хранилище сертификатов не меняется; предупреждения браузера не обходите.")
        self.trust.setWordWrap(True)
        layout.addWidget(self.trust)
        layout.addStretch()
        self.open_button = self.button("Открыть панель RouterKit", "open-panel", self.open_panel, layout)

    def run_task(self, function, success):
        if self.task and self.task.isRunning():
            return
        self.error.clear()
        self.connect_button.setEnabled(False)
        self.apply_button.setEnabled(False)
        self.resume_button.setEnabled(False)
        self.disks.setEnabled(False)
        self.confirm_storage_button.setEnabled(False)
        task = Task(function, self)
        task.done.connect(success)
        task.failed.connect(self.failed)
        task.stage.connect(self.show_stage)
        task.finished.connect(self.task_finished)
        self.task = task
        task.start()

    def task_finished(self):
        self.connect_button.setEnabled(True)
        self.apply_button.setEnabled(True)
        self.resume_button.setEnabled(True)
        self.disks.setEnabled(True)
        self.confirm_storage_button.setEnabled(True)

    def failed(self, code):
        self.error.setText(ERRORS.get(code, "Операция остановлена: " + code + ". Сохраните состояние и проверьте указанный этап."))
        self.password.clear()

    def connect_router(self):
        origin, login, password = self.address.text(), self.login.text(), self.password.text()
        self.password.clear()
        allow_http, certificate = self.http.isChecked(), self.certificate
        tls_confirmed = self.certificate_confirm.isChecked()
        def work(progress):
            scheme, host, port = native_address(origin)
            canonical_origin = scheme + '://' + host + (':' + str(port) if port != (443 if scheme == 'https' else 80) else '')
            if certificate is not None:
                require(certificate.origin == tls_origin(canonical_origin), 'TLS_ENROLLMENT_ORIGIN_CHANGED')
                self.tls_trust.enroll(certificate, confirmed=tls_confirmed)
            elif scheme == 'https':
                certificate_for_origin = self.tls_trust.load(canonical_origin)
            else:
                certificate_for_origin = None
            selected_certificate = certificate if certificate is not None else certificate_for_origin
            if self.transport:
                self.transport.close()
            self.engine = None
            self.transport = self.factory(canonical_origin, allow_local_http=allow_http, certificate=selected_certificate)
            self.transport.login(login, password)
            if isinstance(self.transport, Native):
                if selected_certificate is not None:
                    try:
                        self.tls_trust.bind(self.transport)
                    except BaseException:
                        self.transport.close()
                        raise
                try:
                    seed = self.provisioning_loader(self.bundle_directory)
                except InstallError as error:
                    if error.code != 'RELEASE_PROVISIONING_REQUIRED':
                        raise
                    result = self.transport.discover()
                    result['provisioning'] = error.code
                    return result
                self.transport = self.stage_factory(self.transport, self.store, seed, login, password)
            # Constructor injection is used by source tests, never selected by
            # argv/environment/remote capability data in the public executable.
            self.engine = Installer(self.transport, self.store)
            if hasattr(self.transport, 'configure_wait'):
                self.transport.configure_wait(self.engine.cancel, progress)
            if self.store.read():
                receipt = self.engine.receipt()
                if len(receipt['completed']) == len(STAGES):
                    return {'complete': self.engine.finalize(receipt)}
                self.engine.guard(receipt)
                result = {"resume": receipt}
            else:
                result = {"discovered": self.engine.discover()}
            result['devices'] = self.transport.devices()
            return result
        self.run_task(work, self.connected)

    def connected(self, result):
        if result.get("result") == "NATIVE_WRITE_CONTRACT_REQUIRED":
            version = " · ".join(result["version"].values())
            self.error.setText("Вход выполнен. " + version + "\nЗапись закрыта: приложению нужен provisioned trust, подписанный seed/runtime комплект и точный принятый native-контракт. Источник ключей из выбранной папки не используется.")
            return
        if self.transport.evidence == 'synthetic':
            self.notice.setText("Синтетический стенд · оборудование не подключено\nПроверяется работа мастера, native/seed и общих owners; аппаратная приёмка отсутствует.")
        else:
            self.notice.setText("Подписанный комплект проверен. Каждая запись требует принятого exact native contract и свежего readback.")
        if 'complete' in result:
            return self.finished(result['complete'])
        if "resume" in result:
            if len(result["resume"]["completed"]) == len(STAGES):
                return self.finished(self.engine.safe_report())
            r = result["resume"]
            self.error.setText("Найден незавершённый сеанс. Принятый выбор устройств сохраняется. Введите исходный источник повторно, если установка VPN ещё не завершена.")
            self.pages.setCurrentIndex(2)
        else:
            self.discovered = result["discovered"]
            target = self.discovered["target"]
            self.target_label.setText(target["model"] + " · " + target["display"] + "\nСборка: " + target["build"] + " · " + target["channel"])
            self.disks.clear()
            self.disks.addItem("Выберите накопитель", None)
            for disk in self.discovered["disks"]:
                if not disk["internal"] and not disk["system"]:
                    text = "%s · %.1f ГБ · порт %s · %s" % (disk["serial"], disk["bytes"] / 1e9, disk["port"], disk["filesystem"])
                    self.disks.addItem(text, disk["id"])
            self.pages.setCurrentIndex(1)
        self.devices.clear()
        for device in result['devices']:
            item = QListWidgetItem(device["label"])
            item.setData(Qt.UserRole, device["id"])
            item.setCheckState(Qt.Unchecked)
            self.devices.addItem(item)
        if "resume" in result and result["resume"]["scope"]:
            scope = result["resume"]["scope"]
            selected = {d["device"] for d in scope["devices"]}
            for i in range(self.devices.count()):
                self.devices.item(i).setCheckState(Qt.Checked if self.devices.item(i).data(Qt.UserRole) in selected else Qt.Unchecked)
            self.devices.setEnabled(False)
            self.recurring.setChecked(scope["recurring"])
            self.recurring.setEnabled(False)

    def confirm_storage(self):
        disk_id = self.disks.currentData()
        erase, reboot = self.erase.isChecked(), self.reboot.isChecked()
        def work(progress):
            require(self.storage_ready, 'STORAGE_CONFIRMATION_REQUIRED')
            return self.engine.confirm(self.discovered, disk_id, erase=erase, components_reboot=reboot,
                                       storage_plan=self.storage_plan_value)
        self.run_task(work, lambda _: self.pages.setCurrentIndex(2))

    def inspect_source(self):
        kind = "json" if self.kind.currentIndex() == 0 else "https"
        value = self.source_input.text()
        self.source_input.clear()
        self.run_task(lambda _: self.source.inspect(kind, value), self.source_ready)

    def source_ready(self, result):
        self.candidate = result["candidate_id"]
        self.nodes.clear()
        for node in result["nodes"]:
            item = QListWidgetItem("Узел %d · %s / %s" % (node["index"], node["network"], node["security"]))
            item.setData(Qt.UserRole, node["index"])
            item.setCheckState(Qt.Unchecked)
            self.nodes.addItem(item)

    def install(self):
        try:
            receipt = self.engine.receipt()
            selection = None
            if "runtime" not in receipt["completed"] and (self.candidate is not None or not (receipt["pending"] and receipt["pending"]["stage"] == "runtime")):
                choices = [self.nodes.item(i).data(Qt.UserRole) for i in range(self.nodes.count()) if self.nodes.item(i).checkState() == Qt.Checked]
                selection = self.source.selected(self.candidate, choices, recurring=self.recurring.isChecked())
            devices = [{"device": self.devices.item(i).data(Qt.UserRole), "slot": 1, "confirm": True, "normal_path": "current"}
                       for i in range(self.devices.count()) if self.devices.item(i).checkState() == Qt.Checked]
            password = self.panel_password.text()
            require("panel" in receipt["completed"] or receipt["pending"] and receipt["pending"]["stage"] == "panel" or 12 <= len(password) <= 256, "PANEL_PASSWORD_REQUIRED")
            self.panel_password.clear()
            self.engine.cancel.clear()
            self.pages.setCurrentIndex(3)
            self.run_task(lambda progress: self.engine.apply(selection, devices=devices, panel_password=password, progress=progress), self.finished)
        except InstallError as error:
            self.failed(error.code)

    def cancel_install(self):
        if self.engine:
            self.engine.cancel.set()
            self.error.setText("Запрошена остановка. Текущая операция должна завершиться; окно можно закрыть после ответа.")

    def show_stage(self, stage):
        self.stage_label.setText(LABELS.get(stage, stage))
        index = len(STAGES) if stage == "complete" else STAGES.index(stage)
        self.progress.setValue(index)
        self.stage_list.setText("\n".join(LABELS[s] for s in STAGES[:index]))

    def finished(self, report):
        self.report = report
        self.source.clear()
        r = self.engine.receipt()
        handoff = r["handoff"] or {}
        title = "Синтетическая установка завершена. Аппаратная приёмка остаётся открытой." if self.transport.evidence == 'synthetic' else "Подтверждённые стадии установки завершены."
        self.final_text.setText(title + "\n\nВыполнено: %d из %d стадий. Default не изменён.\n\nОтпечаток сертификата панели:\n%s" % (len(report["completed"]), len(STAGES), handoff.get("certificate_sha256", "не получен")))
        self.open_button.setEnabled(bool(handoff.get("origin")))
        self.pages.setCurrentIndex(4)

    def open_panel(self):
        handoff = self.engine.receipt()["handoff"]
        # Origin comes only from the authenticated target receipt, never source.
        if handoff:
            self.opener(QUrl(handoff["origin"]))

    def closeEvent(self, event):
        if self.task and self.task.isRunning():
            self.cancel_install()
            event.ignore()
            return
        self.source.clear()
        if self.transport:
            self.transport.close()
        event.accept()

    def toggle_theme(self):
        self.dark = not self.dark
        self.palette()

    def palette(self):
        bg, fg, surface, border, muted, accent = (("#202a38", "#e7edf5", "#2b3748", "#455268", "#b4c1d2", "#90b9ed") if self.dark
            else ("#ffffff", "#192b3f", "#f4f7fb", "#d9e2ec", "#5e7185", "#245ea8"))
        self.theme.setText("Светлая тема" if self.dark else "Тёмная тема")
        self.setStyleSheet("""
            QWidget { background: %s; color: %s; font-family: 'Segoe UI', 'Noto Sans', sans-serif; font-size: 14px; }
            QLabel#brand { font-size: 24px; font-weight: 700; }
            QLabel#heading { font-size: 27px; font-weight: 600; }
            QLabel#subtitle, QLabel#footer, QLabel#steps { color: %s; }
            QLabel#footer { font-size: 12px; }
            QLabel#notice { background: %s; padding: 12px; border-radius: 7px; font-size: 13px; }
            QLineEdit, QComboBox, QListWidget, QTextEdit { background: %s; border: 1px solid %s; border-radius: 6px; padding: 8px; }
            QPushButton { border: 1px solid %s; border-radius: 6px; padding: 9px 16px; }
            QPushButton:hover { background: %s; }
            QPushButton#connect, QPushButton#install, QPushButton#confirm-storage, QPushButton#open-panel { background: %s; color: %s; font-weight: 600; }
            QPushButton:disabled { color: %s; }
            QLabel#error { color: %s; }
            QCheckBox { spacing: 8px; }
            QProgressBar { border: 1px solid %s; border-radius: 5px; min-height: 24px; text-align: center; }
            QProgressBar::chunk { background: %s; border-radius: 4px; }
        """ % (bg, fg, muted, surface, bg, border, border, surface, accent, bg, muted, accent, border, accent))


def main():
    app = QApplication([])
    app.setApplicationName("RouterKit Installer")
    app.setOrganizationName("RouterKit")
    window = Wizard()
    window.show()
    return app.exec()
