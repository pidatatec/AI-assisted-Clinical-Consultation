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
    PatientRecommendations,
    PatientRecommendationsUpdate,
    RecordingMetadataUpdate,
)
from ..services.consultation_service import (
    create_patient_consultation,
    get_doctor_consultation,
    get_doctor_consultation_record,
    list_doctor_consultations,
)
from ..services.transcription import TranscriptionManager
from ..services.transcription.text_processing import process_transcript
from ..services.transcription.base_transcription import (
    TranscriptionProviderUnavailableError,
)
from ..models.transcript import TranscriptRecord
from ..config import DOCTOR_ID, MAX_AUDIO_CHUNK_BYTES, MAX_CONSULTATION_AUDIO_BYTES
from ..services.patient_service import get_doctor_patient
from ..storage import (
    PatientNotFoundError,
    SessionNotFoundError,
    session_path,
)
from ..storage import locked_session, save_session, utc_now
from ..services.signatures import signature_path
from ..services.recommendations import generate_patient_recommendations
from ..services.gemini import (
    GeminiConfigurationError,
    GeminiGenerationError,
    GeminiUnavailableError,
)

router = APIRouter(prefix="/api/consultations", tags=["consultations"])
_SHRUTI_MANAGER = TranscriptionManager("shruti")
_AUDIO_TYPES = {
    "audio/webm": ".webm",
    "audio/ogg": ".ogg",
    "audio/wav": ".wav",
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
}


@router.post("/{consultation_id}/patient-recommendations/generate", response_model=PatientRecommendations)
def generate_recommendations(consultation_id: str) -> PatientRecommendations:
    with locked_session(consultation_id):
        try:
            data = get_doctor_consultation(consultation_id)
            patient = get_doctor_patient(data["patient_id"])
        except SessionNotFoundError as error:
            raise HTTPException(status_code=404, detail="Consultation not found.") from error
        except (PatientNotFoundError, KeyError) as error:
            raise HTTPException(status_code=404, detail="Consultation patient not found.") from error
        transcript = data.get("transcript") or {}
        if not transcript.get("reviewed_at") or not transcript.get("edited_transcript", "").strip():
            raise HTTPException(
                status_code=409,
                detail="Save the doctor-reviewed transcript before generating recommendations.",
            )
        try:
            generated = generate_patient_recommendations(data, patient.model_dump(mode="json"))
        except GeminiConfigurationError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        except GeminiUnavailableError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        except GeminiGenerationError as error:
            raise HTTPException(status_code=502, detail=str(error)) from error
        saved = PatientRecommendations(
            **generated,
            generated_at=utc_now(),
        )
        data["patient_recommendations"] = saved.model_dump(mode="json")
        data["pdf_filename"] = None
        save_session(consultation_id, data)
        return saved


@router.put("/{consultation_id}/patient-recommendations", response_model=PatientRecommendations)
def update_recommendations(
    consultation_id: str, update: PatientRecommendationsUpdate
) -> PatientRecommendations:
    with locked_session(consultation_id):
        try:
            data = get_doctor_consultation(consultation_id)
        except SessionNotFoundError as error:
            raise HTTPException(status_code=404, detail="Consultation not found.") from error
        previous = data.get("patient_recommendations")
        if not previous:
            raise HTTPException(status_code=409, detail="Generate recommendations before reviewing them.")
        old_text = {
            item["recommendation_id"]: item["text"]
            for key in ("lifestyle", "home_care", "medical")
            for item in previous.get(key, {}).get("items", [])
        }
        updated = update.model_dump(mode="json")
        for key in ("lifestyle", "home_care", "medical"):
            for item in updated[key]["items"]:
                prior = old_text.get(item["recommendation_id"])
                if prior is None:
                    raise HTTPException(status_code=400, detail="Unknown recommendation item.")
                item["edited"] = item["text"] != prior or bool(item.get("edited"))
        saved = PatientRecommendations(
            **updated,
            generated_at=previous["generated_at"],
            reviewed_at=utc_now(),
        )
        data["patient_recommendations"] = saved.model_dump(mode="json")
        data["pdf_filename"] = None
        save_session(consultation_id, data)
        return saved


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


