"""
Portfolio PDF Generator — saved work and historical learning records.
"""
import io
from datetime import date, datetime
from typing import Optional
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable,
)

INK    = colors.HexColor("#2C2318")
PARA   = colors.HexColor("#9A3F4A")
ACCENT = colors.HexColor("#BD6809")


def _paragraph_text(value) -> str:
    # ReportLab Paragraph accepts markup; treat all learner/source text literally.
    return escape(str(value or "")).replace("\r\n", "\n").replace("\r", "\n").replace("\n", "<br/>")


def build_mastery_portfolio_pdf(
    student: dict,
    portfolio_items: list[dict],
    school_name: str = "Dear Adeline Classical Academy",
    school_address: str = "Oklahoma",
    generated_date: Optional[datetime] = None,
) -> bytes:
    """
    Generate a portfolio PDF showcasing saved work and historical records.

    Args:
        student: Dict with keys: name, id, gradeLevel
        portfolio_items: List of dicts with keys:
            - title (str): What the student made/accomplished
            - category (str): Track name (e.g., "Creation Science", "Creative Economy")
            - description (str): Student's reflection or narrative
            - dateCompleted (str or datetime): When it was completed
            - proofUrl (str, optional): Link to evidence (portfolio site, photo, etc.)
            - impact (str, optional): Why this matters (real-world application)
        school_name: School name for header
        school_address: School location for header
        generated_date: PDF generation timestamp

    Returns:
        bytes: PDF file content
    """
    generated_date = generated_date or datetime.now()
    buf = io.BytesIO()

    doc = SimpleDocTemplate(buf, pagesize=LETTER,
        leftMargin=1.0*inch, rightMargin=1.0*inch,
        topMargin=1.0*inch, bottomMargin=0.75*inch)

    story = []

    title_style = ParagraphStyle("Title", fontName="Times-Bold", fontSize=16,
        textColor=INK, spaceAfter=2, alignment=1)
    sub_title_style = ParagraphStyle("SubTitle", fontName="Times-Roman", fontSize=11,
        textColor=INK, spaceAfter=1, alignment=1)
    section_style = ParagraphStyle("Section", fontName="Times-Bold", fontSize=11,
        textColor=PARA, spaceBefore=12, spaceAfter=6)
    body_style = ParagraphStyle("Body", fontName="Times-Roman", fontSize=10,
        textColor=INK, spaceAfter=4, leading=12)
    small_style = ParagraphStyle("Small", fontName="Times-Roman", fontSize=9,
        textColor=INK, spaceAfter=2, leading=10)
    italic_style = ParagraphStyle("Italic", fontName="Times-Italic", fontSize=9,
        textColor=INK, spaceAfter=2, leading=10)
    category_style = ParagraphStyle("Category", fontName="Times-Italic", fontSize=9,
        textColor=PARA, spaceAfter=2)

    # Header
    story.append(Paragraph(_paragraph_text(school_name), title_style))
    story.append(Paragraph(_paragraph_text(school_address), sub_title_style))
    story.append(Spacer(1, 0.15*inch))
    story.append(HRFlowable(width="100%", thickness=2, color=PARA))
    story.append(Spacer(1, 0.15*inch))

    # Student info
    student_info = [
        ["Student Name:", Paragraph(_paragraph_text(student.get("name")), body_style)],
        ["Student ID:", Paragraph(_paragraph_text(str(student.get("id") or "")[:8]), body_style)],
        ["Grade Level:", Paragraph(_paragraph_text(student.get("gradeLevel")), body_style)],
        ["Generated:", generated_date.strftime("%B %d, %Y")],
    ]
    info_table = Table(student_info, colWidths=[1.5*inch, 3.5*inch])
    info_table.setStyle(TableStyle([
        ("ALIGN", (0,0), (0,-1), "RIGHT"), ("ALIGN", (1,0), (1,-1), "LEFT"),
        ("FONTNAME", (0,0), (0,-1), "Times-Bold"), ("FONTSIZE", (0,0), (-1,-1), 10),
        ("TEXTCOLOR", (0,0), (-1,-1), INK),
        ("TOPPADDING", (0,0), (-1,-1), 3), ("BOTTOMPADDING", (0,0), (-1,-1), 3),
    ]))
    story.append(info_table)
    story.append(Spacer(1, 0.2*inch))

    # Portfolio intro
    story.append(Paragraph("LEARNING PORTFOLIO", section_style))
    story.append(Paragraph(
        "Saved learning evidence, project records, recorded activities and reading history. "
        "Saved work and reading completion are not by themselves proof of mastery or course credit. "
        "Review approved course awards in the academic transcript.",
        italic_style))
    story.append(Spacer(1, 0.15*inch))

    # Filter portfolio items
    if not portfolio_items:
        story.append(Paragraph("No portfolio items to display.", body_style))
        doc.build(story)
        buf.seek(0)
        return buf.read()

    # Portfolio items
    for idx, item in enumerate(portfolio_items, 1):
        # Item header with title and category
        title_text = item.get("title", "Untitled")
        category_text = item.get("category", "")

        story.append(Paragraph(f"{idx}. {_paragraph_text(title_text)}", body_style))
        if category_text:
            story.append(Paragraph(f"Track: {_paragraph_text(category_text)}", category_style))

        # Metadata row
        completed = item.get("dateCompleted")
        if isinstance(completed, str):
            try:
                completed = datetime.fromisoformat(completed.replace("Z", "+00:00"))
            except (ValueError, TypeError):
                completed = None
        date_str = completed.strftime("%B %d, %Y") if isinstance(completed, (date, datetime)) else "—"

        metadata = [
            ["Recorded date:", date_str],
        ]
        if item.get("proofUrl"):
            metadata.append(["Evidence:", Paragraph(_paragraph_text(item["proofUrl"]), small_style)])

        if metadata:
            meta_table = Table(metadata, colWidths=[1.5*inch, 3.5*inch])
            meta_table.setStyle(TableStyle([
                ("ALIGN", (0,0), (0,-1), "RIGHT"), ("ALIGN", (1,0), (1,-1), "LEFT"),
                ("FONTNAME", (0,0), (0,-1), "Times-Bold"), ("FONTSIZE", (0,0), (-1,-1), 9),
                ("TEXTCOLOR", (0,0), (-1,-1), INK),
                ("TOPPADDING", (0,0), (-1,-1), 2), ("BOTTOMPADDING", (0,0), (-1,-1), 2),
            ]))
            story.append(meta_table)

        if item.get("status"):
            story.append(Paragraph(f"<b>Record status:</b> {_paragraph_text(item['status'])}", body_style))
        if item.get("artifactDescription"):
            story.append(Paragraph(f"<b>Artifact:</b> {_paragraph_text(item['artifactDescription'])}", small_style))
        if item.get("attachmentCount"):
            story.append(Paragraph(
                f"Linked materials: {int(item['attachmentCount'])}. See the authenticated portfolio for access.",
                small_style,
            ))

        # Description
        description = item.get("description", "")
        if description:
            story.append(Paragraph("<b>Student Reflection:</b>", small_style))
            story.append(Paragraph(_paragraph_text(description), small_style))

        if item.get("reviewMessage"):
            story.append(Paragraph("<b>Review note:</b>", small_style))
            story.append(Paragraph(_paragraph_text(item["reviewMessage"]), small_style))
        for next_step in item.get("nextSteps") or []:
            story.append(Paragraph(f"<b>Next step:</b> {_paragraph_text(next_step)}", small_style))

        # Recorded metadata / impact (not a new credit award)
        impact = item.get("impact", "")
        if impact:
            story.append(Paragraph("<b>Recorded detail:</b>", small_style))
            story.append(Paragraph(_paragraph_text(impact), small_style))

        story.append(Spacer(1, 0.1*inch))

    story.append(Spacer(1, 0.15*inch))

    # Portfolio seal
    story.append(HRFlowable(width="100%", thickness=0.5, color=ACCENT))
    story.append(Spacer(1, 0.08*inch))
    story.append(Paragraph("RECORD SCOPE",
        ParagraphStyle("Seal", fontName="Times-Bold", fontSize=10, textColor=ACCENT)))
    story.append(Paragraph(
        "This export preserves learning records for review; it does not certify mastery, "
        "graduation eligibility or external credit equivalency. The official transcript "
        "separately records sealed parent-approved course awards.",
        italic_style))
    story.append(Spacer(1, 0.4*inch))

    sig_table = Table(
        [["_____________________", "", "_____________________"],
         ["Parent/Guardian", "", "Date"]],
        colWidths=[2.0*inch, 1.0*inch, 2.0*inch])
    sig_table.setStyle(TableStyle([
        ("ALIGN", (0,0), (-1,-1), "CENTER"), ("FONTSIZE", (0,0), (-1,-1), 9),
    ]))
    story.append(sig_table)

    doc.build(story)
    buf.seek(0)
    return buf.read()

