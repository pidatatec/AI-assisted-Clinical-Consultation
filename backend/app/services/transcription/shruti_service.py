"""Local Shruti transcription through the Cactus Whistle runtime."""

import asyncio
import hashlib
import json
import logging
import os
import shutil
import subprocess
import tempfile
import threading
from functools import lru_cache
from pathlib import Path
from typing import Any

from .base_transcription import (
    BaseTranscriptionService,
    TranscriptionProviderUnavailableError,
    TranscriptionResult,
)
from ...config import BACKEND_ROOT, MODELS_DIR

PROJECT_ROOT = BACKEND_ROOT.parent


def _shruti_model_config() -> dict[str, Any]:
    registry_path = BACKEND_ROOT / "model_registry.json"
    try:
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
        return next(model for model in registry["models"] if model["id"] == "shruti-telugu")
    except (OSError, ValueError, KeyError, StopIteration) as error:
        raise RuntimeError(
            f"The Shruti Telugu model configuration is unavailable: {registry_path}"
        ) from error


SHRUTI_MODEL_CONFIG = _shruti_model_config()
DEFAULT_MODEL_PATH = (
    MODELS_DIR
    / SHRUTI_MODEL_CONFIG["install_subdirectory"]
    / SHRUTI_MODEL_CONFIG["filename"]
)
MODEL_SIZE_BYTES = int(SHRUTI_MODEL_CONFIG["size_bytes"])
MODEL_SHA256 = SHRUTI_MODEL_CONFIG["sha256"].lower()
_MODEL_LOAD_LOCK = threading.Lock()
_INFERENCE_LOCK = threading.Lock()
_LOGGER = logging.getLogger(__name__)


def _find_ffmpeg() -> str:
    configured_path = os.environ.get("FFMPEG_PATH")
    if configured_path:
        executable = Path(configured_path).expanduser()
        if executable.is_dir():
            executable /= "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
        if executable.is_file():
            return str(executable.resolve())
        raise RuntimeError(
            f"FFMPEG_PATH does not point to an FFmpeg executable: {executable}"
        )

    executable = shutil.which("ffmpeg")
    if executable:
        return executable

    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            package_root = Path(local_app_data) / "Microsoft" / "WinGet" / "Packages"
            candidates = package_root.glob(
                "Gyan.FFmpeg_*/**/bin/ffmpeg.exe"
            )
            for candidate in sorted(
                (path for path in candidates if path.is_file()),
                key=lambda path: path.stat().st_mtime,
                reverse=True,
            ):
                return str(candidate.resolve())

    raise RuntimeError(
        "FFmpeg is required to prepare recorded audio for Shruti. Install "
        "FFmpeg, add it to PATH, or set FFMPEG_PATH to its executable."
    )


def _validate_model_file(path: Path) -> None:
    try:
        exists = path.is_file()
        size = path.stat().st_size if exists else 0
    except OSError as error:
        raise TranscriptionProviderUnavailableError(
            f"The Shruti Telugu model could not be accessed at {path}."
        ) from error
    if not exists:
        raise TranscriptionProviderUnavailableError(
            "Shruti Telugu model was not found at "
            f"{path}. Run the project setup script to install required models."
        )
    if size != MODEL_SIZE_BYTES:
        raise TranscriptionProviderUnavailableError(
            "The Shruti Telugu model is incomplete or has an unexpected size. "
            "Re-download shruti-telugu.cact from udgamlabs/shruti-telugu."
        )
    digest = hashlib.sha256()
    try:
        with path.open("rb") as model_file:
            while chunk := model_file.read(1024 * 1024):
                digest.update(chunk)
    except OSError as error:
        raise TranscriptionProviderUnavailableError(
            f"The Shruti Telugu model could not be read from {path}."
        ) from error
    if digest.hexdigest() != MODEL_SHA256:
        raise TranscriptionProviderUnavailableError(
            "The Shruti Telugu model checksum is invalid. Re-download "
            "shruti-telugu.cact from udgamlabs/shruti-telugu."
        )


@lru_cache(maxsize=1)
def _load_model(model_path: str) -> Any:
    path = Path(model_path)
    _validate_model_file(path)
    try:
        # The package's usage telemetry is not needed for local transcription.
        os.environ.setdefault("CACTUS_TELEMETRY", "0")
        from cactus import Whistle
    except ImportError as error:
        raise TranscriptionProviderUnavailableError(
            "Shruti requires cactus-compute. Install backend dependencies and retry."
        ) from error
    try:
        return Whistle(str(path))
    except Exception as error:
        _LOGGER.exception("Shruti could not load model from %s", path)
        raise TranscriptionProviderUnavailableError(
            "Shruti could not load the Telugu model. Check that the local model "
            "file is valid and compatible with cactus-compute. "
            f"Runtime error: {error}"
        ) from error


def _cached_model(model_path: str) -> Any:
    # lru_cache protects its dictionary but can still run the wrapped function
    # more than once when concurrent requests miss the same key.
    with _MODEL_LOAD_LOCK:
        return _load_model(model_path)


