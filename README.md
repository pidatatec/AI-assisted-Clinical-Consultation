# CareNote: Patient Interaction and Clinical Summary

CareNote is a local prototype for collecting patient-reported information and
medical documents, preparing a Gemini-generated clinical summary, and creating a
PDF draft for physician review. It is not a diagnostic service or a production
healthcare system.

## Requirements

- Python 3.10 or later
- Node.js 18 or later (Node 20 LTS recommended) and npm
- A Google Gemini API key with access to the configured model

## Configure Gemini

1. If you do not already have a `.env`, copy `.env.example` to `.env`. Do not
   overwrite an existing local `.env`.
2. Set `GEMINI_API_KEY` in `.env`. Keep this local file private; it is ignored by Git.
3. Optionally adjust `GEMINI_MODEL` and the session/upload limits. The default is
   `gemini-3.5-flash-lite`, which Google's current model and pricing documentation
   lists as stable with free-tier input/output access.

The backend loads `.env` on startup. The API key is used only by the backend and
is never bundled into the frontend.

Temporary Gemini generation failures (HTTP 408, 429, 500, 502, 503, 504, or 529)
are retried up to three times with exponential backoff and jitter. If Gemini
remains unavailable, the review page keeps the saved patient information,
responses, and documents so generation can be retried without re-entering them.
The application does not automatically switch models. For example, Google's
model documentation lists
[`gemini-3.8-flash`](https://ai.google.dev/gemini-api/docs/models/gemini-3.8-flash)
as supporting structured output and PDF input; select it explicitly by setting
`GEMINI_MODEL=gemini-3.8-flash` in `.env` and restarting the backend. Model
availability and pricing still depend on the account and API access.

## Start the application (Windows PowerShell)

From the repository root, create a Python environment and install backend
dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

In a second PowerShell window, start the frontend:

```powershell
cd frontend
npm install
npm run dev
```

Open the Vite URL shown in the terminal (normally `http://127.0.0.1:5173`).
The backend API and interactive OpenAPI page are available at
`http://127.0.0.1:8000` and `http://127.0.0.1:8000/docs`.

## Workflow

1. Start a session and enter patient details and any available medical history.
2. Record patient answers to the standard and operator-added questions.
3. Upload relevant PDF, DOCX, TXT, JPG, JPEG, or PNG files (maximum 15 MB each,
   10 files and 40 MB per session).
4. Patients may ask the AI a separate question after consenting to send that
   question to Google Gemini. Review the intake and explicitly consent again
   before the clinical summary and uploaded documents are sent for processing.
5. Review patient statements, extracted laboratory findings, and AI observations
   as separate sections. Correct extracted values if needed, edit the draft and
   doctor remarks, then explicitly approve it as the reviewing physician.
6. Generate, preview, and download the approved PDF. Delete the session when finished.

CareNote also supports English/Telugu session selection, language-matched browser
speech synthesis and recognition, adaptive Gemini follow-up questions, patient
AI questions with a separate consent step, a rule-based punctuation service,
editable laboratory extraction, doctor remarks, and Telugu-font PDF rendering.
Telugu PDFs embed Noto Sans Telugu, use HarfBuzz shaping, and preserve searchable
Unicode text. Browser speech recognition support and installed voices vary by
browser and device; unavailable features show an error and text controls remain
available.

Readable PDF, DOCX, and TXT content is extracted and labeled by its source file.
PDFs and supported images are also passed to Gemini's vision-capable model so
scanned reports and images can be considered. Text and original files are kept in
the corresponding local session directory while the session is active.

## API endpoints

- `POST /api/patient/session`
- `POST|GET /api/patient/{session_id}/information`
- `POST /api/patient/{session_id}/responses`
- `POST|GET /api/patient/{session_id}/documents`
- `DELETE /api/patient/{session_id}/documents/{document_id}`
- `POST /api/clinical-summary/{session_id}/generate`
- `GET|PUT /api/clinical-summary/{session_id}`
- `POST|GET /api/clinical-summary/{session_id}/pdf`
- `DELETE /api/patient/{session_id}`
- `PUT /api/patient/{session_id}/language`
- `POST /api/punctuation`
- `POST /api/patient/{session_id}/conversation/next`
- `GET /api/patient/{session_id}/reports/extraction`
- `PUT /api/patient/{session_id}/reports/{document_id}/extraction`
- `POST /api/patient/{session_id}/questions` (requires `consent: true`)

## Local data and safety

- Session IDs are random UUIDs; each session has its own directory under
  `backend/data/sessions`.
- The temporary intake TXT file is deleted after summary processing. Uploaded
  files and generated PDFs remain in the session directory until the session is
  deleted or expires.
- Sessions older than `SESSION_TTL_HOURS` (24 by default) are removed when the
  backend starts. Use **Delete session data** for immediate cleanup.
- The backend does not log patient answers or document content. Patient AI
  questions and clinical-summary/document processing each require their own
  explicit consent.
- Google's Gemini API free tier may use submitted content to improve its products.
  The consent screen discloses this; use real patient data only where the patient,
  organization, and applicable privacy rules permit that external processing.
- The summary is a draft. It does not generate diagnoses, prescriptions,
  medication recommendations, or drug-interaction checks. A qualified physician
  must review and correct the content before clinical use.
- Local storage, UUID session IDs, and this prototype's controls are not a
  substitute for authentication, access control, encryption-at-rest, audit
  controls, regulatory review, or deployment hardening. Do not use this prototype
  with real patient information unless the environment and external AI processing
  have been appropriately approved.

## Tests

From the repository root:

```powershell
python -m unittest discover -s backend\tests -v
```

The workflow tests mock the Gemini service and do not send test information to
Google. A live AI workflow requires a valid API key, network access, and an
available model.
