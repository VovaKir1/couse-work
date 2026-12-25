from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from pdf_output import register_fonts


def build_policy(code, fields):
    register_fonts()
    output = BytesIO()
    title = "Полис добровольного медицинского страхования"
    doc = SimpleDocTemplate(output, pagesize=A4, title=f"{title} № {code}",
                            leftMargin=47, rightMargin=47, topMargin=57, bottomMargin=48)
    dark = colors.HexColor("#222b3b")
    accent = colors.HexColor("#364568")
    muted = colors.HexColor("#556075")
    body = ParagraphStyle("PolicyBody", fontName="ReportRegular", fontSize=11, leading=15, textColor=dark)
    brand = ParagraphStyle("PolicyBrand", parent=body, fontName="ReportBold", textColor=accent,
                           fontSize=10, leading=13)
    heading = ParagraphStyle("PolicyTitle", parent=body, fontName="ReportBold", fontSize=25, leading=30)
    number = ParagraphStyle("PolicyNumber", parent=body, fontName="ReportBold",
                            fontSize=16, leading=22, textColor=colors.white)
    label = ParagraphStyle("PolicyLabel", parent=body, textColor=muted)
    width = doc.width - 12
    band = Table([[Paragraph(f"Полис № {escape(code)}", number)]], colWidths=[width])
    band.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), accent),
        ("LEFTPADDING", (0, 0), (-1, -1), 14),
        ("TOPPADDING", (0, 0), (-1, -1), 11),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 11),
    ]))
    details = Table([[Paragraph(caption, label), Paragraph(escape(value), body)]
                     for caption, value in fields], colWidths=[135, width - 135])
    details.setStyle(TableStyle([
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.HexColor("#f1f3f8"), colors.white]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    story = [
        Paragraph("Медицинское страхование", brand),
        Spacer(1, 13),
        Paragraph(title, heading),
        Spacer(1, 22),
        band,
        Spacer(1, 15),
        details,
    ]
    doc.build(story)
    return output.getvalue()
