import sys
from subprocess import SubprocessError

from PyQt6.QtCore import QLockFile, QSize, Qt
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMainWindow, QPushButton, QStackedWidget, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget, QAbstractItemView, QButtonGroup, QMessageBox, QTabWidget,
)
from mysql.connector import Error as MySQLError

from backups import BackupPage
from cards import ContactCard, display_name
from claims import CaseRegistry, Catalogs
from contracts import ContractRegistry
from reports import ReportPage
from mysql_store import MySQLStore
from setup_mysql import ROOT, ensure_server
from users import UserRegistry
from theme import LoginCover, STYLE, icon


APP_NAME = "Медицинское страхование"
SECTIONS = ["Застрахованные", "Договоры", "Страховые случаи", "Справочники", "Отчёты", "Пользователи",
            "Резервные копии"]
NAV_ICONS = ("people", "contracts", "cases", "catalogs", "reports", "users", "backups")


def label(text, style=""):
    widget = QLabel(text)
    widget.setObjectName(style)
    return widget


def panel(name):
    widget = QFrame()
    widget.setObjectName(name)
    return widget


class Login(QWidget):
    def __init__(self, store, on_login):
        super().__init__()
        self.store = store
        self.on_login = on_login
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = panel("card")
        card.setFixedSize(790, 420)
        split = QHBoxLayout(card)
        split.setContentsMargins(0, 0, 0, 0)
        cover = LoginCover()
        cover.setFixedWidth(340)
        cover_body = QVBoxLayout(cover)
        cover_body.setContentsMargins(32, 38, 22, 32)
        mark = QLabel()
        mark.setPixmap(icon("brand", 48).pixmap(48, 48))
        cover_body.addWidget(mark)
        cover_body.addSpacing(15)
        cover_body.addWidget(label("Медицинское\nстрахование", "coverTitle"))
        cover_body.addStretch()
        split.addWidget(cover)
        outer.addWidget(card)
        form = QVBoxLayout()
        split.addLayout(form, 1)
        form.setContentsMargins(39, 43, 42, 43)
        form.setSpacing(10)
        form.addWidget(label("Вход в систему", "title"))
        form.addSpacing(8)
        self.login = QLineEdit()
        self.login.setPlaceholderText("Введите логин")
        self.password = QLineEdit()
        self.password.setPlaceholderText("Введите пароль")
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        for caption, field in [("Логин", self.login), ("Пароль", self.password)]:
            title = label(caption)
            title.setBuddy(field)
            form.addWidget(title)
            form.addWidget(field)
            field.returnPressed.connect(self.submit)
        self.error = label("", "error")
        form.addWidget(self.error)
        self.enter = QPushButton("Войти")
        self.enter.setObjectName("primary")
        self.enter.setMinimumHeight(28)
        self.enter.clicked.connect(self.submit)
        form.addWidget(self.enter)

    def submit(self):
        account = self.store.authenticate(self.login.text().strip(), self.password.text())
        if account:
            self.password.clear()
            self.error.clear()
            self.on_login(account)
        else:
            self.error.setText("Проверьте логин и пароль.")
            self.password.selectAll()
            self.password.setFocus()


