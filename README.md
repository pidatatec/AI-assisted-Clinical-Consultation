# CareNote: Doctor-Oriented Clinical Consultation Assistant

CareNote is a local, single-doctor prototype for recording consultations,
reviewing transcripts, preparing a Gemini-generated clinical summary, and
producing a doctor-approved consultation report. The doctor remains responsible
for clinical decisions. CareNote is not a diagnostic service or a production
healthcare system.

## Requirements

- Python 3.10 or later
- Node.js 20 or later and npm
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

## Install and start CareNote

Use Python 3.10 or newer, Node.js 20 or newer, and npm on Windows, Linux, or
macOS. Setup is centralized in the root `setup.py`; it installs the Python
packages listed in `backend/requirements.txt`, checks system dependencies,
downloads required configured models, and verifies their size and SHA-256. It
uses paths anchored to `backend/`, so it can be launched from any working
directory. It never downloads models when the application starts.

The setup downloads Shruti Telugu ASR from the configured public Hugging Face
URL to `backend/models/shruti/shruti-telugu.cact` by default. A verified local
copy is reused. Downloads are written to a temporary file and installed only
after size and checksum verification. If the network is unavailable, a download
fails, or there is insufficient disk space, setup reports the issue and leaves
the model file uninstalled or preserves the previous file.

### Windows (PowerShell)

From the repository root:

```powershell
winget install --id Python.Python.3.12 --exact
winget install --id OpenJS.NodeJS.LTS --exact
winget install --id Gyan.FFmpeg --exact --source winget
py -3 -m venv .venv
.\.venv\Scripts\python.exe setup.py
```

The launcher is also available as `setup.bat`. It uses the repository `.venv`
when present, otherwise the Python launcher (`py -3`) or `python` on `PATH`:

```powershell
.\setup.bat
```

### Linux

On Debian or Ubuntu, install Python, venv support, FFmpeg, Node.js, and npm:

```bash
sudo apt update
sudo apt install python3 python3-venv python3-pip ffmpeg nodejs npm
python3 --version
node --version
npm --version
```

Confirm Python is 3.10+ and Node is 20+; if your distribution provides an older
Node version, install Node.js 20+ from the Node.js package source for that
distribution. Then, from the repository root:

```bash
python3 -m venv .venv
bash setup.sh
```

### macOS

Install Homebrew, then install Python 3.10+, Node.js 20+, and FFmpeg:

```bash
brew install python@3.12 node ffmpeg
python3 --version
node --version
npm --version
```

Then, from the repository root:

```bash
python3 -m venv .venv
bash setup.sh
```

### Configure optional paths and system dependencies

FFmpeg is required for Shruti audio conversion. Setup checks that it runs and
prints platform-specific installation guidance when it is missing. It does not
silently install system packages or request administrator access. Install
FFmpeg, then rerun setup. If FFmpeg is installed outside `PATH`, put its full
path in `FFMPEG_PATH` in `.env` (for example,
`FFMPEG_PATH=C:\Tools\ffmpeg\bin\ffmpeg.exe` on Windows).

The default model directory is `backend/models`. Set `CARENTE_MODELS_DIR` in
`.env` to customize it; relative values resolve from `backend/`. To override the
model file itself, set `SHRUTI_MODEL_PATH`; relative values also resolve from
`backend/`. The same variables are read by setup and by the Shruti loader.
`.env.example` lists these optional settings. Model files are excluded from Git.

To skip a step, use `python setup.py --skip-python-dependencies` or
`python setup.py --skip-models`. Models added to `backend/model_registry.json`
can be selected with `--model MODEL_ID` or installed with `--all-models`.

### Run the backend and frontend

After setup succeeds, start the backend from the repository root. On Windows:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

On Linux and macOS:

```bash
.venv/bin/python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

In a second terminal, install and start the frontend on any platform:

```bash
cd frontend
npm install
npm run dev
```

Open the Vite URL shown in the terminal (normally `http://127.0.0.1:5173`).
The backend API and interactive OpenAPI page are available at
`http://127.0.0.1:8000` and `http://127.0.0.1:8000/docs`.

## Doctor consultation workflow

1. Use the doctor dashboard to register a patient or select an existing record;
   previous linked consultations are listed in the patient history.
2. Start a consultation. Obtain explicit recording consent before enabling the
   microphone. Recording consent is separate from consent to send patient data
   to Gemini. Audio is recorded locally in ordered chunks; microphone errors and
   unsupported browsers leave text entry available.
3. Stop the recording and select **Transcribe / retry with Shruti**. This sends
   the saved recording to the local Shruti Telugu model; retrying does not
   require another recording. Review the original and rule-processed text, make
   corrections, and save the doctor-reviewed transcript. Speaker labels are not
   inferred. Browser speech recognition remains available in the intake flow.
4. Explicitly obtain consent before generating an AI summary. The corrected
   transcript and relevant patient information are sent to Gemini only for that
   request. The summary distinguishes patient-reported information, doctor
   observations, and AI-generated suggestions; unavailable information is not
   inferred.
5. Enter or confirm the assessment, precautions, lifestyle and dietary
   recommendations, follow-up, and additional observations as the doctor.
   Review the summary and explicitly approve it before finalizing.
6. Generate the approval-gated PDF report. It includes doctor and patient
   information, the reviewed transcript, the AI draft, doctor-approved content,
   recommendations, and approval details.

The original patient-intake workflow remains available for compatibility,
including document upload and review. It continues to require separate consent
for Gemini questions and summary/document processing.

## Transcription architecture

`TRANSCRIPTION_PROVIDER` accepts `browser`, `shruti`, or `whisper`. Browser
speech recognition remains in the patient-intake conversation. The doctor
consultation can transcribe its saved recording with local Shruti Telugu after
recording consent. Run the root setup script once to install `cactus-compute`,
the configured Shruti model, and verify FFmpeg. The model loads lazily and is
reused; model files are not downloaded at startup. Audio chunks stay unchanged;
FFmpeg creates a temporary mono 16 kHz WAV for inference. Shruti returns text without speaker
labels or timestamps. The doctor reviews the raw transcript, the existing rule
processor prepares a separate punctuated version, and doctor edits are saved
separately. The Gemini summary endpoint requires this review and still requires
its separate explicit AI-processing consent. Whisper remains an interface-only
placeholder.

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

- `GET /api/doctors/me`
- `POST|GET /api/patients`
- `GET /api/patients/{patient_id}`
- `POST|GET /api/consultations`
- `GET /api/consultations/{consultation_id}`
- `POST /api/patient/{session_id}/recording-consent`
- `PUT /api/consultations/{consultation_id}/recording`
- `POST /api/consultations/{consultation_id}/audio-chunks`
- `POST|GET|PUT /api/consultations/{consultation_id}/transcript`
- `POST /api/consultations/{consultation_id}/transcript/transcribe`
- `PUT /api/consultations/{consultation_id}/recommendations`
- `POST /api/consultations/{consultation_id}/approval`
- `POST /api/transcripts/process`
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
- Unlinked legacy sessions older than `SESSION_TTL_HOURS` (24 by default) are
  removed when the backend starts. Patient-linked consultations are retained
  until explicitly deleted. Use the relevant delete action for cleanup.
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
  have been appropriately approved. Doctor IDs scope records in application
  logic but do not authenticate API callers.

## Tests

From the repository root:

```powershell
python -m unittest discover -s backend\tests -v
```

For frontend interaction tests and a production build:

```powershell
cd frontend
npm test
npm run build
```

The workflow tests mock the Gemini service and do not send test information to
Google. A live AI workflow requires a valid API key, network access, and an
available model.
