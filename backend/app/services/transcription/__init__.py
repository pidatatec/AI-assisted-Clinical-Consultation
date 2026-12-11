"""Model-independent transcription and transcript-processing interfaces."""

from .base_transcription import (
    BaseTranscriptionService,
    TranscriptSegment,
    TranscriptionProviderUnavailableError,
    TranscriptionResult,
)
from .transcription_manager import TranscriptionManager

__all__ = [
    "BaseTranscriptionService",
    "TranscriptSegment",
    "TranscriptionManager",
    "TranscriptionProviderUnavailableError",
    "TranscriptionResult",
]
