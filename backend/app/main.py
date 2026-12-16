import logging
import os
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncGenerator, Awaitable, Callable
from uuid import UUID

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from starlette.requests import Request
from starlette.responses import Response

from .config import (
    ALLOWED_EXTENSIONS,
    ALLOWED_ORIGINS,
    DOCTOR_ID,
    DOCTOR_NAME,
    DOCTOR_SPECIALTY,
    DOCTOR_CLINIC,
    MAX_DOCUMENTS_PER_SESSION,
    MAX_SESSION_UPLOAD_BYTES,
    MAX_UPLOAD_BYTES,
)
from .schemas import (
    ClinicalSummary,
    ClinicalSummaryRecord,
    ClinicalSummaryUpdate,
    LaboratoryFinding,
    ConsentRequest,
    PDFCreated,
    ConversationQuestion,
    ConversationRequest,
    PunctuationRequest,
    PunctuationResponse,
    TranscriptProcessingRequest,
    TranscriptProcessingResponse,
    PatientQuestionEntry,
    PatientQuestionRequest,
    PatientQuestionResponse,
    ReportExtraction,
    ReportExtractionUpdate,
    SessionLanguageRequest,
    PatientInformation,
    QuestionResponse,
    ResponsesUpdate,
    SessionCreated,
    SessionInformation,
    UploadedDocument,
)
from .models.transcript import TranscriptRecord
from .services.documents import InvalidDocumentError, validate_document
from .services.documents import extract_report_preview
from .services.punctuation_service import format_text
from .services.transcription.text_processing import process_transcript
from .api.consultations import router as consultations_router
from .api.doctors import router as doctors_router
from .api.patients import router as patients_router
from .api.transcripts import router as transcripts_router
from .services.gemini import (
    GeminiConfigurationError,
    GeminiGenerationError,
    GeminiUnavailableError,
    generate_summary,
)
from .services.pdf import build_pdf
from .services.signatures import signature_path
from .storage import (
    SessionNotFoundError,
    create_session,
    delete_session,
    load_session,
    locked_session,
    save_session,
    session_path,
    utc_now,
)

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
logger = logging.getLogger("patient_app")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    from .storage import remove_expired_sessions

    removed = remove_expired_sessions()
    if removed:
        logger.info("Expired local sessions removed: %d", removed)
    yield


app = FastAPI(
    title="Doctor-Oriented Clinical Consultation Assistant",
    description=(
        "Local doctor-led consultation prototype for reviewing transcripts, "
        "preparing a consent-gated AI summary, and approving a clinical report."
    ),
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type"],
)
app.include_router(doctors_router)
app.include_router(patients_router)
app.include_router(consultations_router)
app.include_router(transcripts_router)


