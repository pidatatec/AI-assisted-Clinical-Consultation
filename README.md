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

## Start the application (Windows PowerShell)

From the repository root, create a Python environment and install backend
dependencies:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
hf --help
python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

The `cactus-compute` dependency includes the Hugging Face `hf` download CLI.
The Shruti service uses Cactus's native Windows runtime; the model loads on the
first transcription and stays cached for the life of the backend process.

### Shruti and FFmpeg on Windows

The official `udgamlabs/shruti-telugu` model is expected at
`backend\models\shruti\shruti-telugu.cact`. If it is not already there, download
it from the repository root:

```powershell
New-Item -ItemType Directory -Force backend\models\shruti | Out-Null
hf download udgamlabs/shruti-telugu shruti-telugu.cact --local-dir backend\models\shruti
if ($LASTEXITCODE -ne 0) { throw "Shruti model download failed; correct the network issue and rerun the command." }
$model = Get-Item backend\models\shruti\shruti-telugu.cact
if ($model.Length -ne 29742633) { throw "The Shruti model download is incomplete; rerun the download command." }
if ((Get-FileHash $model.FullName -Algorithm SHA256).Hash -ne "197166720F32163BC2102EBF9DC0374D51EC9928175649071DA92D943CCA0D9E") { throw "The Shruti model checksum does not match the official file." }
```

The backend does not download the model at startup. Hugging Face's download
command can be rerun after an interrupted transfer; the application only loads a
local model and reports a clear error if it is absent or invalid.

Install FFmpeg if it is not present:

```powershell
winget install --id Gyan.FFmpeg --exact --source winget
```

Verify it with `ffmpeg -version` after opening a new terminal. If FFmpeg is not
on `PATH`, the backend also checks the standard per-user WinGet installation
location, regardless of the backend's current working directory. For a custom
installation, set `FFMPEG_PATH` to the full executable path before starting the
backend, for example:

```powershell
$env:FFMPEG_PATH = "C:\Tools\ffmpeg\bin\ffmpeg.exe"
& $env:FFMPEG_PATH -version
```

Restart the backend after changing environment variables. FFmpeg combines the
saved browser recording chunks into a temporary mono, 16 kHz PCM WAV. The
original uploaded chunks are not modified or deleted.

In a second PowerShell window, start the frontend:

```powershell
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
recording consent. Install the `cactus-compute` dependency, put
`shruti-telugu.cact` at `backend/models/shruti/shruti-telugu.cact`, and install
FFmpeg on the backend host. Set `SHRUTI_MODEL_PATH` to override the model path.
The model loads lazily and is reused. Audio chunks stay unchanged; FFmpeg creates
a temporary mono 16 kHz WAV for inference. Shruti returns text without speaker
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
