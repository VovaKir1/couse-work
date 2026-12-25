from collections import defaultdict
from datetime import date
from decimal import Decimal
from io import BytesIO
from xml.sax.saxutils import escape

from PyQt6.QtCore import QDate
from PyQt6.QtWidgets import (
    QComboBox, QDateEdit, QFormLayout, QLabel, QMessageBox, QPushButton,
    QVBoxLayout, QWidget, QTableWidget, QTableWidgetItem, QAbstractItemView, QHBoxLayout,
)
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from cards import display_name
from contracts import formatted_date, term_status
from money import format_amount
from pdf_output import export_pdf, register_fonts


REPORTS = (
    ("Реестр договоров", ("Номер", "Страхователь", "Застрахованный", "Программа", "Начало",
                         "Окончание", "Страховая сумма", "Статус"), (0.13, 0.15, 0.16, 0.14, 0.09, 0.09, 0.12, 0.12), (6,)),
    ("Страховые случаи за период", ("№", "Договор", "Дата обращения", "Медорганизация", "Услуга",
                                    "Стоимость", "Оплачено"), (0.05, 0.12, 0.12, 0.24, 0.23, 0.12, 0.12), (5, 6)),
    ("Оплаты по медицинским организациям", ("Медицинская организация", "ИНН", "Оплаченных случаев",
                                            "Сумма оплаты"), (0.45, 0.17, 0.18, 0.20), (2, 3)),
)


def report_data(store, index, start=None, end=None):
    contracts = store.records("contracts")
    if index == 0:
        people = {row["number"]: display_name(row) for row in store.records("people")}
        holders = {row["number"]: display_name(row) for row in store.records("holders")}
        today = date.today()
        rows = [(row["code"], holders[row["holder_id"]], people[row["person_id"]], row["program"],
                 formatted_date(row["start"]), formatted_date(row["end"]), format_amount(row["amount"]),
                 term_status(row, today)) for row in contracts]
        return rows, ""
    cases = sorted((row for row in store.records("cases") if start <= row["date"] <= end),
                   key=lambda row: (row["date"], row["number"]))
    clinics = {row["number"]: row for row in store.records("clinics")}
    if index == 1:
        codes = {row["number"]: row["code"] for row in contracts}
        services = {row["number"]: row["name"] for row in store.records("services")}
        rows = [(str(row["number"]), codes[row["contract_id"]], formatted_date(row["date"]),
                 clinics[row["clinic_id"]]["name"], services[row["service_id"]],
                 format_amount(row["cost"]), format_amount(row["paid"])) for row in cases]
        return rows, f"Стоимость всего: {format_amount(sum(Decimal(row['cost']) for row in cases))}. " \
                     f"Оплачено всего: {format_amount(sum(Decimal(row['paid']) for row in cases))}."

    payments = defaultdict(list)
    for row in cases:
        paid = Decimal(row["paid"])
        if paid > 0:
            payments[row["clinic_id"]].append(paid)
    rows = [(clinics[key]["name"], clinics[key]["inn"], str(len(payments[key])), format_amount(sum(payments[key])))
            for key in sorted(payments, key=lambda key: (clinics[key]["name"].casefold(), clinics[key]["inn"]))]
    return rows, f"Оплачено всего: {format_amount(sum(sum(values) for values in payments.values()))}."


