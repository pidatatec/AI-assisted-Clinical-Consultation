from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class APIModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PatientInformation(APIModel):
    name: str = Field(min_length=1, max_length=120)
    age: Optional[int] = Field(default=None, ge=0, le=130)
    gender: Optional[str] = Field(default=None, max_length=80)
    contact_information: Optional[str] = Field(default=None, max_length=200)
    consultation_date: date
    medical_conditions: list[str] = Field(default_factory=list)
    previous_surgeries: list[str] = Field(default_factory=list)
    current_medications: list[str] = Field(default_factory=list)
    known_allergies: list[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def require_patient_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Patient name cannot be blank.")
        return normalized


class QuestionResponse(APIModel):
    question: str = Field(min_length=1, max_length=500)
    answer: str = Field(min_length=1, max_length=5000)

    @field_validator("question", "answer")
    @classmethod
    def require_nonblank_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Question and answer text cannot be blank.")
        return value


class ResponsesUpdate(APIModel):
    responses: list[QuestionResponse] = Field(default_factory=list, max_length=30)


class SessionCreated(APIModel):
    session_id: str
    created_at: datetime


class SessionInformation(APIModel):
    session_id: str
    created_at: datetime
    updated_at: datetime
    information: Optional[PatientInformation] = None
    responses: list[QuestionResponse] = Field(default_factory=list)
    documents: list["UploadedDocument"] = Field(default_factory=list)
    summary: Optional["ClinicalSummaryRecord"] = None


class UploadedDocument(APIModel):
    document_id: str
    filename: str
    size: int
    content_type: str
    uploaded_at: datetime


class ConsentRequest(APIModel):
    consent: bool


class InvestigationReport(APIModel):
    source_document: str
    findings: str = ""
    test_values: list[str] = Field(default_factory=list)


class ClinicalSummary(APIModel):
    patient_information: PatientInformation
    chief_complaints: list[str] = Field(default_factory=list)
    history_of_present_illness: str = ""
    associated_symptoms: list[str] = Field(default_factory=list)
    relevant_medical_history: list[str] = Field(default_factory=list)
    current_medications: list[str] = Field(default_factory=list)
    known_allergies: list[str] = Field(default_factory=list)
    previous_investigation_reports: list[InvestigationReport] = Field(
        default_factory=list
    )
    ai_generated_clinical_summary: str = ""
    missing_or_unavailable_information: list[str] = Field(default_factory=list)


class ClinicalSummaryRecord(APIModel):
    session_id: str
    summary: ClinicalSummary
    original_ai_summary: ClinicalSummary
    generated_at: datetime
    is_edited: bool = False


class ClinicalSummaryUpdate(APIModel):
    summary: ClinicalSummary


class PDFCreated(APIModel):
    download_url: str
    filename: str


SessionInformation.model_rebuild()
