import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, Mock

import pymupdf
from fastapi.testclient import TestClient
from google.genai.errors import APIError

from backend.app import main, storage
from backend.app.api import consultations as consultation_api
from backend.app.schemas import ClinicalSummary, PatientInformation
from backend.app.services import recommendations
from backend.app.services.gemini import GeminiGenerationError, GeminiUnavailableError
from backend.app.services.pdf import build_pdf


class RecommendationServiceTests(unittest.TestCase):
    def setUp(self):
        self.data = {
            "transcript": {"edited_transcript": "Doctor: cough for three days.", "reviewed_at": "2026-12-01T10:00:00Z"},
            "responses": [{"question": "Allergies?", "answer": "Penicillin"}],
            "information": {"medical_conditions": ["Asthma"], "known_allergies": ["Penicillin"]},
        }
        self.patient = {
            "name": "Patient", "age": None, "gender": None,
            "medical_history": [], "existing_conditions": ["Asthma"],
            "current_medications": ["Inhaler, as recorded"], "allergies": ["Penicillin"],
            "previous_surgeries": [],
        }

    def _client(self, response):
        model_api = SimpleNamespace(generate_content=Mock(return_value=response))
        return SimpleNamespace(models=model_api)

    def test_returns_all_categories_and_preserves_incomplete_context(self):
        response = SimpleNamespace(parsed={
            "lifestyle": ["Rest as tolerated."],
            "home_care": ["Monitor breathing symptoms."],
            "medical": ["Doctor may consider further evaluation."],
            "insufficient_information": ["Medication name and dose need confirmation."],
        }, text=None)
        client = self._client(response)
        with patch.object(recommendations, "_client", return_value=client) as factory:
            result = recommendations.generate_patient_recommendations(self.data, self.patient)
        self.assertEqual(set(result), {"lifestyle", "home_care", "medical", "insufficient_information"})
        self.assertEqual(result["lifestyle"]["items"][0]["status"], "pending")
        self.assertIn("Medication name", result["insufficient_information"][0])
        prompt = factory.return_value.models.generate_content.call_args.kwargs["contents"][0]
        self.assertIn("Penicillin", prompt)
        self.assertIn("Inhaler, as recorded", prompt)
        self.assertIn("Asthma", prompt)

    def test_requires_doctor_reviewed_transcript(self):
        self.data["transcript"]["reviewed_at"] = None
        with self.assertRaisesRegex(recommendations.GeminiGenerationError, "doctor-reviewed"):
            recommendations.generate_patient_recommendations(self.data, self.patient)

    def test_rejects_invalid_gemini_response(self):
        client = self._client(SimpleNamespace(parsed={"lifestyle": "not a list"}, text=None))
        with patch.object(recommendations, "_client", return_value=client):
            with self.assertRaisesRegex(recommendations.GeminiGenerationError, "invalid recommendation response"):
                recommendations.generate_patient_recommendations(self.data, self.patient)

    def test_invalid_json_and_missing_fields_are_rejected_and_logged_safely(self):
        for response in (
            SimpleNamespace(parsed=None, text="{invalid json"),
            SimpleNamespace(parsed={"lifestyle": [], "home_care": [], "medical": []}, text=None),
        ):
            client = self._client(response)
            with patch.object(recommendations, "_client", return_value=client):
                with self.assertLogs(recommendations.logger, level="ERROR") as logs:
                    with self.assertRaisesRegex(recommendations.GeminiGenerationError, "invalid recommendation response"):
                        recommendations.generate_patient_recommendations(self.data, self.patient)
            self.assertIn("traceback", "\n".join(logs.output))
            self.assertNotIn("Doctor: cough", "\n".join(logs.output))

    def test_temporary_gemini_failures_retry_then_return_unavailable(self):
        error = APIError(429, {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "rate limited"}})
        generate = Mock(side_effect=error)
        client = SimpleNamespace(models=SimpleNamespace(generate_content=generate))
        with patch.object(recommendations, "_client", return_value=client), \
                patch.object(recommendations.time, "sleep") as sleep, \
                patch.object(recommendations.random, "uniform", return_value=0):
            with self.assertLogs(recommendations.logger, level="ERROR"):
                with self.assertRaises(recommendations.GeminiUnavailableError) as raised:
                    recommendations.generate_patient_recommendations(self.data, self.patient)
        self.assertEqual(generate.call_count, 4)
        self.assertEqual(sleep.call_count, 3)
        self.assertIs(raised.exception.__cause__, error)

    def test_non_retryable_gemini_error_preserves_upstream_status(self):
        error = APIError(400, {"error": {"code": 400, "status": "INVALID_ARGUMENT", "message": "bad schema"}})
        client = SimpleNamespace(models=SimpleNamespace(generate_content=Mock(side_effect=error)))
        with patch.object(recommendations, "_client", return_value=client):
            with self.assertLogs(recommendations.logger, level="ERROR") as logs:
                with self.assertRaisesRegex(recommendations.GeminiGenerationError, "HTTP 400") as raised:
                    recommendations.generate_patient_recommendations(self.data, self.patient)
        self.assertIs(raised.exception.__cause__, error)
        self.assertIn("http_status=400", "\n".join(logs.output))
        self.assertNotIn("bad schema", "\n".join(logs.output))


class RecommendationWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.sessions = Path(self.temp.name) / "sessions"
        self.sessions.mkdir()
        self.patients = Path(self.temp.name) / "patients"
        self.patches = [
            patch.object(storage, "SESSIONS_ROOT", self.sessions),
            patch.object(storage, "PATIENTS_ROOT", self.patients),
        ]
        for item in self.patches: item.start()
        self.client_context = TestClient(main.app)
        self.client = self.client_context.__enter__()

    def tearDown(self):
        self.client_context.__exit__(None, None, None)
        for item in self.patches: item.stop()
        self.temp.cleanup()

    def test_doctor_edits_approves_and_rejects_individual_items(self):
        patient = self.client.post("/api/patients", json={"name": "Test", "allergies": ["Penicillin"]}).json()
        consultation = self.client.post("/api/consultations", json={"patient_id": patient["patient_id"]}).json()
        cid = consultation["consultation_id"]
        self.client.post(f"/api/consultations/{cid}/transcript", json={"raw_transcript": "Cough."})
        reviewed = self.client.put(f"/api/consultations/{cid}/transcript", json={"edited_transcript": "Doctor: cough."})
        self.assertEqual(reviewed.status_code, 200)
        generated = {
            "lifestyle": ["Hydrate."], "home_care": ["Monitor symptoms."],
            "medical": ["Doctor may consider evaluation."], "insufficient_information": [],
        }
        fake = SimpleNamespace(models=SimpleNamespace(generate_content=lambda **_: SimpleNamespace(parsed=generated, text=None)))
        with patch.object(recommendations, "_client", return_value=fake):
            result = self.client.post(f"/api/consultations/{cid}/patient-recommendations/generate")
        self.assertEqual(result.status_code, 200, result.text)
        body = result.json()
        body["lifestyle"]["items"][0]["text"] = "Hydrate as appropriate."
        body["lifestyle"]["items"][0]["status"] = "approved"
        body["home_care"]["items"][0]["status"] = "rejected"
        body["medical"]["items"][0]["status"] = "approved"
        body.pop("generated_at")
        body.pop("reviewed_at")
        edited = self.client.put(f"/api/consultations/{cid}/patient-recommendations", json=body)
        self.assertEqual(edited.status_code, 200, edited.text)
        self.assertTrue(edited.json()["lifestyle"]["items"][0]["edited"])
        self.assertEqual(edited.json()["home_care"]["items"][0]["status"], "rejected")

    def test_upstream_failures_map_to_useful_gateway_statuses(self):
        patient = self.client.post("/api/patients", json={"name": "Status Test"}).json()
        consultation = self.client.post("/api/consultations", json={"patient_id": patient["patient_id"]}).json()
        cid = consultation["consultation_id"]
        self.client.post(f"/api/consultations/{cid}/transcript", json={"raw_transcript": "Notes."})
        self.client.put(f"/api/consultations/{cid}/transcript", json={"edited_transcript": "Reviewed notes."})
        cases = (
            (GeminiUnavailableError("Gemini temporarily unavailable."), 503, "temporarily unavailable"),
            (GeminiGenerationError("Gemini returned an invalid recommendation response."), 502, "invalid recommendation response"),
        )
        for error, status, message in cases:
            with patch.object(consultation_api, "generate_patient_recommendations", side_effect=error):
                response = self.client.post(f"/api/consultations/{cid}/patient-recommendations/generate")
            self.assertEqual(response.status_code, status, response.text)
            self.assertIn(message, response.json()["detail"])


class RecommendationPdfTests(unittest.TestCase):
    def test_only_approved_recommendations_appear_in_pdf(self):
        summary = ClinicalSummary(patient_information=PatientInformation(name="Patient", consultation_date="2026-12-01"))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "summary.pdf"
            build_pdf(summary, path, "consult", "2026-12-01T00:00:00Z", False,
                patient_recommendations={
                    "lifestyle": {"items": [{"text": "Approved lifestyle item", "status": "approved"}]},
                    "home_care": {"items": [{"text": "Rejected home care item", "status": "rejected"}]},
                    "medical": {"items": [{"text": "Pending medical item", "status": "pending"}]},
                })
            document = pymupdf.open(path)
            text = "\n".join(page.get_text() for page in document)
            document.close()
        self.assertIn("Approved lifestyle item", text)
        self.assertNotIn("Rejected home care item", text)
        self.assertNotIn("Pending medical item", text)


if __name__ == "__main__":
    unittest.main()
