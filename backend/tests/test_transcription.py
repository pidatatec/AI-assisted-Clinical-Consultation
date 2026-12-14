import asyncio
import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from fastapi.testclient import TestClient

from backend.app import main
from backend.app.services.transcription.text_processing import process_transcript
from backend.app.services.transcription import (
    TranscriptionManager,
    TranscriptionProviderUnavailableError,
)
from backend.app.services.transcription import shruti_service
from backend.app.services.transcription.base_transcription import TranscriptionResult


class TranscriptionProviderTests(unittest.TestCase):
    def test_browser_results_preserve_text_timestamps_and_unknown_speaker(self):
        manager = TranscriptionManager("browser")
        result = manager.accept_browser_result(
            "  I have fever, నాకు cough  ",
            language="te-en",
            start_seconds=4.5,
            end_seconds=7.0,
        )
        self.assertEqual(result.text, "I have fever, నాకు cough")
        self.assertEqual(result.provider, "browser")
        self.assertEqual(result.language, "te-en")
        self.assertEqual(result.segments[0].start_seconds, 4.5)
        self.assertEqual(result.segments[0].end_seconds, 7.0)
        self.assertIsNone(result.segments[0].speaker)

    def test_providers_are_lazy_and_unintegrated_models_fail_clearly(self):
        for provider in ("whisper",):
            manager = TranscriptionManager(provider)
            self.assertIsNone(manager._service)
            with self.assertRaisesRegex(
                TranscriptionProviderUnavailableError,
                f"{provider.capitalize()} transcription is not integrated.",
            ):
                asyncio.run(
                    manager.transcribe_chunk(
                        audio=b"audio",
                        mime_type="audio/webm",
                        language="te-en",
                    )
                )


