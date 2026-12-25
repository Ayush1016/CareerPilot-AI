import io
import re
from pathlib import Path
from typing import Set, Tuple
try:
    import pymupdf
except ImportError:  # pragma: no cover
    import fitz as pymupdf  # type: ignore
from docx import Document
from fastapi import HTTPException, UploadFile, status
from app.config import get_settings

ALLOWED_RESUME_EXTENSIONS: Set[str] = {".pdf", ".docx"}
ALLOWED_JD_EXTENSIONS: Set[str] = {".pdf", ".docx", ".txt"}


class DocumentValidationError(HTTPException):
    def __init__(self, detail: str, status_code: int = status.HTTP_400_BAD_REQUEST):
        super().__init__(status_code=status_code, detail=detail)


def _clean_extracted_text(raw: str) -> str:
    text = raw.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_text_from_pdf(content: bytes) -> str:
    try:
        doc = pymupdf.open(stream=content, filetype="pdf")
    except Exception as exc:
        raise DocumentValidationError(f"Could not parse PDF file: {exc}") from exc

    pages_text = []
    try:
        for page in doc:
            pages_text.append(page.get_text("text"))
    finally:
        doc.close()

    return _clean_extracted_text("\n\n".join(pages_text))


def extract_text_from_docx(content: bytes) -> str:
    try:
        doc = Document(io.BytesIO(content))
    except Exception as exc:
        raise DocumentValidationError(f"Could not parse DOCX file: {exc}") from exc

    blocks = []
    for para in doc.paragraphs:
        if para.text and para.text.strip():
            blocks.append(para.text.strip())

    # Also capture text inside DOCX tables (common in formatted resumes)
    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text and cell.text.strip()]
            # Deduplicate adjacent merged cells
            deduped = []
            for c in cells:
                if not deduped or deduped[-1] != c:
                    deduped.append(c)
            if deduped:
                blocks.append(" | ".join(deduped))

    return _clean_extracted_text("\n".join(blocks))


async def parse_uploaded_document_with_bytes(
    upload: UploadFile,
    allow_txt: bool = False,
    min_chars: int = 40,
) -> Tuple[str, str, int, str, int, bytes]:
    if not upload or not upload.filename:
        raise DocumentValidationError("No file selected for upload.")

    filename = Path(upload.filename).name
    ext = Path(filename).suffix.lower()
    allowed = ALLOWED_JD_EXTENSIONS if allow_txt else ALLOWED_RESUME_EXTENSIONS

    if ext not in allowed:
        allowed_label = ", ".join(sorted(e.upper().lstrip(".") for e in allowed))
        raise DocumentValidationError(
            f"Unsupported file type '{ext or 'unknown'}'. Allowed formats: {allowed_label}."
        )

    settings = get_settings()
    content = await upload.read()
    size_bytes = len(content)

    if size_bytes == 0:
        raise DocumentValidationError("Uploaded file is empty.")

    if size_bytes > settings.max_upload_bytes:
        raise DocumentValidationError(
            f"File exceeds the maximum allowed size of {settings.max_upload_size_mb} MB.",
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )

    if ext == ".pdf":
        text = extract_text_from_pdf(content)
        file_type = "pdf"
    elif ext == ".docx":
        text = extract_text_from_docx(content)
        file_type = "docx"
    else:
        try:
            text = _clean_extracted_text(content.decode("utf-8", errors="replace"))
        except Exception as exc:
            raise DocumentValidationError(f"Could not read text file: {exc}") from exc
        file_type = "txt"

    if len(text) < min_chars:
        raise DocumentValidationError(
            "Insufficient readable text extracted from the document. "
            "Ensure the file is a text-based PDF/DOCX and not an unsearchable scanned image."
        )

    word_count = len(text.split())
    return filename, file_type, size_bytes, text, word_count, content


async def parse_uploaded_document(
    upload: UploadFile,
    allow_txt: bool = False,
    min_chars: int = 40,
) -> Tuple[str, str, int, str, int]:
    filename, file_type, size_bytes, text, word_count, _raw = await parse_uploaded_document_with_bytes(
        upload, allow_txt=allow_txt, min_chars=min_chars
    )
    return filename, file_type, size_bytes, text, word_count
