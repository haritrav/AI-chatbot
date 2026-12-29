"""Document security validation and text extraction for PDF, DOCX, TXT, CSV, and JSON files."""

from dataclasses import dataclass
import csv
from io import BytesIO
import json
from pathlib import Path
import re
import zipfile

from docx import Document as DocxDocument
from pypdf import PdfReader


ALLOWED_EXTENSIONS = {"pdf", "txt", "docx", "csv", "json"}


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
            "Unsupported file format. Only PDF, TXT, DOCX, CSV, and JSON documents are supported."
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
    elif ext in {"txt", "csv", "json"}:
        if b"\x00" in content:
            raise DocumentValidationError(f"Binary content detected in {ext.upper()} upload.")
        try:
            decoded = content.decode("utf-8")
        except UnicodeDecodeError:
            try:
                decoded = content.decode("latin-1")
            except UnicodeDecodeError as exc:
                raise DocumentValidationError(f"{ext.upper()} file encoding is not readable.") from exc
        if ext == "json":
            stripped = decoded.strip()
            if not stripped:
                raise DocumentValidationError("JSON file is empty.")
            try:
                json.loads(stripped)
            except json.JSONDecodeError:
                try:
                    for line in stripped.splitlines():
                        if line.strip():
                            json.loads(line)
                except json.JSONDecodeError as exc:
                    raise DocumentValidationError("Invalid JSON or JSONL dataset format.") from exc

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


def _group_qa_rows(rows: list[dict], fieldnames: list[str] | None = None) -> list[ExtractedSection]:
    keys = fieldnames or (list(rows[0].keys()) if rows else [])
    fields_lower = {str(f).strip().lower(): str(f) for f in keys if f}
    q_col = next((fields_lower[k] for k in ("instruction", "question", "query", "prompt") if k in fields_lower), None)
    a_col = next((fields_lower[k] for k in ("response", "answer", "reply", "output") if k in fields_lower), None)
    cat_col = next((fields_lower[k] for k in ("category", "topic", "section") if k in fields_lower), None)
    intent_col = next((fields_lower[k] for k in ("intent", "tag", "label") if k in fields_lower), None)

    grouped: dict[str, list[str]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        if q_col and a_col:
            q_val = str(row.get(q_col) or "").strip()
            a_val = str(row.get(a_col) or "").strip()
            if not q_val and not a_val:
                continue
            heading_parts = [
                str(row.get(cat_col) or "").strip() if cat_col else "",
                str(row.get(intent_col) or "").strip() if intent_col else "",
            ]
            heading = " - ".join(p for p in heading_parts if p) or "Knowledge Base Q&A"
            entry = f"Question: {q_val}\nAnswer: {a_val}"
        else:
            heading = "Dataset Records"
            entry = " | ".join(f"{k}: {str(v or '').strip()}" for k, v in row.items() if str(v or "").strip())
            if not entry:
                continue
        grouped.setdefault(heading, []).append(entry)

    return [
        ExtractedSection(text="\n\n".join(entries), section_heading=heading[:120])
        for heading, entries in grouped.items()
        if entries
    ]


def extract_csv(file_path: Path) -> list[ExtractedSection]:
    raw = file_path.read_bytes()
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        content = raw.decode("latin-1")

    reader = csv.DictReader(content.splitlines())
    if not reader.fieldnames:
        return []
    return _group_qa_rows(list(reader), list(reader.fieldnames))


def extract_json(file_path: Path) -> list[ExtractedSection]:
    raw = file_path.read_bytes()
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        content = raw.decode("latin-1")

    stripped = content.strip()
    if not stripped:
        return []

    rows: list[dict] = []
    try:
        parsed = json.loads(stripped)
        if isinstance(parsed, list):
            rows = [r for r in parsed if isinstance(r, dict)]
        elif isinstance(parsed, dict):
            nested = next((v for v in parsed.values() if isinstance(v, list)), None)
            rows = [r for r in (nested or [parsed]) if isinstance(r, dict)]
    except json.JSONDecodeError:
        for line in stripped.splitlines():
            line_text = line.strip()
            if not line_text:
                continue
            item = json.loads(line_text)
            if isinstance(item, dict):
                rows.append(item)

    if not rows:
        return []
    return _group_qa_rows(rows)


def load_document_sections(file_path: Path, file_type: str) -> list[ExtractedSection]:
    if file_type == "pdf":
        return extract_pdf(file_path)
    if file_type == "docx":
        return extract_docx(file_path)
    if file_type == "txt":
        return extract_txt(file_path)
    if file_type == "csv":
        return extract_csv(file_path)
    if file_type == "json":
        return extract_json(file_path)
    raise DocumentValidationError(f"Unsupported file type: {file_type}")
