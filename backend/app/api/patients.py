from fastapi import APIRouter, HTTPException

from ..models.patient import PatientCreate, PatientRecord
from ..services.patient_service import (
    create_doctor_patient,
    get_doctor_patient,
    list_doctor_patients,
    update_doctor_patient,
)
from ..storage import PatientNotFoundError

router = APIRouter(prefix="/api/patients", tags=["patients"])


@router.get("", response_model=list[PatientRecord])
def list_patients() -> list[PatientRecord]:
    return list_doctor_patients()


@router.post("", response_model=PatientRecord, status_code=201)
def create_patient(request: PatientCreate) -> PatientRecord:
    return create_doctor_patient(request)


@router.get("/{patient_id}", response_model=PatientRecord)
def get_patient(patient_id: str) -> PatientRecord:
    try:
        return get_doctor_patient(patient_id)
    except PatientNotFoundError as error:
        raise HTTPException(status_code=404, detail="Patient not found.") from error


@router.put("/{patient_id}", response_model=PatientRecord)
def update_patient(patient_id: str, request: PatientCreate) -> PatientRecord:
    try:
        return update_doctor_patient(patient_id, request)
    except PatientNotFoundError as error:
        raise HTTPException(status_code=404, detail="Patient not found.") from error
