import asyncio
import unittest

from fastapi.testclient import TestClient

from backend.app import main
from backend.app.services.transcription.text_processing import process_transcript
from backend.app.services.transcription import (
    TranscriptionManager,
    TranscriptionProviderUnavailableError,
)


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
        for provider in ("shruti", "whisper"):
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