@router.post(
    "/{consultation_id}/transcript/transcribe",
    response_model=TranscriptRecord,
)
async def transcribe_consultation(consultation_id: str) -> TranscriptRecord:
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
                detail="Transcription requires a patient-linked consultation.",
            )
        if not data.get("recording_consent_at"):
            raise HTTPException(
                status_code=400,
                detail="Patient recording consent is required before transcription.",
            )
        if (data.get("recording") or {}).get("status") != "stopped":
            raise HTTPException(
                status_code=409,
                detail="Stop the consultation recording before transcription.",
            )
        chunks = sorted(data.get("audio_chunks", []), key=lambda item: item["index"])
        chunk_snapshot = [
            (item["index"], item["filename"]) for item in chunks
        ]
        audio_directory = directory / "audio"
        audio_files = []
        for item in chunks:
            audio_path = (audio_directory / item["filename"]).resolve()
            if audio_path.parent != audio_directory.resolve() or not audio_path.is_file():
                raise HTTPException(
                    status_code=409,
                    detail="A saved consultation audio chunk is missing.",
                )
            audio_files.append(audio_path)
        if not audio_files:
            raise HTTPException(
                status_code=409,
                detail="No recorded audio is available to transcribe.",
            )

    try:
        transcription = await _SHRUTI_MANAGER.transcribe_files(audio_files, "te-en")
    except TranscriptionProviderUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except (RuntimeError, ValueError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    processed = process_transcript(transcription.text)
    with locked_session(consultation_id):
        try:
            data = get_doctor_consultation(consultation_id)
        except SessionNotFoundError as error:
            raise HTTPException(
                status_code=404, detail="Consultation not found."
            ) from error
        if not data.get("recording_consent_at"):
            raise HTTPException(
                status_code=400,
                detail="Patient recording consent is required before transcription.",
            )
        current_chunks = sorted(
            data.get("audio_chunks", []), key=lambda item: item["index"]
        )
        if (
            (data.get("recording") or {}).get("status") != "stopped"
            or [(item["index"], item["filename"]) for item in current_chunks]
            != chunk_snapshot
        ):
            raise HTTPException(
                status_code=409,
                detail="The recording changed during transcription. Retry with the stopped recording.",
            )
        now = utc_now().isoformat()
        transcript = {
            "raw_transcript": transcription.text,
            "processed_transcript": processed.processed_transcript,
            "edited_transcript": processed.processed_transcript,
            "segments": [],
            "reviewed_at": None,
            "processing_metadata": processed.processing_metadata,
            "transcription_metadata": {
                **transcription.metadata,
                "provider": transcription.provider,
                "language": transcription.language,
            },
            "updated_at": now,
        }
        data["transcript"] = transcript
        data["transcript_processing_metadata"] = processed.processing_metadata
        data["transcript_boundaries"] = processed.sentence_boundaries
        data["transcript_questions"] = processed.detected_questions
        # A retry produces a new draft; any summary and approval based on the
        # previous transcript are no longer valid.
        data["summary"] = None
        data["original_ai_summary"] = None
        data["summary_generated_at"] = None
        data["summary_edited"] = False
        data["summary_approved"] = False
        data["summary_approved_by"] = None
        data["summary_approved_at"] = None
        data["doctor_recommendations"] = None
        data["patient_recommendations"] = None
        data["pdf_filename"] = None
        save_session(consultation_id, data)
        return TranscriptRecord(consultation_id=consultation_id, **transcript)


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
            data.setdefault("approval_audit", []).append({
                "consultation_id": consultation_id,
                "doctor_id": DOCTOR_ID,
                "action": "revoked",
                "timestamp": utc_now().isoformat(),
            })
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
        if not signature_path(DOCTOR_ID).is_file():
            raise HTTPException(
                status_code=409,
                detail="Upload a doctor signature before approving and signing this consultation.",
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
        data.setdefault("approval_audit", []).append({
            "consultation_id": consultation_id,
            "doctor_id": DOCTOR_ID,
            "action": "approved_and_signed",
            "timestamp": approved_at.isoformat(),
        })
        save_session(consultation_id, data)
        return DoctorApproval(
            approved=True,
            approved_by=DOCTOR_ID,
            approved_at=approved_at,
        )