class Registry(QWidget):
    def __init__(self, store, account, logout):
        super().__init__()
        self.store = store
        self.setObjectName("page")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        rail = panel("rail")
        rail.setFixedWidth(232)
        layout.addWidget(rail)
        menu = QVBoxLayout(rail)
        menu.setContentsMargins(13, 26, 13, 20)
        menu.setSpacing(6)
        logo = QHBoxLayout()
        logo.setContentsMargins(9, 0, 0, 0)
        logo.setSpacing(12)
        mark = QLabel()
        mark.setPixmap(icon("brand", 38).pixmap(38, 38))
        logo.addWidget(mark)
        brand = label(APP_NAME, "brand")
        brand.setWordWrap(True)
        logo.addWidget(brand, 1)
        menu.addLayout(logo)
        menu.addSpacing(26)
        count = {"Администратор": len(SECTIONS), "Менеджер": 5, "Оператор": 3}[account.role]
        navigation = QButtonGroup(self)
        for index, name in enumerate(SECTIONS[:count]):
            if index == 5:
                menu.addSpacing(16)
            item = QPushButton(name)
            item.setIcon(icon(NAV_ICONS[index]))
            item.setIconSize(QSize(19, 19))
            item.setObjectName("section")
            item.setCheckable(True)
            navigation.addButton(item, index)
            item.setChecked(index == 0)
            menu.addWidget(item)
        menu.addStretch()
        content = QVBoxLayout()
        content.setContentsMargins(28, 22, 28, 20)
        content.setSpacing(16)
        layout.addLayout(content, 1)
        top = QHBoxLayout()
        heading = label("Клиенты", "title")
        top.addWidget(heading, 1)
        initials = "".join(part[0] for part in account.name.split()[:2])
        avatar = label(initials, "avatar")
        avatar.setFixedSize(38, 38)
        avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        top.addWidget(avatar)
        top.addSpacing(4)
        identity = QVBoxLayout()
        identity.setSpacing(1)
        identity.addWidget(label(account.name, "profile"))
        identity.addWidget(label(account.role, "muted"))
        top.addLayout(identity)
        top.addSpacing(12)
        exit_button = QPushButton("Выйти")
        exit_button.clicked.connect(logout)
        top.addWidget(exit_button)
        content.addLayout(top)
        surface = panel("surface")
        surface_layout = QVBoxLayout(surface)
        surface_layout.setContentsMargins(14, 14, 14, 14)
        tabs = QTabWidget()
        tabs.addTab(ContactRegistry(store, "people"), "Застрахованные")
        tabs.addTab(ContactRegistry(store, "holders"), "Страхователи")
        contracts = ContractRegistry(store, account.role)
        cases = CaseRegistry(store)
        sections = QStackedWidget()
        sections.addWidget(tabs)
        sections.addWidget(contracts)
        sections.addWidget(cases)
        if count >= 4:
            sections.addWidget(Catalogs(store))
            reports = ReportPage(store)
            sections.addWidget(reports)
        if account.role == "Администратор":
            sections.addWidget(UserRegistry(store, account))
            sections.addWidget(BackupPage(store, account, logout))
        surface_layout.addWidget(sections)
        content.addWidget(surface, 1)

        def show_section(index):
            if index == 1:
                contracts.reload()
            elif index == 2:
                cases.reload()
            elif index == 4:
                reports.refresh()
            heading.setText(SECTIONS[index] if index else "Клиенты")
            sections.setCurrentIndex(index)

        navigation.idClicked.connect(show_section)


