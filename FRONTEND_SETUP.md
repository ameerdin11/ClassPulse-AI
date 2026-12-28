# ClassPulse AI Pro · Frontend update

The app still starts from `frontend/app.py`. The interface uses a Streamlit component with local HTML, CSS, JavaScript, icons and fonts. No Node.js setup is needed.

## Install on Windows

Use one of the following options.

- **Update your current project.** Back up your existing `frontend` folder. Extract the frontend update ZIP into the project root, the folder containing `backend`, `features` and `data`. Merge the `frontend` folder and replace the existing `frontend/app.py` and `requirements.txt`. Keep your local `.env`. The update contains a sanitized `.env.example` to replace the old example that included a database password.
- **Use the full project copy.** Extract the updated project ZIP. Open `ClassPulseAI-Pro` and copy your original local `.env` into it. If you are configuring a new machine, copy `.env.example` to `.env`, then fill in your PostgreSQL and Microsoft Foundry settings. The downloads exclude the private `.env` file.

Keep the entire `frontend/ui` directory together with `frontend/app.py` and `frontend/classpulse_service.py`. Your database, Microsoft Foundry client, report generators, evaluation code and MCP server keep their original locations.

## Start the app

Open PowerShell from the project root. If you already have an active project virtual environment, skip creating another one.

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

The following commands also work without activating the environment if you replace `python` with `.\venv\Scripts\python.exe`. The frontend was tested on Python 3.12 with Streamlit 1.69.

**Terminal 1** runs FastAPI. Start PostgreSQL first and confirm that the database named in `DATABASE_URL` exists. The supplied backend initializes its tables when it starts.

```powershell
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2** runs the frontend from the same folder.

```powershell
.\venv\Scripts\Activate.ps1
python -m streamlit run frontend/app.py
```

Open the local URL printed by Streamlit, usually `http://localhost:8501`. The status at the bottom of the sidebar checks the FastAPI health route and database connection. Select it to check again. If the backend runs elsewhere, set `API_BASE_URL` in `.env` and restart Streamlit.

## First run

1. Open **Upload marks** and select **Use quiz_marks.csv**. This loads `data/quiz_marks.csv` and the example metadata. Use a unique assessment ID when working with your own marks.
2. Select **Analyze marks**. The supplied file has five valid rows, a total of 29/50 and a 58% class average. Expand **Student results** to verify individual scores. Any excluded rows are shown before approval.
3. Use **Edit assessment** to adjust the file, enrollment, maximum marks or category thresholds. **Approve & save** writes valid results and any optional teaching note to PostgreSQL. Only approve test data in a test database.
4. In **PDF reports**, choose **Class report** or **Student report**, generate the PDF and select **Download PDF**. Student reports use the selected result from the analyzed sheet. Manual entries and the sample preview are always drafts. The original PDF generators also write a copy under `features/reports/output`.
5. In **Approved history**, open **View** and choose two approved assessments as the prior and current records. Use the same class for both. **Progress** shows group counts, changes by student ID and any missing students. A change in class averages is measured in percentage points.

## Assistant

The teacher profile lets you set your display name and default class for this session. For persistent defaults, set `CLASSPULSE_TEACHER_NAME` and `CLASSPULSE_CLASS_ID` in `.env`. Recent chats are stored for the session. Each new chat receives a separate Foundry conversation.

The assistant uses the existing `backend/foundry_client.py` and the Azure identity available to your local environment. If you use Azure CLI for development, sign in with `az login` and confirm your account has access to the configured Foundry project and agent. The selected class ID is included in questions. **Attach marks** opens the assessment workflow. The UI does not automatically send the raw marks sheet to Foundry.

Review each Outlook request before sending. Your agent must be configured to request approval for sending mail. **Approve & send** submits the pending request to the real connected tool. No email is needed to test the other screens.

## Verification

The updated frontend was checked with the project's FastAPI routes, an isolated PostgreSQL database, CSV and XLSX inputs, and the supplied ReportLab generators. Class and student PDF downloads were tested in Streamlit. Foundry and Outlook responses were simulated during testing. No real email was sent.

Do not share `.env` or a populated environment template. Keep generated student reports private.
