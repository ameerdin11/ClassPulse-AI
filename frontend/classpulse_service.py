"""Keep ClassPulse's FastAPI, Foundry, approval and PDF work on the Python side."""

import base64
import json
import logging
import math
import re
from xml.sax.saxutils import escape
import os
import uuid
from datetime import date
from pathlib import Path

import requests

PROJECT = Path(__file__).resolve().parents[1]
API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
META = ("class_id", "assessment_id", "assessment_title", "assessment_date")
GROUPS = ("Needs Additional Support", "On Track", "Strong Performance")
LOG = logging.getLogger("classpulse.frontend")


class Notice(Exception):
    """A user-facing validation or service message."""


def required(obj, key):
    value = str(obj.get(key) or "").strip()
    if not value:
        raise Notice("Enter a value for " + key.replace("_", " ") + ".")
    return value


def health():
    try:
        return requests.get(f"{API_BASE_URL}/api/health", timeout=3).status_code == 200
    except requests.RequestException:
        return False


def api(model, route, *, timeout=15, **kwargs):
    url = f"{API_BASE_URL}/api/{route}"
    try:
        response = (
            requests.post(url, timeout=timeout, **kwargs)
            if kwargs
            else requests.get(url, timeout=timeout)
        )
    except requests.RequestException as exc:
        model["online"] = False
        suffix = (
            " Check history before trying to approve again."
            if route == "assessments/approve"
            else ""
        )
        raise Notice(
            "Could not reach FastAPI. Check the server and API_BASE_URL." + suffix
        ) from exc
    model["online"] = True
    if not response.ok:
        try:
            detail = response.json().get("detail")
            if isinstance(detail, list):
                detail = " ".join(str(x.get("msg", "")) for x in detail if isinstance(x, dict))
        except (ValueError, AttributeError):
            detail = None
        message = (
            detail[:400]
            if isinstance(detail, str) and detail
            else "Check the submitted data and try again."
        )
        raise Notice(f"API error ({response.status_code}). {message}")
    if route == "assessments/approve":
        return None
    try:
        return response.json()
    except ValueError as exc:
        raise Notice("FastAPI returned an unreadable response.") from exc


def unwrap_analysis(payload):
    if not isinstance(payload, dict):
        return {}
    for item in [payload] + [
        payload.get(k) for k in ("class_summary", "analysis", "summary", "data", "result")
    ]:
        if isinstance(item, dict) and ("assessed_count" in item or "category_counts" in item):
            return item
    return {}


def analyze(model, payload):
    metadata = {k: required(payload, k) for k in META}
    try:
        date.fromisoformat(metadata["assessment_date"])
    except ValueError as exc:
        raise Notice("Choose a valid assessment date.") from exc
    try:
        maximum = float(payload.get("max_marks", 10))
        enrolled = int(payload.get("enrolled_count", 5))
        lower = float(payload.get("on_track_min", 50))
        upper = float(payload.get("strong_min", 80))
    except (TypeError, ValueError, OverflowError) as exc:
        raise Notice("Check the marks, enrollment and thresholds.") from exc
    if not math.isfinite(maximum) or maximum <= 0 or not 0 < enrolled <= 2147483647:
        raise Notice("Maximum marks and enrollment must be greater than zero.")
    if not 0 <= lower < upper <= 100:
        raise Notice(
            "The On Track cutoff must be lower than Strong Performance. Use percentages from 0 to 100."
        )
    if (
        len(metadata["class_id"]) > 60
        or len(metadata["assessment_id"]) > 60
        or len(metadata["assessment_title"]) > 200
    ):
        raise Notice("Use at most 60 characters per ID and 200 for the title.")
    metadata.update(
        max_marks=maximum, enrolled_count=enrolled, on_track_min=lower, strong_min=upper
    )
    file = payload["file"]
    name = Path(required(file, "name").replace("\\", "/")).name
    types = {
        ".csv": "text/csv",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".xls": "application/vnd.ms-excel",
    }
    mime = types.get(Path(name).suffix.lower())
    if not mime:
        raise Notice("Choose a CSV or Excel file.")
    content = base64.b64decode(file["content"], validate=True)
    if not content:
        raise Notice("The selected marks sheet is empty.")
    raw = api(
        model,
        "assessments/analyze",
        timeout=20,
        data=metadata,
        files={"file": (name, content, mime)},
    )
    summary = unwrap_analysis(raw)
    if (
        not summary
        or not isinstance(raw.get("individual_results"), list)
        or not raw.get("class_summary")
    ):
        raise Notice("The API did not return an assessment summary. Check its response format.")
    if summary.get("assessed_count", 0) > enrolled:
        raise Notice(
            "The file has more valid students than the enrollment. Update Enrolled students and analyze again."
        )
    if any(
        len(row["student_id"]) > 50 or len(row["student_name"]) > 120
        for row in raw["individual_results"]
    ):
        raise Notice(
            "The database allows up to 50 characters per student ID and 120 per student name. Shorten these values and retry."
        )
    summary = {**metadata, **summary}
    for key in META:
        summary[key] = summary.get(key) or metadata[key]
    # Approvals always use this exact response, even if a later input changes.
    analysis = {"id": uuid.uuid4().hex, "raw": raw, "summary": summary, "approved": False}
    model["assessment"] = analysis
    return analysis


