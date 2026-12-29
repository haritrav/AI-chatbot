"""Document ingestion, storage, indexing, reprocessing, and deletion service."""

import hashlib
from pathlib import Path
import uuid

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import ObjectDeletedError, StaleDataError

from app.config import get_settings
from app.models.entities import AuditLog, Document, DocumentChunkRecord, User
from app.rag.chunker import chunk_sections
from app.rag.cleaner import clean_text
from app.rag.embeddings import get_embedding_provider
from app.rag.loaders import (
    DocumentValidationError,
    load_document_sections,
    sanitize_filename,
    validate_uploaded_file,
)
from app.rag.vector_store import get_vector_store
from app.services.audit_service import record_audit_log


class DocumentService:
    """Manages knowledge-base documents in PostgreSQL, disk storage, and ChromaDB."""

    def upload_and_index(
        self,
        db: Session,
        *,
        filename: str,
        content: bytes,
        content_type: str | None = None,
        title: str | None,
        source_url: str | None,
        uploaded_by: uuid.UUID | None,
        replace_existing: bool = False,
        ip_address: str | None = None,
    ) -> Document:
        settings = get_settings()
        try:
            file_type = validate_uploaded_file(
                filename,
                content,
                settings.max_upload_size_bytes,
                content_type=content_type,
            )
        except DocumentValidationError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        file_hash = hashlib.sha256(content).hexdigest()
        existing_same_hash = db.scalar(select(Document).where(Document.file_hash == file_hash))
        if existing_same_hash and not replace_existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Duplicate document detected: '{existing_same_hash.title}' has identical content.",
            )

        safe_name = sanitize_filename(filename)
        doc_title = (title or Path(safe_name).stem.replace("_", " ").replace("-", " ")).strip() or safe_name

        upload_dir = Path(settings.UPLOAD_STORAGE_DIRECTORY)
        upload_dir.mkdir(parents=True, exist_ok=True)
        doc_id = uuid.uuid4()
        stored_path = upload_dir / f"{doc_id}_{safe_name}"
        stored_path.write_bytes(content)

        doc = Document(
            id=doc_id,
            title=doc_title,
            filename=safe_name,
            file_path=str(stored_path),
            file_hash=file_hash,
            file_type=file_type,
            file_size=len(content),
            file_content=content,
            source_url=source_url.strip() if source_url else None,
            processing_status="processing",
            uploaded_by=uploaded_by,
            version=1,
        )
        db.add(doc)
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            stored_path.unlink(missing_ok=True)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Document record rejected by database schema constraints.",
            ) from exc
        db.refresh(doc)

        doc = self._index_document(db, doc)

        record_audit_log(
            db,
            actor_id=uploaded_by,
            action="document_uploaded",
            target_type="document",
            target_id=str(doc.id),
            details={"title": doc.title, "status": doc.processing_status, "chunks": doc.chunk_count},
            ip_address=ip_address,
        )
        return doc

    def _index_document(self, db: Session, doc: Document) -> Document:
        settings = get_settings()
        vector_store = get_vector_store()
        try:
            doc.processing_status = "processing"
            doc.error_message = None
            db.commit()

            sections = load_document_sections(Path(doc.file_path), doc.file_type)
            chunks = chunk_sections(
                sections,
                document_id=str(doc.id),
                document_title=doc.title,
                source_url=doc.source_url,
                upload_version=doc.version,
                chunk_size=settings.CHUNK_SIZE,
                chunk_overlap=settings.CHUNK_OVERLAP,
                original_filename=doc.filename,
                file_type=doc.file_type,
                upload_date=doc.created_at.isoformat() if doc.created_at else "",
            )
            if not chunks:
                raise ValueError("No readable text content could be extracted from this document.")

            # Save extracted chunk texts first so serverless /tmp wipes still allow Reprocess & preview
            db.execute(delete(DocumentChunkRecord).where(DocumentChunkRecord.document_id == doc.id))
            chunk_records: list[DocumentChunkRecord] = []
            for idx, chunk in enumerate(chunks):
                rec = DocumentChunkRecord(
                    id=chunk.chunk_id,
                    document_id=doc.id,
                    chunk_index=idx,
                    text=chunk.text,
                    chunk_metadata=chunk.metadata,
                    embedding=[],
                )
                db.add(rec)
                chunk_records.append(rec)
            db.commit()

            # Compute embeddings and populate ChromaDB + PostgreSQL embeddings
            embedder = get_embedding_provider()
            embeddings = embedder.embed_documents([c.text for c in chunks])

            vector_store.delete_document(str(doc.id))
            inserted = vector_store.upsert_chunks(chunks, embeddings=embeddings)

            for rec, emb in zip(chunk_records, embeddings):
                rec.embedding = [float(x) for x in emb]

            doc.chunk_count = inserted
            doc.processing_status = "indexed"
            doc.error_message = None
            db.commit()
            db.refresh(doc)
            return doc
        except (ObjectDeletedError, StaleDataError) as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document was deleted while processing.",
            ) from exc
        except Exception as exc:
            return self._mark_document_failed(db, doc, exc)

    def _mark_document_failed(self, db: Session, doc: Document, exc: Exception) -> Document:
        doc_id = doc.id
        db.rollback()
        fresh_doc = db.get(Document, doc_id)
        if not fresh_doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document was deleted while processing.",
            )
        fresh_doc.processing_status = "failed"
        fresh_doc.error_message = str(exc)[:500]
        db.commit()
        db.refresh(fresh_doc)
        return fresh_doc

    def replace_document(
        self,
        db: Session,
        *,
        document_id: uuid.UUID,
        filename: str,
        content: bytes,
        content_type: str | None = None,
        title: str | None,
        source_url: str | None,
        actor_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> Document:
        settings = get_settings()
        doc = db.get(Document, document_id)
        if not doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
        try:
            file_type = validate_uploaded_file(
                filename,
                content,
                settings.max_upload_size_bytes,
                content_type=content_type,
            )
        except DocumentValidationError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        safe_name = sanitize_filename(filename)
        old_path = Path(doc.file_path)
        upload_dir = Path(settings.UPLOAD_STORAGE_DIRECTORY)
        upload_dir.mkdir(parents=True, exist_ok=True)
        new_path = upload_dir / f"{doc.id}_v{doc.version + 1}_{safe_name}"
        new_path.write_bytes(content)

        doc.filename = safe_name
        doc.file_path = str(new_path)
        doc.file_hash = hashlib.sha256(content).hexdigest()
        doc.file_type = file_type
        doc.file_size = len(content)
        doc.file_content = content
        doc.version += 1
        if title:
            doc.title = title.strip()
        if source_url is not None:
            doc.source_url = source_url.strip() or None
        try:
            db.commit()
        except (ObjectDeletedError, StaleDataError) as exc:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.") from exc

        if old_path.exists() and old_path != new_path:
            old_path.unlink(missing_ok=True)

        doc = self._index_document(db, doc)

        record_audit_log(
            db,
            actor_id=actor_id,
            action="document_replaced",
            target_type="document",
            target_id=str(doc.id),
            details={"version": doc.version, "status": doc.processing_status},
            ip_address=ip_address,
        )
        return doc

    def ensure_source_file(self, doc: Document) -> bool:
        """Ensure original file exists on local storage by restoring persisted DB bytes or bundled files."""
        target = Path(doc.file_path)
        if target.exists():
            return True
        if doc.file_content:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(doc.file_content)
            return True
        return self._restore_bundled_source_if_present(doc)

    def _restore_bundled_source_if_present(self, doc: Document) -> bool:
        """Restore bundled repo data/sample files if ephemeral serverless /tmp storage was cleared."""
        search_roots = [
            Path(__file__).resolve().parents[1] / "data" / "sample_documents",
            Path(__file__).resolve().parents[3] / "data" / "sample_documents",
            Path(__file__).resolve().parents[3] / "data" / "datasets",
            Path(__file__).resolve().parents[3] / "data",
        ]
        for root in search_roots:
            if not root.exists():
                continue
            for candidate in root.iterdir():
                if not candidate.is_file():
                    continue
                content = candidate.read_bytes()
                if hashlib.sha256(content).hexdigest() == doc.file_hash or candidate.name == doc.filename:
                    target = Path(doc.file_path)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(content)
                    return True
        return False

    def reprocess_document(
        self,
        db: Session,
        *,
        document_id: uuid.UUID,
        actor_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> Document:
        doc = db.get(Document, document_id)
        if not doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
        if not self.ensure_source_file(doc):
            stored_chunks = list(
                db.scalars(
                    select(DocumentChunkRecord)
                    .where(DocumentChunkRecord.document_id == doc.id)
                    .order_by(DocumentChunkRecord.chunk_index.asc())
                )
            )
            if not stored_chunks:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Source file is missing from storage. Please upload or replace the file.",
                )
            doc = self._reprocess_from_stored_chunks(db, doc, stored_chunks)
        else:
            doc.version += 1
            try:
                db.commit()
            except (ObjectDeletedError, StaleDataError) as exc:
                db.rollback()
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.") from exc
            doc = self._index_document(db, doc)

        record_audit_log(
            db,
            actor_id=actor_id,
            action="document_reprocessed",
            target_type="document",
            target_id=str(doc.id),
            details={"version": doc.version, "status": doc.processing_status},
            ip_address=ip_address,
        )
        return doc

    def _reprocess_from_stored_chunks(
        self,
        db: Session,
        doc: Document,
        stored_chunks: list[DocumentChunkRecord],
    ) -> Document:
        from app.rag.chunker import DocumentChunk

        vector_store = get_vector_store()
        try:
            doc.version += 1
            doc.processing_status = "processing"
            doc.error_message = None
            db.commit()

            chunks = [
                DocumentChunk(
                    chunk_id=rec.id,
                    text=rec.text,
                    metadata=rec.chunk_metadata or {},
                )
                for rec in stored_chunks
            ]
            embedder = get_embedding_provider()
            embeddings = embedder.embed_documents([c.text for c in chunks])
            vector_store.delete_document(str(doc.id))
            inserted = vector_store.upsert_chunks(chunks, embeddings=embeddings)
            for rec, emb in zip(stored_chunks, embeddings):
                rec.embedding = [float(x) for x in emb]
            doc.chunk_count = inserted
            doc.processing_status = "indexed"
            doc.error_message = None
            db.commit()
            db.refresh(doc)
            return doc
        except (ObjectDeletedError, StaleDataError) as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document was deleted while processing.",
            ) from exc
        except Exception as exc:
            return self._mark_document_failed(db, doc, exc)

    def delete_document(
        self,
        db: Session,
        *,
        document_id: uuid.UUID,
        actor_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> None:
        doc = db.get(Document, document_id)
        if not doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

        vector_store = get_vector_store()
        vector_store.delete_document(str(doc.id))

        file_path = Path(doc.file_path)
        if file_path.exists():
            file_path.unlink(missing_ok=True)

        title = doc.title
        db.delete(doc)
        try:
            db.commit()
        except (ObjectDeletedError, StaleDataError) as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            ) from exc

        record_audit_log(
            db,
            actor_id=actor_id,
            action="document_deleted",
            target_type="document",
            target_id=str(document_id),
            details={"title": title},
            ip_address=ip_address,
        )

    def get_document_preview(self, doc: Document, max_chars: int = 4000, db: Session | None = None) -> str:
        if self.ensure_source_file(doc):
            path = Path(doc.file_path)
            sections = load_document_sections(path, doc.file_type)
            combined = "\n\n".join(
                f"[{sec.section_heading}]\n{clean_text(sec.text)}" if sec.section_heading else clean_text(sec.text)
                for sec in sections
                if sec.text.strip()
            )
            return combined[:max_chars]

        if db is not None:
            rows = list(
                db.scalars(
                    select(DocumentChunkRecord)
                    .where(DocumentChunkRecord.document_id == doc.id)
                    .order_by(DocumentChunkRecord.chunk_index.asc())
                )
            )
            if rows:
                return "\n\n".join(r.text for r in rows)[:max_chars]
        return ""

    def _resolve_sample_dir(self) -> Path:
        candidates = [
            Path(__file__).resolve().parents[1] / "data" / "sample_documents",
            Path(__file__).resolve().parents[3] / "data" / "sample_documents",
        ]
        sample_dir = next((p for p in candidates if p.exists()), None)
        if sample_dir is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Sample documents directory is unavailable.",
            )
        return sample_dir

    def seed_sample_documents(
        self,
        db: Session,
        *,
        uploaded_by: uuid.UUID | None,
        ip_address: str | None = None,
        retry_existing: bool = True,
    ) -> list[Document]:
        sample_dir = self._resolve_sample_dir()

        seeded: list[Document] = []
        for file_path in sorted(sample_dir.glob("*.txt")):
            content = file_path.read_bytes()
            file_hash = hashlib.sha256(content).hexdigest()
            existing = db.scalar(select(Document).where(Document.file_hash == file_hash))
            if existing:
                if retry_existing and existing.processing_status != "indexed":
                    self._index_document(db, existing)
                seeded.append(existing)
                continue
            doc = self.upload_and_index(
                db,
                filename=file_path.name,
                content=content,
                title=file_path.stem.replace("_", " ").title(),
                source_url=None,
                uploaded_by=uploaded_by,
                ip_address=ip_address,
            )
            seeded.append(doc)
        return seeded

    def ensure_default_knowledge_base(self, db: Session) -> None:
        """Auto-seed built-in policy, Bitext & MakTek KB docs in production when missing."""
        settings = get_settings()
        if settings.APP_ENV != "production":
            return
        deleted_before = db.scalar(
            select(func.count(AuditLog.id)).where(AuditLog.action == "document_deleted")
        ) or 0
        if deleted_before > 0:
            return
        sample_dir = self._resolve_sample_dir()
        existing_hashes = set(db.scalars(select(Document.file_hash)))
        sample_hashes = {
            hashlib.sha256(file_path.read_bytes()).hexdigest()
            for file_path in sample_dir.glob("*.txt")
        }
        if sample_hashes.issubset(existing_hashes):
            return
        admin_user = db.scalar(select(User).where(User.role == "admin").limit(1))
        self.seed_sample_documents(
            db,
            uploaded_by=admin_user.id if admin_user else None,
            retry_existing=False,
        )


document_service = DocumentService()
