from .base_transcription import (
    BaseTranscriptionService,
    TranscriptSegment,
    TranscriptionProviderUnavailableError,
    TranscriptionResult,
)


class BrowserTranscriptionService(BaseTranscriptionService):
    provider_name = "browser"

    async def transcribe_chunk(
        self,
        audio: bytes,
        mime_type: str,
        language: str,
        start_seconds: float,
    ) -> TranscriptionResult:
        raise TranscriptionProviderUnavailableError(
            "Browser speech recognition runs in the client; submit its recognized text instead."
        )

    def accept_recognized_text(
        self,
        text: str,
        language: str = "te-en",
        start_seconds: float | None = None,
        end_seconds: float | None = None,
    ) -> TranscriptionResult:
        normalized = text.strip()
        segments = (
            [
                TranscriptSegment(
                    text=normalized,
                    start_seconds=start_seconds,
                    end_seconds=end_seconds,
                )
            ]
            if normalized
            else []
        )
        return TranscriptionResult(
            provider=self.provider_name,
            language=language,
            text=normalized,
            segments=segments,
        )
