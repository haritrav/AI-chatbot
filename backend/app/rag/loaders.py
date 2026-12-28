"""Document security validation and text extraction for PDF, DOCX, and TXT files."""

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
import re
import zipfile

from docx import Document as DocxDocument
from pypdf import PdfReader


ALLOWED_EXTENSIONS = {"pdf", "txt", "docx"}


class DocumentValidationError(ValueError):
    """Raised when an uploaded file fails security or format validation."""


@dataclass
class ExtractedSection:
    text: str
    page_number: int | None = None
    section_heading: str | None = None


def sanitize_filename(filename: str) -> str:
    base = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._\- ]+", "_", base).strip()
    return cleaned or "document"


def validate_uploaded_file(filename: str, content: bytes, max_bytes: int) -> str:
    """Validate extension, size, and magic bytes/structure to reject unsafe files."""
    if not content:
        raise DocumentValidationError("Uploaded file is empty.")
    if len(content) > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise DocumentValidationError(f"File exceeds maximum allowed size of {max_mb} MB.")

    ext = Path(filename).suffix.lower().lstrip(".")
    if ext not in ALLOWED_EXTENSIONS:
        raise DocumentValidationError(
            "Unsupported file format. Only PDF, TXT, and DOCX documents are supported."
        )

    if ext == "pdf":
        if not content.lstrip()[:8].startswith(b"%PDF-"):
            raise DocumentValidationError("Invalid PDF signature. File may be corrupted or spoofed.")
    elif ext == "docx":
        if not content.startswith(b"PK\x03\x04"):
            raise DocumentValidationError("Invalid DOCX archive signature.")
        try:
            with zipfile.ZipFile(BytesIO(content)) as zf:
                names = set(zf.namelist())
                if "word/document.xml" not in names:
                    raise DocumentValidationError("Invalid DOCX structure: missing word/document.xml.")
                # Guard against zip bombs
                total_uncompressed = sum(info.file_size for info in zf.infolist())
                if total_uncompressed > max_bytes * 10:
                    raise DocumentValidationError("DOCX uncompressed payload exceeds safety threshold.")
        except zipfile.BadZipFile as exc:
            raise DocumentValidationError("Corrupted DOCX archive.") from exc
    elif ext == "txt":
        if b"\x00" in content:
            raise DocumentValidationError("Binary content detected in TXT upload.")
        try:
            content.decode("utf-8")
        except UnicodeDecodeError:
            try:
                content.decode("latin-1")
            except UnicodeDecodeError as exc:
                raise DocumentValidationError("TXT file encoding is not readable.") from exc

    return ext


def _infer_heading_from_lines(text: str) -> str | None:
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            return stripped.lstrip("#").strip()[:120]
        if len(stripped) <= 90 and (stripped.isupper() or stripped.endswith(":")):
            return stripped.rstrip(":")[:120]
        break
    return None


def extract_pdf(file_path: Path) -> list[ExtractedSection]:
    reader = PdfReader(str(file_path))
    sections: list[ExtractedSection] = []
    for idx, page in enumerate(reader.pages, start=1):
        raw_text = page.extract_text() or ""
        if raw_text.strip():
            sections.append(
                ExtractedSection(
                    text=raw_text,
                    page_number=idx,
                    section_heading=_infer_heading_from_lines(raw_text) or f"Page {idx}",
                )
            )
    return sections


def extract_docx(file_path: Path) -> list[ExtractedSection]:
    doc = DocxDocument(str(file_path))
    sections: list[ExtractedSection] = []
    current_heading = "General"
    buffer: list[str] = []

    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style_name = (para.style.name or "").lower() if para.style else ""
        if style_name.startswith("heading"):
            if buffer:
                sections.append(
                    ExtractedSection(text="\n".join(buffer), section_heading=current_heading)
                )
                buffer = []
            current_heading = text[:120]
        else:
            buffer.append(text)

    for table in doc.tables:
        for row in table.rows:
            row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
            if row_text:
                buffer.append(row_text)

    if buffer:
        sections.append(ExtractedSection(text="\n".join(buffer), section_heading=current_heading))
    return sections


def extract_txt(file_path: Path) -> list[ExtractedSection]:
    raw = file_path.read_bytes()
    try:
        content = raw.decode("utf-8")
    except UnicodeDecodeError:
        content = raw.decode("latin-1")

    sections: list[ExtractedSection] = []
    current_heading = "Overview"
    buffer: list[str] = []

    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            if buffer:
                sections.append(
                    ExtractedSection(text="\n".join(buffer), section_heading=current_heading)
                )
                buffer = []
            current_heading = stripped.lstrip("#").strip()[:120] or current_heading
        else:
            buffer.append(line)

    if buffer:
        sections.append(ExtractedSection(text="\n".join(buffer), section_heading=current_heading))
    return sections


def load_document_sections(file_path: Path, file_type: str) -> list[ExtractedSection]:
    if file_type == "pdf":
        return extract_pdf(file_path)
    if file_type == "docx":
        return extract_docx(file_path)
    if file_type == "txt":
        return extract_txt(file_path)
    raise DocumentValidationError(f"Unsupported file type: {file_type}")
