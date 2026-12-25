import re
from datetime import date

from PyQt6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QVBoxLayout,
)


def display_name(record):
    if record.get("kind") == "Организация":
        return record["company"]
    return " ".join(record[key] for key in ("surname", "name", "patronymic") if record[key])


class ContactCard(QDialog):
    def __init__(self, kind, record, on_save, parent):
        super().__init__(parent)
        self.on_save = on_save
        self.is_holder = kind == "holders"
        self.record = record or {}
        self.fields = {}
        title = "страхователя" if self.is_holder else "застрахованного"
        self.setWindowTitle(f"Карточка {title}")
        self.setMinimumWidth(475)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)
        self.form = QFormLayout()
        layout.addLayout(self.form)
        if self.is_holder:
            self.combo("kind", "Тип страхователя", ["Физическое лицо", "Организация"])
            self.line("company", "Наименование")
            self.line("inn", "ИНН")
        self.line("surname", "Фамилия")
        self.line("name", "Имя")
        self.line("patronymic", "Отчество")
        self.line("birth", "Дата рождения (ДД.ММ.ГГГГ)")
        birth = self.fields["birth"]
        birth.setInputMask("99.99.9999;_")
        if not self.record.get("birth"):
            birth.setCursorPosition(0)
        self.combo("sex", "Пол", ["", "Женский", "Мужской"])
        self.line("phone", "Телефон (обязательно)")
        self.set_phone_mask()
        self.line("address", "Адрес")
        self.error = QLabel()
        self.error.setObjectName("error")
        self.error.setWordWrap(True)
        self.error.hide()
        layout.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Сохранить")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Отменить")
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        if self.is_holder:
            self.fields["kind"].currentTextChanged.connect(self.update_rows)
            self.update_rows()

    def line(self, key, title):
        field = QLineEdit(self.record.get(key, ""))
        field.setMaxLength(250 if key == "address" else 120)
        self.fields[key] = field
        self.form.addRow(title, field)

    def set_phone_mask(self):
        phone = self.fields["phone"]
        saved = phone.text().strip()
        digits = re.sub(r"[^0-9]", "", saved)
        if len(digits) == 11 and (digits.startswith("7") or (digits.startswith("8") and not saved.startswith("+"))):
            digits = digits[1:]
        elif saved and (len(digits) != 10 or saved.startswith("+")):
            return
        phone.setInputMask("+7 (999) 999-99-99;_")
        phone.setText("+7" + digits)
        if not digits:
            phone.setCursorPosition(4)

    def combo(self, key, title, options):
        field = QComboBox()
        field.addItems(options)
        field.setCurrentText(self.record.get(key, options[0]))
        self.fields[key] = field
        self.form.addRow(title, field)

    def update_rows(self):
        company = self.fields["kind"].currentText() == "Организация"
        for key in ("company", "inn"):
            self.form.setRowVisible(self.fields[key], company)
        for key in ("surname", "name", "patronymic", "birth", "sex"):
            self.form.setRowVisible(self.fields[key], not company)
        self.error.hide()

    def save(self):
        values = {key: (field.currentText() if isinstance(field, QComboBox) else field.text().strip())
                  for key, field in self.fields.items()}
        try:
            self.validate(values)
            self.on_save(values)
        except ValueError as error:
            self.error.setText(str(error))
        except OSError as error:
            self.error.setText(str(error))
        else:
            self.accept()
            return
        self.error.show()

    def validate(self, values):
        if values.get("kind") == "Организация":
            if not values["company"]:
                raise ValueError("Укажите наименование организации.")
            if values["inn"] and not re.fullmatch(r"[0-9]{10}|[0-9]{12}", values["inn"]):
                raise ValueError("ИНН должен состоять из 10 или 12 цифр.")
            for key in ("surname", "name", "patronymic", "birth", "sex"):
                values[key] = ""
        else:
            if not values["surname"] or not values["name"]:
                raise ValueError("Укажите фамилию и имя.")
            try:
                day, month, year = map(int, values["birth"].split("."))
                birth = date(year, month, day)
            except ValueError:
                raise ValueError("Введите дату рождения в формате ДД.ММ.ГГГГ.") from None
            if not re.fullmatch(r"[0-9]{2}\.[0-9]{2}\.[0-9]{4}", values["birth"]):
                raise ValueError("Введите дату рождения в формате ДД.ММ.ГГГГ.")
            if birth > date.today():
                raise ValueError("Дата рождения не может быть в будущем.")
            if not values["sex"]:
                raise ValueError("Выберите пол.")
            if self.is_holder:
                values["company"] = values["inn"] = ""
        phone = values["phone"]
        phone_field = self.fields["phone"]
        if not phone or phone_field.inputMask() and re.sub(r"[^0-9]", "", phone) == "7":
            raise ValueError("Укажите телефон.")
        if phone_field.inputMask():
            digits = re.sub(r"[^0-9]", "", phone)
            if len(digits) != 11:
                raise ValueError("Введите 10 цифр номера телефона после +7.")
        elif not re.fullmatch(r"\+?[0-9 ()-]+", phone) or not 7 <= sum(c.isdigit() for c in phone) <= 15:
            raise ValueError("Проверьте телефон. Номер должен содержать от 7 до 15 цифр.")
