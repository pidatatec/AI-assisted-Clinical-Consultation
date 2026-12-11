from .base_transcription import (
    BaseTranscriptionService,
    TranscriptionResult,
)
from pathlib import Path
from ...config import TRANSCRIPTION_PROVIDER


class TranscriptionManager:
    _PROVIDERS = {"browser", "shruti", "whisper"}

    def __init__(self, provider_name: str | None = None) -> None:
        self.provider_name = (provider_name or TRANSCRIPTION_PROVIDER).lower()
        if self.provider_name not in self._PROVIDERS:
            raise ValueError(
                f"Unsupported transcription provider: {self.provider_name}"
            )
        self._service: BaseTranscriptionService | None = None

    def _get_service(self) -> BaseTranscriptionService:
        if self._service is None:
            if self.provider_name == "browser":
                from .browser_transcription import BrowserTranscriptionService

                self._service = BrowserTranscriptionService()
            elif self.provider_name == "shruti":
                from .shruti_service import ShrutiTranscriptionService

                self._service = ShrutiTranscriptionService()
            else:
                from .whisper_service import WhisperTranscriptionService

                self._service = WhisperTranscriptionService()
        return self._service

    async def transcribe_chunk(
        self,
        audio: bytes,
        mime_type: str,
        language: str = "te-en",
        start_seconds: float = 0,
    ) -> TranscriptionResult:
        return await self._get_service().transcribe_chunk(
            audio=audio,
            mime_type=mime_type,
            language=language,
            start_seconds=start_seconds,
        )

    async def transcribe_files(
        self, audio_files: list[Path], language: str = "te-en"
    ) -> TranscriptionResult:
        return await self._get_service().transcribe_files(audio_files, language)

    def accept_browser_result(
        self,
        text: str,
        language: str = "te-en",
        start_seconds: float | None = None,
        end_seconds: float | None = None,
    ) -> TranscriptionResult:
        service = self._get_service()
        return service.accept_recognized_text(
            text=text,
            language=language,
            start_seconds=start_seconds,
            end_seconds=end_seconds,
        )
