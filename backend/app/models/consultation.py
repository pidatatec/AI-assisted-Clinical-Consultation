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
    approval: DoctorApproval | None = None
