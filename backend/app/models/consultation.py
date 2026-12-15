from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class RecordingMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str
    duration_seconds: float = Field(ge=0)
    mime_type: str = Field(default="", max_length=100)
    byte_count: int = Field(default=0, ge=0)
    audio_chunk_count: int = Field(default=0, ge=0)
    updated_at: datetime


class RecordingMetadataUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str = Field(pattern=r"^(recording|paused|stopped)$")
    duration_seconds: float = Field(ge=0)
    mime_type: str = Field(default="", max_length=100)
    byte_count: int = Field(default=0, ge=0)


class DoctorRecommendations(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doctor_assessment: str = Field(default="", max_length=10000)
    precautions: str = Field(default="", max_length=10000)
    lifestyle_recommendations: str = Field(default="", max_length=10000)
    dietary_instructions: str = Field(default="", max_length=10000)
    follow_up_instructions: str = Field(default="", max_length=10000)
    additional_observations: str = Field(default="", max_length=10000)
    reviewed_at: datetime | None = None


class ApprovalUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approved: bool


class DoctorApproval(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approved: bool
    approved_by: str | None = None
    approved_at: datetime | None = None


class PatientRecommendationItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recommendation_id: str
    text: str = Field(min_length=1, max_length=3000)
    status: str = Field(default="pending", pattern=r"^(pending|approved|rejected)$")
    edited: bool = False


class RecommendationCategory(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[PatientRecommendationItem] = Field(default_factory=list, max_length=30)


class PatientRecommendations(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lifestyle: RecommendationCategory = Field(default_factory=RecommendationCategory)
    home_care: RecommendationCategory = Field(default_factory=RecommendationCategory)
    medical: RecommendationCategory = Field(default_factory=RecommendationCategory)
    insufficient_information: list[str] = Field(default_factory=list, max_length=30)
    generated_at: datetime
    reviewed_at: datetime | None = None


class PatientRecommendationsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lifestyle: RecommendationCategory
    home_care: RecommendationCategory
    medical: RecommendationCategory
    insufficient_information: list[str] = Field(default_factory=list, max_length=30)


class ConsultationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patient_id: str = Field(min_length=1)


class ConsultationRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consultation_id: str
    patient_id: str | None = None
    doctor_id: str | None = None
    patient_name: str
    started_at: datetime
    ended_at: datetime | None = None
    status: str
    recording: RecordingMetadata | None = None
    doctor_recommendations: DoctorRecommendations | None = None
    patient_recommendations: PatientRecommendations | None = None
    approval: DoctorApproval | None = None
