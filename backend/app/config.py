import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent
load_dotenv(PROJECT_ROOT / ".env")

_models_directory = Path(
    os.environ.get("CARENTE_MODELS_DIR") or BACKEND_ROOT / "models"
).expanduser()
MODELS_DIR = (
    _models_directory
    if _models_directory.is_absolute()
    else BACKEND_ROOT / _models_directory
).resolve()

DATA_ROOT = Path(
    os.environ.get("PATIENT_DATA_DIR", PROJECT_ROOT / "backend" / "data")
).resolve()
SESSIONS_ROOT = DATA_ROOT / "sessions"
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
DOCTOR_ID = os.environ.get("DOCTOR_ID", "local-doctor")
DOCTOR_NAME = os.environ.get("DOCTOR_NAME", "Local Doctor")
DOCTOR_SPECIALTY = os.environ.get("DOCTOR_SPECIALTY", "")
DOCTOR_CLINIC = os.environ.get("DOCTOR_CLINIC", "")
TRANSCRIPTION_PROVIDER = os.environ.get("TRANSCRIPTION_PROVIDER", "browser").lower()
SESSION_TTL_HOURS = int(os.environ.get("SESSION_TTL_HOURS", "24"))
MAX_UPLOAD_BYTES = int(os.environ.get("MAX_UPLOAD_BYTES", str(15 * 1024 * 1024)))
MAX_SESSION_UPLOAD_BYTES = int(
    os.environ.get("MAX_SESSION_UPLOAD_BYTES", str(40 * 1024 * 1024))
)
MAX_DOCUMENTS_PER_SESSION = int(os.environ.get("MAX_DOCUMENTS_PER_SESSION", "10"))
MAX_SIGNATURE_BYTES = int(os.environ.get("MAX_SIGNATURE_BYTES", str(2 * 1024 * 1024)))
MAX_AUDIO_CHUNK_BYTES = int(
    os.environ.get("MAX_AUDIO_CHUNK_BYTES", str(20 * 1024 * 1024))
)
MAX_CONSULTATION_AUDIO_BYTES = int(
    os.environ.get("MAX_CONSULTATION_AUDIO_BYTES", str(1024 * 1024 * 1024))
)
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".jpg", ".jpeg", ".png"}
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get(
        "FRONTEND_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]

