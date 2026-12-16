import io
import os

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError

from ..models.doctor import DoctorProfile
from ..services.doctor_service import get_local_doctor
from ..config import DOCTOR_ID, MAX_SIGNATURE_BYTES
from ..services.signatures import signature_path
from .. import storage
from ..storage import locked_session, load_session, save_session, utc_now

router = APIRouter(prefix="/api/doctors", tags=["doctors"])


@router.get("/me", response_model=DoctorProfile)
def get_doctor_profile() -> DoctorProfile:
    return get_local_doctor()


@router.get("/me/signature")
def get_signature_status() -> dict[str, object]:
    path = signature_path(DOCTOR_ID)
    return {"registered": path.is_file(), "preview_url": "/api/doctors/me/signature/image" if path.is_file() else None}


@router.get("/me/signature/image")
def get_signature_image() -> FileResponse:
    path = signature_path(DOCTOR_ID)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="No doctor signature is registered.")
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.put("/me/signature")
async def upload_signature(file: UploadFile = File(...)) -> dict[str, object]:
    raw = await file.read(MAX_SIGNATURE_BYTES + 1)
    if not raw or len(raw) > MAX_SIGNATURE_BYTES:
        raise HTTPException(status_code=413, detail=f"Signature image must be at most {MAX_SIGNATURE_BYTES // (1024 * 1024)} MB.")
    try:
        with Image.open(io.BytesIO(raw)) as source:
            if source.format not in {"PNG", "JPEG"}:
                raise HTTPException(status_code=400, detail="Upload a PNG or JPEG signature image.")
            source.verify()
        with Image.open(io.BytesIO(raw)) as source:
            if source.width * source.height > 4_000_000:
                raise HTTPException(status_code=400, detail="Signature image dimensions are too large.")
            normalized = source.convert("RGBA")
            output = io.BytesIO()
            normalized.save(output, format="PNG", optimize=True)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise HTTPException(status_code=400, detail="The uploaded signature image is invalid.") from error

    path = signature_path(DOCTOR_ID)
    replacing = path.is_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass
    temporary = path.with_suffix(".upload")
    try:
        temporary.write_bytes(output.getvalue())
        try:
            os.chmod(temporary, 0o600)
        except OSError:
            pass
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    if replacing:
        timestamp = utc_now().isoformat()
        for directory in storage.SESSIONS_ROOT.iterdir() if storage.SESSIONS_ROOT.exists() else []:
            if not directory.is_dir() or directory.is_symlink():
                continue
            try:
                with locked_session(directory.name):
                    data = load_session(directory.name)
                    if data.get("doctor_id") != DOCTOR_ID or not data.get("summary_approved"):
                        continue
                    data["summary_approved"] = False
                    data["summary_approved_by"] = None
                    data["summary_approved_at"] = None
                    data["pdf_filename"] = None
                    data.setdefault("approval_audit", []).append({
                        "consultation_id": directory.name,
                        "doctor_id": DOCTOR_ID,
                        "action": "revoked_signature_replaced",
                        "timestamp": timestamp,
                    })
                    save_session(directory.name, data)
            except storage.SessionNotFoundError:
                continue
    return {"registered": True, "preview_url": "/api/doctors/me/signature/image"}
