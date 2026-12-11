import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from ..models.consultation import (
    ApprovalUpdate,
    ConsultationCreate,
    ConsultationRecord,
    DoctorApproval,
    DoctorRecommendations,
    RecordingMetadataUpdate,
)
from ..services.consultation_service import (
    create_patient_consultation,
    get_doctor_consultation,
    get_doctor_consultation_record,
    list_doctor_consultations,
)
from ..config import DOCTOR_ID, MAX_AUDIO_CHUNK_BYTES, MAX_CONSULTATION_AUDIO_BYTES
from ..services.patient_service import get_doctor_patient
from ..storage import (
    PatientNotFoundError,
    SessionNotFoundError,
    session_path,
)
from ..storage import locked_session, save_session, utc_now

router = APIRouter(prefix="/api/consultations", tags=["consultations"])
_AUDIO_TYPES = {
    "audio/webm": ".webm",
    "audio/ogg": ".ogg",
    "audio/wav": ".wav",
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
}


@router.get("", response_model=list[ConsultationRecord])
def list_consultations(patient_id: str | None = None) -> list[ConsultationRecord]:
    if patient_id:
        try:
            get_doctor_patient(patient_id)
        except PatientNotFoundError as error:
            raise HTTPException(
                status_code=404, detail="Patient not found."
            ) from error
    return list_doctor_consultations(patient_id)


@router.post("", response_model=ConsultationRecord, status_code=201)
def create_consultation(request: ConsultationCreate) -> ConsultationRecord:
    try:
        return create_patient_consultation(request.patient_id)
    except PatientNotFoundError as error:
        raise HTTPException(status_code=404, detail="Patient not found.") from error


@router.get("/{consultation_id}", response_model=ConsultationRecord)
def get_consultation(consultation_id: str) -> ConsultationRecord:
    try:
        return get_doctor_consultation_record(consultation_id)
    except SessionNotFoundError as error:
        raise HTTPException(
            status_code=404, detail="Consultation not found."
        ) from error


@router.put("/{consultation_id}/recording", response_model=ConsultationRecord)
def save_recording_metadata(
    consultation_id: str, update: RecordingMetadataUpdate
) -> ConsultationRecord:
    with locked_session(consultation_id):
        try:
            stored = get_doctor_consultation(consultation_id)
        except SessionNotFoundError as error:
            raise HTTPException(
                status_code=404, detail="Consultation not found."
            ) from error
        if not stored.get("patient_id"):
            raise HTTPException(
                status_code=409,
                detail="Recording metadata requires a patient-linked consultation.",
            )
        if not stored.get("recording_consent_at"):
            raise HTTPException(
                status_code=400,
                detail="Patient recording consent is required before recording.",
            )
        recorded_bytes = sum(
            item["size"] for item in stored.get("audio_chunks", [])
        )
        stored["recording"] = {
            **update.model_dump(),
            "byte_count": recorded_bytes,
            "audio_chunk_count": len(stored.get("audio_chunks", [])),
            "updated_at": utc_now().isoformat(),
        }
        save_session(consultation_id, stored)
        return get_doctor_consultation_record(consultation_id)