def current(model, analysis_id):
    assessment = model.get("assessment")
    if not assessment or assessment["id"] != analysis_id:
        raise Notice("This assessment is no longer active. Review the latest analysis.")
    return assessment


def approve(model, payload):
    item = current(model, payload.get("analysis_id"))
    if item["approved"]:
        return {"approved": True}
    if not item["raw"]["individual_results"]:
        raise Notice("Correct the file before saving. It contains no valid results.")
    if item["raw"].get("validation_issues") and payload.get("reviewed_issues") is not True:
        raise Notice("Check the skipped rows before approving the valid results.")
    body = {"teaching_action_note": str(payload.get("teaching_action_note") or "").strip()}
    body["approved_by"] = required(payload, "approved_by")
    if len(body["approved_by"]) > 120:
        raise Notice("The teacher name must be 120 characters or fewer.")
    body["analysis"] = item["raw"]
    api(model, "assessments/approve", json=body)
    item["approved"] = True
    return {"approved": True}


def agent_response(chat, response):
    chat["conversation_id"] = response.get("conversation_id") or chat.get("conversation_id")
    result = {"text": response.get("text") or ""}
    chat["pending"] = None
    if response.get("approvals"):
        pending = {"id": uuid.uuid4().hex, "approvals": response["approvals"]}
        chat["pending"] = pending
        result["pending"] = pending
        return result

    # Forward verified MCP attachments in the same format as report downloads.
    pdf = response.get("pdf")
    if response.get("pdf_error"):
        result["pdf_error"] = response["pdf_error"]
    elif pdf is not None:
        try:
            content = pdf.get("pdf_base64") if isinstance(pdf, dict) else None
            if not isinstance(content, str):
                raise ValueError("Missing PDF data")
            raw = base64.b64decode(content, validate=True)
            if not raw.startswith(b"%PDF-") or not raw.rstrip().endswith(b"%%EOF"):
                raise ValueError("Incomplete PDF")
        except ValueError:
            result["pdf_error"] = "Invalid PDF attachment"
            result["text"] = "PDF download failed. Please try exporting the lesson again."
        else:
            filename = pdf.get("filename")
            if not isinstance(filename, str) or not re.fullmatch(
                r"[A-Za-z0-9][A-Za-z0-9_ -]{0,119}\.pdf", filename, re.I
            ):
                filename = "ClassPulse_Lesson_Plan.pdf"
            result["pdf"] = {
                "name": filename,
                "content": content,
                "mime_type": "application/pdf",
            }
    return result


def assistant(model, action, payload):
    key = required(payload, "chat")
    if action == "clear":
        model["chats"].pop(key, None)
        return {}
    try:
        from backend.foundry_client import ask_classpulse_agent, submit_mcp_approval
    except ImportError as exc:
        raise Notice(
            "The Foundry client is unavailable. Check backend/foundry_client.py and its dependencies."
        ) from exc
    chat = model["chats"].setdefault(key, {})
    pending = chat.get("pending")
    if action == "ask":
        if pending:
            return {"text": "Review the pending request first.", "pending": pending}
        prompt = required(payload, "prompt")
        class_id = required(payload, "class_id")
        try:
            result = ask_classpulse_agent(
                f"Class ID: {class_id}\n{prompt}", chat.get("conversation_id")
            )
        except Exception as exc:
            raise Notice(
                "Foundry could not respond. Check your Azure sign-in, project endpoint and agent name."
            ) from exc
        return agent_response(chat, result)
    choice = payload.get("approve")
    if not pending or pending["id"] != payload.get("request_id") or type(choice) is not bool:
        raise Notice("This request is no longer pending. No decision was submitted.")
    # Do not accept tool arguments from the browser. Use the agent's original request once.
    chat["pending"] = None
    try:
        result = submit_mcp_approval(chat["conversation_id"], pending["approvals"], approve=choice)
        answer = agent_response(chat, result)
    except Exception:
        LOG.warning("Approval submission could not be confirmed.")
        return {
            "text": "The decision could not be confirmed. Check Outlook before requesting another send."
        }
    if not answer.get("pending") and not answer["text"]:
        answer["text"] = (
            "Approval submitted. Check Outlook for delivery status."
            if choice
            else "Request rejected."
        )
    return answer


