import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pymupdf as fitz
from fastapi.testclient import TestClient
from PIL import Image

from backend.app import main, storage
from backend.app.api import consultations as consultation_api
from backend.app.schemas import ClinicalSummary, PatientInformation
from backend.app.services.documents import extract_document_text, validate_document
from backend.app.services import gemini as gemini_service
from backend.app.services.punctuation_service import format_text
from backend.app.services.pdf import build_pdf
from backend.app.services.signatures import TEST_SIGNATURE_PATH, signature_path
from backend.app.services.transcription.base_transcription import TranscriptionResult


class TeluguPdfTests(unittest.TestCase):
    def _verify_script_pdf(self, directory, name, language, patient_name,
                           complaint, summary_text, transcript=""):
        summary = ClinicalSummary(
            patient_information=PatientInformation(
                name=patient_name,
                age=30,
                consultation_date="2026-12-09",
            ),
            chief_complaints=[complaint],
            ai_generated_clinical_summary=summary_text,
        )
        output = Path(directory) / f"{name}.pdf"
        build_pdf(
            summary,
            output,
            f"{name}-session",
            "2026-12-09T00:00:00Z",
            False,
            language,
            consultation_transcript=transcript,
        )
        document = fitz.open(output)
        try:
            extracted = "\n".join(page.get_text() for page in document)
            fonts = [font for page in document for font in page.get_fonts()]
            printed_text = patient_name + complaint + summary_text + transcript
            has_telugu = language == "te" or any(
                "\u0c00" <= character <= "\u0c7f"
                for character in printed_text
            )
            has_other_indic = any(
                "\u0900" <= character <= "\u0bff"
                or "\u0c80" <= character <= "\u0d7f"
                for character in printed_text
            )
            if has_telugu:
                telugu_fonts = [font for font in fonts if "NotoSansTelugu" in font[3]]
                self.assertTrue(telugu_fonts, "Telugu PDF must use embedded Noto Sans Telugu")
                for font in telugu_fonts:
                    extracted_font = document.extract_font(font[0])
                    self.assertTrue(extracted_font[3], "Noto Sans Telugu must be embedded")
            else:
                self.assertFalse(any("NotoSansTelugu" in font[3] for font in fonts))
            if has_other_indic:
                indic_fonts = [font for font in fonts if "Nirmala" in font[3]]
                self.assertTrue(indic_fonts, "Other Indic PDF text must use an embedded fallback font")
                for font in indic_fonts:
                    extracted_font = document.extract_font(font[0])
                    self.assertTrue(extracted_font[3], "Indic fallback font must be embedded")
            self.assertIn(patient_name, extracted)
            self.assertIn(complaint, extracted)
            self.assertIn(summary_text, extracted)
            if transcript:
                self.assertIn(transcript, extracted)
            return output
        finally:
            document.close()

    def test_script_based_font_selection_for_english_telugu_and_mixed_text(self):
        telugu = (
            "\u0c28\u0c3e\u0c15\u0c41 \u0c1c\u0c4d\u0c35\u0c30\u0c02 "
            "\u0c09\u0c02\u0c26\u0c3f. \u0c2e\u0c40\u0c15\u0c41 "
            "\u0c24\u0c32\u0c28\u0c4a\u0c2a\u0c4d\u0c2a\u0c3f "
            "\u0c0e\u0c28\u0c4d\u0c28\u0c3f \u0c30\u0c4b\u0c1c\u0c41\u0c32\u0c41?"
        )
        mixed = telugu + " Fever for 2 days; take 500 mg paracetamol."
        devanagari = "\u0915\u093e\u092b\u093c"
        cases = (
            ("english-only", "en", "Patient One", "Fever", "Fever for two days.", ""),
            ("telugu-only", "te", telugu, telugu, telugu, ""),
            ("mixed-en", "en", "Patient Two", mixed, mixed, ""),
            ("english-session-telugu-transcript", "en", "Patient Three",
             "Headache", "Headache for two days.", mixed),
            ("telugu-session-english-terms", "te", "Patient Four",
             "fever diagnosis", "Metformin 500 mg once daily.", "Fever and BP review."),
            ("other-indic-fallback", "en", "Patient Five", devanagari,
             devanagari + " reported.", ""),
        )
        with tempfile.TemporaryDirectory() as directory:
            outputs = []
            for name, language, patient_name, complaint, summary_text, transcript in cases:
                outputs.append(
                    self._verify_script_pdf(
                        directory, name, language, patient_name, complaint,
                        summary_text, transcript,
                    )
                )
            self.assertEqual(len(outputs), 6)

    def test_build_pdf_with_telugu_font_and_text(self):
        patient = PatientInformation(
            name="విద్యార్థి",
            age=30,
            consultation_date="2026-12-09",
            medical_conditions=[],
            previous_surgeries=[],
            current_medications=[],
            known_allergies=[],
        )
        summary = ClinicalSummary(
            patient_information=patient,
            chief_complaints=["తలనొప్పి"],
            history_of_present_illness="రెండు రోజులుగా తలనొప్పి ఉంది.",
            ai_generated_clinical_summary="వైద్యుల సమీక్ష అవసరం.",
        )
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "telugu.pdf"
            build_pdf(
                summary,
                output,
                "telugu-session",
                "2026-12-09T00:00:00Z",
                False,
                "te",
            )
            document = fitz.open(output)
            text = "\n".join(page.get_text() for page in document)
            document.close()
            self.assertIn("వైద్య సారాంశం", text)
            self.assertIn("తలనొప్పి", text)
            self.assertNotIn("\ue000", text)

    def test_signature_section_embeds_test_image_and_handles_missing_image(self):
        summary = ClinicalSummary(
            patient_information=PatientInformation(name="Signature Patient", consultation_date="2026-12-09"),
            chief_complaints=["Review"],
            ai_generated_clinical_summary="Reviewed summary.",
        )
        with tempfile.TemporaryDirectory() as directory:
            signed_path = Path(directory) / "signed.pdf"
            build_pdf(
                summary, signed_path, "test-consultation", "2026-12-09T00:00:00Z",
                False, approved=True, doctor_name="Test Doctor",
                doctor_designation="Physician", approved_by="Test Doctor",
                approved_at="2026-12-09T00:00:00Z",
                doctor_signature_path=TEST_SIGNATURE_PATH, test_signature=True,
            )
            document = fitz.open(signed_path)
            text = "\n".join(page.get_text() for page in document)
            self.assertIn("Doctor's Approval", text)
            self.assertIn("TEST SIGNATURE", text)
            self.assertIn("Test Doctor", text)
            self.assertTrue(any(page.get_images() for page in document))
            document.close()

            missing_path = Path(directory) / "missing.pdf"
            build_pdf(
                summary, missing_path, "test-consultation", "2026-12-09T00:00:00Z",
                False, approved=True, doctor_name="Test Doctor",
                approved_at="2026-12-09T00:00:00Z",
            )
            document = fitz.open(missing_path)
            self.assertIn("No registered doctor signature is available.", "\n".join(page.get_text() for page in document))
            self.assertFalse(any(page.get_images() for page in document))
            document.close()

    def test_long_telugu_paragraphs_and_tables_remain_searchable_across_pages(self):
        patient = PatientInformation(
            name="విద్యార్థి",
            age=30,
            consultation_date="2026-12-09",
        )
        long_text = "రెండు రోజులుగా తలనొప్పి ఉంది మరియు ఇతర వివరాలు నమోదు చేయబడ్డాయి. " * 24
        summary = ClinicalSummary(
            patient_information=patient,
            chief_complaints=["తలనొప్పి"],
            history_of_present_illness=long_text,
            previous_investigation_reports=[
                {
                    "source_document": "నివేదిక.txt",
                    "findings": long_text,
                    "test_values": [
                        f"పరీక్ష విలువ {index}: {index + 1} mg/dL"
                        for index in range(35)
                    ],
                }
            ],
            laboratory_findings=[
                {
                    "source_document": "నివేదిక.txt",
                    "extraction_source": "corrected",
                    "test_name": "హీమోగ్లోబిన్",
                    "value": "10",
                    "unit": "g/dL",
                    "reference_range": "12-16",
                    "abnormal": True,
                }
            ],
            ai_generated_clinical_summary=long_text,
            doctor_remarks="వైద్యుడి సమీక్ష అవసరం.",
        )
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "long-telugu.pdf"
            build_pdf(
                summary,
                output,
                "telugu-session",
                "2026-12-09T00:00:00Z",
                True,
                "te",
            )
            document = fitz.open(output)
            text = "\n".join(page.get_text() for page in document)
            self.assertGreater(document.page_count, 1)
            self.assertIn("వైద్య సారాంశం", text)
            self.assertIn("వైద్యుడి వ్యాఖ్యలు", text)
            self.assertIn("పరీక్ష విలువ 34: 35 mg/dL", text)
            self.assertIn("ఫలితాలు", text)
            self.assertIn("హీమోగ్లోబిన్", text)
            self.assertIn("సరిచేసిన", text)
            self.assertNotIn("Patient Information", text)
            self.assertNotIn("\ue000", text)
            self.assertTrue(any(page.search_for("తలనొప్పి") for page in document))
            self.assertTrue(
                any("NotoSansTelugu" in font[3] for page in document for font in page.get_fonts())
            )
            document.close()


