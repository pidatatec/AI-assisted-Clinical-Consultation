from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class TranscriptSegment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    start_seconds: float | None = Field(default=None, ge=0)
    end_seconds: float | None = Field(default=None, ge=0)
    speaker: str | None = None


class TranscriptCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    raw_transcript: str = Field(max_length=100000)
    segments: list[TranscriptSegment] = Field(default_factory=list, max_length=5000)


class TranscriptEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    edited_transcript: str = Field(max_length=100000)


class TranscriptRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consultation_id: str
    raw_transcript: str
    processed_transcript: str
    edited_transcript: str
    segments: list[TranscriptSegment] = Field(default_factory=list)
    updated_at: datetime
    reviewed_at: datetime | None = None
    processing_metadata: dict[str, Any] = Field(default_factory=dict)
    transcription_metadata: dict[str, Any] = Field(default_factory=dict)
