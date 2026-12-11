from .base_transcription import (
    BaseTranscriptionService,
    TranscriptionProviderUnavailableError,
    TranscriptionResult,
)


class WhisperTranscriptionService(BaseTranscriptionService):
    provider_name = "whisper"

    async def transcribe_chunk(
        self,
        audio: bytes,
        mime_type: str,
        language: str,
        start_seconds: float,
    ) -> TranscriptionResult:
        raise TranscriptionProviderUnavailableError(
            "Whisper transcription is not integrated."
        )
