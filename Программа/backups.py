from datetime import date

from PyQt6.QtWidgets import QFileDialog, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget


class BackupPage(QWidget):
    def __init__(self, store, account, logout):
        super().__init__()
        self.store = store
        self.account = account
        self.logout = logout
        layout = QVBoxLayout(self)
        backup = QPushButton("Создать резервную копию")
        backup.setObjectName("primary")
        backup.clicked.connect(self.backup)
        restore = QPushButton("Восстановить из копии")
        restore.clicked.connect(self.restore)
        layout.setSpacing(12)
        layout.addWidget(QLabel("Архив ZIP содержит записи всех реестров, учётные записи и дамп MySQL."))
        layout.addWidget(backup)
        layout.addSpacing(15)
        warning = QLabel("При восстановлении данные из архива заменят текущие записи. После этого потребуется повторный вход.")
        warning.setWordWrap(True)
        layout.addWidget(warning)
        layout.addWidget(restore)
        layout.addStretch()

    def backup(self):
        filename, _ = QFileDialog.getSaveFileName(
            self, "Сохранить резервную копию", f"medical-insurance-{date.today().isoformat()}.zip", "ZIP (*.zip)",
        )
        if not filename:
            return
        if not filename.lower().endswith(".zip"):
            QMessageBox.warning(self, "Резервная копия", "Укажите имя файла с расширением .zip.")
            return
        try:
            self.store.backup(self.account, filename)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Резервная копия", str(error))
        else:
            QMessageBox.information(self, "Резервная копия", "Копия сохранена.")

    def restore(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Выбрать резервную копию", "", "ZIP (*.zip)")
        if not filename:
            return
        answer = QMessageBox.question(
            self, "Восстановление базы",
            "Восстановление заменит текущие записи и учётные записи данными из копии. Продолжить?",
            defaultButton=QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.store.restore(self.account, filename)
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "Восстановление базы", str(error))
        else:
            QMessageBox.information(self, "Восстановление базы", "Копия восстановлена. Войдите в систему заново.")
            self.logout()
