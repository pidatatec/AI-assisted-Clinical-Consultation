import io
import json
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
