from datetime import date, datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .models.transcript import TranscriptRecord
from .models.consultation import DoctorApproval, DoctorRecommendations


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
    original_transcription: Optional[str] = Field(default=None, max_length=5000)

    @field_validator("question", "answer")
    @classmethod
    def require_nonblank_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Question and answer text cannot be blank.")
        return value


class ResponsesUpdate(APIModel):
    responses: list[QuestionResponse] = Field(default_factory=list, max_length=30)


class SessionLanguageRequest(APIModel):
    language: str = Field(pattern=r"^(en|te)$")


class PunctuationRequest(APIModel):
    text: str = Field(min_length=1, max_length=5000)
    language: str = Field(pattern=r"^(en|te)$")


class PunctuationResponse(APIModel):
    original_text: str
    formatted_text: str
    language: str


class ConversationRequest(APIModel):
    language: str = Field(default="en", pattern=r"^(en|te)$")
    consent: bool = False


class TranscriptProcessingRequest(APIModel):
    text: str = Field(max_length=100000)


class TranscriptBoundary(APIModel):
    start: int
    end: int
    text: str


class DetectedQuestion(APIModel):
    start: int
    end: int
    text: str


class TranscriptProcessingResponse(APIModel):
    processed_transcript: str
    sentence_boundaries: list[TranscriptBoundary]
    detected_questions: list[DetectedQuestion]
    processing_metadata: dict[str, Any]


class ConversationQuestion(APIModel):
    question: str = Field(min_length=1, max_length=500)
    enough_information: bool = False


class PatientQuestionRequest(APIModel):
    question: str = Field(min_length=1, max_length=2000)
    consent: bool = False

    @field_validator("question")
    @classmethod
    def require_nonblank_question(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Question cannot be blank.")
        return normalized


class PatientQuestionEntry(APIModel):
    question: str
    answer: str
    asked_at: datetime


class PatientQuestionResponse(APIModel):
    question: str
    answer: str


class ExtractedLabValue(APIModel):
    test_name: str
    value: str
    unit: str = ""
    reference_range: str = ""
    abnormal: bool = False


class LaboratoryFinding(ExtractedLabValue):
    source_document: str
    extraction_source: str = "automatic"


class ReportExtraction(APIModel):
    document_id: str
    filename: str
    extracted_text: str = ""
    lab_values: list[ExtractedLabValue] = Field(default_factory=list)
    processing_status: str = "processed"
    extraction_source: str = "automatic"


class ReportExtractionUpdate(APIModel):
    lab_values: list[ExtractedLabValue] = Field(max_length=100)


class SessionCreated(APIModel):
    session_id: str
    created_at: datetime


class SessionInformation(APIModel):
    session_id: str
    created_at: datetime
    updated_at: datetime
    language: str = "en"
    recording_consent_at: Optional[datetime] = None
    adaptive_question_consent_at: Optional[datetime] = None
    consultation_started_at: Optional[datetime] = None
    patient_id: Optional[str] = None
    doctor_id: Optional[str] = None
    recording: Optional[dict[str, Any]] = None
    transcript: Optional[TranscriptRecord] = None
    doctor_recommendations: Optional[DoctorRecommendations] = None
    patient_recommendations: Optional[dict[str, Any]] = None
    approval: Optional[DoctorApproval] = None
    information: Optional[PatientInformation] = None
    responses: list[QuestionResponse] = Field(default_factory=list)
    patient_questions: list[PatientQuestionEntry] = Field(default_factory=list)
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
    laboratory_findings: list[LaboratoryFinding] = Field(default_factory=list)
    patient_reported_information: list[str] = Field(default_factory=list)
    doctor_observations: list[str] = Field(default_factory=list)
    ai_generated_suggestions: list[str] = Field(default_factory=list)
    ai_generated_clinical_summary: str = ""
    missing_or_unavailable_information: list[str] = Field(default_factory=list)
    doctor_remarks: str = ""


class ClinicalSummaryRecord(APIModel):
    session_id: str
    summary: ClinicalSummary
    original_ai_summary: ClinicalSummary
    generated_at: datetime
    is_edited: bool = False
    approved: bool = False
    approved_by: Optional[str] = None
    approved_at: Optional[datetime] = None


class ClinicalSummaryUpdate(APIModel):
    summary: ClinicalSummary
    approved: bool = False


class PDFCreated(APIModel):
    download_url: str
    filename: str


SessionInformation.model_rebuild()
