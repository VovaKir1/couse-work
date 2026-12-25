from PyQt6.QtWidgets import QComboBox, QLineEdit, QMessageBox, QPushButton

from claims import EntryForm, RecordList
from storage import ROLES


class UserRegistry(RecordList):
    def __init__(self, store, actor):
        self.store = store
        self.actor = actor
        super().__init__(["Логин", "ФИО", "Роль"], "Добавить пользователя")
        self.edit = QPushButton("Изменить")
        self.edit.clicked.connect(lambda: self.open_form(self.selected()))
        self.remove = QPushButton("Удалить")
        self.remove.clicked.connect(self.delete_selected)
        self.toolbar.addWidget(self.edit)
        self.toolbar.addWidget(self.remove)
        self.table.itemSelectionChanged.connect(self.update_buttons)
        self.table.cellDoubleClicked.connect(lambda row, col: self.open_form(self.visible[row][0]))
        self.reload()

    def reload(self):
        rows = sorted(self.store.records("users"), key=lambda row: row["login"])
        self.show_rows([(row, [row["login"], row["name"], row["role"]]) for row in rows])
        self.update_buttons()

    def update_buttons(self):
        selected = self.selected()
        self.edit.setEnabled(selected is not None)
        self.remove.setEnabled(bool(selected and selected["number"] != self.actor.number))

    def open_form(self, record=None):
        current = record or {}
        form = EntryForm("Учётная запись", self)
        login = QLineEdit(current.get("login", ""))
        login.setMaxLength(60)
        name = QLineEdit(current.get("name", ""))
        name.setMaxLength(150)
        role = QComboBox()
        role.addItems(ROLES)
        role.setCurrentText(current.get("role", "Оператор"))
        password = QLineEdit()
        confirmation = QLineEdit()
        for field in (password, confirmation):
            field.setEchoMode(QLineEdit.EchoMode.Password)
            field.setMaxLength(128)
        if record:
            password.setPlaceholderText("Оставьте пустым, чтобы сохранить пароль")
        else:
            password.setPlaceholderText("От 8 символов")
        if current.get("number") == self.actor.number:
            for field in (login, name, role):
                field.setEnabled(False)
        for caption, field in [
            ("Логин", login), ("ФИО", name), ("Роль", role),
            ("Пароль", password), ("Повтор пароля", confirmation),
        ]:
            form.form.addRow(caption, field)

        def save():
            if password.text() != confirmation.text():
                raise ValueError("Пароли не совпадают.")
            self.store.save_user(self.actor, current.get("number"), login.text(),
                                 name.text(), role.currentText(), password.text())

        form.finish(save)
        if form.exec():
            self.search.clear()
            self.reload()

    def delete_selected(self):
        selected = self.selected()
        if not selected or selected["number"] == self.actor.number:
            return
        dialog = QMessageBox(QMessageBox.Icon.Question, "Удаление учётной записи",
                             f"Удалить учётную запись «{selected['login']}»?", parent=self)
        confirm = dialog.addButton("Удалить", QMessageBox.ButtonRole.DestructiveRole)
        cancel = dialog.addButton("Отменить", QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(cancel)
        dialog.exec()
        if dialog.clickedButton() != confirm:
            return
        try:
            self.store.delete_user(self.actor, selected["number"])
        except ValueError as error:
            QMessageBox.warning(self, "Удаление учётной записи", str(error))
        except OSError:
            QMessageBox.warning(self, "Ошибка", "Не удалось удалить учётную запись.")
        self.reload()
