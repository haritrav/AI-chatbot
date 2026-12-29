"""Sentence- and paragraph-aware text chunker with rich citation metadata."""

from dataclasses import dataclass
import re

from app.rag.cleaner import clean_text
from app.rag.loaders import ExtractedSection


@dataclass
class DocumentChunk:
    chunk_id: str
    text: str
    metadata: dict


def _split_into_segments(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    if len(text) <= chunk_size:
        return [text]

    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    segments: list[str] = []
    current = ""

    for para in paragraphs:
        if len(para) > chunk_size:
            sentences = re.split(r"(?<=[.!?])\s+", para)
            for sent in sentences:
                if len(sent) > chunk_size:
                    # Hard split oversized single sentences with overlap
                    start = 0
                    while start < len(sent):
                        end = min(len(sent), start + chunk_size)
                        segments.append(sent[start:end].strip())
                        if end == len(sent):
                            break
                        start = max(0, end - chunk_overlap)
                    current = ""
                elif len(current) + len(sent) + 1 <= chunk_size:
                    current = f"{current} {sent}".strip()
                else:
                    if current:
                        segments.append(current)
                    overlap_tail = current[-chunk_overlap:] if chunk_overlap > 0 else ""
                    current = f"{overlap_tail} {sent}".strip()
        elif len(current) + len(para) + 2 <= chunk_size:
            current = f"{current}\n\n{para}".strip() if current else para
        else:
            if current:
                segments.append(current)
            overlap_tail = current[-chunk_overlap:] if chunk_overlap > 0 else ""
            current = f"{overlap_tail}\n\n{para}".strip() if overlap_tail else para

    if current:
        segments.append(current)
    return [seg for seg in segments if seg]


def chunk_sections(
    sections: list[ExtractedSection],
    *,
    document_id: str,
    document_title: str,
    source_url: str | None,
    upload_version: int,
    chunk_size: int = 700,
    chunk_overlap: int = 120,
    original_filename: str | None = None,
    file_type: str | None = None,
    upload_date: str | None = None,
) -> list[DocumentChunk]:
    """Convert extracted document sections into overlapping chunks with metadata."""
    chunks: list[DocumentChunk] = []
    chunk_counter = 0

    for sec in sections:
        cleaned = clean_text(sec.text)
        if not cleaned:
            continue
        pieces = _split_into_segments(cleaned, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        for piece in pieces:
            chunk_counter += 1
            chunk_id = f"{document_id}_v{upload_version}_c{chunk_counter}"
            metadata = {
                "document_id": document_id,
                "document_title": document_title,
                "document_name": document_title,
                "original_filename": original_filename or "",
                "file_type": file_type or "",
                "source_url": source_url or "",
                "source": source_url or original_filename or document_title,
                "section_heading": sec.section_heading or "General",
                "page_number": sec.page_number if sec.page_number is not None else -1,
                "row_number": sec.row_number if sec.row_number is not None else -1,
                "chunk_id": chunk_id,
                "upload_date": upload_date or "",
                "upload_version": upload_version,
            }
            chunks.append(DocumentChunk(chunk_id=chunk_id, text=piece, metadata=metadata))
    return chunks
