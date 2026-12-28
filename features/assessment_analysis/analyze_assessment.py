import json
from pathlib import Path

import pandas as pd


def classify_status(percentage: float, thresholds: dict) -> str:
    """Neutral school-approved categories only."""
    if percentage >= thresholds["strong_min"]:
        return "Strong Performance"
    if percentage >= thresholds["on_track_min"]:
        return "On Track"
    return "Needs Additional Support"


def analyze_assessment(
    class_id: str,
    assessment_id: str,
    assessment_title: str,
    assessment_date: str,
    file_path: str | Path,
    max_marks: float = 10.0,
    enrolled_count: int | None = None,
    thresholds: dict | None = None,
) -> dict:
    """Validate CSV/Excel marks and return structured DRAFT analysis JSON."""
    if thresholds is None:
        thresholds = {"on_track_min": 50.0, "strong_min": 80.0}

    path = Path(file_path)
    if path.suffix.lower() in {".xlsx", ".xls"}:
        df = pd.read_excel(path, dtype={"student_id": str, "student_name": str})
    else:
        df = pd.read_csv(path, dtype={"student_id": str, "student_name": str})

    df.columns = [c.strip().lower() for c in df.columns]
    required = {"student_id", "student_name", "marks"}
    if not required.issubset(set(df.columns)):
        missing = sorted(required - set(df.columns))
        raise ValueError(f"Missing required column(s): {', '.join(missing)}")

    seen_ids = set()
    valid_students = []
    validation_issues = []

    for idx, row in df.iterrows():
        row_num = idx + 2
        sid = str(row["student_id"]).strip() if pd.notna(row["student_id"]) else ""
        name = str(row["student_name"]).strip() if pd.notna(row["student_name"]) else ""
        raw_marks = row["marks"]

        if not sid or not name or pd.isna(raw_marks):
            validation_issues.append(f"Row {row_num}: Missing student_id, student_name, or marks.")
            continue
        if sid in seen_ids:
            validation_issues.append(f"Row {row_num}: Duplicate student_id '{sid}'.")
            continue

        try:
            marks = float(raw_marks)
        except (ValueError, TypeError):
            validation_issues.append(f"Row {row_num}: Invalid marks '{raw_marks}'.")
            continue

        if marks < 0 or marks > max_marks:
            validation_issues.append(f"Row {row_num}: Marks {marks} out of range (0-{max_marks}).")
            continue

        seen_ids.add(sid)
        pct = round((marks / max_marks) * 100, 1)
        valid_students.append({
            "student_id": sid,
            "student_name": name,
            "marks": marks,
            "max_marks": max_marks,
            "percentage": pct,
            "status": classify_status(pct, thresholds),
        })

    assessed = len(valid_students)
    total_scored = round(sum(s["marks"] for s in valid_students), 2)
    total_possible = round(assessed * max_marks, 2)
    avg_marks = round(total_scored / assessed, 2) if assessed else 0.0
    avg_pct = round((total_scored / total_possible) * 100, 1) if total_possible else 0.0

    counts = {
        "Needs Additional Support": sum(1 for s in valid_students if s["status"] == "Needs Additional Support"),
        "On Track": sum(1 for s in valid_students if s["status"] == "On Track"),
        "Strong Performance": sum(1 for s in valid_students if s["status"] == "Strong Performance"),
    }

    return {
        "teacher_approval_required": True,
        "approved_for_official_history": False,
        "class_summary": {
            "class_id": class_id,
            "assessment_id": assessment_id,
            "assessment_title": assessment_title,
            "assessment_date": assessment_date,
            "enrolled_count": enrolled_count if enrolled_count is not None else assessed,
            "assessed_count": assessed,
            "total_marks_scored": total_scored,
            "total_possible_marks": total_possible,
            "average_marks": avg_marks,
            "average_percentage": avg_pct,
            "category_counts": counts,
            "score_distribution": {
                "min_marks": min((s["marks"] for s in valid_students), default=None),
                "max_marks": max((s["marks"] for s in valid_students), default=None),
                "scores": sorted([s["marks"] for s in valid_students]),
            },
            "thresholds_used": thresholds,
        },
        "individual_results": valid_students,
        "validation_issues": validation_issues,
    }


if __name__ == "__main__":
    csv_file = Path(__file__).resolve().parents[2] / "data" / "quiz_marks.csv"
    res = analyze_assessment(
        class_id="GRADE-7-MATH",
        assessment_id="QUIZ-FRACTIONS-01",
        assessment_title="Grade 7 Fractions Quiz",
        assessment_date="2026-12-24",
        file_path=csv_file,
        max_marks=10,
        enrolled_count=5,
    )
    print(json.dumps(res["class_summary"], indent=2))