class ShrutiServiceTests(unittest.TestCase):
    def tearDown(self):
        shruti_service._load_model.cache_clear()

    def test_ffmpeg_path_override_is_resolved_independently_of_the_cwd(self):
        with tempfile.TemporaryDirectory() as directory:
            executable = Path(directory) / "ffmpeg.exe"
            executable.write_bytes(b"ffmpeg")
            with patch.dict(os.environ, {"FFMPEG_PATH": str(executable)}):
                with patch.object(shruti_service.shutil, "which", return_value=None):
                    self.assertEqual(
                        shruti_service._find_ffmpeg(), str(executable.resolve())
                    )

    @unittest.skipUnless(os.name == "nt", "WinGet discovery is Windows-specific")
    def test_ffmpeg_is_discovered_from_the_winget_install_location(self):
        with tempfile.TemporaryDirectory() as directory:
            executable = (
                Path(directory)
                / "Microsoft"
                / "WinGet"
                / "Packages"
                / "Gyan.FFmpeg_test"
                / "ffmpeg-9.1-full_build"
                / "bin"
                / "ffmpeg.exe"
            )
            executable.parent.mkdir(parents=True)
            executable.write_bytes(b"ffmpeg")
            with patch.dict(
                os.environ,
                {"LOCALAPPDATA": directory, "FFMPEG_PATH": ""},
            ):
                with patch.object(shruti_service.shutil, "which", return_value=None):
                    self.assertEqual(
                        shruti_service._find_ffmpeg(), str(executable.resolve())
                    )

    def test_model_load_is_lazy_and_cached_by_model_path(self):
        with tempfile.TemporaryDirectory() as directory:
            model_path = Path(directory) / "shruti-telugu.cact"
            model_bytes = b"mock-model"
            model_path.write_bytes(model_bytes)
            factory = Mock(return_value=object())
            with patch.multiple(
                shruti_service,
                MODEL_SIZE_BYTES=len(model_bytes),
                MODEL_SHA256=hashlib.sha256(model_bytes).hexdigest(),
            ):
                with patch.dict(
                    sys.modules, {"cactus": SimpleNamespace(Whistle=factory)}
                ):
                    self.assertEqual(
                        shruti_service._load_model.cache_info().currsize, 0
                    )
                    first = shruti_service._load_model(str(model_path))
                    second = shruti_service._load_model(str(model_path))
            self.assertIs(first, second)
            factory.assert_called_once_with(str(model_path))

    def test_incomplete_or_corrupt_model_is_rejected_before_native_load(self):
        with tempfile.TemporaryDirectory() as directory:
            model_path = Path(directory) / "shruti-telugu.cact"
            model_path.write_bytes(b"partial")
            with self.assertRaisesRegex(
                TranscriptionProviderUnavailableError, "incomplete"
            ):
                shruti_service._load_model(str(model_path))

            model_bytes = b"complete but incorrect"
            model_path.write_bytes(model_bytes)
            with patch.object(shruti_service, "MODEL_SIZE_BYTES", len(model_bytes)):
                with self.assertRaisesRegex(
                    TranscriptionProviderUnavailableError, "checksum is invalid"
                ):
                    shruti_service._load_model(str(model_path))

    def test_missing_model_and_runtime_report_actionable_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / "missing.cact"
            with self.assertRaisesRegex(
                TranscriptionProviderUnavailableError, "model was not found"
            ):
                shruti_service._load_model(str(missing))

    def test_relative_model_path_override_is_resolved_from_backend_directory(self):
        with patch.dict(os.environ, {"SHRUTI_MODEL_PATH": "custom-models/shruti.cact"}):
            service = shruti_service.ShrutiTranscriptionService()
        self.assertEqual(
            service.model_path,
            (shruti_service.BACKEND_ROOT / "custom-models" / "shruti.cact").resolve(),
        )

    def test_blank_model_path_setting_uses_configured_default(self):
        with patch.dict(os.environ, {"SHRUTI_MODEL_PATH": ""}):
            service = shruti_service.ShrutiTranscriptionService()
        self.assertEqual(service.model_path, shruti_service.DEFAULT_MODEL_PATH.resolve())

    def test_audio_conversion_combines_chunks_without_changing_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = root / "chunk_00000.webm"
            second = root / "chunk_00001.webm"
            first.write_bytes(b"webm-part-one")
            second.write_bytes(b"webm-part-two")

            def fake_ffmpeg(args, **kwargs):
                Path(args[-1]).write_bytes(b"wav-audio")
                return SimpleNamespace(returncode=0, stderr="")

            with patch.object(shruti_service.subprocess, "run", side_effect=fake_ffmpeg) as run:
                wav = shruti_service._convert_to_wav([first, second], root / "work")

            self.assertEqual(wav.read_bytes(), b"wav-audio")
            self.assertEqual(first.read_bytes(), b"webm-part-one")
            self.assertEqual(second.read_bytes(), b"webm-part-two")
            command = run.call_args.args[0]
            self.assertEqual(command[command.index("-ac") + 1], "1")
            self.assertEqual(command[command.index("-ar") + 1], "16000")
            self.assertEqual(
                (root / "work" / "consultation-source.audio").read_bytes(),
                b"webm-part-onewebm-part-two",
            )

    def test_transcription_uses_cached_model_and_returns_text_without_segments(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model_path = root / "shruti-telugu.cact"
            model_path.write_bytes(b"mock-model")
            audio = root / "recording.wav"
            audio.write_bytes(b"original-audio")
            model = SimpleNamespace(
                transcribe=Mock(
                    return_value={"text": "నాకు fever ఉంది", "language": "te"}
                )
            )

            def fake_ffmpeg(args, **kwargs):
                Path(args[-1]).write_bytes(b"normalized-wav")
                return SimpleNamespace(returncode=0, stderr="")

            service = shruti_service.ShrutiTranscriptionService(model_path)
            with patch.object(shruti_service, "_load_model", return_value=model) as load:
                with patch.object(shruti_service.subprocess, "run", side_effect=fake_ffmpeg):
                    result = asyncio.run(service.transcribe_files([audio]))

            self.assertEqual(result.text, "నాకు fever ఉంది")
            self.assertEqual(result.language, "te")
            self.assertEqual(result.segments, [])
            self.assertEqual(result.metadata["audio_sample_rate"], "16000")
            self.assertEqual(audio.read_bytes(), b"original-audio")
            load.assert_called_once_with(str(model_path.resolve()))
            model.transcribe.assert_called_once()

    def test_inference_runs_through_to_thread_and_surfaces_conversion_errors(self):
        service = shruti_service.ShrutiTranscriptionService("/missing/model.cact")
        expected = TranscriptionResult("shruti", "te", "text")
        with patch.object(asyncio, "to_thread", new=AsyncMock(return_value=expected)) as worker:
            result = asyncio.run(service.transcribe_files([Path("audio.webm")]))
        self.assertIs(result, expected)
        worker.assert_awaited_once()

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "broken.webm"
            source.write_bytes(b"bad")
            with patch.object(
                shruti_service.subprocess,
                "run",
                return_value=SimpleNamespace(returncode=1, stderr="invalid data"),
            ):
                with self.assertRaisesRegex(RuntimeError, "could not be decoded"):
                    shruti_service._convert_to_wav([source], Path(directory) / "work")

    def test_model_inference_failure_is_returned_as_a_clear_retry_error(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            audio = root / "recording.webm"
            audio.write_bytes(b"audio")
            wav = root / "prepared.wav"
            wav.write_bytes(b"normalized")
            model = SimpleNamespace(
                transcribe=Mock(side_effect=RuntimeError("native engine failed"))
            )
            service = shruti_service.ShrutiTranscriptionService(root / "model.cact")
            with patch.object(
                shruti_service, "_convert_to_wav", return_value=wav
            ):
                with patch.object(shruti_service, "_cached_model", return_value=model):
                    with self.assertRaisesRegex(RuntimeError, "Retry"):
                        service._transcribe_files_sync([audio], "te-en")



class TranscriptionManagerTests(unittest.TestCase):
    def test_unknown_provider_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unsupported transcription provider"):
            TranscriptionManager("unknown")


class RuleBasedTranscriptProcessingTests(unittest.TestCase):
    def test_english_statements_questions_and_sentence_ending(self):
        result = process_transcript(
            "I have fever and cough. When did the pain start"
        )
        self.assertEqual(
            result.processed_transcript,
            "I have fever and cough. When did the pain start?",
        )
        self.assertEqual(len(result.sentence_boundaries), 2)
        self.assertEqual(len(result.detected_questions), 1)

    def test_telugu_statement_and_question_patterns(self):
        self.assertEqual(
            process_transcript("మీకు ఎప్పటి నుంచి fever ఉంది").processed_transcript,
            "మీకు ఎప్పటి నుంచి fever ఉంది?",
        )
        self.assertEqual(
            process_transcript(
                "నాకు రెండు రోజుల నుంచి fever ఉంది నాకు cough కూడా ఉంది"
            ).processed_transcript,
            "నాకు రెండు రోజుల నుంచి fever ఉంది. నాకు cough కూడా ఉంది.",
        )

    def test_mixed_script_segments_without_transliteration(self):
        result = process_transcript(
            "I have fever and cough నాకు body pains కూడా ఉన్నాయి"
        )
        self.assertEqual(
            result.processed_transcript,
            "I have fever and cough. నాకు body pains కూడా ఉన్నాయి.",
        )
        self.assertEqual(result.processing_metadata["scripts"], ["latin", "telugu"])

    def test_telugu_either_or_question_is_not_split(self):
        result = process_transcript("మీకు fever ఉందా లేదా cough ఉందా")
        self.assertEqual(result.processed_transcript, "మీకు fever ఉందా లేదా cough ఉందా?")
        self.assertEqual(len(result.sentence_boundaries), 1)
        self.assertEqual(len(result.detected_questions), 1)

    def test_symptom_lists_receive_basic_commas(self):
        self.assertEqual(
            process_transcript("I have fever cough headache").processed_transcript,
            "I have fever, cough, headache.",
        )
        self.assertEqual(
            process_transcript(
                "నాకు జ్వరం దగ్గు తలనొప్పి ఉన్నాయి"
            ).processed_transcript,
            "నాకు జ్వరం, దగ్గు, తలనొప్పి ఉన్నాయి.",
        )

    def test_medication_dosage_and_scripts_are_preserved(self):
        transcript = "I have taken Metformin 500 mg twice daily"
        result = process_transcript(transcript)
        self.assertEqual(
            result.processed_transcript,
            "I have taken Metformin 500 mg twice daily.",
        )
        self.assertIn("Metformin 500 mg", result.processed_transcript)
        self.assertIn("twice daily", result.processed_transcript)

    def test_empty_and_unclear_transcripts_are_not_invented_or_punctuated(self):
        self.assertEqual(process_transcript("").processed_transcript, "")
        self.assertEqual(process_transcript("   ").sentence_boundaries, [])
        self.assertEqual(process_transcript("hmm").processed_transcript, "hmm")

    def test_processing_endpoint_returns_boundaries_questions_and_metadata(self):
        with TestClient(main.app) as client:
            response = client.post(
                "/api/transcripts/process",
                json={"text": "మీకు fever ఉందా"},
            )
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(payload["processed_transcript"], "మీకు fever ఉందా?")
        self.assertEqual(len(payload["sentence_boundaries"]), 1)
        self.assertEqual(len(payload["detected_questions"]), 1)
        self.assertIn("rules_applied", payload["processing_metadata"])
