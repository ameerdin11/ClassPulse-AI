import os
from typing import List, Dict, Any, Optional
from dotenv import load_dotenv
from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient

import asyncio
import base64
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


async def export_lesson_pdf(content: str) -> dict:
    """Call the local MCP server over stdio. Keep the file out of model context."""
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client

    if not content.strip():
        raise ValueError("Lesson text is empty.")
    root = Path(__file__).resolve().parents[1]
    params = StdioServerParameters(
        command=sys.executable, args=[str(root / "mcp_server" / "server.py")],
        cwd=str(root), env=dict(os.environ),
    )
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            result = await session.call_tool("generate_lesson_plan_pdf", {"content": content})
    if getattr(result, "isError", False) or getattr(result, "is_error", False):
        raise RuntimeError("MCP PDF tool failed.")
    data = getattr(result, "structuredContent", None) or getattr(result, "structured_content", None)
    if not data:
        data = json.loads(next(block.text for block in result.content if block.type == "text"))
    if not data.get("success"):
        raise ValueError(data.get("message", "No PDF returned."))
    raw = base64.b64decode(data["pdf_base64"], validate=True)
    if not raw.startswith(b"%PDF-") or not raw.rstrip().endswith(b"%%EOF"):
        raise ValueError("Invalid PDF returned by MCP.")
    return {"filename": "ClassPulse_Lesson_Plan.pdf", "mime_type": "application/pdf",
            "pdf_base64": data["pdf_base64"]}


async def _timed_export(text):
    return await asyncio.wait_for(export_lesson_pdf(text), timeout=60)


def _finish_reply(reply):
    if reply["approvals"]:
        return reply
    match = re.fullmatch(r"<lesson_pdf>(.*?)</lesson_pdf>", reply["text"].strip(), re.S)
    if not match:
        if "sandbox:/mnt/data/" in reply["text"]:
            reply["text"] = "No downloadable file was received. Please request the lesson plan as a PDF again."
        return reply
    text = match.group(1).strip()
    reply["text"] = text
    if not text or "sandbox:" in text:
        reply["text"] = "Please provide the full lesson plan to export."
        return reply
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            reply["pdf"] = pool.submit(lambda: asyncio.run(_timed_export(text))).result()
    except Exception as exc:
        reply["pdf_error"] = type(exc).__name__
        reply["text"] += "\n\nPDF export failed. Please check the local MCP server."
    return reply


load_dotenv()


def _extract_result(conversation_id: str, response) -> Dict[str, Any]:
    """Extracts either normal text reply or pending MCP approval requests."""
    approvals: List[Dict[str, Any]] = []
    for item in getattr(response, "output", []) or []:
        if getattr(item, "type", None) == "mcp_approval_request":
            approvals.append(
                {
                    "id": getattr(item, "id", ""),
                    "server_label": getattr(item, "server_label", "outlook123"),
                    "name": getattr(item, "name", ""),
                    "arguments": getattr(item, "arguments", ""),
                }
            )
    return {
        "text": getattr(response, "output_text", "") or "",
        "conversation_id": conversation_id,
        "approvals": approvals,
    }


_HISTORY_SQL = """
SELECT h.assessment_id, h.approved_at, h.average_percentage,
       h.needs_support_count, h.on_track_count, h.strong_count
FROM approved_history h JOIN assessments a ON a.assessment_id=h.assessment_id
WHERE a.class_id=:class_id AND h.approved_by=:teacher
ORDER BY h.approved_at DESC, h.assessment_id DESC LIMIT 50
"""


def _history_command(message, conversation_id):
    prompt = re.sub(r"^Class ID: [^\n]*\n", "", message).strip().lower().rstrip(".?!")
    if prompt not in {"/history", "/history ai", "show my approved history",
                      "show my approved assessment history",
                      "show my teacher-approved assessment history"}:
        return None, message

    def local(text):
        return {"text": text, "conversation_id": conversation_id, "approvals": []}, message

    # Single-teacher demo configuration, not a multi-user authorization system.
    class_id = os.getenv("CLASSPULSE_CLASS_ID") or "GRADE-7-MATH"
    teacher = os.getenv("CLASSPULSE_TEACHER_NAME") or "Ayesha Khan"
    if message.startswith("Class ID: ") and message.splitlines()[0] != "Class ID: " + class_id:
        return local("Select the configured demo class before requesting history.")
    root = str(Path(__file__).resolve().parents[1])
    if root not in sys.path:
        sys.path.insert(0, root)
    try:
        from backend.database import SessionLocal
        from sqlalchemy import text
        with SessionLocal() as db:
            rows = db.execute(text(_HISTORY_SQL), {"class_id":class_id,"teacher":teacher}).all()
    except Exception as exc:
        return local(f"Local history unavailable ({type(exc).__name__}). Check DATABASE_URL and PostgreSQL.")
    if not rows:
        return local("No matching approvals. Check CLASSPULSE_CLASS_ID and CLASSPULSE_TEACHER_NAME.")
    if prompt == "/history ai":
        summary = [{"average_pct":float(r[2]), "support":int(r[3]), "on_track":int(r[4]),
                    "strong":int(r[5])} for r in rows]
        return None, ("Summarize these approved class results, most recently approved first. "
                      "Compare the first two averages in percentage points if available. "
                      "Use only these numbers. Do not invoke tools or claim causation. "
                      + json.dumps(summary))
    lines = [f"Local approved history | {class_id} | {len(rows)} results (latest 50)"]
    for sid, date, pct, support, track, strong in rows:
        lines.append(f"- {sid} | {str(date)[:10]} | {pct:g}% | Support {support}, On track {track}, Strong {strong}")
    return local("\n".join(lines))