def build_pdf(index, rows, summary, start=None, end=None):
    title, headings, widths, numeric = REPORTS[index]
    register_fonts()
    output = BytesIO()
    document = SimpleDocTemplate(output, pagesize=landscape(A4), title=title,
                                 leftMargin=35, rightMargin=35, topMargin=46, bottomMargin=40)
    ink = colors.HexColor("#222b3b")
    muted = colors.HexColor("#556075")
    body = ParagraphStyle("Cell", fontName="ReportRegular", fontSize=9, leading=12, textColor=ink)
    amount = ParagraphStyle("Amount", parent=body, alignment=TA_RIGHT)
    header = ParagraphStyle("Header", parent=body, fontName="ReportBold", textColor=colors.white)
    heading = ParagraphStyle("Title", parent=body, fontName="ReportBold", fontSize=23, leading=29)
    metadata = ParagraphStyle("Meta", parent=body, fontSize=10, leading=14, textColor=muted)
    story = [Paragraph(title, heading), Spacer(1, 7)]
    if index:
        story.append(Paragraph(f"Период по дате обращения: {formatted_date(start)} - {formatted_date(end)}", metadata))
    story.append(Paragraph(f"Записей: {len(rows)}", metadata))
    if summary:
        story.append(Paragraph(escape(summary), metadata))
    story.append(Spacer(1, 14))
    if rows:
        data = [[Paragraph(value, header) for value in headings]]
        for row in rows:
            data.append([Paragraph(escape(value), amount if col in numeric else body)
                         for col, value in enumerate(row)])
        usable_width = document.width - 12
        scale = usable_width / sum(widths)
        table = LongTable(data, colWidths=[part * scale for part in widths], repeatRows=1, splitInRow=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#364568")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f3f8")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(table)
    else:
        story.append(Paragraph("По выбранным условиям записей нет.", body))

    def page_footer(canvas, doc):
        width, height = doc.pagesize
        canvas.setFont("ReportRegular", 9)
        canvas.setFillColor(muted)
        canvas.drawString(41, height - 31, "Медицинское страхование")
        canvas.drawString(41, 22, date.today().strftime("%d.%m.%Y"))
        canvas.drawRightString(width - 41, 22, f"Страница {doc.page}")

    document.build(story, onFirstPage=page_footer, onLaterPages=page_footer)
    return output.getvalue()


class ReportPage(QWidget):
    def __init__(self, store):
        super().__init__()
        self.store = store
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(14)
        form = QFormLayout()
        toolbar = QHBoxLayout()
        layout.addLayout(toolbar)
        toolbar.addLayout(form, 1)
        self.kind = QComboBox()
        self.kind.addItems([config[0] for config in REPORTS])
        form.addRow("Вид отчёта", self.kind)
        today = QDate.currentDate()
        self.start = QDateEdit(QDate(today.year(), today.month(), 1))
        self.end = QDateEdit(today)
        for caption, widget in (("Дата обращения с", self.start), ("Дата обращения по", self.end)):
            widget.setDisplayFormat("dd.MM.yyyy")
            widget.setCalendarPopup(True)
            form.addRow(caption, widget)
            form.setRowVisible(widget, False)
        self.kind.currentIndexChanged.connect(lambda index: self.show_dates(form, index))
        self.feedback = QLabel()
        self.feedback.setWordWrap(True)
        export = QPushButton("Сохранить PDF")
        export.setObjectName("primary")
        export.clicked.connect(self.export)
        toolbar.addWidget(export)
        self.preview = QTableWidget()
        self.preview.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.preview.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.preview.setAlternatingRowColors(True)
        self.preview.setShowGrid(False)
        self.preview.verticalHeader().hide()
        self.preview.verticalHeader().setDefaultSectionSize(40)
        self.preview.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.preview, 1)
        layout.addWidget(self.feedback)
        self.start.dateChanged.connect(self.refresh)
        self.end.dateChanged.connect(self.refresh)
        self.refresh()

    def show_dates(self, form, index):
        for widget in (self.start, self.end):
            form.setRowVisible(widget, index != 0)
        self.refresh()

    def refresh(self):
        index = self.kind.currentIndex()
        start = self.start.date().toPyDate().isoformat()
        end = self.end.date().toPyDate().isoformat()
        headers = REPORTS[index][1]
        self.preview.setColumnCount(len(headers))
        self.preview.setHorizontalHeaderLabels(headers)
        self.preview.setRowCount(0)
        if index and start > end:
            self.feedback.setText("Проверьте даты начала и окончания периода.")
            return
        rows, summary = report_data(self.store, index, start, end)
        self.preview.setRowCount(len(rows))
        for i, row in enumerate(rows):
            for j, value in enumerate(row):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                self.preview.setItem(i, j, item)
        self.preview.resizeColumnsToContents()
        self.feedback.setText(f"Записей: {len(rows)}    {summary}")

    def export(self):
        self.feedback.clear()
        index = self.kind.currentIndex()
        start = self.start.date().toPyDate().isoformat()
        end = self.end.date().toPyDate().isoformat()
        if index and start > end:
            QMessageBox.warning(self, "Период отчёта", "Конец периода должен быть не раньше начала.")
            return
        count = 0

        def build():
            nonlocal count
            rows, summary = report_data(self.store, index, start, end)
            count = len(rows)
            return build_pdf(index, rows, summary, start, end)

        if export_pdf(self, "Сохранить отчёт", REPORTS[index][0] + ".pdf", build):
            self.feedback.setText(f"Отчёт сохранён. Записей: {count}.")
