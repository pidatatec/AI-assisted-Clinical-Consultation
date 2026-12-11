from .base_transcription import (
    BaseTranscriptionService,
    TranscriptionProviderUnavailableError,
    TranscriptionResult,
)


class ShrutiTranscriptionService(BaseTranscriptionService):
    provider_name = "shruti"

    async def transcribe_chunk(
        self,
        audio: bytes,
        mime_type: str,
        language: str,
        start_seconds: float,
    ) -> TranscriptionResult:
        raise TranscriptionProviderUnavailableError(
            "Shruti transcription is not integrated."
        )
