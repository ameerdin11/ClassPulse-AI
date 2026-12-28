import json


def compare_progress(prior_assessment: dict, current_assessment: dict) -> dict:
    """Compare prior and current approved results by stable student ID (observed change only)."""
    p_sum = prior_assessment["class_summary"]
    c_sum = current_assessment["class_summary"]

    prior_by_id = {s["student_id"]: s for s in prior_assessment["individual_results"]}
    curr_by_id = {s["student_id"]: s for s in current_assessment["individual_results"]}

    all_ids = sorted(set(prior_by_id) | set(curr_by_id))
    comparisons, missing_prior, missing_curr = [], [], []

    for sid in all_ids:
        old, new = prior_by_id.get(sid), curr_by_id.get(sid)
        if old and new:
            comparisons.append({
                "student_id": sid,
                "student_name": new["student_name"],
                "prior_marks": old["marks"],
                "current_marks": new["marks"],
                "observed_marks_change": round(new["marks"] - old["marks"], 2),
                "prior_status": old["status"],
                "current_status": new["status"],
                "status_changed": old["status"] != new["status"],
            })
        elif new:
            missing_prior.append(sid)
        else:
            missing_curr.append(sid)

    category_changes = {}
    for cat in ["Needs Additional Support", "On Track", "Strong Performance"]:
        old_c = p_sum["category_counts"].get(cat, 0)
        new_c = c_sum["category_counts"].get(cat, 0)
        category_changes[cat] = {
            "prior_count": old_c,
            "current_count": new_c,
            "observed_change_summary": f"{old_c} -> {new_c}",
        }

    return {
        "prior_assessment_id": p_sum["assessment_id"],
        "current_assessment_id": c_sum["assessment_id"],
        "class_average_observed_change": {
            "prior_avg_pct": p_sum["average_percentage"],
            "current_avg_pct": c_sum["average_percentage"],
            "observed_pct_change": round(c_sum["average_percentage"] - p_sum["average_percentage"], 1),
        },
        "category_observed_changes": category_changes,
        "student_comparisons": comparisons,
        "missing_in_prior": missing_prior,
        "missing_in_current": missing_curr,
        "causation_note": (
            "Observed change only. This comparison does NOT prove that any specific "
            "classroom activity or teaching action definitely caused the change."
        ),
        "teacher_approval_required": True,
    }


if __name__ == "__main__":
    demo_prior = {
        "class_summary": {
            "assessment_id": "QUIZ-FRACTIONS-00",
            "average_percentage": 52.0,
            "category_counts": {"Needs Additional Support": 12, "On Track": 6, "Strong Performance": 2},
        },
        "individual_results": [
            {"student_id": "STU-001", "student_name": "Ali", "marks": 3.0, "status": "Needs Additional Support"},
        ],
    }
    demo_curr = {
        "class_summary": {
            "assessment_id": "QUIZ-FRACTIONS-01",
            "average_percentage": 58.0,
            "category_counts": {"Needs Additional Support": 5, "On Track": 10, "Strong Performance": 5},
        },
        "individual_results": [
            {"student_id": "STU-001", "student_name": "Ali", "marks": 4.0, "status": "Needs Additional Support"},
        ],
    }
    print(json.dumps(compare_progress(demo_prior, demo_curr), indent=2))
