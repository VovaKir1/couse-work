import re
from datetime import date

from PyQt6.QtCore import QDate, Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFormLayout,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from cards import display_name
from claims import CaseRegistry
from money import format_amount, parse_amount
from pdf_output import export_pdf
from policy import build_policy


COLORS = {
    "Действует": ("#d5efe1", "#19583e"),
    "Срок истекает": ("#fff0c8", "#684e15"),
    "Истёк": ("#fce0e0", "#832c30"),
    "Ожидает начала": ("#e0edf7", "#285273"),
    "Расторгнут": ("#e8ebeb", "#405655"),
}


def term_status(record, today=None):
    today = today or date.today()
    if record.get("terminated"):
        return "Расторгнут"
    days = (date.fromisoformat(record["end"]) - today).days
    if days < 0:
        return "Истёк"
    if today < date.fromisoformat(record["start"]):
        return "Ожидает начала"
    return "Срок истекает" if days <= 30 else "Действует"


def formatted_date(value):
    return date.fromisoformat(value).strftime("%d.%m.%Y")


class ContractCard(QDialog):
    def __init__(self, store, record, editable, parent):
        super().__init__(parent)
        self.store = store
        self.record = record or {}
        self.setWindowTitle("Договор страхования")
        self.setMinimumWidth(475)
        form = QFormLayout(self)
        form.setContentsMargins(22, 20, 22, 20)
        self.code = QLineEdit(self.record.get("code", ""))
        self.code.setMaxLength(80)
        self.holder = self.contact_box("holders", "holder_id", "Выберите страхователя")
        self.person = self.contact_box("people", "person_id", "Выберите застрахованного")
        self.program = QComboBox()
        self.program.addItem("Выберите программу", "")
        for row in sorted(store.records("programs"), key=lambda row: row["name"].casefold()):
            self.program.addItem(row["name"], row["name"])
        self.program.setCurrentIndex(max(0, self.program.findData(self.record.get("program"))))
        self.start = self.date_field("start")
        self.end = self.date_field("end")
        self.amount = QLineEdit(self.record.get("amount", "").replace(".", ","))
        self.amount.setMaxLength(18)
        self.amount.setPlaceholderText("Например, 100000,00")
        for title, field in (
            ("Номер договора", self.code), ("Страхователь", self.holder),
            ("Застрахованный", self.person), ("Страховая программа", self.program),
            ("Дата начала", self.start), ("Дата окончания", self.end),
            ("Страховая сумма, ₽", self.amount),
        ):
            field.setEnabled(editable)
            form.addRow(title, field)
        if self.record:
            form.addRow("Статус", QLabel(term_status(self.record)))
            form.addRow("Остаток страховой суммы", QLabel(format_amount(store.balance(record))))
        self.error = QLabel()
        self.error.setObjectName("error")
        self.error.setWordWrap(True)
        self.error.hide()
        form.addRow(self.error)
        standard = QDialogButtonBox.StandardButton
        buttons = QDialogButtonBox(standard.Save | standard.Cancel if editable else standard.Close)
        if editable:
            buttons.button(standard.Save).setText("Сохранить")
            buttons.button(standard.Cancel).setText("Отменить")
            buttons.accepted.connect(self.save)
        else:
            buttons.button(standard.Close).setText("Закрыть")
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def date_field(self, key):
        value = self.record.get(key)
        field = QDateEdit(QDate.fromString(value, Qt.DateFormat.ISODate) if value else QDate.currentDate())
        field.setDisplayFormat("dd.MM.yyyy")
        field.setCalendarPopup(True)
        return field

    def contact_box(self, kind, field, placeholder):
        box = QComboBox()
        box.addItem(placeholder, None)
        for row in sorted(self.store.records(kind), key=lambda row: display_name(row).casefold()):
            box.addItem(f"{display_name(row)} · № {row['number']:04d}", row["number"])
        box.setCurrentIndex(max(0, box.findData(self.record.get(field))))
        return box

    def save(self):
        try:
            self.store.save("contracts", self.values(), self.record.get("number"))
        except ValueError as error:
            self.error.setText(str(error))
        except OSError as error:
            self.error.setText(str(error))
        else:
            self.accept()
            return
        self.error.show()

    def values(self):
        code = self.code.text().strip()
        holder = self.holder.currentData()
        person = self.person.currentData()
        program = self.program.currentData()
        if not (code and holder is not None and person is not None and program):
            raise ValueError("Укажите номер договора, страхователя, застрахованного и программу.")
        if any(row["code"].casefold() == code.casefold() and row["number"] != self.record.get("number")
               for row in self.store.records("contracts")):
            raise ValueError("Договор с таким номером уже существует.")
        if self.end.date() < self.start.date():
            raise ValueError("Дата окончания должна быть не раньше даты начала.")
        amount = parse_amount(self.amount.text())
        if amount <= 0:
            raise ValueError("Введите положительную страховую сумму с точностью до копеек.")
        return {
            "code": code, "holder_id": holder, "person_id": person, "program": program,
            "start": self.start.date().toString(Qt.DateFormat.ISODate),
            "end": self.end.date().toString(Qt.DateFormat.ISODate),
            "amount": f"{amount:.2f}", "terminated": self.record.get("terminated"),
        }