def ask_classpulse_agent(
    user_message: str, conversation_id: Optional[str] = None
) -> Dict[str, Any]:
    """Reuses conversation_id for real multi-turn memory in Microsoft Foundry."""
    local, user_message = _history_command(user_message, conversation_id)
    if local is not None:
        return local
    endpoint = os.getenv("FOUNDRY_PROJECT_ENDPOINT")
    agent_name = os.getenv("FOUNDRY_AGENT_NAME", "classpulse-ai")
    if not endpoint:
        raise ValueError("FOUNDRY_PROJECT_ENDPOINT is missing in your .env file.")

    credential = DefaultAzureCredential()
    with AIProjectClient(endpoint=endpoint, credential=credential) as project_client:
        openai_client = project_client.get_openai_client()

        if re.search(r"\bpdf\b", user_message, re.I):
            user_message += (
                "\nIf this requests a lesson plan PDF export, respond ONLY with "
                "<lesson_pdf> followed by the complete plain text lesson plan and "
                "</lesson_pdf>. For a previous plan, reproduce it faithfully. "
                "If the lesson is missing, ask for it without tags. Never invent "
                "download links. For other requests answer normally."
            )
        if conversation_id:
            # Continue SAME conversation (agent remembers everything!)
            openai_client.conversations.items.create(
                conversation_id=conversation_id,
                items=[{"type": "message", "role": "user", "content": user_message}],
            )
            active_id = conversation_id
        else:
            # Start fresh conversation
            conversation = openai_client.conversations.create(
                items=[{"type": "message", "role": "user", "content": user_message}]
            )
            active_id = conversation.id

        response = openai_client.responses.create(
            conversation=active_id,
            extra_body={
                "agent_reference": {"name": agent_name, "type": "agent_reference"}
            },
        )
        return _finish_reply(_extract_result(active_id, response))


def submit_mcp_approval(
    conversation_id: str, approval_requests: List[Dict[str, Any]], approve: bool
) -> Dict[str, Any]:
    """Sends explicit Teacher Approve/Reject decision back to Microsoft Foundry."""
    endpoint = os.getenv("FOUNDRY_PROJECT_ENDPOINT")
    agent_name = os.getenv("FOUNDRY_AGENT_NAME", "classpulse-ai")
    if not endpoint:
        raise ValueError("FOUNDRY_PROJECT_ENDPOINT is missing in your .env file.")

    approval_inputs = []
    for req in approval_requests:
        entry: Dict[str, Any] = {
            "type": "mcp_approval_response",
            "approval_request_id": req["id"],
            "approve": approve,
        }
        if not approve:
            entry["reason"] = "Teacher rejected sending this email."
        approval_inputs.append(entry)

    credential = DefaultAzureCredential()
    with AIProjectClient(endpoint=endpoint, credential=credential) as project_client:
        openai_client = project_client.get_openai_client()
        response = openai_client.responses.create(
            conversation=conversation_id,
            input=approval_inputs,
            extra_body={
                "agent_reference": {"name": agent_name, "type": "agent_reference"}
            },
        )
        return _finish_reply(_extract_result(conversation_id, response))


def _save_pdf(attachment):
    from uuid import uuid4

    raw = base64.b64decode(attachment["pdf_base64"], validate=True)
    if not raw.startswith(b"%PDF-") or not raw.rstrip().endswith(b"%%EOF"):
        raise ValueError("Invalid PDF attachment")
    folder = Path(__file__).resolve().parents[1] / "downloads"
    folder.mkdir(exist_ok=True)
    path = folder / f"ClassPulse_Lesson_{uuid4().hex[:12]}.pdf"
    with path.open("xb") as stream:
        stream.write(raw)
    return path


def terminal_chat():
    print("/history = local results | /history ai = send numeric summary to Foundry")
    print("ClassPulse AI | /new starts a fresh chat | exit quits")
    conversation_id = None
    while True:
        message = input("\nYou: ").strip()
        if not message:
            continue
        if message.lower() in {"exit", "quit", "/exit"}:
            return
        if message.lower() == "/new":
            conversation_id = None
            print("New chat started.")
            continue
        try:
            reply = ask_classpulse_agent(message, conversation_id)
            while True:
                conversation_id = reply["conversation_id"]
                if reply.get("text"):
                    print("\nAI:", reply["text"])
                if reply.get("pdf_error"):
                    print("PDF error:", reply["pdf_error"])
                pending = reply.get("approvals") or []
                if not pending:
                    if reply.get("pdf"):
                        print("PDF saved:", _save_pdf(reply["pdf"]))
                    elif not reply.get("text"):
                        print("No text or file returned.")
                    break
                print("\nReview all requested actions. Approval can send real email.")
                print(json.dumps(pending, indent=2, ensure_ascii=True))
                while True:
                    choice = input("Type APPROVE to run all, REJECT to deny, or exit: ").strip()
                    if choice.lower() in {"quit", "exit", "/exit"}:
                        return
                    if choice in {"APPROVE", "REJECT"}:
                        break
                try:
                    reply = submit_mcp_approval(conversation_id, pending, choice == "APPROVE")
                except Exception:
                    print("Decision status unknown. Check the service before retrying.")
                    conversation_id = None
                    raise
        except Exception as exc:
            print(f"Error ({type(exc).__name__}): {exc}")


if __name__ == "__main__":
    try:
        terminal_chat()
    except (KeyboardInterrupt, EOFError):
        pass
    print("\nChat ended.")
