import re
from datetime import date

from PyQt6.QtCore import QDate, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFormLayout,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton, QTableWidget,
    QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from money import format_amount, parse_amount


CATALOGS = {
    "programs": ("Страховые программы", (("name", "Название"), ("description", "Описание"))),
    "clinics": ("Медицинские организации", (("name", "Название"), ("inn", "ИНН"),
                                           ("address", "Адрес"), ("phone", "Телефон"))),
    "services": ("Виды услуг", (("name", "Название"), ("description", "Описание"))),
}


class EntryForm(QDialog):
    def __init__(self, title, parent):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(495)
        self.form = QFormLayout(self)
        self.form.setContentsMargins(22, 20, 22, 20)

    def finish(self, save):
        self.error = QLabel()
        self.error.setObjectName("error")
        self.error.setWordWrap(True)
        self.error.hide()
        self.form.addRow(self.error)
        standard = QDialogButtonBox.StandardButton
        buttons = QDialogButtonBox(standard.Save | standard.Cancel)
        buttons.button(standard.Save).setText("Сохранить")
        buttons.button(standard.Cancel).setText("Отменить")
        buttons.accepted.connect(lambda: self.submit(save))
        buttons.rejected.connect(self.reject)
        self.form.addRow(buttons)

    def submit(self, save):
        try:
            save()
        except ValueError as error:
            self.error.setText(str(error))
        except OSError as error:
            self.error.setText(str(error))
        else:
            self.accept()
            return
        self.error.show()


class RecordList(QWidget):
    def __init__(self, headings, add_text):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        toolbar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Поиск по реестру")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.reload)
        toolbar.addWidget(self.search, 1)
        add = QPushButton(add_text)
        add.setObjectName("primary")
        add.clicked.connect(lambda: self.open_form())
        toolbar.addWidget(add)
        self.toolbar = toolbar
        layout.addLayout(toolbar)
        self.table = QTableWidget(0, len(headings))
        self.table.setHorizontalHeaderLabels(headings)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setDefaultSectionSize(42)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)
        self.count = QLabel()
        self.count.setObjectName("muted")
        layout.addWidget(self.count)

    def show_rows(self, rows):
        query = self.search.text().strip().casefold().replace("ё", "е")
        self.visible = [(record, values) for record, values in rows
                        if query in " ".join(values).casefold().replace("ё", "е")]
        self.table.clearSelection()
        self.table.setRowCount(len(self.visible))
        for index, (_, values) in enumerate(self.visible):
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                self.table.setItem(index, column, item)
        self.table.resizeColumnsToContents()
        for index in range(self.table.columnCount() - 1):
            self.table.setColumnWidth(index, min(self.table.columnWidth(index), 270))
        self.count.setText(f"Показано записей: {len(self.visible)} из {len(rows)}" if rows else "Записей пока нет.")

    def selected(self):
        rows = self.table.selectionModel().selectedRows()
        return self.visible[rows[0].row()][0] if rows else None


