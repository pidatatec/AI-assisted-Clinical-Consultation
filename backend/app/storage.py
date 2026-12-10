import json
import os
import re
import shutil
import tempfile
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Generator

from .config import SESSIONS_ROOT, SESSION_TTL_HOURS

_locks: dict[str, threading.RLock] = {}
_locks_guard = threading.Lock()
_SESSION_ID_PATTERN = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


class SessionNotFoundError(Exception):
    pass


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_now() -> str:
    return utc_now().isoformat()


def session_path(session_id: str) -> Path:
    if not _SESSION_ID_PATTERN.fullmatch(session_id):
        raise SessionNotFoundError
    path = (SESSIONS_ROOT / session_id).resolve()
    if path.parent != SESSIONS_ROOT:
        raise SessionNotFoundError
    return path


@contextmanager
def locked_session(session_id: str) -> Generator[None, None, None]:
    with _locks_guard:
        lock = _locks.setdefault(session_id, threading.RLock())
    with lock:
        yield


def create_session() -> dict[str, Any]:
    SESSIONS_ROOT.mkdir(parents=True, exist_ok=True)
    session_id = str(uuid.uuid4())
    now = iso_now()
    directory = session_path(session_id)
    directory.mkdir(mode=0o700)
    data: dict[str, Any] = {
        "session_id": session_id,
        "created_at": now,
        "updated_at": now,
        "language": "en",
        "information": None,
        "responses": [],
        "patient_questions": [],
        "documents": [],
        "report_extractions": {},
        "consent_at": None,
        "patient_question_consent_at": None,
        "summary": None,
        "original_ai_summary": None,
        "summary_generated_at": None,
        "summary_edited": False,
        "summary_approved": False,
        "pdf_filename": None,
    }
    save_session(session_id, data, update_timestamp=False)
    return data


def load_session(session_id: str) -> dict[str, Any]:
    directory = session_path(session_id)
    metadata_path = directory / "session.json"
    try:
        with metadata_path.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except (FileNotFoundError, json.JSONDecodeError) as error:
        raise SessionNotFoundError from error
    if data.get("session_id") != session_id:
        raise SessionNotFoundError
    return data


def save_session(
    session_id: str, data: dict[str, Any], update_timestamp: bool = True
) -> None:
    directory = session_path(session_id)
    if not directory.is_dir():
        raise SessionNotFoundError
    if update_timestamp:
        data["updated_at"] = iso_now()
    descriptor, temporary_name = tempfile.mkstemp(
        prefix="session_", suffix=".tmp", dir=directory
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.flush()
        Path(temporary_name).replace(directory / "session.json")
    except Exception:
        Path(temporary_name).unlink(missing_ok=True)
        raise


def delete_session(session_id: str) -> None:
    directory = session_path(session_id)
    if not directory.is_dir():
        raise SessionNotFoundError
    shutil.rmtree(directory)
    with _locks_guard:
        _locks.pop(session_id, None)


def remove_expired_sessions() -> int:
    SESSIONS_ROOT.mkdir(parents=True, exist_ok=True)
    expiration = utc_now() - timedelta(hours=SESSION_TTL_HOURS)
    removed = 0
    for directory in SESSIONS_ROOT.iterdir():
        if not directory.is_dir() or directory.is_symlink():
            continue
        try:
            updated_at = datetime.fromisoformat(
                load_session(directory.name)["updated_at"]
            )
        except (SessionNotFoundError, ValueError, KeyError, TypeError):
            updated_at = datetime.fromtimestamp(
                directory.stat().st_mtime, timezone.utc
            )
        if updated_at.tzinfo is None:
            updated_at = updated_at.replace(tzinfo=timezone.utc)
        if updated_at < expiration:
            shutil.rmtree(directory)
            removed += 1
    return removed

