import os
from pathlib import Path
from typing import Dict, Any, Optional, List

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    HRFlowable,
)

OUTPUT_DIR = Path(__file__).resolve().parent / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def _get_styles():
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "CPTitle",
        parent=styles["Heading1"],
        fontSize=18,
        textColor=colors.HexColor("#1E3A5F"),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "CPSubtitle",
        parent=styles["Normal"],
        fontSize=10,
        textColor=colors.HexColor("#4B5563"),
        spaceAfter=10,
    )
    heading_style = ParagraphStyle(
        "CPHeading",
        parent=styles["Heading2"],
        fontSize=12,
        textColor=colors.HexColor("#1E3A5F"),
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "CPBody",
        parent=styles["Normal"],
        fontSize=10,
        textColor=colors.HexColor("#1F2937"),
        leading=14,
        spaceAfter=6,
    )
    banner_draft = ParagraphStyle(
        "CPBannerDraft",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#92400E"),
        backColor=colors.HexColor("#FEF3C7"),
        borderPadding=6,
        spaceAfter=10,
    )
    banner_approved = ParagraphStyle(
        "CPBannerApproved",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#065F46"),
        backColor=colors.HexColor("#D1FAE5"),
        borderPadding=6,
        spaceAfter=10,
    )
    return {
        "title": title_style,
        "subtitle": subtitle_style,
        "heading": heading_style,
        "body": body_style,
        "banner_draft": banner_draft,
        "banner_approved": banner_approved,
    }


def _status_banner_text(is_approved: bool) -> str:
    if is_approved:
        return "STATUS: TEACHER APPROVED — Ready for official school records and sharing."
    return (
        "STATUS: DRAFT — Teacher review and approval are mandatory before saving "
        "to official history or sharing this report."
    )