class CatalogList(RecordList):
    def __init__(self, store, kind):
        self.store = store
        self.kind = kind
        self.title, self.columns = CATALOGS[kind]
        super().__init__([title for _, title in self.columns], "Добавить")
        self.edit = QPushButton("Изменить")
        self.edit.clicked.connect(lambda: self.open_form(self.selected()))
        self.remove = QPushButton("Удалить")
        self.remove.clicked.connect(self.delete_selected)
        for button in (self.edit, self.remove):
            self.toolbar.addWidget(button)
        self.table.itemSelectionChanged.connect(self.update_buttons)
        self.table.cellDoubleClicked.connect(lambda row, col: self.open_form(self.visible[row][0]))
        self.reload()

    def update_buttons(self):
        selected = self.selected() is not None
        self.edit.setEnabled(selected)
        self.remove.setEnabled(selected)

    def reload(self):
        self.show_rows([(row, [row[key] for key, _ in self.columns]) for row in self.store.records(self.kind)])
        self.update_buttons()

    def open_form(self, record=None):
        form = EntryForm(self.title, self)
        current = record or {}
        fields = {}
        for key, label in self.columns:
            field = QLineEdit(current.get(key, ""))
            field.setMaxLength(250)
            form.form.addRow(label, field)
            fields[key] = field

        def save():
            values = {key: field.text().strip() for key, field in fields.items()}
            if not values["name"]:
                raise ValueError("Укажите название.")
            others = [row for row in self.store.records(self.kind) if row["number"] != current.get("number")]
            if self.kind == "clinics":
                if not re.fullmatch(r"[0-9]{10}|[0-9]{12}", values["inn"]):
                    raise ValueError("Введите ИНН из 10 или 12 цифр.")
                if any(row["inn"] == values["inn"] for row in others):
                    raise ValueError("Медицинская организация с таким ИНН уже существует.")
            elif any(row["name"].casefold() == values["name"].casefold() for row in others):
                raise ValueError("Запись с таким названием уже существует.")
            self.store.save(self.kind, values, current.get("number"))

        form.finish(save)
        if form.exec():
            self.search.clear()
            self.reload()

    def delete_selected(self):
        record = self.selected()
        if not record:
            return
        dialog = QMessageBox(QMessageBox.Icon.Question, "Удаление записи",
                             f"Удалить «{record['name']}»?", parent=self)
        confirm = dialog.addButton("Удалить", QMessageBox.ButtonRole.DestructiveRole)
        cancel = dialog.addButton("Отменить", QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(cancel)
        dialog.exec()
        if dialog.clickedButton() != confirm:
            return
        try:
            self.store.delete(self.kind, record["number"])
        except ValueError as error:
            QMessageBox.warning(self, "Удаление записи", str(error))
        except OSError:
            QMessageBox.warning(self, "Ошибка", "Не удалось удалить запись.")
        self.reload()


class Catalogs(QTabWidget):
    def __init__(self, store):
        super().__init__()
        for kind, (title, _) in CATALOGS.items():
            self.addTab(CatalogList(store, kind), title)


class CaseRegistry(RecordList):
    case_registered = pyqtSignal()

    def __init__(self, store, contract_id=None):
        self.store = store
        self.contract_id = contract_id
        super().__init__(["№", "Договор", "Дата обращения", "Медорганизация", "Услуга", "Стоимость", "Оплачено"],
                         "Зарегистрировать случай")
        if contract_id is not None:
            self.table.setColumnHidden(1, True)
            header = self.table.horizontalHeader()
            header.setStretchLastSection(False)
            header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
            for index in (3, 4):
                header.setSectionResizeMode(index, QHeaderView.ResizeMode.Stretch)
        self.reload()

    def reload(self):
        titles = {kind: {row["number"]: row[key] for row in self.store.records(kind)}
                  for kind, key in (("contracts", "code"), ("clinics", "name"), ("services", "name"))}
        self.show_rows([(row, [
            str(row["number"]), titles["contracts"][row["contract_id"]],
            date.fromisoformat(row["date"]).strftime("%d.%m.%Y"),
            titles["clinics"][row["clinic_id"]], titles["services"][row["service_id"]],
            format_amount(row["cost"]), format_amount(row["paid"]),
        ]) for row in reversed(self.store.records("cases"))
            if self.contract_id is None or row["contract_id"] == self.contract_id])

    def open_form(self):
        if self.contract_id is not None:
            record = self.store.find("contracts", self.contract_id)
            if record["start"] > min(date.today().isoformat(), record.get("terminated") or record["end"]):
                QMessageBox.information(self, "Регистрация случая", "Договор ещё не вступил в силу.")
                return
        options = [("contracts", "Договор", "code"), ("clinics", "Медицинская организация", "name"),
                   ("services", "Вид услуги", "name")]
        if not all(self.store.records(kind) for kind, _, _ in options):
            QMessageBox.information(self, "Регистрация случая",
                                    "Для регистрации нужны договор, медицинская организация и вид услуги.")
            return
        form = EntryForm("Регистрация страхового случая", self)
        boxes = []
        for kind, caption, key in options:
            box = QComboBox()
            box.addItem("Выберите из списка", None)
            for row in sorted(self.store.records(kind), key=lambda row: row[key].casefold()):
                if kind == "contracts" and row["start"] > min(date.today().isoformat(), row.get("terminated") or row["end"]):
                    continue
                name = row[key] if kind != "clinics" else f"{row[key]} · ИНН {row['inn']}"
                box.addItem(name, row["number"])
            if kind == "contracts" and self.contract_id is not None:
                box.setCurrentIndex(box.findData(self.contract_id))
                box.setEnabled(False)
            form.form.addRow(caption, box)
            boxes.append(box)
        balance = QLabel("—")
        form.form.addRow("Остаток по договору", balance)

        def update_balance():
            contract = self.store.find("contracts", boxes[0].currentData())
            balance.setText(format_amount(self.store.balance(contract)) if contract else "—")

        day = QDateEdit(QDate.currentDate())
        day.setDisplayFormat("dd.MM.yyyy")
        day.setCalendarPopup(True)
        day.setMaximumDate(QDate.currentDate())
        def update_contract():
            update_balance()
            contract = self.store.find("contracts", boxes[0].currentData())
            if contract:
                end = min(contract["end"], contract.get("terminated") or contract["end"], date.today().isoformat())
                day.setDateRange(QDate.fromString(contract["start"], Qt.DateFormat.ISODate),
                                 QDate.fromString(end, Qt.DateFormat.ISODate))
                day.setDate(day.maximumDate())

        boxes[0].currentIndexChanged.connect(update_contract)
        update_contract()
        form.form.addRow("Дата обращения", day)
        cost, paid = QLineEdit(), QLineEdit("0")
        for field in (cost, paid):
            field.setMaxLength(18)
        form.form.addRow("Стоимость, ₽", cost)
        form.form.addRow("Оплачено, ₽", paid)

        def save():
            contract, clinic, service = (box.currentData() for box in boxes)
            self.store.save("cases", dict(contract_id=contract, clinic_id=clinic, service_id=service,
                                          date=day.date().toString(Qt.DateFormat.ISODate),
                                          cost=f"{parse_amount(cost.text()):.2f}", paid=f"{parse_amount(paid.text()):.2f}"))

        form.finish(save)
        if form.exec():
            self.search.clear()
            self.reload()
            self.case_registered.emit()
