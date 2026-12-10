import zipfile
import re
import logging
from pathlib import Path
from typing import Any

import pymupdf as fitz
from docx import Document
from PIL import Image

from ..config import MAX_UPLOAD_BYTES

MAX_PDF_PAGES = 100
MAX_EXTRACTED_CHARACTERS = 20_000
logger = logging.getLogger(__name__)


class InvalidDocumentError(ValueError):
    pass


def validate_document(path: Path) -> None:
    extension = path.suffix.lower()
    if path.stat().st_size > MAX_UPLOAD_BYTES:
        raise InvalidDocumentError("Document exceeds the per-file size limit.")
    if extension == ".pdf":
        if path.read_bytes()[:5] != b"%PDF-":
            raise InvalidDocumentError("File content does not match the PDF extension.")
        try:
            with fitz.open(path) as document:
                if document.is_encrypted or not document.page_count:
                    raise InvalidDocumentError("PDF is encrypted or has no pages.")
                if document.page_count > MAX_PDF_PAGES:
                    raise InvalidDocumentError(
                        f"PDF exceeds the {MAX_PDF_PAGES}-page limit."
                    )
        except fitz.FileDataError as error:
            raise InvalidDocumentError("The PDF could not be opened.") from error
    elif extension == ".docx":
        if not zipfile.is_zipfile(path):
            raise InvalidDocumentError("File content does not match the DOCX extension.")
        try:
            Document(path)
        except Exception as error:
            raise InvalidDocumentError("The Word document could not be opened.") from error
    elif extension == ".txt":
        try:
            path.read_text(encoding="utf-8")
        except UnicodeDecodeError as error:
            raise InvalidDocumentError("Text documents must use UTF-8 encoding.") from error
    elif extension in {".jpg", ".jpeg", ".png"}:
        try:
            with Image.open(path) as image:
                image.verify()
        except Exception as error:
            raise InvalidDocumentError("The image could not be opened.") from error
    else:
        raise InvalidDocumentError("Unsupported document type.")


def extract_document_text(path: Path) -> str:
    extension = path.suffix.lower()
    if extension == ".txt":
        return path.read_text(encoding="utf-8").strip()
    if extension == ".docx":
        document = Document(path)
        content = [paragraph.text.strip() for paragraph in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                content.append(" | ".join(cell.text.strip() for cell in row.cells))
        return "\n".join(line for line in content if line)
    if extension == ".pdf":
        with fitz.open(path) as document:
            return "\n".join(page.get_text("text") for page in document).strip()
    return ""


def bounded_source_text(filename: str, text: str) -> str:
    if not text:
        return f"[SOURCE DOCUMENT: {filename}]\nNo embedded text was extracted."
    if len(text) > MAX_EXTRACTED_CHARACTERS:
        text = (
            text[:MAX_EXTRACTED_CHARACTERS]
            + "\n[Extracted text truncated due to processing limits.]"
        )
    return f"[SOURCE DOCUMENT: {filename}]\n{text}"


LAB_LINE_PATTERN = re.compile(
    r"(?P<name>[A-Za-z][A-Za-z0-9 /()._-]{1,60}?)"
    r"\s+(?P<value>\d+(?:\.\d+)?)"
    r"(?:\s*(?P<unit>%|g/dL|mg/dL|mmol/L|million/µL|million/uL|/µL|/uL|cells/µL|x10\^?9/L|[A-Za-z/%µμ/]+))?"
    r"(?:\s+(?P<range>\d+(?:\.\d+)?\s*(?:–|-)\s*\d+(?:\.\d+)?(?:\s*[A-Za-z/%µμ/]+)?))?",
    re.IGNORECASE,
)
ABNORMAL_MARKERS = re.compile(r"\b(high|low|abnormal|H|L|\*)\b", re.IGNORECASE)


def extract_lab_values(text: str) -> list[dict[str, Any]]:
    findings = []
    for line in text.splitlines():
        match = LAB_LINE_PATTERN.search(line)
        if not match:
            continue
        name = re.sub(r"\s+", " ", match.group("name")).strip(" :")
        value = match.group("value")
        unit = match.group("unit") or ""
        reference_range = match.group("range") or ""
        findings.append(
            {
                "test_name": name,
                "value": value,
                "unit": unit,
                "reference_range": reference_range,
                "abnormal": bool(
                    ABNORMAL_MARKERS.search(line)
                    or _value_outside_range(value, reference_range)
                ),
            }
        )
    return findings


def _value_outside_range(value: str, reference_range: str) -> bool:
    if not reference_range:
        return False
    bounds = re.findall(r"\d+(?:\.\d+)?", reference_range)
    if len(bounds) != 2:
        return False
    try:
        numeric_value = float(value)
        return numeric_value < float(bounds[0]) or numeric_value > float(bounds[1])
    except ValueError:
        return False


def extract_report_preview(document_path: Path, document_id: str, filename: str) -> dict[str, Any]:
    text = extract_document_text(document_path)
    processing_status = "processed"
    if not text and document_path.suffix.lower() in {".jpg", ".jpeg", ".png"}:
        try:
            import pytesseract

            text = pytesseract.image_to_string(str(document_path), lang="eng+tel")
        except Exception:
            logger.warning("OCR could not process uploaded image %s.", filename)
            text = ""
            processing_status = "ocr_unavailable"
    if not text and processing_status == "processed":
        processing_status = "no_text_detected"
    bounded = text[:MAX_EXTRACTED_CHARACTERS]
    return {
        "document_id": document_id,
        "filename": filename,
        "extracted_text": bounded,
        "lab_values": extract_lab_values(bounded),
        "processing_status": processing_status,
        "extraction_source": "automatic",
    }
