from uuid import uuid4

from ..config import DOCTOR_ID
from ..models.patient import PatientCreate, PatientRecord
from ..storage import (
    PatientNotFoundError,
    create_patient as persist_patient,
    list_patients as load_patients,
    load_patient,
    locked_session,
    save_patient,
    utc_now,
)


def list_doctor_patients() -> list[PatientRecord]:
    records = [
        PatientRecord.model_validate(record)
        for record in load_patients()
        if record.get("doctor_id") == DOCTOR_ID
    ]
    return sorted(records, key=lambda record: record.updated_at, reverse=True)


def get_doctor_patient(patient_id: str) -> PatientRecord:
    try:
        record = load_patient(patient_id)
    except PatientNotFoundError:
        raise
    if record.get("doctor_id") != DOCTOR_ID:
        raise PatientNotFoundError
    return PatientRecord.model_validate(record)


def create_doctor_patient(request: PatientCreate) -> PatientRecord:
    now = utc_now()
    patient_id = str(uuid4())
    patient = PatientRecord(
        **request.model_dump(),
        patient_id=patient_id,
        doctor_id=DOCTOR_ID,
        created_at=now,
        updated_at=now,
    )
    with locked_session(f"patient:{patient_id}"):
        persist_patient(patient.model_dump(mode="json"))
    return patient


def update_doctor_patient(
    patient_id: str, request: PatientCreate
) -> PatientRecord:
    with locked_session(f"patient:{patient_id}"):
        patient = get_doctor_patient(patient_id)
        updated = PatientRecord(
            **request.model_dump(),
            patient_id=patient.patient_id,
            doctor_id=patient.doctor_id,
            created_at=patient.created_at,
            updated_at=utc_now(),
            last_consultation_at=patient.last_consultation_at,
        )
        save_patient(patient_id, updated.model_dump(mode="json"))
    return updated


def mark_patient_consulted(patient_id: str, occurred_at) -> None:
    with locked_session(f"patient:{patient_id}"):
        patient = get_doctor_patient(patient_id)
        updated = patient.model_copy(
            update={"last_consultation_at": occurred_at, "updated_at": utc_now()}
        )
        save_patient(patient_id, updated.model_dump(mode="json"))