def sample_summary():
    return {
        "class_id": "GRADE-7-MATH",
        "assessment_id": "QUIZ-FRACTIONS-01",
        "assessment_title": "Grade 7 Fractions Quiz",
        "assessment_date": "2026-12-24",
        "assessed_count": 5,
        "enrolled_count": 5,
        "total_marks_scored": 29.0,
        "total_possible_marks": 50,
        "average_marks": 5.8,
        "average_percentage": 58.0,
        "category_counts": dict(zip(GROUPS, [2, 1, 2])),
        "score_distribution": {"min_marks": 3.0, "max_marks": 9.0, "scores": [3, 4, 5, 8, 9]},
    }


def report(model, payload):
    try:
        from features.reports.generate_reports import (
            generate_class_report_pdf,
            generate_student_report_pdf,
        )
    except ImportError as exc:
        raise Notice("Check features/reports/generate_reports.py and its dependencies.") from exc
    if payload.get("analysis_id"):
        item = current(model, payload["analysis_id"])
        summary, approved = item["summary"], item["approved"]
    else:
        summary, approved = sample_summary(), False

    # Keep the approved report tied to the exact analysis returned by FastAPI.
    # Only the selected ID crosses the component boundary for a roster-based report.
    def safe_name(value):
        return re.sub(r"[^A-Za-z0-9._-]+", "_", str(value))[:60] or "report"

    def printable(data, fields):
        return {**data, **{key: escape(str(data[key])) for key in fields}}

    suffix = f"{safe_name(summary['assessment_id'])}_{uuid.uuid4().hex[:10]}.pdf"
    student = payload.get("student")
    if student is None:
        path = generate_class_report_pdf(
            summary=printable(summary, META),
            is_approved=approved,
            filename=f"class_report_{suffix}",
        )
    else:
        maximum = summary.get("max_marks", 10)
        sid = required(student, "student_id")
        if payload.get("analysis_id") and not payload.get("manual"):
            row = next(
                (r for r in item["raw"]["individual_results"] if r["student_id"] == sid), None
            )
            if row is None:
                raise Notice("Select a student from the current marks sheet.")
            details = {**row, "category": row["status"]}
            maximum = row.get("max_marks", maximum)
        else:
            approved = False
            marks = float(student["marks"])
            if not 0 <= marks <= maximum:
                raise Notice(f"Enter marks between 0 and {maximum}.")
            from features.assessment_analysis.analyze_assessment import classify_status

            pct = round(marks / maximum * 100, 1)
            thresholds = summary.get("thresholds_used", {"on_track_min": 50, "strong_min": 80})
            details = {
                "student_id": sid,
                "student_name": required(student, "student_name"),
                "marks": marks,
                "percentage": pct,
                "category": classify_status(pct, thresholds),
            }
        metadata = {k: summary[k] for k in META}
        metadata["class_id"] = escape(str(metadata["class_id"]))
        path = generate_student_report_pdf(
            student=printable(details, ("student_id", "student_name")),
            assessment_meta={**metadata, "max_marks": maximum},
            is_approved=approved,
            filename=f"student_report_{safe_name(sid)}_{suffix}",
        )
    content = Path(path).read_bytes()
    return {"name": Path(path).name, "content": base64.b64encode(content).decode("ascii")}


def dispatch(model, action, payload):
    if action == "health":
        model["online"] = health()
        return {"online": model["online"]}
    if action in ("ask", "review", "clear"):
        return assistant(model, action, payload)
    if action == "sample":
        sheet = PROJECT / "data" / "quiz_marks.csv"
        if not sheet.is_file():
            raise Notice("The sample data/quiz_marks.csv is missing.")
        return {"name": sheet.name, "content": base64.b64encode(sheet.read_bytes()).decode("ascii")}
    if action == "analyze":
        return analyze(model, payload)
    if action == "approve":
        return approve(model, payload)
    if action == "report":
        return report(model, payload)
    if action == "compare":
        body = {
            key: required(payload, key) for key in ("prior_assessment_id", "current_assessment_id")
        }
        if body["prior_assessment_id"] == body["current_assessment_id"]:
            raise Notice("Choose two different assessments.")
        return api(model, "progress/compare", json=body)
    if action == "history":
        rows = api(model, "history", timeout=10)
        if isinstance(rows, dict):
            rows = next(
                (
                    rows[k]
                    for k in ("history", "data", "records", "items", "results")
                    if isinstance(rows.get(k), list)
                ),
                None,
            )
        if not isinstance(rows, list):
            raise Notice("Expected a list of assessments from the history API.")
        return {"rows": rows}
    raise Notice("Unknown action.")


def handle_event(model, event):
    try:
        result = dispatch(model, event["action"], event.get("payload", {}))
        return {
            "id": event["id"],
            "data": json.loads(json.dumps(result, default=str, allow_nan=False)),
        }
    except Notice as exc:
        return {"id": event["id"], "error": str(exc)}
    except Exception as exc:
        LOG.error("ClassPulse %s failed (%s)", event.get("action"), type(exc).__name__)
        return {
            "id": event["id"],
            "error": "This action failed. Check the project configuration and service logs.",
        }
