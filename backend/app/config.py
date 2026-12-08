import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

DATA_ROOT = Path(
    os.environ.get("PATIENT_DATA_DIR", PROJECT_ROOT / "backend" / "data")
).resolve()
SESSIONS_ROOT = DATA_ROOT / "sessions"
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
SESSION_TTL_HOURS = int(os.environ.get("SESSION_TTL_HOURS", "24"))
MAX_UPLOAD_BYTES = int(os.environ.get("MAX_UPLOAD_BYTES", str(15 * 1024 * 1024)))
MAX_SESSION_UPLOAD_BYTES = int(
    os.environ.get("MAX_SESSION_UPLOAD_BYTES", str(40 * 1024 * 1024))
)
MAX_DOCUMENTS_PER_SESSION = int(os.environ.get("MAX_DOCUMENTS_PER_SESSION", "10"))
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".jpg", ".jpeg", ".png"}
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get(
        "FRONTEND_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]

