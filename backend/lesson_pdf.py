from io import BytesIO
from html import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.colors import HexColor
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer
)


def generate_lesson_pdf(content: str) -> bytes:
    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        title="ClassPulse AI - Lesson Plan",
        rightMargin=40,
        leftMargin=40,
        topMargin=40,
        bottomMargin=40
    )

    styles = getSampleStyleSheet()

    title_style = styles["Title"]
    title_style.textColor = HexColor("#2563EB")

    body_style = styles["BodyText"]
    body_style.fontSize = 11
    body_style.leading = 16

    elements = [
        Paragraph("ClassPulse AI", title_style),
        Spacer(1, 10),
        Paragraph("Lesson Plan", styles["Heading2"]),
        Spacer(1, 15)
    ]

    for line in content.splitlines():
        if line.strip():
            elements.append(
                Paragraph(escape(line), body_style)
            )
        else:
            elements.append(Spacer(1, 8))

    doc.build(elements)

    return buffer.getvalue()