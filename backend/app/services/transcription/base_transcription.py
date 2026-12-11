from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path


class TranscriptionProviderUnavailableError(RuntimeError):
    pass


@dataclass(frozen=True)
class TranscriptSegment:
    text: str
    start_seconds: float | None = None
    end_seconds: float | None = None
    speaker: str | None = None


@dataclass(frozen=True)
class TranscriptionResult:
    provider: str
    language: str
    text: str
    segments: list[TranscriptSegment] = field(default_factory=list)
    metadata: dict[str, str] = field(default_factory=dict)


class BaseTranscriptionService(ABC):
    provider_name: str

    def accept_recognized_text(
        self,
        text: str,
        language: str = "te-en",
        start_seconds: float | None = None,
        end_seconds: float | None = None,
    ) -> TranscriptionResult:
        raise TranscriptionProviderUnavailableError(
            "The selected provider does not accept browser recognition results."
        )

    async def transcribe_files(
        self, audio_files: list[Path], language: str = "te-en"
    ) -> TranscriptionResult:
        raise TranscriptionProviderUnavailableError(
            f"{self.provider_name.capitalize()} does not transcribe saved audio files."
        )

    @abstractmethod
    async def transcribe_chunk(
        self,
        audio: bytes,
        mime_type: str,
        language: str,
        start_seconds: float,
    ) -> TranscriptionResult:
        raise NotImplementedError