def _result_text(result: Any) -> tuple[str, str]:
    if isinstance(result, dict):
        if result.get("success") is False:
            raise RuntimeError(str(result.get("error") or "Shruti inference failed."))
        text = result.get("text") or result.get("response") or ""
        language = result.get("language")
    elif isinstance(result, str):
        text, language = result, None
    else:
        text = getattr(result, "text", "")
        language = getattr(result, "language", None)
    if not isinstance(text, str):
        raise RuntimeError("Shruti returned an unsupported transcription result.")
    return text.strip(), language if isinstance(language, str) else "te-en"


def _convert_to_wav(audio_files: list[Path], working_directory: Path) -> Path:
    if not audio_files:
        raise ValueError("No recorded audio chunks were found for this consultation.")
    working_directory.mkdir(parents=True, exist_ok=True)
    source_path = working_directory / "consultation-source.audio"
    wav_path = working_directory / "consultation-16khz-mono.wav"
    try:
        with source_path.open("wb") as destination:
            for audio_file in audio_files:
                with audio_file.open("rb") as source:
                    while chunk := source.read(1024 * 1024):
                        destination.write(chunk)
    except OSError as error:
        raise RuntimeError("The saved consultation audio could not be read.") from error

    try:
        ffmpeg = _find_ffmpeg()
        conversion = subprocess.run(
            [
                ffmpeg,
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-i",
                str(source_path),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "pcm_s16le",
                str(wav_path),
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=600,
        )
    except FileNotFoundError as error:
        raise RuntimeError(
            "FFmpeg is required to prepare recorded audio for Shruti. Install "
            "FFmpeg and make sure it is available on PATH."
        ) from error
    except subprocess.TimeoutExpired as error:
        raise RuntimeError("Audio conversion timed out. Retry transcription.") from error
    except OSError as error:
        raise RuntimeError("FFmpeg could not prepare the recorded audio.") from error

    if conversion.returncode != 0 or not wav_path.is_file() or wav_path.stat().st_size == 0:
        detail = (conversion.stderr or "").strip()
        raise RuntimeError(
            "The saved recording could not be decoded. Check that its audio "
            "format is supported."
            + (f" ({detail[-500:]})" if detail else "")
        )
    return wav_path


class ShrutiTranscriptionService(BaseTranscriptionService):
    provider_name = "shruti"

    def __init__(self, model_path: Path | str | None = None) -> None:
        configured_path = model_path or os.environ.get(
            SHRUTI_MODEL_CONFIG["model_path_environment_variable"]
        ) or DEFAULT_MODEL_PATH
        path = Path(configured_path).expanduser()
        self.model_path = (
            path if path.is_absolute() else BACKEND_ROOT / path
        ).resolve()

    async def transcribe_files(
        self, audio_files: list[Path], language: str = "te-en"
    ) -> TranscriptionResult:
        return await asyncio.to_thread(
            self._transcribe_files_sync, audio_files, language
        )

    def _transcribe_files_sync(
        self, audio_files: list[Path], language: str
    ) -> TranscriptionResult:
        with tempfile.TemporaryDirectory(prefix="carenote-shruti-") as directory:
            wav_path = _convert_to_wav(audio_files, Path(directory))
            model = _cached_model(str(self.model_path))
            try:
                # The model is shared across requests; serialize calls in case the
                # native runtime keeps mutable inference state on the model object.
                with _INFERENCE_LOCK:
                    raw_result = model.transcribe(str(wav_path))
                text, detected_language = _result_text(raw_result)
            except TranscriptionProviderUnavailableError:
                raise
            except Exception as error:
                _LOGGER.exception("Shruti inference failed")
                raise RuntimeError(
                    "Shruti could not transcribe this recording. Retry, or check "
                    "that the audio contains clear speech. "
                    f"Runtime error: {error}"
                ) from error

        return TranscriptionResult(
            provider=self.provider_name,
            language=detected_language or language,
            text=text,
            # Shruti is called without timestamp or diarization options.
            segments=[],
            metadata={
                "model": self.model_path.name,
                "audio_sample_rate": "16000",
                "audio_channels": "1",
                "audio_format": "wav",
            },
        )

    async def transcribe_chunk(
        self,
        audio: bytes,
        mime_type: str,
        language: str = "te-en",
        start_seconds: float = 0,
    ) -> TranscriptionResult:
        suffix = {
            "audio/webm": ".webm",
            "audio/ogg": ".ogg",
            "audio/wav": ".wav",
            "audio/mpeg": ".mp3",
            "audio/mp4": ".m4a",
        }.get(mime_type.split(";", 1)[0].lower())
        if suffix is None:
            raise TranscriptionProviderUnavailableError(
                f"Shruti does not support the recorded audio type: {mime_type}."
            )
        return await asyncio.to_thread(self._transcribe_chunk_sync, audio, suffix, language)

    def _transcribe_chunk_sync(
        self, audio: bytes, suffix: str, language: str
    ) -> TranscriptionResult:
        with tempfile.TemporaryDirectory(prefix="carenote-shruti-") as directory:
            source = Path(directory) / f"chunk{suffix}"
            source.write_bytes(audio)
            return self._transcribe_files_sync([source], language)