def generate_class_report_pdf(
    summary: Dict[str, Any],
    comparison: Optional[Dict[str, Any]] = None,
    recommendations: Optional[List[str]] = None,
    is_approved: bool = False,
    filename: Optional[str] = None,
) -> str:
    """Generates a Principal-ready Class Performance Report PDF."""
    assessment_id = summary.get("assessment_id", "ASSESSMENT")
    out_name = filename or f"class_report_{assessment_id}.pdf"
    out_path = OUTPUT_DIR / out_name

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        rightMargin=0.65 * inch,
        leftMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
    )
    st = _get_styles()
    story = []

    story.append(Paragraph("ClassPulse AI — Class Performance Report", st["title"]))
    story.append(
        Paragraph(
            f"Class: {summary.get('class_id', 'N/A')} | "
            f"Assessment: {summary.get('assessment_title', 'N/A')} ({assessment_id}) | "
            f"Date: {summary.get('assessment_date', 'N/A')}",
            st["subtitle"],
        )
    )
    banner_style = st["banner_approved"] if is_approved else st["banner_draft"]
    story.append(Paragraph(_status_banner_text(is_approved), banner_style))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#CBD5E1")))

    story.append(Paragraph("1. Overall Class Summary", st["heading"]))
    dist = summary.get("score_distribution", {})
    overview_data = [
        ["Metric", "Value"],
        ["Enrolled Students", str(summary.get("enrolled_count", "N/A"))],
        ["Assessed Students", str(summary.get("assessed_count", "N/A"))],
        [
            "Total Marks Scored",
            f"{summary.get('total_marks_scored', 'N/A')} / {summary.get('total_possible_marks', 'N/A')}",
        ],
        [
            "Class Average",
            f"{summary.get('average_marks', 'N/A')} ({summary.get('average_percentage', 'N/A')}%)",
        ],
        [
            "Score Range (Min - Max)",
            f"{dist.get('min_marks', 'N/A')} - {dist.get('max_marks', 'N/A')}",
        ],
    ]
    overview_table = Table(overview_data, colWidths=[2.6 * inch, 3.8 * inch])
    overview_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("PADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story.append(overview_table)

    story.append(Paragraph("2. Performance Category Counts (Neutral)", st["heading"]))
    counts = summary.get("category_counts", {})
    cat_data = [
        ["Category", "Student Count"],
        ["Needs Additional Support", str(counts.get("Needs Additional Support", 0))],
        ["On Track", str(counts.get("On Track", 0))],
        ["Strong Performance", str(counts.get("Strong Performance", 0))],
    ]
    cat_table = Table(cat_data, colWidths=[3.8 * inch, 2.6 * inch])
    cat_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F766E")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F0FDFA")]),
                ("PADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story.append(cat_table)

    if comparison:
        story.append(Paragraph("3. Prior vs. Current Observed Change", st["heading"]))
        avg_chg = comparison.get("class_average_observed_change", {})
        story.append(
            Paragraph(
                f"Prior Average: {avg_chg.get('prior_avg_pct', 'N/A')}% | "
                f"Current Average: {avg_chg.get('current_avg_pct', 'N/A')}% | "
                f"Observed Change: {avg_chg.get('observed_pct_change', 'N/A')}%",
                st["body"],
            )
        )
        comp_cats = comparison.get("category_observed_changes", {})
        comp_rows = [["Category", "Observed Change"]]
        for label in ["Needs Additional Support", "On Track", "Strong Performance"]:
            comp_rows.append(
                [label, comp_cats.get(label, {}).get("observed_change_summary", "N/A")]
            )
        comp_table = Table(comp_rows, colWidths=[3.8 * inch, 2.6 * inch])
        comp_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("PADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(comp_table)
        story.append(Spacer(1, 6))
        story.append(
            Paragraph(
                comparison.get(
                    "causation_note",
                    "Observed change only. This does NOT prove causation.",
                ),
                st["body"],
            )
        )

    story.append(Paragraph("4. General Teaching Recommendations", st["heading"]))
    recs = recommendations or [
        "Schedule short guided practice sessions for students in the Needs Additional Support category.",
        "Maintain steady pacing and periodic check-ins for students currently On Track.",
        "Offer optional enrichment problems for students demonstrating Strong Performance.",
    ]
    for r in recs:
        story.append(Paragraph(f"• {r}", st["body"]))

    story.append(Spacer(1, 14))
    story.append(
        Paragraph(
            "Note: This report reflects overall assessment marks only. "
            "No topic-wise weakness detection or causation claims are made. "
            "Thresholds used: teacher/school-approved configuration.",
            st["subtitle"],
        )
    )

    doc.build(story)
    return str(out_path)


def generate_student_report_pdf(
    student: Dict[str, Any],
    assessment_meta: Dict[str, Any],
    prior_marks: Optional[float] = None,
    support_note: Optional[str] = None,
    is_approved: bool = False,
    filename: Optional[str] = None,
) -> str:
    """Generates a neutral Individual Student Report PDF."""
    student_id = student.get("student_id", "STU")
    assessment_id = assessment_meta.get("assessment_id", "ASSESSMENT")
    out_name = filename or f"student_report_{student_id}_{assessment_id}.pdf"
    out_path = OUTPUT_DIR / out_name

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        rightMargin=0.65 * inch,
        leftMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
    )
    st = _get_styles()
    story = []

    story.append(Paragraph("ClassPulse AI — Individual Student Report", st["title"]))
    story.append(
        Paragraph(
            f"Student: {student.get('student_name', 'N/A')} ({student_id}) | "
            f"Class: {assessment_meta.get('class_id', 'N/A')}",
            st["subtitle"],
        )
    )
    banner_style = st["banner_approved"] if is_approved else st["banner_draft"]
    story.append(Paragraph(_status_banner_text(is_approved), banner_style))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#CBD5E1")))

    story.append(Paragraph("1. Assessment Result Summary", st["heading"]))
    rows = [
        ["Field", "Details"],
        ["Assessment Title", str(assessment_meta.get("assessment_title", "N/A"))],
        ["Assessment Date", str(assessment_meta.get("assessment_date", "N/A"))],
        [
            "Marks Scored",
            f"{student.get('marks', 'N/A')} / {assessment_meta.get('max_marks', 10)}",
        ],
        ["Percentage", f"{student.get('percentage', 'N/A')}%"],
        ["Status Category", str(student.get("category", "N/A"))],
    ]
    if prior_marks is not None and student.get("marks") is not None:
        diff = round(float(student["marks"]) - float(prior_marks), 2)
        rows.append(["Prior Assessment Marks", str(prior_marks)])
        rows.append(["Observed Change (Marks)", f"{diff:+.2f}"])
    else:
        rows.append(["Prior Assessment Comparison", "Not available (no prior approved record)"])

    tbl = Table(rows, colWidths=[2.6 * inch, 3.8 * inch])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("PADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story.append(tbl)

    story.append(Paragraph("2. Neutral Next-Step Support", st["heading"]))
    default_advice = (
        "Continue regular practice and review the teacher's feedback during the next "
        "classroom check-in. Observed changes do not prove causation by any single activity."
    )
    story.append(Paragraph(support_note or default_advice, st["body"]))

    story.append(Spacer(1, 14))
    story.append(
        Paragraph(
            "Note: Neutral categories only (Needs Additional Support, On Track, Strong Performance). "
            "No topic-wise weakness detection is included in this report.",
            st["subtitle"],
        )
    )

    doc.build(story)
    return str(out_path)


if __name__ == "__main__":
    sample_summary = {
        "class_id": "GRADE-7-MATH",
        "assessment_id": "QUIZ-FRACTIONS-01",
        "assessment_title": "Grade 7 Fractions Quiz",
        "assessment_date": "2026-12-24",
        "enrolled_count": 5,
        "assessed_count": 5,
        "total_marks_scored": 29.0,
        "total_possible_marks": 50,
        "average_marks": 5.8,
        "average_percentage": 58.0,
        "category_counts": {
            "Needs Additional Support": 2,
            "On Track": 1,
            "Strong Performance": 2,
        },
        "score_distribution": {"min_marks": 3.0, "max_marks": 9.0, "scores": [3.0, 4.0, 5.0, 8.0, 9.0]},
    }
    sample_comparison = {
        "class_average_observed_change": {
            "prior_avg_pct": 52.0,
            "current_avg_pct": 58.0,
            "observed_pct_change": 6.0,
        },
        "category_observed_changes": {
            "Needs Additional Support": {"observed_change_summary": "12 -> 5"},
            "On Track": {"observed_change_summary": "6 -> 10"},
            "Strong Performance": {"observed_change_summary": "2 -> 5"},
        },
        "causation_note": (
            "Observed change only. This comparison does NOT prove that any specific "
            "classroom activity or teaching action definitely caused the change."
        ),
    }
    class_pdf = generate_class_report_pdf(sample_summary, sample_comparison, is_approved=False)
    student_pdf = generate_student_report_pdf(
        student={
            "student_id": "STU-001",
            "student_name": "Ali",
            "marks": 4.0,
            "percentage": 40.0,
            "category": "Needs Additional Support",
        },
        assessment_meta={
            "class_id": "GRADE-7-MATH",
            "assessment_id": "QUIZ-FRACTIONS-01",
            "assessment_title": "Grade 7 Fractions Quiz",
            "assessment_date": "2026-12-24",
            "max_marks": 10,
        },
        prior_marks=3.0,
        is_approved=False,
    )
    print("Generated Class Report:", class_pdf)
    print("Generated Student Report:", student_pdf)