class ContactRegistry(QWidget):
    def __init__(self, store, kind):
        super().__init__()
        self.store = store
        self.kind = kind
        body = QVBoxLayout(self)
        body.setContentsMargins(2, 15, 2, 2)
        body.setSpacing(12)
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("Поиск по ФИО, номеру или адресу" if kind == "people"
                                           else "Поиск по имени, номеру или ИНН")
        self.search_box.setClearButtonEnabled(True)
        toolbar = QHBoxLayout()
        toolbar.addWidget(self.search_box, 1)
        add = QPushButton("Добавить")
        add.setObjectName("primary")
        add.clicked.connect(lambda: self.open_card())
        toolbar.addWidget(add)
        self.edit = QPushButton("Изменить")
        self.edit.clicked.connect(self.edit_selected)
        toolbar.addWidget(self.edit)
        self.remove = QPushButton("Удалить")
        self.remove.clicked.connect(self.delete_selected)
        toolbar.addWidget(self.remove)
        body.addLayout(toolbar)
        columns = ["№", "ФИО", "Дата рождения", "Пол", "Адрес"]
        if kind == "holders":
            columns = ["№", "Страхователь", "Тип", "Телефон", "Адрес"]
        self.table = QTableWidget(0, len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(39)
        header = self.table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setStretchLastSection(True)
        body.addWidget(self.table, 1)
        self.counter = label("", "muted")
        body.addWidget(self.counter)
        self.search_box.textChanged.connect(self.refresh)
        self.table.itemSelectionChanged.connect(self.update_buttons)
        self.table.cellDoubleClicked.connect(lambda row, col: self.open_card(self.visible_rows[row]))
        self.refresh()

    def refresh(self):
        records = self.store.records(self.kind)
        terms = self.search_box.text().casefold().replace("ё", "е").split()
        self.visible_rows = []
        for record in records:
            searchable = " ".join([f"{record['number']:04d}", display_name(record),
                                   record["phone"], record["address"], record.get("inn", "")])
            if all(term in searchable.casefold().replace("ё", "е") for term in terms):
                self.visible_rows.append(record)
        self.table.clearSelection()
        self.table.setRowCount(len(self.visible_rows))
        for row, record in enumerate(self.visible_rows):
            details = [record["birth"], record["sex"]] if self.kind == "people" else [record["kind"], record["phone"]]
            values = [f"{record['number']:04d}", display_name(record), *details, record["address"]]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                if col == 0:
                    item.setForeground(QColor("#657187"))
                self.table.setItem(row, col, item)
        self.update_buttons()
        if not records:
            self.counter.setText("Записей пока нет. Нажмите «Добавить».")
        elif not self.visible_rows:
            self.counter.setText("Совпадений нет. Измените запрос.")
        else:
            self.counter.setText(f"Показано записей: {len(self.visible_rows)} из {len(records)}")

    def update_buttons(self):
        selected = self.table.selectionModel().hasSelection()
        self.edit.setEnabled(selected)
        self.remove.setEnabled(selected)

    def edit_selected(self):
        rows = self.table.selectionModel().selectedRows()
        if rows:
            self.open_card(self.visible_rows[rows[0].row()])

    def open_card(self, record=None):
        number = record["number"] if record else None
        card = ContactCard(self.kind, record, lambda fields: self.store.save(self.kind, fields, number), self)
        if card.exec():
            if record is None:
                self.search_box.clear()
            self.refresh()

    def delete_selected(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        record = self.visible_rows[rows[0].row()]
        confirmation = QMessageBox(QMessageBox.Icon.Question, "Удаление записи",
                                   f"Удалить запись «{display_name(record)}»?", parent=self)
        delete = confirmation.addButton("Удалить", QMessageBox.ButtonRole.DestructiveRole)
        cancel = confirmation.addButton("Отменить", QMessageBox.ButtonRole.RejectRole)
        confirmation.setDefaultButton(cancel)
        confirmation.exec()
        if confirmation.clickedButton() != delete:
            return
        try:
            self.store.delete(self.kind, record["number"])
        except ValueError as error:
            QMessageBox.warning(self, "Удаление записи", str(error))
        except OSError:
            QMessageBox.warning(self, "Ошибка", "Не удалось удалить запись. Проверьте подключение к MySQL.")
        self.refresh()


class Window(QMainWindow):
    def __init__(self, store):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.registry_size = QSize(1220, 660)
        self.registry_maximized = False
        self.store = store
        self.pages = QStackedWidget()
        self.setCentralWidget(self.pages)
        self.login = Login(self.store, self.open_registry)
        self.pages.addWidget(self.login)
        self.show_login()

    def center_window(self):
        bounds = self.screen().availableGeometry()
        frame = self.frameGeometry()
        frame.moveCenter(bounds.center())
        self.move(frame.topLeft())

    def show_login(self):
        if self.isMaximized():
            self.showNormal()
        self.setFixedSize(self.login.sizeHint())
        self.center_window()
        self.login.login.setFocus()

    def open_registry(self, account):
        self.setMaximumSize(16777215, 16777215)
        self.setMinimumSize(860, 545)
        registry = Registry(self.store, account, self.logout)
        self.pages.addWidget(registry)
        self.pages.setCurrentWidget(registry)
        available = self.screen().availableGeometry().size() - QSize(16, 48)
        self.resize(self.registry_size.boundedTo(available))
        self.center_window()
        if self.registry_maximized:
            self.showMaximized()

    def logout(self):
        self.registry_maximized = self.isMaximized()
        self.registry_size = self.normalGeometry().size()
        registry = self.pages.currentWidget()
        self.pages.setCurrentWidget(self.login)
        self.pages.removeWidget(registry)
        registry.deleteLater()
        self.login.login.clear()
        self.show_login()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(STYLE)
    app.setWindowIcon(icon("brand", 64))
    lock = QLockFile(str(ROOT / "contacts.lock"))
    if not lock.tryLock():
        QMessageBox.warning(None, APP_NAME, "Программа уже открыта или папка недоступна для записи.")
        sys.exit(1)
    try:
        config, mysql_bin = ensure_server()
        store = MySQLStore(config, mysql_bin, ROOT / "contacts.json")
    except (OSError, ValueError, MySQLError, SubprocessError) as error:
        QMessageBox.critical(None, APP_NAME, f"Не удалось открыть базу MySQL.\n{error}")
        sys.exit(1)
    window = Window(store)
    window.show()
    sys.exit(app.exec())