class PunctuationServiceTests(unittest.TestCase):
    def test_english_question_and_termination(self):
        self.assertEqual(format_text("Do you have fever", "en"), "Do you have fever?")
        self.assertEqual(
            format_text("I have been feeling tired for two days", "en"),
            "I have been feeling tired for two days.",
        )

    def test_english_lists_and_exclamations(self):
        self.assertEqual(
            format_text("I have fever cough and headache", "en"),
            "I have fever, cough, and headache.",
        )
        self.assertEqual(format_text("Oh that hurts", "en"), "Oh, that hurts!")

    def test_telugu_preserves_script_and_punctuation(self):
        self.assertEqual(format_text("మీకు జ్వరం ఉందా", "te"), "మీకు జ్వరం ఉందా?")
        self.assertEqual(format_text("నాకు జ్వరం దగ్గు తలనొప్పి ఉన్నాయి", "te"), "నాకు జ్వరం, దగ్గు, తలనొప్పి ఉన్నాయి।")
        self.assertEqual(format_text("అయ్యో చాలా నొప్పిగా ఉంది", "te"), "అయ్యో! చాలా నొప్పిగా ఉంది")


class GeminiLanguageTests(unittest.TestCase):
    def test_adaptive_intake_can_stop_without_returning_another_question(self):
        client = SimpleNamespace(
            models=SimpleNamespace(
                generate_content=lambda **_: SimpleNamespace(
                    parsed={"question": "", "enough_information": True},
                    text=None,
                )
            )
        )
        with patch.object(gemini_service, "_client", return_value=client):
            result = gemini_service.generate_next_question({}, [], "te")
        self.assertEqual(result, {"question": "", "enough_information": True})

    def test_telugu_patient_question_rejects_non_telugu_answer(self):
        client = SimpleNamespace(
            models=SimpleNamespace(
                generate_content=lambda **_: SimpleNamespace(
                    text="Please contact your clinician."
                )
            )
        )
        with patch.object(gemini_service, "_client", return_value=client):
            with self.assertRaisesRegex(
                gemini_service.GeminiGenerationError, "Telugu"
            ):
                gemini_service.generate_patient_answer("ఏం చేయాలి?", "te")


