import sys
import tempfile
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import select, text

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.database import (
    ApprovedHistory,
    Assessment,
    AssessmentResult,
    SessionLocal,
    Student,
    TeachingAction,
    init_db,
)
from features.assessment_analysis.analyze_assessment import analyze_assessment
from features.progress_comparison.compare_progress import compare_progress

app = FastAPI(
    title="ClassPulse AI API",
    description="Backend API connecting Streamlit, PostgreSQL (pgAdmin), Python tools, and Microsoft Foundry.",
    version="2.0.0",
)

init_db()


class ApprovePayload(BaseModel):
    analysis: dict
    approved_by: str
    teaching_action_note: str = ""


class ComparePayload(BaseModel):
    prior_assessment_id: str
    current_assessment_id: str


@app.get("/api/health")
def health_check():
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected", "service": "ClassPulse AI v2"}


@app.post("/api/assessments/analyze")
async def analyze_upload(
    class_id: str = Form(...),
    assessment_id: str = Form(...),
    assessment_title: str = Form(...),
    assessment_date: str = Form(...),
    max_marks: float = Form(10.0),
    enrolled_count: int = Form(5),
    on_track_min: float = Form(50.0),
    strong_min: float = Form(80.0),
    file: UploadFile = File(...),
):
    suffix = Path(file.filename or "marks.csv").suffix or ".csv"
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(await file.read())
        tmp_path = Path(tmp.name)
    try:
        return analyze_assessment(
            class_id=class_id,
            assessment_id=assessment_id,
            assessment_title=assessment_title,
            assessment_date=assessment_date,
            file_path=tmp_path,
            max_marks=max_marks,
            enrolled_count=enrolled_count,
            thresholds={"on_track_min": on_track_min, "strong_min": strong_min},
        )
    finally:
        tmp_path.unlink(missing_ok=True)


@app.post("/api/assessments/approve")
def approve_assessment(payload: ApprovePayload):
    summary = payload.analysis["class_summary"]
    results = payload.analysis["individual_results"]
    counts = summary["category_counts"]

    with SessionLocal() as db:
        existing = db.execute(
            select(ApprovedHistory).where(
                ApprovedHistory.assessment_id == summary["assessment_id"]
            )
        ).scalar_one_or_none()
        if existing:
            raise HTTPException(
                status_code=409,
                detail=f"Assessment '{summary['assessment_id']}' is already approved in official history.",
            )

        assessment = Assessment(
            assessment_id=summary["assessment_id"],
            class_id=summary["class_id"],
            title=summary["assessment_title"],
            assessment_date=summary["assessment_date"],
            max_marks=results[0]["max_marks"] if results else 10.0,
            enrolled_count=summary["enrolled_count"],
        )
        db.merge(assessment)

        for s in results:
            db.merge(
                Student(
                    student_id=s["student_id"],
                    full_name=s["student_name"],
                    class_id=summary["class_id"],
                )
            )
        db.flush()  # Parent Assessment aur Students pehle PostgreSQL mein save honge

        for s in results:
            db.add(
                AssessmentResult(
                    assessment_id=summary["assessment_id"],
                    student_id=s["student_id"],
                    marks=s["marks"],
                    percentage=s["percentage"],
                    status=s["status"],
                )
            )

        db.add(
            ApprovedHistory(
                assessment_id=summary["assessment_id"],
                approved_by=payload.approved_by.strip() or "Teacher",
                average_marks=summary["average_marks"],
                average_percentage=summary["average_percentage"],
                needs_support_count=counts["Needs Additional Support"],
                on_track_count=counts["On Track"],
                strong_count=counts["Strong Performance"],
            )
        )

        if payload.teaching_action_note.strip():
            db.add(
                TeachingAction(
                    assessment_id=summary["assessment_id"],
                    action_note=payload.teaching_action_note.strip(),
                )
            )

        db.commit()

    return {"status": "approved_and_saved", "assessment_id": summary["assessment_id"]}


@app.get("/api/history")
def list_history():
    with SessionLocal() as db:
        rows = (
            db.execute(select(ApprovedHistory).order_by(ApprovedHistory.approved_at.desc()))
            .scalars()
            .all()
        )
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


def _load_snapshot(db, assessment_id: str) -> dict:
    hist = db.execute(
        select(ApprovedHistory).where(ApprovedHistory.assessment_id == assessment_id)
    ).scalar_one_or_none()
    if not hist:
        raise HTTPException(
            status_code=404, detail=f"Approved assessment '{assessment_id}' not found."
        )
    rows = db.execute(
        select(AssessmentResult, Student)
        .join(Student, AssessmentResult.student_id == Student.student_id)
        .where(AssessmentResult.assessment_id == assessment_id)
    ).all()
    return {
        "class_summary": {
            "assessment_id": assessment_id,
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
            for r, s in rows
        ],
    }


@app.post("/api/progress/compare")
def compare_assessments(payload: ComparePayload):
    with SessionLocal() as db:
        prior = _load_snapshot(db, payload.prior_assessment_id)
        current = _load_snapshot(db, payload.current_assessment_id)
    return compare_progress(prior, current)
