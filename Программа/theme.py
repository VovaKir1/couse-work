from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QFrame


STYLE = """
QWidget { color: #242a36; font: 14px "Segoe UI"; selection-background-color: #44557a; selection-color: white; }
QMainWindow, QWidget#page, QDialog { background: #f1f3f7; }
QFrame#card, QFrame#surface { background: white; border: 1px solid #dfe3eb; border-radius: 15px; }
QFrame#rail { background: #20232c; }
QLabel#brand { color: #ffffff; font-size: 16px; font-weight: 600; }
QLabel#coverTitle { color: white; font-size: 29px; font-weight: 600; }
QLabel#title { font-size: 25px; font-weight: 650; color: #191f2a; }
QLabel#muted { color: #616b7c; font-size: 13px; }
QLabel#profile { font-weight: 600; }
QLabel#avatar { background: #e0e5f0; border-radius: 19px; color: #3a4765; font-weight: 650; }
QLabel#error { color: #ac3447; }
QLineEdit, QComboBox, QDateEdit {
    background: white; border: 1px solid #cfd5df; border-radius: 7px;
    padding: 6px 9px; min-height: 21px; color: #202632;
}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus { border-color: #556b99; background: #fbfcff; }
QLineEdit:disabled, QComboBox:disabled, QDateEdit:disabled { background: #e9ecf1; color: #596376; }
QComboBox QAbstractItemView { background: white; color: #242a36; selection-background-color: #435174; }
QPushButton { background: white; border: 1px solid #cfd5df; border-radius: 7px; padding: 7px 13px; min-height: 19px; }
QPushButton:hover { background: #f0f3f9; border-color: #aeb8cb; }
QPushButton:focus { border-color: #526a9d; }
QPushButton:pressed { background: #e0e6f1; }
QPushButton:disabled { color: #838b9a; border-color: #e3e6ec; background: #f6f7f9; }
QPushButton#primary, QDialogButtonBox QPushButton:default {
    background: #364568; border-color: #364568; color: white; font-weight: 600;
}
QPushButton#primary:hover, QDialogButtonBox QPushButton:default:hover { background: #485c88; }
QPushButton#primary:pressed { background: #263552; }
QPushButton#section { color: #cdd1dc; background: transparent; border: 1px solid transparent;
    text-align: left; padding: 10px 12px; border-radius: 8px; }
QPushButton#section:hover { background: #2e3442; color: white; }
QPushButton#section:checked { background: #404b63; color: white; font-weight: 600; }
QPushButton#section:focus { border-color: #7d8aa6; }
QTabWidget::pane { border: none; background: white; }
QTabBar::tab { background: white; color: #626d80; padding: 10px 15px; border-bottom: 2px solid #e8ebf1; }
QTabBar::tab:selected { color: #283758; font-weight: 600; border-bottom-color: #425781; }
QTabBar::tab:hover { background: #f4f6fb; }
QTableWidget { background: white; alternate-background-color: #f8f9fc; border: 1px solid #e3e7ed;
    border-radius: 7px; gridline-color: #e6e9ef; selection-background-color: #dfe6f5; selection-color: #172748; }
QTableWidget::item { padding: 0px 5px; }
QTableWidget::item:hover:!selected { background: #edf1f8; }
QHeaderView::section { background: #eef1f6; color: #48556d; padding: 10px 7px; font-size: 13px;
    border: none; border-bottom: 1px solid #dfe4ed; font-weight: 600; }
QScrollBar:vertical { width: 12px; background: #f6f7fa; }
QScrollBar:horizontal { height: 12px; background: #f6f7fa; }
QScrollBar::handle { background: #b8c0ce; border-radius: 4px; margin: 2px; min-height: 24px; min-width: 24px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QToolTip { color: white; background: #242a36; padding: 5px; border: none; }
"""


def icon(name, size=20, color="#e2e7f2"):
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size / 12, size / 12)
    painter.setPen(QPen(QColor(color), 1.65, Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    if name == "brand":
        painter.setBrush(QColor("#405377"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(QRectF(0, 0, 24, 24), 6, 6)
        painter.setBrush(QColor("white"))
        painter.drawRoundedRect(QRectF(10, 5, 4, 14), 1, 1)
        painter.drawRoundedRect(QRectF(5, 10, 14, 4), 1, 1)
    elif name == "people":
        painter.drawRoundedRect(QRectF(2, 4, 20, 16), 3, 3)
        painter.drawEllipse(QPointF(8, 10), 2, 2)
        painter.drawArc(QRectF(4, 14, 8, 6), 15 * 16, 150 * 16)
        painter.drawLine(15, 9, 19, 9)
        painter.drawLine(15, 13, 18, 13)
    elif name == "contracts":
        painter.drawRoundedRect(QRectF(5, 2, 14, 20), 2, 2)
        for y in (7, 11, 15):
            painter.drawLine(9, y, 15 if y < 15 else 13, y)
    elif name == "cases":
        painter.drawRoundedRect(QRectF(2, 7, 20, 14), 3, 3)
        painter.drawRoundedRect(QRectF(8, 3, 8, 4), 1, 1)
        painter.drawLine(9, 14, 15, 14)
        painter.drawLine(12, 11, 12, 17)
    elif name == "catalogs":
        for x in (3, 14):
            for y in (3, 14):
                painter.drawRoundedRect(QRectF(x, y, 7, 7), 1.5, 1.5)
    elif name == "reports":
        painter.drawLine(3, 20, 21, 20)
        for x, y in ((6, 12), (12, 5), (18, 9)):
            painter.drawLine(x, 17, x, y)
    elif name == "users":
        painter.drawEllipse(QPointF(12, 7), 4, 4)
        painter.drawArc(QRectF(4, 14, 16, 13), 0, 180 * 16)
    elif name == "backups":
        painter.drawEllipse(QRectF(4, 3, 16, 6))
        for y in (9, 15):
            painter.drawArc(QRectF(4, y, 16, 6), 0, -180 * 16)
        for x in (4, 20):
            painter.drawLine(x, 6, x, 18)
    painter.end()
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)


class LoginCover(QFrame):
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width, height = self.width(), self.height()
        gradient = QLinearGradient(0, 0, width, height)
        gradient.setColorAt(0, QColor("#20232c"))
        gradient.setColorAt(1, QColor("#414e6c"))
        painter.setBrush(gradient)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(self.rect(), 14, 14)
        painter.setClipPath(self.cover_path())
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for i in range(32):
            offset = i * 5
            curve = QPainterPath(QPointF(-5, height * .63 + offset))
            curve.cubicTo(width * .36, height * .91 + offset, width * .7,
                          height * .35 + offset * 1.8, width + 10, height * .58 + offset)
            painter.setPen(QPen(QColor(193, 207, 238, 70), 1))
            painter.drawPath(curve)
        painter.end()

    def cover_path(self):
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), 14, 14)
        return path
