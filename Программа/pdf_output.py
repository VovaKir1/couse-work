import os
from pathlib import Path

from PyQt6.QtCore import QIODevice, QSaveFile
from PyQt6.QtWidgets import QFileDialog, QMessageBox
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont


def register_fonts():
    fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    for family, filename in (("ReportRegular", "arial.ttf"), ("ReportBold", "arialbd.ttf")):
        if family not in pdfmetrics.getRegisteredFontNames():
            path = fonts / filename
            if not path.is_file():
                raise OSError("Для PDF нужен системный шрифт Arial.")
            pdfmetrics.registerFont(TTFont(family, str(path)))


def export_pdf(parent, title, filename, build):
    name, _ = QFileDialog.getSaveFileName(parent, title, filename, "PDF (*.pdf)")
    if not name:
        return False
    if not name.lower().endswith(".pdf"):
        name += ".pdf"
        if Path(name).exists() and QMessageBox.question(
                parent, title, f"Заменить файл «{Path(name).name}»?",
                defaultButton=QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return False
    try:
        content = build()
        target = QSaveFile(name)
        if not target.open(QIODevice.OpenModeFlag.WriteOnly):
            raise OSError(target.errorString())
        if target.write(content) != len(content) or not target.commit():
            raise OSError(target.errorString())
    except Exception as error:
        QMessageBox.warning(parent, "Ошибка экспорта", f"Не удалось сохранить PDF. {error}")
        return False
    return True