@app.middleware("http")
async def disable_patient_data_caching(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
    return response


def _session_data(session_id: str) -> tuple[Path, dict[str, Any]]:
    try:
        directory = session_path(session_id)
        return directory, load_session(session_id)
    except SessionNotFoundError as error:
        raise HTTPException(status_code=404, detail="Patient session not found.") from error


def _summary_record(data: dict[str, Any]) -> ClinicalSummaryRecord | None:
    if not data.get("summary"):
        return None
    return ClinicalSummaryRecord(
        session_id=data["session_id"],
        summary=ClinicalSummary.model_validate(data["summary"]),
        original_ai_summary=ClinicalSummary.model_validate(
            data["original_ai_summary"]
        ),
        generated_at=data["summary_generated_at"],
        is_edited=data["summary_edited"],
        approved=data.get("summary_approved", False),
        approved_by=data.get("summary_approved_by"),
        approved_at=data.get("summary_approved_at"),
    )


def _public_document(document: dict[str, Any]) -> UploadedDocument:
    return UploadedDocument(
        document_id=document["document_id"],
        filename=document["filename"],
        size=document["size"],
        content_type=document["content_type"],
        uploaded_at=document["uploaded_at"],
    )


def _session_response(data: dict[str, Any]) -> SessionInformation:
    stored_transcript = data.get("transcript")
    transcript = (
        TranscriptRecord.model_validate(
            {
                **stored_transcript,
                "consultation_id": data["session_id"],
            }
        )
        if stored_transcript is not None
        else None
    )
    return SessionInformation(
        session_id=data["session_id"],
        created_at=data["created_at"],
        updated_at=data["updated_at"],
        language=data.get("language", "en"),
        recording_consent_at=data.get("recording_consent_at"),
        adaptive_question_consent_at=data.get("adaptive_question_consent_at"),
        consultation_started_at=data.get("consultation_started_at"),
        patient_id=data.get("patient_id"),
        doctor_id=data.get("doctor_id"),
        recording=(
            {
                **data["recording"],
                "audio_chunk_count": len(data.get("audio_chunks", [])),
            }
            if data.get("recording")
            else None
        ),
        transcript=transcript,
        doctor_recommendations=data.get("doctor_recommendations"),
        patient_recommendations=data.get("patient_recommendations"),
        approval={
            "approved": data.get("summary_approved", False),
            "approved_by": data.get("summary_approved_by"),
            "approved_at": data.get("summary_approved_at"),
        },
        information=(
            PatientInformation.model_validate(data["information"])
            if data.get("information")
            else None
        ),
        responses=[
            QuestionResponse.model_validate(response)
            for response in data.get("responses", [])
        ],
        patient_questions=[
            PatientQuestionEntry.model_validate(entry)
            for entry in data.get("patient_questions", [])
        ],
        documents=[_public_document(document) for document in data.get("documents", [])],
        summary=_summary_record(data),
    )


def _safe_filename(filename: str | None) -> str:
    if not filename:
        raise HTTPException(status_code=400, detail="Every upload needs a filename.")
    normalized = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    if (
        not normalized
        or len(normalized) > 180
        or any(ord(character) < 32 for character in normalized)
    ):
        raise HTTPException(status_code=400, detail="Invalid upload filename.")
    return normalized


def _invalidate_summary(data: dict[str, Any]) -> None:
    data["summary"] = None
    data["original_ai_summary"] = None
    data["summary_generated_at"] = None
    data["summary_edited"] = False
    data["summary_approved"] = False
    data["summary_approved_by"] = None
    data["summary_approved_at"] = None
    data["pdf_filename"] = None


def _laboratory_findings(
    directory: Path, data: dict[str, Any]
) -> list[LaboratoryFinding]:
    findings = []
    corrections = data.get("report_extractions", {})
    for document in data.get("documents", []):
        preview = extract_report_preview(
            directory / document["stored_name"],
            document["document_id"],
            document["filename"],
        )
        corrected = document["document_id"] in corrections
        values = corrections.get(document["document_id"], preview["lab_values"])
        findings.extend(
            LaboratoryFinding(
                source_document=document["filename"],
                extraction_source="corrected" if corrected else "automatic",
                **value,
            )
            for value in values
        )
    return findings


def _single_line(value: str) -> str:
    return " ".join(value.split())


def _create_intake_file(
    directory: Path,
    information: PatientInformation,
    responses: list[QuestionResponse],
) -> Path:
    details = [
        f"Patient Name: {_single_line(information.name)}",
        f"Patient Age: {information.age if information.age is not None else 'Not provided'}",
        f"Patient Gender: {_single_line(information.gender or 'Not provided')}",
        f"Contact Information: {_single_line(information.contact_information or 'Not provided')}",
        f"Consultation Date: {information.consultation_date.isoformat()}",
    ]
    for label, entries in (
        ("Existing Medical Condition", information.medical_conditions),
        ("Previous Surgery", information.previous_surgeries),
        ("Current Medication", information.current_medications),
        ("Known Allergy", information.known_allergies),
    ):
        details.extend(f"{label}: {_single_line(entry)}" for entry in entries)
    for response in responses:
        details.append(
            f"Doctor/System Question: {_single_line(response.question)}\n"
            f"Patient Response: {_single_line(response.answer)}"
        )
        if response.original_transcription:
            details.append(
                "Original Voice Transcription: "
                f"{_single_line(response.original_transcription)}"
            )
    descriptor, filename = tempfile.mkstemp(
        prefix="intake_", suffix=".txt", dir=directory
    )
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        file.write("\n".join(details) + "\n")
    return Path(filename)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/patient/session", response_model=SessionCreated, status_code=201)
def create_patient_session(request: SessionLanguageRequest | None = None) -> SessionCreated:
    data = create_session()
    if request:
        data["language"] = request.language
        save_session(data["session_id"], data)
    return SessionCreated(session_id=data["session_id"], created_at=data["created_at"])


@app.put("/api/patient/{session_id}/language", response_model=SessionInformation)
def set_patient_language(
    session_id: str, request: SessionLanguageRequest
) -> SessionInformation:
    with locked_session(session_id):
        _, data = _session_data(session_id)
        data["language"] = request.language
        save_session(session_id, data)
        return _session_response(data)


@app.post("/api/punctuation", response_model=PunctuationResponse)
def punctuate_text(request: PunctuationRequest) -> PunctuationResponse:
    return PunctuationResponse(
        original_text=request.text,
        formatted_text=format_text(request.text, request.language),
        language=request.language,
    )


@app.post(
    "/api/transcripts/process",
    response_model=TranscriptProcessingResponse,
)
def process_transcript_text(
    request: TranscriptProcessingRequest,
) -> TranscriptProcessingResponse:
    result = process_transcript(request.text)
    return TranscriptProcessingResponse(
        processed_transcript=result.processed_transcript,
        sentence_boundaries=result.sentence_boundaries,
        detected_questions=result.detected_questions,
        processing_metadata=result.processing_metadata,
    )


@app.post(
    "/api/patient/{session_id}/recording-consent",
    response_model=SessionInformation,
)
def set_recording_consent(
    session_id: str, request: ConsentRequest
) -> SessionInformation:
    with locked_session(session_id):
        _, data = _session_data(session_id)
        data["recording_consent_at"] = (
            utc_now().isoformat() if request.consent else None
        )
        save_session(session_id, data)
        return _session_response(data)


@app.post(
    "/api/patient/{session_id}/conversation/next",
    response_model=ConversationQuestion,
)
def next_conversation_question(
    session_id: str, request: ConversationRequest
) -> ConversationQuestion:
    if not request.consent:
        raise HTTPException(
            status_code=400,
            detail="Patient consent is required before sending information to Gemini.",
        )
    from .services.gemini import generate_next_question

    with locked_session(session_id):
        _, data = _session_data(session_id)
        language = data.get("language", request.language)
        data["adaptive_question_consent_at"] = utc_now().isoformat()
        save_session(session_id, data)
        try:
            return ConversationQuestion.model_validate(
                generate_next_question(
                    data.get("information"),
                    data.get("responses", []),
                    language,
                )
            )
        except GeminiConfigurationError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        except GeminiGenerationError as error:
            raise HTTPException(status_code=502, detail=str(error)) from error
        except Exception as error:
            logger.exception("Adaptive conversation question generation failed.")
            raise HTTPException(
                status_code=502,
                detail="The next question could not be generated. Please retry.",
            ) from error


@app.post(
    "/api/patient/{session_id}/questions",
    response_model=PatientQuestionEntry,
    status_code=201,
)
def ask_patient_question(
    session_id: str, request: PatientQuestionRequest
) -> PatientQuestionEntry:
    from .services.gemini import generate_patient_answer

    with locked_session(session_id):
        _, data = _session_data(session_id)
        if not request.consent:
            raise HTTPException(
                status_code=400,
                detail="Consent is required before sending this question to AI.",
            )
        language = data.get("language", "en")
        data["patient_question_consent_at"] = utc_now().isoformat()
        save_session(session_id, data)
        try:
            answer = generate_patient_answer(request.question, language)
        except GeminiConfigurationError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        except GeminiGenerationError as error:
            raise HTTPException(status_code=502, detail=str(error)) from error
        except Exception as error:
            logger.exception("Patient question generation failed.")
            raise HTTPException(
                status_code=502,
                detail="The patient question could not be answered. Please retry.",
            ) from error
        entry = PatientQuestionEntry(
            question=request.question,
            answer=answer,
            asked_at=utc_now(),
        )
        data.setdefault("patient_questions", []).append(entry.model_dump(mode="json"))
        save_session(session_id, data)
        return entry


@app.post(
    "/api/patient/{session_id}/information", response_model=SessionInformation
)
def save_patient_information(
    session_id: str, information: PatientInformation
) -> SessionInformation:
    with locked_session(session_id):
        _, data = _session_data(session_id)
        data["information"] = information.model_dump(mode="json")
        _invalidate_summary(data)
        save_session(session_id, data)
        return _session_response(data)


@app.get(
    "/api/patient/{session_id}/information", response_model=SessionInformation
)
def get_patient_information(session_id: str) -> SessionInformation:
    _, data = _session_data(session_id)
    return _session_response(data)


@app.post(
    "/api/patient/{session_id}/responses", response_model=SessionInformation
)
def save_patient_responses(
    session_id: str, update: ResponsesUpdate
) -> SessionInformation:
    with locked_session(session_id):
        _, data = _session_data(session_id)
        data["responses"] = [
            response.model_dump(mode="json") for response in update.responses
        ]
        _invalidate_summary(data)
        save_session(session_id, data)
        return _session_response(data)


@app.post(
    "/api/patient/{session_id}/documents",
    response_model=list[UploadedDocument],
    status_code=201,
)
async def upload_patient_documents(
    session_id: str, files: list[UploadFile] = File(...)
) -> list[UploadedDocument]:
    staged_paths: list[Path] = []
    with locked_session(session_id):
        directory, data = _session_data(session_id)
        existing_documents = data["documents"]
        if len(existing_documents) + len(files) > MAX_DOCUMENTS_PER_SESSION:
            raise HTTPException(
                status_code=413,
                detail=f"A session can contain at most {MAX_DOCUMENTS_PER_SESSION} documents.",
            )
        current_size = sum(document["size"] for document in existing_documents)
        new_documents = []
        added_size = 0
        try:
            for upload in files:
                filename = _safe_filename(upload.filename)
                extension = Path(filename).suffix.lower()
                if extension not in ALLOWED_EXTENSIONS:
                    raise HTTPException(
                        status_code=415,
                        detail=f"Unsupported document type: {extension or 'unknown'}.",
                    )

                document_id = str(UUID(bytes=os.urandom(16), version=4))
                stored_name = f"{document_id}{extension}"
                staged_path = directory / f".{document_id}.upload{extension}"
                staged_paths.append(staged_path)
                size = 0
                with staged_path.open("xb") as destination:
                    while chunk := await upload.read(64 * 1024):
                        size += len(chunk)
                        added_size += len(chunk)
                        if size > MAX_UPLOAD_BYTES:
                            raise HTTPException(
                                status_code=413,
                                detail="A document exceeds the per-file size limit.",
                            )
                        if current_size + added_size > MAX_SESSION_UPLOAD_BYTES:
                            raise HTTPException(
                                status_code=413,
                                detail="The session upload size limit was exceeded.",
                            )
                        destination.write(chunk)
                if size == 0:
                    raise HTTPException(status_code=400, detail="Uploaded file is empty.")
                try:
                    validate_document(staged_path)
                except InvalidDocumentError as error:
                    raise HTTPException(status_code=400, detail=str(error)) from error
                final_path = directory / stored_name
                staged_path.replace(final_path)
                staged_paths[-1] = final_path
                new_documents.append(
                    {
                        "document_id": document_id,
                        "filename": filename,
                        "stored_name": stored_name,
                        "size": size,
                        "content_type": upload.content_type or "application/octet-stream",
                        "uploaded_at": utc_now().isoformat(),
                    }
                )
                await upload.close()
            data["documents"].extend(new_documents)
            _invalidate_summary(data)
            save_session(session_id, data)
        except Exception:
            for path in staged_paths:
                path.unlink(missing_ok=True)
            raise
        finally:
            for upload in files:
                await upload.close()
    return [_public_document(document) for document in data["documents"]]


@app.get(
    "/api/patient/{session_id}/documents", response_model=list[UploadedDocument]
)
def list_patient_documents(session_id: str) -> list[UploadedDocument]:
    _, data = _session_data(session_id)
    return [_public_document(document) for document in data["documents"]]


@app.get(
    "/api/patient/{session_id}/reports/extraction",
    response_model=list[ReportExtraction],
)
def get_report_extractions(session_id: str) -> list[ReportExtraction]:
    directory, data = _session_data(session_id)
    extracted = []
    for document in data.get("documents", []):
        path = directory / document["stored_name"]
        if path.is_file():
            preview = extract_report_preview(
                path, document["document_id"], document["filename"]
            )
            override = data.get("report_extractions", {}).get(
                document["document_id"]
            )
            if override is not None:
                preview["lab_values"] = override
                preview["extraction_source"] = "corrected"
            extracted.append(ReportExtraction.model_validate(preview))
    return extracted


@app.put(
    "/api/patient/{session_id}/reports/{document_id}/extraction",
    response_model=ReportExtraction,
)
def update_report_extraction(
    session_id: str, document_id: str, update: ReportExtractionUpdate
) -> ReportExtraction:
    with locked_session(session_id):
        directory, data = _session_data(session_id)
        document = next(
            (
                item
                for item in data.get("documents", [])
                if item["document_id"] == document_id
            ),
            None,
        )
        if document is None:
            raise HTTPException(status_code=404, detail="Document not found.")
        path = directory / document["stored_name"]
        preview = extract_report_preview(path, document_id, document["filename"])
        values = [value.model_dump() for value in update.lab_values]
        data.setdefault("report_extractions", {})[document_id] = values
        _invalidate_summary(data)
        save_session(session_id, data)
        preview["lab_values"] = values
        preview["extraction_source"] = "corrected"
        return ReportExtraction.model_validate(preview)


@app.delete(
    "/api/patient/{session_id}/documents/{document_id}",
    response_model=list[UploadedDocument],
)
def remove_patient_document(
    session_id: str, document_id: str
) -> list[UploadedDocument]:
    with locked_session(session_id):
        directory, data = _session_data(session_id)
        selected = next(
            (
                document
                for document in data["documents"]
                if document["document_id"] == document_id
            ),
            None,
        )
        if selected is None:
            raise HTTPException(status_code=404, detail="Document not found.")
        stored_path = directory / selected["stored_name"]
        if stored_path.parent != directory or not stored_path.is_file():
            raise HTTPException(status_code=404, detail="Document not found.")
        stored_path.unlink()
        data["documents"].remove(selected)
        data.get("report_extractions", {}).pop(document_id, None)
        _invalidate_summary(data)
        save_session(session_id, data)
    return [
        UploadedDocument.model_validate(document)
        for document in data["documents"]
    ]


@app.post(
    "/api/clinical-summary/{session_id}/generate",
    response_model=ClinicalSummaryRecord,
)
def generate_clinical_summary(
    session_id: str, request: ConsentRequest
) -> ClinicalSummaryRecord:
    if not request.consent:
        raise HTTPException(
            status_code=400,
            detail="Patient consent is required before sending information to Gemini.",
        )
    with locked_session(session_id):
        directory, data = _session_data(session_id)
        if not data.get("information"):
            raise HTTPException(
                status_code=409, detail="Save patient information before generating."
            )
        transcript = data.get("transcript")
        transcript_text = (
            transcript.get("edited_transcript", "").strip()
            if transcript
            else ""
        )
        if data.get("patient_id") and not transcript_text:
            raise HTTPException(
                status_code=409,
                detail="Save a reviewed consultation transcript before generating the summary.",
            )
        if data.get("patient_id") and not (transcript or {}).get("reviewed_at"):
            raise HTTPException(
                status_code=409,
                detail="Review and save the consultation transcript before generating the summary.",
            )
        data["consent_at"] = utc_now().isoformat()
        save_session(session_id, data)
        information = PatientInformation.model_validate(data["information"])
        responses = [
            QuestionResponse.model_validate(response)
            for response in data.get("responses", [])
        ]
        intake_path = _create_intake_file(directory, information, responses)
        try:
            try:
                summary = generate_summary(
                    patient_information=information.model_dump(mode="json"),
                    responses=[
                        response.model_dump(mode="json") for response in responses
                    ],
                    intake_path=intake_path,
                    documents=[
                        {
                            **document,
                            "corrected_lab_values": data.get(
                                "report_extractions", {}
                            ).get(document["document_id"]),
                        }
                        for document in data["documents"]
                    ],
                    session_directory=directory,
                    language=data.get("language", "en"),
                    transcript_text=transcript_text or None,
                )
            except GeminiConfigurationError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error
            except GeminiUnavailableError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error
            except GeminiGenerationError as error:
                raise HTTPException(status_code=502, detail=str(error)) from error
        finally:
            intake_path.unlink(missing_ok=True)

        summary.laboratory_findings = _laboratory_findings(directory, data)
        generated_at = utc_now().isoformat()
        summary_data = summary.model_dump(mode="json")
        data["summary"] = summary_data
        data["original_ai_summary"] = summary_data
        data["summary_generated_at"] = generated_at
        data["summary_edited"] = False
        data["summary_approved"] = False
        data["summary_approved_by"] = None
        data["summary_approved_at"] = None
        data["pdf_filename"] = None
        save_session(session_id, data)
        return _summary_record(data)


@app.get(
    "/api/clinical-summary/{session_id}", response_model=ClinicalSummaryRecord
)
def get_clinical_summary(session_id: str) -> ClinicalSummaryRecord:
    _, data = _session_data(session_id)
    record = _summary_record(data)
    if record is None:
        raise HTTPException(status_code=404, detail="Clinical summary not generated.")
    return record


@app.put(
    "/api/clinical-summary/{session_id}", response_model=ClinicalSummaryRecord
)
def update_clinical_summary(
    session_id: str, update: ClinicalSummaryUpdate
) -> ClinicalSummaryRecord:
    with locked_session(session_id):
        _, data = _session_data(session_id)
        if not data.get("summary"):
            raise HTTPException(status_code=404, detail="Clinical summary not generated.")
        if data.get("patient_id") and update.approved:
            raise HTTPException(
                status_code=409,
                detail="Approve patient-linked consultations through the doctor approval action.",
            )
        updated_summary = update.summary.model_dump(mode="json")
        updated_summary["laboratory_findings"] = data["summary"].get(
            "laboratory_findings", []
        )
        data["summary"] = updated_summary
        data["summary_edited"] = (
            updated_summary != data["original_ai_summary"]
        )
        data["summary_approved"] = update.approved
        data["summary_approved_by"] = DOCTOR_ID if update.approved else None
        data["summary_approved_at"] = (
            utc_now().isoformat() if update.approved else None
        )
        data["pdf_filename"] = None
        save_session(session_id, data)
        return _summary_record(data)


@app.post(
    "/api/clinical-summary/{session_id}/pdf", response_model=PDFCreated
)
def create_clinical_summary_pdf(session_id: str) -> PDFCreated:
    with locked_session(session_id):
        directory, data = _session_data(session_id)
        if data.get("patient_id") and data.get("doctor_id") != DOCTOR_ID:
            raise HTTPException(status_code=404, detail="Consultation not found.")
        if not data.get("summary"):
            raise HTTPException(status_code=409, detail="Generate a summary first.")
        if not data.get("summary_approved", False):
            raise HTTPException(
                status_code=409,
                detail="A physician must approve the summary before PDF generation.",
            )
        filename = f"Clinical_Summary_{session_id}.pdf"
        doctor_recommendations = data.get("doctor_recommendations")
        try:
            build_pdf(
                summary=ClinicalSummary.model_validate(data["summary"]),
                output_path=directory / filename,
                consultation_id=session_id,
                generated_at=data["summary_generated_at"],
                is_edited=data["summary_edited"],
                language=data.get("language", "en"),
                approved=data.get("summary_approved", False),
                doctor_name=DOCTOR_NAME if data.get("patient_id") else None,
                doctor_specialty=DOCTOR_SPECIALTY,
                doctor_clinic=DOCTOR_CLINIC,
                consultation_transcript=(
                    data.get("transcript", {}).get("edited_transcript", "")
                    if data.get("patient_id")
                    else ""
                ),
                doctor_recommendations=(
                    doctor_recommendations
                    if data.get("patient_id")
                    else None
                ),
                patient_recommendations=(
                    data.get("patient_recommendations")
                    if data.get("patient_id")
                    else None
                ),
                doctor_signature_path=(
                    signature_path(DOCTOR_ID)
                    if data.get("patient_id") and data.get("summary_approved")
                    else None
                ),
                doctor_designation=DOCTOR_SPECIALTY,
                approved_by=(
                    DOCTOR_NAME
                    if data.get("patient_id")
                    and data.get("summary_approved_by") == DOCTOR_ID
                    else None
                ),
                approved_at=(
                    data.get("summary_approved_at")
                    if data.get("patient_id")
                    else None
                ),
            )
        except Exception as error:
            logger.error("Clinical summary PDF generation failed.")
            raise HTTPException(
                status_code=500, detail="The clinical summary PDF could not be generated."
            ) from error
        data["pdf_filename"] = filename
        save_session(session_id, data)
    return PDFCreated(
        download_url=f"/api/clinical-summary/{session_id}/pdf",
        filename=filename,
    )


@app.get("/api/clinical-summary/{session_id}/pdf")
def download_clinical_summary_pdf(session_id: str) -> FileResponse:
    directory, data = _session_data(session_id)
    filename = data.get("pdf_filename")
    if not filename or Path(filename).name != filename:
        raise HTTPException(status_code=404, detail="PDF not generated.")
    path = directory / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="PDF not generated.")
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=filename,
    )


@app.delete("/api/patient/{session_id}")
def remove_patient_session(session_id: str) -> dict[str, str]:
    with locked_session(session_id):
        try:
            delete_session(session_id)
        except SessionNotFoundError as error:
            raise HTTPException(
                status_code=404, detail="Patient session not found."
            ) from error
    return {"message": "Session data deleted successfully."}

