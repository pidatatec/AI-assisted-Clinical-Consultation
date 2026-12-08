import zipfile
from pathlib import Path

import pymupdf as fitz
from docx import Document
from PIL import Image

from ..config import MAX_UPLOAD_BYTES

MAX_PDF_PAGES = 100
MAX_EXTRACTED_CHARACTERS = 20_000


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
