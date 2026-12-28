import base64
from datetime import date, timedelta
import pandas as pd
import sys
from pathlib import Path

try:
    from mcp.server.mcpserver import MCPServer
except ModuleNotFoundError as exc:
    if exc.name != "mcp.server.mcpserver":
        raise
    from mcp.server.fastmcp import FastMCP as MCPServer

from sqlalchemy import select

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.lesson_pdf import generate_lesson_pdf
from backend.database import (
    ApprovedHistory,
    Assessment,
    AssessmentResult,
    SessionLocal,
    Student,
)
from features.assessment_analysis.analyze_assessment import analyze_assessment
from features.progress_comparison.compare_progress import compare_progress

mcp = MCPServer("ClassPulseAI-Tools")



@mcp.tool()
def analyze_assessment_file(
    class_id: str,
    assessment_id: str,
    assessment_title: str,
    assessment_date: str,
    file_path: str,
    max_marks: float = 10.0,
    enrolled_count: int = 5,
    on_track_min: float = 50.0,
    strong_min: float = 80.0,
) -> dict:
    """Validate a CSV/Excel marks file and return DRAFT analysis using neutral categories only."""
    return analyze_assessment(
        class_id=class_id,
        assessment_id=assessment_id,
        assessment_title=assessment_title,
        assessment_date=assessment_date,
        file_path=file_path,
        max_marks=max_marks,
        enrolled_count=enrolled_count,
        thresholds={"on_track_min": on_track_min, "strong_min": strong_min},
    )


@mcp.tool()
def get_approved_history() -> list[dict]:
    """Read-only list of teacher-approved assessments stored in PostgreSQL."""
    with SessionLocal() as db:
        rows = db.execute(select(ApprovedHistory).order_by(ApprovedHistory.approved_at.desc())).scalars().all()
        return [
            {
                "assessment_id": r.assessment_id,
                "approved_by": r.approved_by,
                "approved_at": r.approved_at.isoformat() if r.approved_at else None,
                "average_marks": r.average_marks,
                "average_percentage": r.average_percentage,
                "needs_support_count": r.needs_support_count,
                "on_track_count": r.on_track_count,
                "strong_count": r.strong_count,
            }
            for r in rows
        ]


def _load_approved_snapshot(db, assessment_id: str) -> dict:
    hist = db.execute(
        select(ApprovedHistory).where(ApprovedHistory.assessment_id == assessment_id)
    ).scalar_one_or_none()
    if not hist:
        raise ValueError(f"Approved history not found for assessment_id='{assessment_id}'.")

    assessment = db.get(Assessment, assessment_id)
    results = db.execute(
        select(AssessmentResult, Student)
        .join(Student, AssessmentResult.student_id == Student.student_id)
        .where(AssessmentResult.assessment_id == assessment_id)
    ).all()

    return {
        "class_summary": {
            "assessment_id": assessment_id,
            "class_id": assessment.class_id if assessment else "Unknown",
            "average_percentage": hist.average_percentage,
            "category_counts": {
                "Needs Additional Support": hist.needs_support_count,
                "On Track": hist.on_track_count,
                "Strong Performance": hist.strong_count,
            },
        },
        "individual_results": [
            {
                "student_id": r.student_id,
                "student_name": s.full_name,
                "marks": r.marks,
                "percentage": r.percentage,
                "status": r.status,
            }
            for r, s in results
        ],
    }


@mcp.tool()
def compare_approved_assessments(prior_assessment_id: str, current_assessment_id: str) -> dict:
    """Compare two teacher-approved assessments from PostgreSQL (observed change only)."""
    with SessionLocal() as db:
        prior = _load_approved_snapshot(db, prior_assessment_id)
        current = _load_approved_snapshot(db, current_assessment_id)
    return compare_progress(prior, current)


@mcp.tool()
def get_teacher_schedule(
    days: int = 7,
    start_date: str | None = None,
    class_name: str | None = None,
) -> dict:
    """Return upcoming classes for a date range, optionally filtered by class name.
    start_date is YYYY-MM-DD and defaults to today.
    """
    schedule_path = PROJECT_ROOT / "data" / "class_schedule.csv"
    if not schedule_path.exists():
        return {"error": "Schedule file not found.", "expected_path": str(schedule_path), "classes": []}
    try:
        start = date.fromisoformat(start_date) if start_date else date.today()
    except ValueError:
        return {"error": f"Invalid start_date '{start_date}'. Use YYYY-MM-DD format.", "classes": []}

    days_clean = max(1, int(days))
    end = start + timedelta(days=days_clean - 1)
    df = pd.read_csv(schedule_path)
    df["date"] = pd.to_datetime(df["date"]).dt.date
    mask = (df["date"] >= start) & (df["date"] <= end)
    if class_name:
        mask &= df["class_name"].astype(str).str.contains(class_name.strip(), case=False, na=False)
    upcoming = df.loc[mask].sort_values(["date", "start_time"])
    classes = [
        {
            "date": row["date"].isoformat(),
            "day": str(row.get("day", "")),
            "start_time": str(row.get("start_time", "")),
            "end_time": str(row.get("end_time", "")),
            "class_name": str(row.get("class_name", "")),
            "subject": str(row.get("subject", "")),
            "room": str(row.get("room", "")),
        }
        for _, row in upcoming.iterrows()
    ]
    return {
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "days_requested": days_clean,
        "total_classes": len(classes),
        "classes": classes,
        "message": f"{len(classes)} class(es) scheduled." if classes else "No classes found between start_date and end_date.",
    }


@mcp.tool()
def generate_lesson_plan_pdf(content: str) -> dict:
    """Convert complete lesson plan text to PDF for the client.
    Pass the full lesson, not a file path. Never print Base64 or invent a download URL.
    """
    if not content.strip():
        return {"success": False, "message": "Lesson plan content is empty."}
    pdf_bytes = generate_lesson_pdf(content)
    return {
        "success": True,
        "filename": "ClassPulse_Lesson_Plan.pdf",
        "mime_type": "application/pdf",
        "pdf_base64": base64.b64encode(pdf_bytes).decode("ascii"),
    }


if __name__ == "__main__":
    mcp.run()