@router.post("/{consultation_id}/audio-chunks", status_code=201)
async def upload_audio_chunk(
    consultation_id: str,
    chunk_index: int = Form(ge=0, le=99999),
    duration_seconds: float = Form(ge=0),
    chunk: UploadFile = File(...),
) -> dict[str, int]:
    with locked_session(consultation_id):
        try:
            data = get_doctor_consultation(consultation_id)
            directory = session_path(consultation_id)
        except SessionNotFoundError as error:
            raise HTTPException(
                status_code=404, detail="Consultation not found."
            ) from error
        if not data.get("patient_id"):
            raise HTTPException(
                status_code=409,
                detail="Audio can only be saved to a patient-linked consultation.",
            )
        if not data.get("recording_consent_at"):
            raise HTTPException(
                status_code=400,
                detail="Patient recording consent is required before recording.",
            )
        content_type = (chunk.content_type or "").split(";", 1)[0].strip().lower()
        extension = _AUDIO_TYPES.get(content_type)
        if extension is None:
            raise HTTPException(status_code=415, detail="Unsupported audio format.")
        stored_chunks = data.setdefault("audio_chunks", [])
        if any(item["index"] == chunk_index for item in stored_chunks):
            raise HTTPException(status_code=409, detail="Audio chunk already exists.")
        uploaded_bytes = sum(item["size"] for item in stored_chunks)
        if uploaded_bytes >= MAX_CONSULTATION_AUDIO_BYTES:
            raise HTTPException(
                status_code=413, detail="Consultation audio size limit exceeded."
            )

        audio_directory = directory / "audio"
        audio_directory.mkdir(mode=0o700, exist_ok=True)
        final_path = audio_directory / f"chunk_{chunk_index:05d}{extension}"
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=".audio_", suffix=".tmp", dir=audio_directory
        )
        size = 0
        try:
            with os.fdopen(descriptor, "wb") as destination:
                while contents := await chunk.read(64 * 1024):
                    size += len(contents)
                    if size > MAX_AUDIO_CHUNK_BYTES:
                        raise HTTPException(
                            status_code=413, detail="Audio chunk exceeds the size limit."
                        )
                    if uploaded_bytes + size > MAX_CONSULTATION_AUDIO_BYTES:
                        raise HTTPException(
                            status_code=413,
                            detail="Consultation audio size limit exceeded.",
                        )
                    destination.write(contents)
            if not size:
                raise HTTPException(status_code=400, detail="Audio chunk is empty.")
            Path(temporary_name).replace(final_path)
            stored_chunks.append(
                {
                    "index": chunk_index,
                    "filename": final_path.name,
                    "content_type": content_type,
                    "size": size,
                }
            )
            data["recording"] = {
                "status": "recording",
                "duration_seconds": duration_seconds,
                "mime_type": content_type,
                "byte_count": uploaded_bytes + size,
                "audio_chunk_count": len(stored_chunks),
                "updated_at": utc_now().isoformat(),
            }
            save_session(consultation_id, data)
        except Exception:
            Path(temporary_name).unlink(missing_ok=True)
            final_path.unlink(missing_ok=True)
            raise
        finally:
            await chunk.close()
    return {"chunk_index": chunk_index, "byte_count": size}


@router.put(
    "/{consultation_id}/recommendations",
    response_model=DoctorRecommendations,
)
def save_doctor_recommendations(
    consultation_id: str, recommendations: DoctorRecommendations
) -> DoctorRecommendations:
    with locked_session(consultation_id):
        try:
            data = get_doctor_consultation(consultation_id)
        except SessionNotFoundError as error:
            raise HTTPException(
                status_code=404, detail="Consultation not found."
            ) from error
        saved = recommendations.model_copy(update={"reviewed_at": utc_now()})
        data["doctor_recommendations"] = saved.model_dump(mode="json")
        data["summary_approved"] = False
        data["summary_approved_by"] = None
        data["summary_approved_at"] = None
        data["pdf_filename"] = None
        save_session(consultation_id, data)
        return saved


@router.post(
    "/{consultation_id}/approval",
    response_model=DoctorApproval,
)
def approve_consultation(
    consultation_id: str, request: ApprovalUpdate
) -> DoctorApproval:
    with locked_session(consultation_id):
        try:
            data = get_doctor_consultation(consultation_id)
        except SessionNotFoundError as error:
            raise HTTPException(
                status_code=404, detail="Consultation not found."
            ) from error
        if not request.approved:
            data["summary_approved"] = False
            data["summary_approved_by"] = None
            data["summary_approved_at"] = None
            data["pdf_filename"] = None
            save_session(consultation_id, data)
            return DoctorApproval(approved=False)
        if not data.get("summary"):
            raise HTTPException(
                status_code=409, detail="Generate the clinical summary before approval."
            )
        if data.get("patient_id") and not data.get("doctor_recommendations"):
            raise HTTPException(
                status_code=409,
                detail="Save doctor assessment and recommendations before approval.",
            )
        approved_at = utc_now()
        data["summary_approved"] = True
        data["summary_approved_by"] = DOCTOR_ID
        data["summary_approved_at"] = approved_at.isoformat()
        save_session(consultation_id, data)
        return DoctorApproval(
            approved=True,
            approved_by=DOCTOR_ID,
            approved_at=approved_at,
        )
