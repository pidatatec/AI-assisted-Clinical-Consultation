from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

PatientGender = Literal["Male", "Female", "Other"]


class PatientCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    age: int | None = Field(default=None, ge=0, le=130)
    gender: PatientGender | None = None
    contact_information: str | None = Field(default=None, max_length=200)
    medical_history: list[str] = Field(default_factory=list, max_length=100)
    existing_conditions: list[str] = Field(default_factory=list, max_length=100)
    previous_surgeries: list[str] = Field(default_factory=list, max_length=100)
    current_medications: list[str] = Field(default_factory=list, max_length=100)
    allergies: list[str] = Field(default_factory=list, max_length=100)

    @field_validator("name")
    @classmethod
    def require_nonblank_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Patient name cannot be blank.")
        return normalized


class PatientRecord(PatientCreate):
    gender: str | None = None
    patient_id: str
    doctor_id: str
    created_at: datetime
    updated_at: datetime
    last_consultation_at: datetime | None = None