class ContractDetails(QDialog):
    def __init__(self, store, record, can_edit, parent):
        super().__init__(parent)
        self.store = store
        self.number = record["number"]
        self.changed = False
        self.setMinimumSize(720, 535)
        self.resize(915, 650)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(11)
        form = QFormLayout()
        layout.addLayout(form)
        captions = ("Страхователь", "Застрахованный", "Программа", "Срок действия",
                    "Страховая сумма", "Статус", "Остаток страховой суммы")
        self.fields = {}
        for caption in captions:
            value = QLabel()
            value.setTextFormat(Qt.TextFormat.PlainText)
            value.setWordWrap(True)
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            form.addRow(caption, value)
            self.fields[caption] = value
        self.fields["Остаток страховой суммы"].setStyleSheet("font-weight: 650; color: #364568;")
        heading = QLabel("История обращений")
        heading.setStyleSheet("font-weight: 650;")
        layout.addWidget(heading)
        self.history = CaseRegistry(store, self.number)
        self.history.case_registered.connect(self.refresh_details)
        layout.addWidget(self.history, 1)

        footer = QHBoxLayout()
        self.feedback = QLabel()
        footer.addWidget(self.feedback, 1)
        if can_edit:
            if not record.get("terminated"):
                edit = QPushButton("Изменить договор")
                edit.clicked.connect(self.edit_contract)
                footer.addWidget(edit)
            policy = QPushButton("Сохранить полис PDF")
            policy.clicked.connect(self.save_policy)
            footer.addWidget(policy)
        close = QPushButton("Закрыть")
        close.clicked.connect(self.reject)
        footer.addWidget(close)
        layout.addLayout(footer)
        self.refresh_details()

    def refresh_details(self):
        self.record = self.store.find("contracts", self.number)
        record = self.record
        self.setWindowTitle(f"Договор № {record['code']}")
        status = term_status(record)
        if record.get("terminated"):
            status += f" {formatted_date(record['terminated'])}"
        self.policy_fields = [
            ("Страхователь", display_name(self.store.find("holders", record["holder_id"]))),
            ("Застрахованный", display_name(self.store.find("people", record["person_id"]))),
            ("Программа", record["program"]),
            ("Срок действия", f"{formatted_date(record['start'])} - {formatted_date(record['end'])}"),
            ("Страховая сумма", format_amount(record["amount"])),
            ("Статус", status),
        ]
        for caption, text in self.policy_fields:
            self.fields[caption].setText(text)
        self.fields["Остаток страховой суммы"].setText(format_amount(self.store.balance(record)))

    def edit_contract(self):
        if ContractCard(self.store, self.record, True, self).exec():
            self.changed = True
            self.feedback.clear()
            self.refresh_details()
            self.history.reload()

    def save_policy(self):
        code = self.record["code"]
        safe_code = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", code).rstrip(" .")
        if export_pdf(self, "Сохранить полис", f"Полис {safe_code}.pdf",
                      lambda: build_policy(code, self.policy_fields)):
            self.feedback.setText("Полис сохранён.")


