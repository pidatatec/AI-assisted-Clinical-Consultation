import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pymupdf as fitz
from fastapi.testclient import TestClient
from PIL import Image

from backend.app import main, storage
from backend.app.schemas import ClinicalSummary, PatientInformation
from backend.app.services.documents import extract_document_text, validate_document
from backend.app.services import gemini as gemini_service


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


class PatientWorkflowAPITests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.sessions_root = Path(self.temporary_directory.name) / "sessions"
        self.sessions_root.mkdir()
        self.storage_patch = patch.object(storage, "SESSIONS_ROOT", self.sessions_root)
        self.storage_patch.start()
        self.generate_patch = patch.object(
            main, "generate_summary", side_effect=self._generate_summary
        )
        self.generate_mock = self.generate_patch.start()
        self.client_context = TestClient(main.app)
        self.client = self.client_context.__enter__()

    def tearDown(self):
        self.client_context.__exit__(None, None, None)
        self.generate_patch.stop()
        self.storage_patch.stop()
        self.temporary_directory.cleanup()

    def _generate_summary(self, **kwargs):
        self.intake_path = kwargs["intake_path"]
        self.intake_text = self.intake_path.read_text(encoding="utf-8")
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
        self.assertFalse(self.intake_path.exists())
        self.assertFalse(list((self.sessions_root / session_id).glob("intake_*.txt")))

        updated_summary = record["summary"]
        updated_summary["ai_generated_clinical_summary"] = "Edited by the reviewer."
        update = self.client.put(
            f"/api/clinical-summary/{session_id}",
            json={"summary": updated_summary},
        )
        self.assertEqual(update.status_code, 200, update.text)
        self.assertTrue(update.json()["is_edited"])

        created_pdf = self.client.post(f"/api/clinical-summary/{session_id}/pdf")
        self.assertEqual(created_pdf.status_code, 200, created_pdf.text)
        pdf_response = self.client.get(f"/api/clinical-summary/{session_id}/pdf")
        self.assertEqual(pdf_response.status_code, 200)
        self.assertEqual(pdf_response.headers["content-type"], "application/pdf")
        pdf = fitz.open(stream=io.BytesIO(pdf_response.content), filetype="pdf")
        pdf_text = "\n".join(page.get_text() for page in pdf)
        self.assertIn("Test Patient", pdf_text)
        self.assertIn("Edited by the reviewer.", pdf_text)
        self.assertIn(session_id, pdf_text)
        pdf.close()

        removed = self.client.delete(f"/api/patient/{session_id}")
        self.assertEqual(removed.status_code, 204)
        self.assertFalse((self.sessions_root / session_id).exists())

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