class DocumentServiceTests(unittest.TestCase):
    def test_extracts_supported_document_text(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            text_path = root / "report.txt"
            text_path.write_text("Blood panel: values included.", encoding="utf-8")
            self.assertEqual(
                extract_document_text(text_path), "Blood panel: values included."
            )
            validate_document(text_path)

            word_path = root / "report.docx"
            from docx import Document

            word = Document()
            word.add_paragraph("Previous consultation notes.")
            word.save(word_path)
            validate_document(word_path)
            self.assertIn("Previous consultation", extract_document_text(word_path))

            pdf_path = root / "report.pdf"
            document = fitz.open()
            page = document.new_page()
            page.insert_text((72, 72), "Imaging report text.")
            document.save(pdf_path)
            document.close()
            validate_document(pdf_path)
            self.assertIn("Imaging report text", extract_document_text(pdf_path))

    def test_rejects_mismatched_and_invalid_document_types(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            fake_pdf = Path(temporary_directory) / "report.pdf"
            fake_pdf.write_bytes(b"not a PDF")
            with self.assertRaises(ValueError):
                validate_document(fake_pdf)


class GeminiCleanupTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.intake = self.root / "intake.txt"
        self.intake.write_text("Patient Name: Original Name\n", encoding="utf-8")
        self.image = self.root / "scan.png"
        Image.new("RGB", (2, 2), "white").save(self.image)
        self.information = {
            "name": "Original Name",
            "age": 34,
            "gender": None,
            "contact_information": None,
            "consultation_date": "2026-12-08",
            "medical_conditions": [],
            "previous_surgeries": [],
            "current_medications": [],
            "known_allergies": [],
        }
        self.document = {
            "filename": "scan.png",
            "stored_name": "scan.png",
        }

    def tearDown(self):
        self.temporary_directory.cleanup()

    def test_missing_api_key_fails_with_configuration_message(self):
        from unittest.mock import patch

        with patch.dict("os.environ", {"GEMINI_API_KEY": ""}):
            with self.assertRaisesRegex(
                gemini_service.GeminiConfigurationError, "GEMINI_API_KEY"
            ):
                gemini_service._client()

    def test_sdk_automatic_retries_are_disabled_for_controlled_retry_budget(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}):
            with patch.object(gemini_service.genai, "Client") as client_factory:
                gemini_service._client()

        retry_options = client_factory.call_args.kwargs["http_options"].retry_options
        self.assertEqual(retry_options.attempts, 1)

    def _summary(self, patient_name):
        patient = PatientInformation.model_validate(
            {**self.information, "name": patient_name}
        )
        return ClinicalSummary(
            patient_information=patient,
            ai_generated_clinical_summary="Draft.",
        )

    def test_remote_upload_is_deleted_and_patient_identity_is_preserved(self):
        class FakeFiles:
            deleted = []
            uploaded = []

            def upload(self, file):
                self.uploaded.append(file)
                return SimpleNamespace(name="remote/scan")

            def delete(self, name):
                self.deleted.append(name)

        expected_summary = self._summary("Gemini invented name")

        class FakeModels:
            def generate_content(self, **kwargs):
                self.assert_file_was_attached = any(
                    getattr(item, "name", None) == "remote/scan"
                    for item in kwargs["contents"]
                )
                assert "scan.png" in kwargs["contents"][0]
                return SimpleNamespace(parsed=expected_summary)

        client = SimpleNamespace(files=FakeFiles(), models=FakeModels())
        with patch.object(gemini_service, "_client", return_value=client):
            summary = gemini_service.generate_summary(
                patient_information=self.information,
                responses=[],
                intake_path=self.intake,
                documents=[self.document],
                session_directory=self.root,
            )
        self.assertEqual(summary.patient_information.name, "Original Name")
        self.assertTrue(client.models.assert_file_was_attached)
        self.assertEqual(client.files.deleted, ["remote/scan"])

    def test_remote_upload_is_deleted_when_generation_fails(self):
        class FakeFiles:
            deleted = []
            uploaded = []

            def upload(self, file):
                self.uploaded.append(file)
                return SimpleNamespace(name="remote/scan")

            def delete(self, name):
                self.deleted.append(name)

        class FakeModels:
            def generate_content(self, **kwargs):
                self.called_with_config = "config" in kwargs
                raise RuntimeError("model failure")

        client = SimpleNamespace(files=FakeFiles(), models=FakeModels())
        with patch.object(gemini_service, "_client", return_value=client):
            with self.assertRaises(gemini_service.GeminiGenerationError):
                gemini_service.generate_summary(
                    patient_information=self.information,
                    responses=[],
                    intake_path=self.intake,
                    documents=[self.document],
                    session_directory=self.root,
                )
        self.assertEqual(client.files.deleted, ["remote/scan"])

    def test_gemini_api_error_is_logged_without_exposing_details_to_caller(self):
        from google.genai.errors import ClientError

        class FakeFiles:
            def upload(self, **kwargs):
                assert Path(kwargs["file"]).is_file()
                return SimpleNamespace(name="remote/scan")

            def delete(self, **kwargs):
                assert kwargs["name"] == "remote/scan"

        class FakeModels:
            calls = 0

            def generate_content(self, **kwargs):
                self.calls += 1
                assert kwargs["model"]
                raise ClientError(
                    400,
                    {
                        "error": {
                            "code": 400,
                            "status": "INVALID_ARGUMENT",
                            "message": "Unsupported response schema. test-api-key",
                            "details": [{"private_marker": "must not be logged"}],
                        }
                    },
                )

        client = SimpleNamespace(files=FakeFiles(), models=FakeModels())
        with patch.dict("os.environ", {"GEMINI_API_KEY": "test-api-key"}):
            with patch.object(gemini_service, "_client", return_value=client):
                with patch.object(gemini_service.time, "sleep") as sleep:
                    with self.assertLogs(gemini_service.logger, level="ERROR") as logs:
                        with self.assertRaisesRegex(
                            gemini_service.GeminiGenerationError,
                            "Please retry",
                        ):
                            gemini_service.generate_summary(
                                patient_information=self.information,
                                responses=[],
                                intake_path=self.intake,
                                documents=[self.document],
                                session_directory=self.root,
                            )

        logged_error = "\n".join(logs.output)
        self.assertIn("400 (INVALID_ARGUMENT)", logged_error)
        self.assertNotIn("Unsupported response schema.", logged_error)
        self.assertNotIn("private_marker", logged_error)
        self.assertNotIn("test-api-key", logged_error)
        self.assertEqual(client.models.calls, 1)
        sleep.assert_not_called()

    def test_invalid_api_key_error_is_not_retried(self):
        from google.genai.errors import ClientError

        class FakeFiles:
            def upload(self, file):
                assert Path(file).is_file()
                return SimpleNamespace(name="remote/scan")

            def delete(self, name):
                assert name == "remote/scan"

        class FakeModels:
            calls = 0

            def generate_content(self, **kwargs):
                assert kwargs["model"]
                self.calls += 1
                raise ClientError(
                    401,
                    {
                        "error": {
                            "code": 401,
                            "status": "UNAUTHENTICATED",
                            "message": "Invalid API key.",
                        }
                    },
                )

        client = SimpleNamespace(files=FakeFiles(), models=FakeModels())
        with patch.object(gemini_service, "_client", return_value=client):
            with patch.object(gemini_service.time, "sleep") as sleep:
                with self.assertRaises(gemini_service.GeminiGenerationError):
                    gemini_service.generate_summary(
                        patient_information=self.information,
                        responses=[],
                        intake_path=self.intake,
                        documents=[self.document],
                        session_directory=self.root,
                    )

        self.assertEqual(client.models.calls, 1)
        sleep.assert_not_called()

    def test_transient_gemini_errors_retry_with_jitter_and_reuse_request(self):
        from google.genai.errors import ServerError

        class FakeFiles:
            uploaded = []
            deleted = []

            def upload(self, file):
                self.uploaded.append(file)
                return SimpleNamespace(name="remote/scan")

            def delete(self, name):
                self.deleted.append(name)

        expected_summary = self._summary("Gemini invented name")

        class FakeModels:
            calls = []

            def generate_content(self, **kwargs):
                self.calls.append(kwargs)
                if len(self.calls) <= 2:
                    status = 503 if len(self.calls) == 1 else 500
                    raise ServerError(
                        status,
                        {
                            "error": {
                                "code": status,
                                "status": "UNAVAILABLE",
                                "message": "Temporary provider failure.",
                            }
                        },
                    )
                return SimpleNamespace(parsed=expected_summary)

        client = SimpleNamespace(files=FakeFiles(), models=FakeModels())
        with patch.object(gemini_service, "_client", return_value=client):
            with patch.object(
                gemini_service.random,
                "uniform",
                side_effect=[0.1, 0.2],
            ) as jitter:
                with patch.object(gemini_service.time, "sleep") as sleep:
                    with self.assertLogs(
                        gemini_service.logger, level="WARNING"
                    ) as logs:
                        summary = gemini_service.generate_summary(
                            patient_information=self.information,
                            responses=[
                                {
                                    "question": "What is bothering you?",
                                    "answer": "Headache for three days.",
                                }
                            ],
                            intake_path=self.intake,
                            documents=[self.document],
                            session_directory=self.root,
                        )

        self.assertEqual(summary.patient_information.name, "Original Name")
        self.assertEqual(len(client.models.calls), 3)
        self.assertEqual(len(client.files.uploaded), 1)
        self.assertEqual(client.files.deleted, ["remote/scan"])
        self.assertEqual(client.models.calls[0]["contents"][0], client.models.calls[1]["contents"][0])
        self.assertIs(
            client.models.calls[0]["contents"][1],
            client.models.calls[1]["contents"][1],
        )
        self.assertIs(client.models.calls[0]["config"], client.models.calls[2]["config"])
        self.assertIn("Headache for three days.", client.models.calls[0]["contents"][0])
        self.assertEqual(jitter.call_count, 2)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [0.1, 0.2])
        retry_logs = "\n".join(logs.output)
        self.assertIn("attempt 1/4 failed with HTTP 503", retry_logs)
        self.assertIn("attempt 2/4 failed with HTTP 500", retry_logs)
        self.assertNotIn("Original Name", retry_logs)

    def test_exhausted_transient_errors_raise_service_unavailable(self):
        from google.genai.errors import ServerError

        class FakeFiles:
            uploaded = []
            deleted = []

            def upload(self, file):
                self.uploaded.append(file)
                return SimpleNamespace(name="remote/scan")

            def delete(self, name):
                self.deleted.append(name)

        class FakeModels:
            calls = 0

            def generate_content(self, **kwargs):
                assert kwargs["model"]
                self.calls += 1
                raise ServerError(
                    503,
                    {
                        "error": {
                            "code": 503,
                            "status": "UNAVAILABLE",
                            "message": "Temporary provider failure.",
                        }
                    },
                )

        client = SimpleNamespace(files=FakeFiles(), models=FakeModels())
        with patch.object(gemini_service, "_client", return_value=client):
            with patch.object(gemini_service.random, "uniform", return_value=0.25):
                with patch.object(gemini_service.time, "sleep") as sleep:
                    with self.assertLogs(
                        gemini_service.logger, level="WARNING"
                    ) as logs:
                        with self.assertRaises(
                            gemini_service.GeminiUnavailableError
                        ) as raised:
                            gemini_service.generate_summary(
                                patient_information=self.information,
                                responses=[],
                                intake_path=self.intake,
                                documents=[self.document],
                                session_directory=self.root,
                            )

        self.assertIn("saved", str(raised.exception))
        self.assertIn("without re-entering", str(raised.exception))
        self.assertEqual(client.models.calls, 4)
        self.assertEqual(len(sleep.call_args_list), 3)
        self.assertEqual(len(client.files.uploaded), 1)
        self.assertEqual(client.files.deleted, ["remote/scan"])
        self.assertIn("failed after 4 attempts with HTTP 503", "\n".join(logs.output))