class ContractRegistry(QWidget):
    def __init__(self, store, role):
        super().__init__()
        self.store = store
        self.can_edit = role in ("Администратор", "Менеджер")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        toolbar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Поиск по номеру, имени или программе")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.render)
        toolbar.addWidget(self.search, 1)
        self.open_button = QPushButton("Открыть")
        self.open_button.clicked.connect(self.open_selected)
        toolbar.addWidget(self.open_button)
        if self.can_edit:
            add = QPushButton("Оформить договор")
            add.setObjectName("primary")
            add.clicked.connect(self.create_contract)
            toolbar.addWidget(add)
            self.terminate = QPushButton("Расторгнуть")
            self.terminate.clicked.connect(self.terminate_selected)
            toolbar.addWidget(self.terminate)
        layout.addLayout(toolbar)
        filters = QHBoxLayout()
        self.holders, self.programs, self.statuses = (QComboBox() for _ in range(3))
        self.statuses.addItems(["Все статусы", *COLORS])
        for box in (self.holders, self.programs, self.statuses):
            box.currentIndexChanged.connect(self.render)
            box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            box.setMinimumContentsLength(18)
            filters.addWidget(box, 1)
        layout.addLayout(filters)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels([
            "Номер", "Статус", "Застрахованный", "Страхователь", "Программа",
            "Срок действия", "Сумма",
        ])
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(58)
        header = self.table.horizontalHeader()
        header.setMinimumSectionSize(95)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for column, width in ((0, 144), (1, 142), (5, 116), (6, 124)):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
            header.resizeSection(column, width)
        self.table.itemSelectionChanged.connect(self.update_buttons)
        self.table.cellDoubleClicked.connect(lambda row, col: self.open_selected())
        layout.addWidget(self.table, 1)
        self.counter = QLabel()
        self.counter.setObjectName("muted")
        layout.addWidget(self.counter)
        self.reload()

    def reload(self):
        self.holder_names = {row["number"]: display_name(row) for row in self.store.records("holders")}
        self.person_names = {row["number"]: display_name(row) for row in self.store.records("people")}
        programs = sorted({row["program"] for row in self.store.records("contracts")}, key=str.casefold)
        self.fill_filter(self.holders, "Все страхователи", sorted(self.holder_names.items(), key=lambda pair: pair[1]))
        self.fill_filter(self.programs, "Все программы", [(name, name) for name in programs])
        self.render()

    def fill_filter(self, box, title, choices):
        previous = box.currentData()
        box.blockSignals(True)
        box.clear()
        box.addItem(title, None)
        for value, name in choices:
            box.addItem(name, value)
        box.setCurrentIndex(max(0, box.findData(previous)))
        box.blockSignals(False)

    def render(self):
        records = self.store.records("contracts")
        self.table.clearSelection()
        self.table.setRowCount(0)
        self.visible = []
        query = self.search.text().strip().casefold().replace("ё", "е")
        today = date.today()
        for record in records:
            holder = self.holder_names[record["holder_id"]]
            person = self.person_names[record["person_id"]]
            status = term_status(record, today)
            searchable = " ".join((record["code"], holder, person, record["program"])).casefold().replace("ё", "е")
            if query not in searchable:
                continue
            if self.holders.currentData() not in (None, record["holder_id"]):
                continue
            if self.programs.currentData() not in (None, record["program"]):
                continue
            if self.statuses.currentIndex() and self.statuses.currentText() != status:
                continue
            row = len(self.visible)
            self.visible.append(record)
            self.table.insertRow(row)
            remaining = (date.fromisoformat(record["end"]) - today).days
            status_text = status
            if status in ("Срок истекает", "Действует"):
                status_text += f"\nОсталось {remaining} дн." if remaining else "\nДо конца дня"
            period = f"с {formatted_date(record['start'])}\nпо {formatted_date(record['end'])}"
            values = [record["code"], status_text, person, holder, record["program"], period,
                      format_amount(record["amount"])]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                if col == 1:
                    background, foreground = COLORS[status]
                    item.setBackground(QColor(background))
                    item.setForeground(QColor(foreground))
                self.table.setItem(row, col, item)
        self.counter.setText(f"Показано договоров: {len(self.visible)} из {len(records)}" if records else "Договоров пока нет.")
        self.update_buttons()

    def selected(self):
        rows = self.table.selectionModel().selectedRows()
        return self.visible[rows[0].row()] if rows else None

    def update_buttons(self):
        record = self.selected()
        self.open_button.setEnabled(record is not None)
        if self.can_edit:
            self.terminate.setEnabled(bool(record and term_status(record) not in ("Истёк", "Расторгнут")))

    def create_contract(self):
        if not self.can_edit:
            return
        if not (self.store.records("people") and self.store.records("holders")):
            QMessageBox.information(self, "Оформление договора",
                                    "Сначала добавьте страхователя и застрахованного в разделе «Застрахованные».")
            return
        if not self.store.records("programs"):
            QMessageBox.information(self, "Оформление договора",
                                    "Сначала добавьте страховую программу в разделе «Справочники».")
            return
        if ContractCard(self.store, None, True, self).exec():
            self.search.clear()
            self.holders.setCurrentIndex(0)
            self.programs.setCurrentIndex(0)
            self.statuses.setCurrentIndex(0)
            self.reload()

    def open_selected(self):
        record = self.selected()
        if record:
            details = ContractDetails(self.store, record, self.can_edit, self)
            details.exec()
            if details.changed:
                self.reload()

    def terminate_selected(self):
        record = self.selected()
        if not self.can_edit or not record or term_status(record) in ("Истёк", "Расторгнут"):
            return
        dialog = QMessageBox(QMessageBox.Icon.Question, "Расторжение договора",
                             f"Расторгнуть договор № {record['code']}?", parent=self)
        confirm = dialog.addButton("Расторгнуть", QMessageBox.ButtonRole.DestructiveRole)
        cancel = dialog.addButton("Отменить", QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(cancel)
        dialog.exec()
        if dialog.clickedButton() != confirm:
            return
        fields = {key: value for key, value in record.items() if key != "number"}
        fields["terminated"] = date.today().isoformat()
        try:
            self.store.save("contracts", fields, record["number"])
        except ValueError as error:
            QMessageBox.warning(self, "Ошибка", str(error))
        except OSError:
            QMessageBox.warning(self, "Ошибка", "Не удалось сохранить расторжение договора.")
        else:
            self.reload()
