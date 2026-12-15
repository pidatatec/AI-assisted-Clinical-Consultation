from fastapi import APIRouter, HTTPException

from ..models.transcript import (
    TranscriptCreate,
    TranscriptEdit,
    TranscriptRecord,
)
from ..services.consultation_service import get_doctor_consultation
from ..services.transcription.text_processing import process_transcript
from ..storage import SessionNotFoundError, locked_session, save_session, utc_now

router = APIRouter(prefix="/api/consultations", tags=["transcripts"])


def _session_data(consultation_id: str) -> dict:
    try:
        return get_doctor_consultation(consultation_id)
    except SessionNotFoundError as error:
        raise HTTPException(
            status_code=404, detail="Consultation not found."
        ) from error


def _record(consultation_id: str, transcript: dict) -> TranscriptRecord:
    return TranscriptRecord(
        consultation_id=consultation_id,
        **transcript,
    )


@router.get("/{consultation_id}/transcript", response_model=TranscriptRecord)
def get_transcript(consultation_id: str) -> TranscriptRecord:
    data = _session_data(consultation_id)
    transcript = data.get("transcript")
    if transcript is None:
        raise HTTPException(status_code=404, detail="Transcript not found.")
    return _record(consultation_id, transcript)


@router.post(
    "/{consultation_id}/transcript",
    response_model=TranscriptRecord,
    status_code=201,
)
def create_transcript(
    consultation_id: str, request: TranscriptCreate
) -> TranscriptRecord:
    with locked_session(consultation_id):
        data = _session_data(consultation_id)
        if data.get("transcript") is not None:
            raise HTTPException(
                status_code=409,
                detail="A transcript already exists; edit the processed transcript instead.",
            )
        processed = process_transcript(request.raw_transcript)
        transcript = {
            "raw_transcript": request.raw_transcript,
            "processed_transcript": processed.processed_transcript,
            "edited_transcript": processed.processed_transcript,
            "segments": [
                segment.model_dump(mode="json") for segment in request.segments
            ],
            "reviewed_at": None,
            "processing_metadata": processed.processing_metadata,
            "transcription_metadata": {},
            "updated_at": utc_now().isoformat(),
        }
        data["transcript"] = transcript
        data["transcript_processing_metadata"] = processed.processing_metadata
        data["transcript_boundaries"] = processed.sentence_boundaries
        data["transcript_questions"] = processed.detected_questions
        save_session(consultation_id, data)
        return _record(consultation_id, transcript)


@router.put(
    "/{consultation_id}/transcript",
    response_model=TranscriptRecord,
)
def edit_transcript(
    consultation_id: str, request: TranscriptEdit
) -> TranscriptRecord:
    with locked_session(consultation_id):
        data = _session_data(consultation_id)
        transcript = data.get("transcript")
        if transcript is None:
            raise HTTPException(status_code=404, detail="Transcript not found.")
        transcript["edited_transcript"] = request.edited_transcript
        transcript["reviewed_at"] = utc_now().isoformat()
        transcript["updated_at"] = utc_now().isoformat()
        data["transcript"] = transcript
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
        return _record(consultation_id, transcript)