class PatientWorkflowAPITests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.sessions_root = Path(self.temporary_directory.name) / "sessions"
        self.sessions_root.mkdir()
        self.patients_root = Path(self.temporary_directory.name) / "patients"
        self.signatures_root = Path(self.temporary_directory.name) / "doctor-signatures"
        self.signature_storage_patch = patch(
            "backend.app.services.signatures.SIGNATURES_ROOT", self.signatures_root
        )
        self.signature_storage_patch.start()
        self.storage_patch = patch.object(storage, "SESSIONS_ROOT", self.sessions_root)
        self.storage_patch.start()
        self.patients_patch = patch.object(storage, "PATIENTS_ROOT", self.patients_root)
        self.patients_patch.start()
        self.generate_patch = patch.object(
            main, "generate_summary", side_effect=self._generate_summary
        )
        self.generate_mock = self.generate_patch.start()
        self.client_context = TestClient(main.app)
        self.client = self.client_context.__enter__()

    def tearDown(self):
        self.client_context.__exit__(None, None, None)
        self.generate_patch.stop()
        self.patients_patch.stop()
        self.storage_patch.stop()
        self.signature_storage_patch.stop()
        self.temporary_directory.cleanup()

    def _generate_summary(self, **kwargs):
        self.intake_path = kwargs["intake_path"]
        self.intake_text = self.intake_path.read_text(encoding="utf-8")
        self.transcript_text = kwargs.get("transcript_text")
        return ClinicalSummary(
            patient_information=PatientInformation.model_validate(
                kwargs["patient_information"]
            ),
            chief_complaints=["Patient-reported headache."],
            history_of_present_illness="Duration reported as five days.",
            associated_symptoms=[],
            relevant_medical_history=[],
            current_medications=[],
            known_allergies=[],
            previous_investigation_reports=[],
            ai_generated_clinical_summary="Draft summary for doctor review.",
            missing_or_unavailable_information=[],
        )

    def _create_session(self):
        response = self.client.post("/api/patient/session")
        self.assertEqual(response.status_code, 201)
        return response.json()["session_id"]

    def test_doctor_can_register_patient_and_start_linked_consultation(self):
        profile = self.client.get("/api/doctors/me")
        self.assertEqual(profile.status_code, 200, profile.text)
        self.assertTrue(profile.json()["doctor_id"])

        patient = self.client.post(
            "/api/patients",
            json={
                "name": "Workflow Patient",
                "age": 46,
                "gender": "Female",
                "medical_history": ["Asthma"],
                "existing_conditions": ["Hypertension"],
                "previous_surgeries": ["Appendectomy"],
                "current_medications": ["Medication A 5 mg"],
                "allergies": ["Penicillin"],
            },
        )
        self.assertEqual(patient.status_code, 201, patient.text)
        patient_id = patient.json()["patient_id"]
        self.assertEqual(patient.json()["doctor_id"], profile.json()["doctor_id"])
        self.assertEqual(
            self.client.get("/api/patients").json()[0]["patient_id"], patient_id
        )

        started = self.client.post(
            "/api/consultations",
            json={"patient_id": patient_id},
        )
        self.assertEqual(started.status_code, 201, started.text)
        consultation_id = started.json()["consultation_id"]
        self.assertEqual(started.json()["patient_id"], patient_id)
        self.assertEqual(started.json()["status"], "in_progress")

        consultation = self.client.get(f"/api/consultations/{consultation_id}")
        self.assertEqual(consultation.status_code, 200, consultation.text)
        self.assertEqual(consultation.json()["patient_id"], patient_id)
        session = self.client.get(
            f"/api/patient/{consultation_id}/information"
        )
        information = session.json()["information"]
        self.assertEqual(information["name"], "Workflow Patient")
        self.assertEqual(
            information["medical_conditions"],
            ["Asthma", "Hypertension"],
        )
        self.assertEqual(information["current_medications"], ["Medication A 5 mg"])
        self.assertIsNotNone(consultation.json()["started_at"])
        history = self.client.get(
            f"/api/consultations?patient_id={patient_id}"
        )
        self.assertEqual(
            [entry["consultation_id"] for entry in history.json()],
            [consultation_id],
        )

    def test_deleting_consultation_preserves_patient_and_other_consultations(self):
        patient = self.client.post(
            "/api/patients",
            json={"name": "Preserved Patient", "medical_history": ["Asthma"]},
        )
        self.assertEqual(patient.status_code, 201, patient.text)
        patient_id = patient.json()["patient_id"]
        consultations = [
            self.client.post(
                "/api/consultations",
                json={"patient_id": patient_id},
            )
            for _ in range(2)
        ]
        for response in consultations:
            self.assertEqual(response.status_code, 201, response.text)

        deleted_id = consultations[0].json()["consultation_id"]
        preserved_id = consultations[1].json()["consultation_id"]
        removed = self.client.delete(f"/api/patient/{deleted_id}")

        self.assertEqual(removed.status_code, 200, removed.text)
        self.assertEqual(
            removed.json(),
            {"message": "Session data deleted successfully."},
        )
        self.assertEqual(
            self.client.get(f"/api/patients/{patient_id}").json()["name"],
            "Preserved Patient",
        )
        self.assertEqual(
            self.client.get(f"/api/consultations/{deleted_id}").status_code,
            404,
        )
        history = self.client.get(
            f"/api/consultations?patient_id={patient_id}"
        )
        self.assertEqual(
            [entry["consultation_id"] for entry in history.json()],
            [preserved_id],
        )

    def test_patient_records_are_scoped_to_the_configured_local_doctor(self):
        first = self.client.post(
            "/api/patients",
            json={"name": "Owned Patient"},
        )
        self.assertEqual(first.status_code, 201, first.text)
        patient_id = first.json()["patient_id"]
        stored = storage.load_patient(patient_id)
        stored["doctor_id"] = "another-doctor"
        storage.save_patient(patient_id, stored)

        self.assertEqual(self.client.get("/api/patients").json(), [])
        self.assertEqual(
            self.client.get(f"/api/patients/{patient_id}").status_code, 404
        )
        self.assertEqual(
            self.client.post(
                "/api/consultations",
                json={"patient_id": patient_id},
            ).status_code,
            404,
        )

    def test_gender_choices_are_validated_persisted_and_legacy_values_load(self):
        created_records = []
        for gender in ("Male", "Female", "Other"):
            response = self.client.post(
                "/api/patients",
                json={"name": f"{gender} Patient", "gender": gender},
            )
            self.assertEqual(response.status_code, 201, response.text)
            created_records.append(response.json())
            patient_id = response.json()["patient_id"]
            self.assertEqual(
                self.client.get(f"/api/patients/{patient_id}").json()["gender"],
                gender,
            )

        rejected = self.client.post(
            "/api/patients",
            json={"name": "Invalid Gender Patient", "gender": "Non-binary"},
        )
        self.assertEqual(rejected.status_code, 422)

        female = created_records[1]
        consultation = self.client.post(
            "/api/consultations",
            json={"patient_id": female["patient_id"]},
        )
        self.assertEqual(consultation.status_code, 201, consultation.text)
        consultation_information = self.client.get(
            f"/api/patient/{consultation.json()['consultation_id']}/information"
        )
        self.assertEqual(
            consultation_information.json()["information"]["gender"],
            "Female",
        )

        legacy = created_records[0]
        stored_legacy = storage.load_patient(legacy["patient_id"])
        stored_legacy["gender"] = "Non-binary"
        storage.save_patient(legacy["patient_id"], stored_legacy)
        legacy_response = self.client.get(
            f"/api/patients/{legacy['patient_id']}"
        )
        self.assertEqual(legacy_response.status_code, 200, legacy_response.text)
        self.assertEqual(legacy_response.json()["gender"], "Non-binary")

    def test_audio_chunks_require_recording_consent_and_are_private_files(self):
        patient = self.client.post(
            "/api/patients",
            json={"name": "Recording Consent Patient"},
        )
        consultation = self.client.post(
            "/api/consultations",
            json={"patient_id": patient.json()["patient_id"]},
        )
        consultation_id = consultation.json()["consultation_id"]
        upload_url = f"/api/consultations/{consultation_id}/audio-chunks"
        request_fields = {"chunk_index": "0", "duration_seconds": "10"}

        denied = self.client.post(
            upload_url,
            data=request_fields,
            files={"chunk": ("clip.webm", b"audio-bytes", "audio/webm")},
        )
        self.assertEqual(denied.status_code, 400)

        self.client.post(
            f"/api/patient/{consultation_id}/recording-consent",
            json={"consent": True},
        )
        uploaded = self.client.post(
            upload_url,
            data=request_fields,
            files={"chunk": ("clip.webm", b"audio-bytes", "audio/webm")},
        )
        self.assertEqual(uploaded.status_code, 201, uploaded.text)
        self.assertEqual(uploaded.json()["byte_count"], len(b"audio-bytes"))

        second_chunk = self.client.post(
            upload_url,
            data={"chunk_index": "1", "duration_seconds": "20"},
            files={"chunk": ("clip.webm", b"second-chunk", "audio/webm")},
        )
        self.assertEqual(second_chunk.status_code, 201, second_chunk.text)

        saved = self.client.put(
            f"/api/consultations/{consultation_id}/recording",
            json={
                "status": "stopped",
                "duration_seconds": 20,
                "mime_type": "audio/webm",
                "byte_count": 999999,
            },
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(
            saved.json()["recording"]["byte_count"],
            len(b"audio-bytes") + len(b"second-chunk"),
        )
        self.assertEqual(saved.json()["recording"]["audio_chunk_count"], 2)
        audio_directory = self.sessions_root / consultation_id / "audio"
        self.assertEqual(
            sorted(path.name for path in audio_directory.iterdir()),
            ["chunk_00000.webm", "chunk_00001.webm"],
        )

    def test_saved_audio_transcription_requires_consent_and_supports_retry(self):
        patient = self.client.post(
            "/api/patients", json={"name": "Shruti Patient"}
        )
        consultation = self.client.post(
            "/api/consultations",
            json={"patient_id": patient.json()["patient_id"]},
        )
        consultation_id = consultation.json()["consultation_id"]
        transcribe_url = (
            f"/api/consultations/{consultation_id}/transcript/transcribe"
        )

        no_recording_consent = self.client.post(transcribe_url)
        self.assertEqual(no_recording_consent.status_code, 400)

        self.client.post(
            f"/api/patient/{consultation_id}/recording-consent",
            json={"consent": True},
        )
        no_audio = self.client.post(transcribe_url)
        self.assertEqual(no_audio.status_code, 409)

        audio_url = f"/api/consultations/{consultation_id}/audio-chunks"
        audio = b"original-webm-audio"
        uploaded = self.client.post(
            audio_url,
            data={"chunk_index": "0", "duration_seconds": "5"},
            files={"chunk": ("recording.webm", audio, "audio/webm")},
        )
        self.assertEqual(uploaded.status_code, 201)
        stopped = self.client.put(
            f"/api/consultations/{consultation_id}/recording",
            json={
                "status": "stopped",
                "duration_seconds": 5,
                "mime_type": "audio/webm",
                "byte_count": len(audio),
            },
        )
        self.assertEqual(stopped.status_code, 200)

        fake_transcriber = AsyncMock(
            side_effect=[
                TranscriptionResult("shruti", "te", "నాకు fever ఉంది"),
                TranscriptionResult("shruti", "te", "నాకు cough ఉంది"),
            ]
        )
        with patch.object(
            consultation_api._SHRUTI_MANAGER,
            "transcribe_files",
            new=fake_transcriber,
        ):
            first = self.client.post(transcribe_url)
            retry = self.client.post(transcribe_url)

        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json()["raw_transcript"], "నాకు fever ఉంది")
        self.assertEqual(first.json()["processed_transcript"], "నాకు fever ఉంది.")
        self.assertEqual(first.json()["edited_transcript"], "నాకు fever ఉంది.")
        self.assertIsNone(first.json()["reviewed_at"])
        self.assertEqual(first.json()["segments"], [])
        self.assertEqual(
            first.json()["transcription_metadata"]["provider"], "shruti"
        )
        self.assertIn("rules_applied", first.json()["processing_metadata"])
        self.assertEqual(retry.status_code, 200, retry.text)
        self.assertEqual(retry.json()["raw_transcript"], "నాకు cough ఉంది")
        fake_transcriber.assert_has_awaits(
            [
                unittest.mock.call([self.sessions_root / consultation_id / "audio" / "chunk_00000.webm"], "te-en"),
                unittest.mock.call([self.sessions_root / consultation_id / "audio" / "chunk_00000.webm"], "te-en"),
            ]
        )
        self.assertEqual(
            (self.sessions_root / consultation_id / "audio" / "chunk_00000.webm").read_bytes(),
            audio,
        )

        reviewed_text = "నాకు cough ఉంది. Doctor reviewed the transcript."
        reviewed = self.client.put(
            f"/api/consultations/{consultation_id}/transcript",
            json={"edited_transcript": reviewed_text},
        )
        self.assertEqual(reviewed.status_code, 200, reviewed.text)
        self.assertEqual(reviewed.json()["consultation_id"], consultation_id)

        saved_responses = self.client.post(
            f"/api/patient/{consultation_id}/responses",
            json={
                "responses": [
                    {
                        "question": "What is bothering you?",
                        "answer": "Cough.",
                    }
                ]
            },
        )
        self.assertEqual(saved_responses.status_code, 200, saved_responses.text)
        payload = saved_responses.json()
        self.assertEqual(payload["responses"][0]["answer"], "Cough.")
        self.assertTrue(payload["recording_consent_at"])
        self.assertEqual(
            payload["transcript"]["consultation_id"], consultation_id
        )
        self.assertEqual(payload["transcript"]["raw_transcript"], "నాకు cough ఉంది")
        self.assertEqual(
            payload["transcript"]["processed_transcript"], "నాకు cough ఉంది."
        )
        self.assertEqual(payload["transcript"]["edited_transcript"], reviewed_text)
        self.assertIsNotNone(payload["transcript"]["reviewed_at"])

        persisted = storage.load_session(consultation_id)
        self.assertNotIn("consultation_id", persisted["transcript"])
        self.assertEqual(persisted["transcript"]["raw_transcript"], "నాకు cough ఉంది")
        self.assertEqual(
            persisted["transcript"]["processed_transcript"], "నాకు cough ఉంది."
        )
        self.assertEqual(persisted["transcript"]["edited_transcript"], reviewed_text)
        self.assertEqual(persisted["responses"][0]["answer"], "Cough.")
        self.assertTrue(persisted["recording_consent_at"])

        retrieved = self.client.get(
            f"/api/consultations/{consultation_id}/transcript"
        )
        self.assertEqual(retrieved.status_code, 200, retrieved.text)
        self.assertEqual(retrieved.json()["consultation_id"], consultation_id)
        self.assertEqual(retrieved.json()["edited_transcript"], reviewed_text)

    def test_session_information_without_transcript(self):
        session_id = self._create_session()

        response = self.client.get(f"/api/patient/{session_id}/information")

        self.assertEqual(response.status_code, 200, response.text)
        self.assertIsNone(response.json()["transcript"])

    def test_transcript_keeps_raw_processed_and_doctor_edit_separate(self):
        patient = self.client.post("/api/patients", json={"name": "Transcript Patient"})
        consultation = self.client.post(
            "/api/consultations",
            json={"patient_id": patient.json()["patient_id"]},
        )
        consultation_id = consultation.json()["consultation_id"]
        raw = "మీకు fever ఉందా"
        created = self.client.post(
            f"/api/consultations/{consultation_id}/transcript",
            json={"raw_transcript": raw},
        )
        self.assertEqual(created.status_code, 201, created.text)
        self.assertEqual(created.json()["raw_transcript"], raw)
        self.assertEqual(created.json()["processed_transcript"], "మీకు fever ఉందా?")

        edited = self.client.put(
            f"/api/consultations/{consultation_id}/transcript",
            json={"edited_transcript": "Patient: మీకు fever ఉందా?"},
        )
        self.assertEqual(edited.status_code, 200, edited.text)
        self.assertEqual(edited.json()["raw_transcript"], raw)
        self.assertEqual(edited.json()["processed_transcript"], "మీకు fever ఉందా?")
        self.assertEqual(
            edited.json()["edited_transcript"],
            "Patient: మీకు fever ఉందా?",
        )

    def test_summary_uses_reviewed_transcript_and_requires_approval_records(self):
        patient = self.client.post(
            "/api/patients", json={"name": "Summary Patient", "age": 52}
        )
        consultation = self.client.post(
            "/api/consultations",
            json={"patient_id": patient.json()["patient_id"]},
        )
        consultation_id = consultation.json()["consultation_id"]
        missing_transcript = self.client.post(
            f"/api/clinical-summary/{consultation_id}/generate",
            json={"consent": True},
        )
        self.assertEqual(missing_transcript.status_code, 409)
        self.generate_mock.assert_not_called()

        self.client.post(
            f"/api/consultations/{consultation_id}/transcript",
            json={"raw_transcript": "Patient: I have fever for two days"},
        )
        unreviewed = self.client.post(
            f"/api/clinical-summary/{consultation_id}/generate",
            json={"consent": True},
        )
        self.assertEqual(unreviewed.status_code, 409)
        self.generate_mock.assert_not_called()
        corrected = "Patient: I have fever for three days."
        self.client.put(
            f"/api/consultations/{consultation_id}/transcript",
            json={"edited_transcript": corrected},
        )
        saved_responses = self.client.post(
            f"/api/patient/{consultation_id}/responses",
            json={
                "responses": [
                    {
                        "question": "What is bothering you?",
                        "answer": "Fever for three days.",
                    }
                ]
            },
        )
        self.assertEqual(saved_responses.status_code, 200, saved_responses.text)
        self.assertEqual(
            saved_responses.json()["transcript"]["consultation_id"],
            consultation_id,
        )
        self.assertEqual(
            saved_responses.json()["transcript"]["edited_transcript"], corrected
        )
        no_ai_consent = self.client.post(
            f"/api/clinical-summary/{consultation_id}/generate",
            json={"consent": False},
        )
        self.assertEqual(no_ai_consent.status_code, 400)
        self.generate_mock.assert_not_called()

        generated = self.client.post(
            f"/api/clinical-summary/{consultation_id}/generate",
            json={"consent": True},
        )
        self.assertEqual(generated.status_code, 200, generated.text)
        self.assertEqual(self.transcript_text, corrected)

        signature_status = self.client.get("/api/doctors/me/signature")
        self.assertFalse(signature_status.json()["registered"])
        invalid_signature = self.client.put(
            "/api/doctors/me/signature",
            files={"file": ("signature.gif", b"not an image", "image/gif")},
        )
        self.assertEqual(invalid_signature.status_code, 400)
        oversized_signature = self.client.put(
            "/api/doctors/me/signature",
            files={"file": ("signature.png", b"x" * (2 * 1024 * 1024 + 1), "image/png")},
        )
        self.assertEqual(oversized_signature.status_code, 413)
        rejected_without_signature = self.client.post(
            f"/api/consultations/{consultation_id}/approval", json={"approved": True}
        )
        self.assertEqual(rejected_without_signature.status_code, 409)
        uploaded_signature = self.client.put(
            "/api/doctors/me/signature",
            files={"file": ("test_signature.png", TEST_SIGNATURE_PATH.read_bytes(), "image/png")},
        )
        self.assertEqual(uploaded_signature.status_code, 200, uploaded_signature.text)
        self.assertTrue(uploaded_signature.json()["registered"])
        self.assertNotIn("doctor-signatures", uploaded_signature.text)
        self.assertNotEqual(signature_path("local-doctor"), signature_path("another-doctor"))

        rejected_approval = self.client.post(
            f"/api/consultations/{consultation_id}/approval",
            json={"approved": True},
        )
        self.assertEqual(rejected_approval.status_code, 409)

        recommendations = self.client.put(
            f"/api/consultations/{consultation_id}/recommendations",
            json={
                "doctor_assessment": "Doctor assessment.",
                "precautions": "Precaution entered by doctor.",
                "lifestyle_recommendations": "Lifestyle guidance.",
                "dietary_instructions": "Diet guidance.",
                "follow_up_instructions": "Follow up in one week.",
                "additional_observations": "Observed by doctor.",
            },
        )
        self.assertEqual(recommendations.status_code, 200, recommendations.text)
        self.assertIsNotNone(recommendations.json()["reviewed_at"])
        approval = self.client.post(
            f"/api/consultations/{consultation_id}/approval",
            json={"approved": True},
        )
        self.assertEqual(approval.status_code, 200, approval.text)
        self.assertTrue(approval.json()["approved"])
        self.assertEqual(approval.json()["approved_by"], "local-doctor")
        self.assertIsNotNone(approval.json()["approved_at"])
        summary = self.client.get(
            f"/api/clinical-summary/{consultation_id}"
        )
        self.assertTrue(summary.json()["approved"])
        self.assertEqual(summary.json()["approved_by"], "local-doctor")
        pdf_created = self.client.post(
            f"/api/clinical-summary/{consultation_id}/pdf"
        )
        self.assertEqual(pdf_created.status_code, 200, pdf_created.text)
        pdf_response = self.client.get(
            f"/api/clinical-summary/{consultation_id}/pdf"
        )
        self.assertEqual(pdf_response.status_code, 200)
        pdf = fitz.open(stream=io.BytesIO(pdf_response.content), filetype="pdf")
        pdf_text = "\n".join(page.get_text() for page in pdf)
        self.assertTrue(any(page.get_images() for page in pdf))
        for expected in (
            "Doctor Information",
            "Local Doctor",
            "Doctor-Reviewed Consultation Transcript",
            corrected,
            "AI-Generated Clinical Summary",
            "Doctor-Approved Assessment",
            "Doctor's Precautions",
            "Lifestyle Recommendations",
            "Dietary Instructions",
            "Follow-Up Instructions",
            "Approval Information",
            "Doctor's Approval",
        ):
            self.assertIn(expected, pdf_text)
        pdf.close()
        replacement = self.client.put(
            "/api/doctors/me/signature",
            files={"file": ("test_signature.png", TEST_SIGNATURE_PATH.read_bytes(), "image/png")},
        )
        self.assertEqual(replacement.status_code, 200)
        self.assertEqual(
            self.client.get(f"/api/clinical-summary/{consultation_id}").json()["approved"],
            False,
        )
        stored = storage.load_session(consultation_id)
        self.assertEqual(stored["approval_audit"][-1]["action"], "revoked_signature_replaced")

    def test_telugu_language_is_persisted_in_session(self):
        created = self.client.post(
            "/api/patient/session",
            json={"language": "te"},
        )
        self.assertEqual(created.status_code, 201)
        session_id = created.json()["session_id"]
        response = self.client.get(f"/api/patient/{session_id}/information")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["language"], "te")

    def test_patient_question_is_answered_in_session_language_and_saved(self):
        created = self.client.post("/api/patient/session", json={"language": "te"})
        session_id = created.json()["session_id"]
        question = "తలనొప్పి గురించి ఎవరిని సంప్రదించాలి?"
        answer = "వ్యక్తిగత సలహా కోసం మీ వైద్యుడిని సంప్రదించండి."
        with patch(
            "backend.app.services.gemini.generate_patient_answer",
            return_value=answer,
        ) as generate:
            result = self.client.post(
                f"/api/patient/{session_id}/questions",
                json={"question": question, "consent": True},
            )
        self.assertEqual(result.status_code, 201, result.text)
        self.assertEqual(result.json()["question"], question)
        self.assertEqual(result.json()["answer"], answer)
        generate.assert_called_once_with(question, "te")
        restored = self.client.get(f"/api/patient/{session_id}/information")
        self.assertEqual(restored.json()["patient_questions"][0]["question"], question)

    def test_patient_question_requires_separate_ai_consent(self):
        session_id = self._create_session()
        with patch("backend.app.services.gemini.generate_patient_answer") as generate:
            result = self.client.post(
                f"/api/patient/{session_id}/questions",
                json={"question": "Can I take this medicine?"},
            )
        self.assertEqual(result.status_code, 400)
        generate.assert_not_called()

    def test_adaptive_question_errors_are_not_returned_as_fallback_success(self):
        from backend.app.services.gemini import GeminiGenerationError

        created = self.client.post("/api/patient/session", json={"language": "te"})
        session_id = created.json()["session_id"]
        with patch(
            "backend.app.services.gemini.generate_next_question",
            side_effect=GeminiGenerationError("Generation failed."),
        ):
            result = self.client.post(
                f"/api/patient/{session_id}/conversation/next",
                json={"language": "en", "consent": True},
            )
        self.assertEqual(result.status_code, 502)
        self.assertIn("Generation failed.", result.json()["detail"])

    def test_adaptive_question_requires_explicit_ai_consent(self):
        session_id = self._create_session()
        with patch(
            "backend.app.services.gemini.generate_next_question"
        ) as generate:
            result = self.client.post(
                f"/api/patient/{session_id}/conversation/next",
                json={"language": "en", "consent": False},
            )
        self.assertEqual(result.status_code, 400)
        generate.assert_not_called()

    def test_recording_consent_is_persisted_and_can_be_revoked(self):
        session_id = self._create_session()
        consented = self.client.post(
            f"/api/patient/{session_id}/recording-consent",
            json={"consent": True},
        )
        self.assertEqual(consented.status_code, 200, consented.text)
        self.assertIsNotNone(consented.json()["recording_consent_at"])

        revoked = self.client.post(
            f"/api/patient/{session_id}/recording-consent",
            json={"consent": False},
        )
        self.assertEqual(revoked.status_code, 200, revoked.text)
        self.assertIsNone(revoked.json()["recording_consent_at"])

    def test_corrected_lab_values_are_persisted_and_labeled(self):
        session_id = self._create_session()
        uploaded = self.client.post(
            f"/api/patient/{session_id}/documents",
            files=[("files", ("lab.txt", b"Laboratory report", "text/plain"))],
        )
        self.assertEqual(uploaded.status_code, 201, uploaded.text)
        document_id = uploaded.json()[0]["document_id"]
        correction = {
            "lab_values": [
                {
                    "test_name": "Hemoglobin",
                    "value": "10",
                    "unit": "g/dL",
                    "reference_range": "12-16",
                    "abnormal": True,
                }
            ]
        }
        saved = self.client.put(
            f"/api/patient/{session_id}/reports/{document_id}/extraction",
            json=correction,
        )
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["extraction_source"], "corrected")
        restored = self.client.get(
            f"/api/patient/{session_id}/reports/extraction"
        )
        self.assertEqual(restored.status_code, 200)
        self.assertEqual(restored.json()[0]["lab_values"][0]["test_name"], "Hemoglobin")

    def test_summary_separates_and_preserves_extracted_lab_values(self):
        session_id = self._create_session()
        self._save_information(session_id)
        upload = self.client.post(
            f"/api/patient/{session_id}/documents",
            files=[("files", ("lab.txt", b"Hemoglobin 10 g/dL 12-16", "text/plain"))],
        )
        self.assertEqual(upload.status_code, 201, upload.text)

        generated = self.client.post(
            f"/api/clinical-summary/{session_id}/generate",
            json={"consent": True},
        )
        self.assertEqual(generated.status_code, 200, generated.text)
        finding = generated.json()["summary"]["laboratory_findings"][0]
        self.assertEqual(finding["source_document"], "lab.txt")
        self.assertEqual(finding["test_name"], "Hemoglobin")
        self.assertEqual(finding["value"], "10")
        self.assertTrue(finding["abnormal"])
        self.assertEqual(finding["extraction_source"], "automatic")

        edited_summary = generated.json()["summary"]
        edited_summary["laboratory_findings"][0]["value"] = "12"
        updated = self.client.put(
            f"/api/clinical-summary/{session_id}",
            json={"summary": edited_summary, "approved": True},
        )
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(
            updated.json()["summary"]["laboratory_findings"][0]["value"], "10"
        )
        pdf_created = self.client.post(f"/api/clinical-summary/{session_id}/pdf")
        self.assertEqual(pdf_created.status_code, 200, pdf_created.text)
        pdf_response = self.client.get(f"/api/clinical-summary/{session_id}/pdf")
        pdf = fitz.open(stream=io.BytesIO(pdf_response.content), filetype="pdf")
        pdf_text = "\n".join(page.get_text() for page in pdf)
        self.assertIn("Extracted Laboratory Findings", pdf_text)
        self.assertIn("Hemoglobin", pdf_text)
        self.assertIn("10", pdf_text)
        pdf.close()

    def _save_information(self, session_id):
        response = self.client.post(
            f"/api/patient/{session_id}/information",
            json={
                "name": "Test Patient",
                "age": 34,
                "consultation_date": "2026-12-08",
                "medical_conditions": ["Patient-reported condition"],
                "previous_surgeries": [],
                "current_medications": [],
                "known_allergies": [],
            },
        )
        self.assertEqual(response.status_code, 200, response.text)

    def test_consent_upload_gemini_pdf_edit_and_session_cleanup(self):
        session_id = self._create_session()
        self._save_information(session_id)
        responses = self.client.post(
            f"/api/patient/{session_id}/responses",
            json={
                "responses": [
                    {
                        "question": "What is bothering you?",
                        "answer": "Headache for five days.",
                        "original_transcription": "head ache for five days",
                    }
                ]
            },
        )
        self.assertEqual(responses.status_code, 200, responses.text)

        upload = self.client.post(
            f"/api/patient/{session_id}/documents",
            files=[("files", ("../../lab.txt", b"Source report text.", "text/plain"))],
        )
        self.assertEqual(upload.status_code, 201, upload.text)
        self.assertEqual(upload.json()[0]["filename"], "lab.txt")

        no_consent = self.client.post(
            f"/api/clinical-summary/{session_id}/generate",
            json={"consent": False},
        )
        self.assertEqual(no_consent.status_code, 400)
        self.generate_mock.assert_not_called()

        generated = self.client.post(
            f"/api/clinical-summary/{session_id}/generate",
            json={"consent": True},
        )
        self.assertEqual(generated.status_code, 200, generated.text)
        self.assertEqual(generated.headers["cache-control"], "no-store")
        record = generated.json()
        self.assertEqual(record["summary"]["patient_information"]["name"], "Test Patient")
        self.assertIn("Patient Response: Headache for five days.", self.intake_text)
        self.assertIn("Original Voice Transcription: head ache for five days", self.intake_text)
        self.assertFalse(self.intake_path.exists())
        self.assertFalse(list((self.sessions_root / session_id).glob("intake_*.txt")))

        updated_summary = record["summary"]
        updated_summary["ai_generated_clinical_summary"] = "Edited by the reviewer."
        update = self.client.put(
            f"/api/clinical-summary/{session_id}",
            json={"summary": updated_summary, "approved": True},
        )
        self.assertEqual(update.status_code, 200, update.text)
        self.assertTrue(update.json()["is_edited"])
        self.assertTrue(update.json()["approved"])

        created_pdf = self.client.post(f"/api/clinical-summary/{session_id}/pdf")
        self.assertEqual(created_pdf.status_code, 200, created_pdf.text)
        pdf_response = self.client.get(f"/api/clinical-summary/{session_id}/pdf")
        self.assertEqual(pdf_response.status_code, 200)
        self.assertEqual(pdf_response.headers["content-type"], "application/pdf")
        pdf = fitz.open(stream=io.BytesIO(pdf_response.content), filetype="pdf")
        pdf_text = "\n".join(page.get_text() for page in pdf)
        self.assertIn("Test Patient", pdf_text)
        self.assertIn("Edited by the reviewer.", pdf_text)
        self.assertIn("PHYSICIAN-APPROVED", pdf_text)
        self.assertIn(session_id, pdf_text)
        pdf.close()

        removed = self.client.delete(f"/api/patient/{session_id}")
        self.assertEqual(removed.status_code, 200, removed.text)
        self.assertEqual(
            removed.headers["content-type"].split(";")[0],
            "application/json",
        )
        self.assertEqual(
            removed.json(),
            {"message": "Session data deleted successfully."},
        )
        self.assertFalse((self.sessions_root / session_id).exists())

    def test_gemini_schema_generation_and_pdf_workflow(self):
        from google.genai import types

        session_id = self._create_session()
        self._save_information(session_id)
        response = self.client.post(
            f"/api/patient/{session_id}/responses",
            json={
                "responses": [
                    {
                        "question": "When did this start?",
                        "answer": "The headache began three days ago.",
                    }
                ]
            },
        )
        self.assertEqual(response.status_code, 200, response.text)

        upload = self.client.post(
            f"/api/patient/{session_id}/documents",
            files=[("files", ("lab.txt", b"Test report: value 12.", "text/plain"))],
        )
        self.assertEqual(upload.status_code, 201, upload.text)

        model_output = {
            "patient_information": {
                "name": "Model-generated name",
                "age": 34,
                "gender": None,
                "contact_information": None,
                "consultation_date": "2026-12-08",
                "medical_conditions": [],
                "previous_surgeries": [],
                "current_medications": [],
                "known_allergies": [],
            },
            "chief_complaints": ["Patient-reported headache."],
            "history_of_present_illness": "Headache began three days ago.",
            "associated_symptoms": [],
            "relevant_medical_history": ["Patient-reported condition"],
            "current_medications": [],
            "known_allergies": [],
            "previous_investigation_reports": [
                {
                    "source_document": "lab.txt",
                    "findings": "Test report value recorded.",
                    "test_values": ["12"],
                }
            ],
            "ai_generated_clinical_summary": "Draft for physician review.",
            "missing_or_unavailable_information": ["Gender not provided."],
        }

        class FakeModels:
            def generate_content(_self, **kwargs):
                schema = kwargs["config"].response_schema
                self.assertIsInstance(schema, types.Schema)
                schema_dict = schema.to_json_dict()

                def assert_schema_is_gemini_compatible(value):
                    for unsupported_key in (
                        "$defs",
                        "$ref",
                        "additionalProperties",
                        "additional_properties",
                        "anyOf",
                        "any_of",
                    ):
                        self.assertNotIn(unsupported_key, value)
                    for child in value.get("properties", {}).values():
                        assert_schema_is_gemini_compatible(child)
                    if "items" in value:
                        assert_schema_is_gemini_compatible(value["items"])

                assert_schema_is_gemini_compatible(schema_dict)
                self.assertEqual(schema_dict["type"], "OBJECT")
                self.assertEqual(
                    set(schema_dict["required"]), set(schema_dict["properties"])
                )
                patient_schema = schema_dict["properties"]["patient_information"]
                self.assertTrue(
                    patient_schema["properties"]["age"]["nullable"]
                )
                self.assertIn("lab.txt", kwargs["contents"][0])
                self.assertIn("value 12", kwargs["contents"][0])
                return SimpleNamespace(parsed=None, text=json.dumps(model_output))

        client = SimpleNamespace(models=FakeModels(), files=SimpleNamespace())
        with patch.object(
            main, "generate_summary", wraps=gemini_service.generate_summary
        ):
            with patch.object(gemini_service, "_client", return_value=client):
                generated = self.client.post(
                    f"/api/clinical-summary/{session_id}/generate",
                    json={"consent": True},
                )
        self.assertEqual(generated.status_code, 200, generated.text)
        self.assertEqual(
            generated.json()["summary"]["patient_information"]["name"],
            "Test Patient",
        )
        self.assertFalse(generated.json()["approved"])
        not_approved = self.client.post(f"/api/clinical-summary/{session_id}/pdf")
        self.assertEqual(not_approved.status_code, 409)
        approved_summary = self.client.put(
            f"/api/clinical-summary/{session_id}",
            json={
                "summary": generated.json()["summary"],
                "approved": True,
            },
        )
        self.assertEqual(approved_summary.status_code, 200, approved_summary.text)
        created_pdf = self.client.post(f"/api/clinical-summary/{session_id}/pdf")
        self.assertEqual(created_pdf.status_code, 200, created_pdf.text)
        pdf_response = self.client.get(f"/api/clinical-summary/{session_id}/pdf")
        self.assertEqual(pdf_response.status_code, 200)
        pdf = fitz.open(stream=io.BytesIO(pdf_response.content), filetype="pdf")
        pdf_text = "\n".join(page.get_text() for page in pdf)
        self.assertIn("Test Patient", pdf_text)
        self.assertIn("Test report value recorded.", pdf_text)
        self.assertIn("Draft for physician review.", pdf_text)
        pdf.close()

    def test_unavailable_generation_preserves_session_for_user_retry(self):
        from backend.app.services.gemini import (
            GEMINI_TEMPORARY_UNAVAILABLE_MESSAGE,
            GeminiUnavailableError,
        )

        session_id = self._create_session()
        self._save_information(session_id)
        saved_responses = self.client.post(
            f"/api/patient/{session_id}/responses",
            json={
                "responses": [
                    {
                        "question": "What is bothering you?",
                        "answer": "Headache for three days.",
                    }
                ]
            },
        )
        self.assertEqual(saved_responses.status_code, 200, saved_responses.text)
        upload = self.client.post(
            f"/api/patient/{session_id}/documents",
            files=[("files", ("notes.txt", b"Uploaded clinical notes.", "text/plain"))],
        )
        self.assertEqual(upload.status_code, 201, upload.text)

        generation_calls = 0

        def fail_once_then_generate(**kwargs):
            nonlocal generation_calls
            generation_calls += 1
            if generation_calls == 1:
                raise GeminiUnavailableError(GEMINI_TEMPORARY_UNAVAILABLE_MESSAGE)
            return self._generate_summary(**kwargs)

        self.generate_mock.side_effect = fail_once_then_generate
        failed = self.client.post(
            f"/api/clinical-summary/{session_id}/generate",
            json={"consent": True},
        )
        self.assertEqual(failed.status_code, 503, failed.text)
        self.assertIn("without re-entering", failed.json()["detail"])

        restored = self.client.get(f"/api/patient/{session_id}/information")
        self.assertEqual(restored.status_code, 200, restored.text)
        restored_data = restored.json()
        self.assertEqual(restored_data["information"]["name"], "Test Patient")
        self.assertEqual(
            restored_data["responses"][0]["answer"],
            "Headache for three days.",
        )
        self.assertEqual(restored_data["documents"][0]["filename"], "notes.txt")
        self.assertIsNone(restored_data["summary"])

        retried = self.client.post(
            f"/api/clinical-summary/{session_id}/generate",
            json={"consent": True},
        )
        self.assertEqual(retried.status_code, 200, retried.text)
        self.assertEqual(retried.json()["summary"]["patient_information"]["name"], "Test Patient")
        self.assertEqual(generation_calls, 2)

        persisted = self.client.get(f"/api/patient/{session_id}/information")
        self.assertEqual(persisted.status_code, 200, persisted.text)
        self.assertEqual(
            persisted.json()["summary"]["summary"]["patient_information"]["name"],
            "Test Patient",
        )

    def test_invalid_upload_is_rejected_without_leaving_files(self):
        session_id = self._create_session()
        response = self.client.post(
            f"/api/patient/{session_id}/documents",
            files=[("files", ("report.pdf", b"not a PDF", "application/pdf"))],
        )
        self.assertEqual(response.status_code, 400)
        directory = self.sessions_root / session_id
        self.assertFalse(list(directory.glob("*.upload*")))
        self.assertEqual(response.status_code, 400)

    def test_session_identifier_cannot_traverse_storage(self):
        response = self.client.get("/api/patient/../../information")
        self.assertIn(response.status_code, {404, 405})

    def test_information_change_invalidates_generated_summary(self):
        session_id = self._create_session()
        self._save_information(session_id)
        generated = self.client.post(
            f"/api/clinical-summary/{session_id}/generate", json={"consent": True}
        )
        self.assertEqual(generated.status_code, 200)
        self._save_information(session_id)
        response = self.client.get(f"/api/clinical-summary/{session_id}")
        self.assertEqual(response.status_code, 404)

    def test_missing_gemini_configuration_is_not_a_success_fallback(self):
        from backend.app.services.gemini import GeminiConfigurationError

        session_id = self._create_session()
        self._save_information(session_id)
        self.generate_mock.side_effect = GeminiConfigurationError(
            "Gemini is not configured. Set GEMINI_API_KEY in the backend environment."
        )
        response = self.client.post(
            f"/api/clinical-summary/{session_id}/generate",
            json={"consent": True},
        )
        self.assertEqual(response.status_code, 503)
        self.assertIn("GEMINI_API_KEY", response.json()["detail"])
        self.assertEqual(
            self.client.get(f"/api/clinical-summary/{session_id}").status_code,
            404,
        )


if __name__ == "__main__":
    unittest.main()
