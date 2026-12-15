from datetime import date
from typing import Any

from .. import storage
from ..config import DOCTOR_ID
from ..models.consultation import ConsultationRecord
from ..storage import (
    PatientNotFoundError,
    SessionNotFoundError,
    create_session,
    load_patient,
    load_session,
    save_session,
    utc_now,
)
from .patient_service import mark_patient_consulted


def _record(data: dict[str, Any]) -> ConsultationRecord:
    information = data.get("information") or {}
    return ConsultationRecord(
        consultation_id=data["session_id"],
        patient_id=data.get("patient_id"),
        doctor_id=data.get("doctor_id"),
        patient_name=information.get("name") or "Not provided",
        started_at=data.get("consultation_started_at", data["created_at"]),
        ended_at=data.get("consultation_ended_at"),
        status=(
            "approved"
            if data.get("summary_approved")
            else "completed"
            if data.get("consultation_ended_at")
            else "in_progress"
        ),
        recording=(
            {
                **data["recording"],
                "audio_chunk_count": len(data.get("audio_chunks", [])),
            }
            if data.get("recording")
            else None
        ),
        doctor_recommendations=data.get("doctor_recommendations"),
        patient_recommendations=data.get("patient_recommendations"),
        approval={
            "approved": data.get("summary_approved", False),
            "approved_by": data.get("summary_approved_by"),
            "approved_at": data.get("summary_approved_at"),
        },
    )


def create_patient_consultation(patient_id: str) -> ConsultationRecord:
    try:
        patient = load_patient(patient_id)
    except PatientNotFoundError:
        raise
    if patient.get("doctor_id") != DOCTOR_ID:
        raise PatientNotFoundError
    now = utc_now()
    data = create_session()
    data["patient_id"] = patient_id
    data["doctor_id"] = DOCTOR_ID
    data["consultation_started_at"] = now.isoformat()
    data["information"] = {
        "name": patient["name"],
        "age": patient.get("age"),
        "gender": patient.get("gender"),
        "contact_information": patient.get("contact_information"),
        "consultation_date": date.today().isoformat(),
        "medical_conditions": (
            patient.get("medical_history", [])
            + patient.get("existing_conditions", [])
        ),
        "previous_surgeries": patient.get("previous_surgeries", []),
        "current_medications": patient.get("current_medications", []),
        "known_allergies": patient.get("allergies", []),
    }
    save_session(data["session_id"], data)
    mark_patient_consulted(patient_id, now)
    return _record(data)


def get_doctor_consultation(consultation_id: str) -> dict[str, Any]:
    data = load_session(consultation_id)
    if data.get("doctor_id") not in {None, DOCTOR_ID}:
        raise SessionNotFoundError
    return data


def get_doctor_consultation_record(consultation_id: str) -> ConsultationRecord:
    return _record(get_doctor_consultation(consultation_id))


def list_doctor_consultations(patient_id: str | None = None) -> list[ConsultationRecord]:
    storage.SESSIONS_ROOT.mkdir(parents=True, exist_ok=True)
    consultations = []
    for directory in storage.SESSIONS_ROOT.iterdir():
        if not directory.is_dir() or directory.is_symlink():
            continue
        data = load_session(directory.name)
        if data.get("doctor_id") not in {None, DOCTOR_ID}:
            continue
        if patient_id and data.get("patient_id") != patient_id:
            continue
        consultations.append(_record(data))
    return sorted(consultations, key=lambda record: record.started_at, reverse=True)
