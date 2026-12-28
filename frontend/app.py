"""ClassPulse AI teacher frontend. Run with streamlit run frontend/app.py."""

import base64
import os
import sys
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for folder in (ROOT, HERE):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

load_dotenv(ROOT / ".env")
from classpulse_service import handle_event, health

st.set_page_config(
    page_title="ClassPulse AI · Teacher workspace",
    page_icon="📚",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Only the shell lives in Streamlit's DOM. All other styling belongs to the component.
st.markdown(
    """
    <style>
      [data-testid="stHeader"],[data-testid="stSidebar"],
      [data-testid="stToolbar"],[data-testid="stAppDeployButton"],footer {display:none!important}
      .stApp,[data-testid="stAppViewContainer"] {background:#f8faff}
      .block-container {padding:0!important;max-width:none!important}
      [data-testid="stMain"] {overflow:hidden!important}
      [data-testid="stVerticalBlock"] {gap:0!important}
      iframe[title$="classpulse_workspace"] {
        position:fixed!important;inset:0!important;display:block;
        width:100%!important;height:100vh!important;height:100dvh!important;
        border:none!important;margin:0!important;z-index:1;
      }
      [data-testid="stDialog"] [role="dialog"] {border-radius:20px!important;}
      [data-testid="stDialog"] [data-testid="stDownloadButton"] button {
        background:#365ff5; border:1px solid #365ff5; color:white; border-radius:11px;
        min-height:44px; font-weight:600;
      }
      [data-testid="stDialog"] [data-testid="stDownloadButton"] button:hover {background:#244be1}
    </style>
    """,
    unsafe_allow_html=True,
)


@st.dialog("Your file is ready", icon=":material/download:")
def download_dialog(file):
    """Use Streamlit's native download link so no iframe download permission is needed."""
    st.text(file["name"])
    st.download_button(
        file["label"],
        data=file["bytes"],
        file_name=file["name"],
        mime=file["mime"],
        on_click="ignore",
        type="primary",
        icon=":material/download:",
        width="stretch",
    )


workspace = components.declare_component("classpulse_workspace", path=str(HERE / "ui"))
if "cp_model" not in st.session_state:
    st.session_state.cp_model = {
        "online": health(),
        "chats": {},
        "assessment": None,
        "response": None,
        "processed": set(),
    }
model = st.session_state.cp_model
event = workspace(
    config={
        "name": os.getenv("CLASSPULSE_TEACHER_NAME") or "Ayesha Khan",
        "classId": os.getenv("CLASSPULSE_CLASS_ID") or "GRADE-7-MATH",
        "online": model["online"],
    },
    response=model["response"],
    default=None,
    key="classpulse_ui",
    height=700,
)
# One event per click. Re-renders never repeat a save or a teacher decision.
if isinstance(event, dict) and event.get("id") and event["id"] not in model["processed"]:
    model["processed"].add(event["id"])
    if event.get("action") == "template":
        model["download"] = {
            "name": "classpulse-marks.csv",
            "bytes": b"student_id,student_name,marks\r\n",
            "mime": "text/csv",
            "label": "Download CSV template",
        }
        model["response"] = {"id": event["id"], "data": {"ready": True}}
    else:
        model["response"] = handle_event(model, event)
        if event.get("action") == "report" and "data" in model["response"]:
            file = model["response"]["data"]
            model["download"] = {
                "name": file["name"],
                "bytes": base64.b64decode(file["content"]),
                "mime": "application/pdf",
                "label": "Download PDF",
            }
            model["response"]["data"] = {"ready": True}
    st.rerun()
if "download" in model:
    download_dialog(model.pop("download"))
