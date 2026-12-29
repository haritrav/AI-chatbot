"""Knowledge-base document management API endpoints."""

from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import Document, User
from app.schemas.auth import MessageResponse
from app.schemas.support import DocumentDetailOut, DocumentOut, DocumentStatusOut
from app.security.dependencies import get_current_user, require_admin
from app.security.rate_limit import get_client_ip
from app.services.document_service import document_service

router = APIRouter(prefix="/api/documents", tags=["Documents"])


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    source_url: str | None = Form(default=None),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    content = await file.read()
    doc = document_service.upload_and_index(
        db,
        filename=file.filename or "upload.txt",
        content=content,
        content_type=file.content_type,
        title=title,
        source_url=source_url,
        uploaded_by=admin_user.id,
        ip_address=get_client_ip(request),
    )
    return DocumentOut.model_validate(doc)


@router.put("/{document_id}/replace", response_model=DocumentOut)
async def replace_document(
    document_id: UUID,
    request: Request,
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    source_url: str | None = Form(default=None),
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    content = await file.read()
    doc = document_service.replace_document(
        db,
        document_id=document_id,
        filename=file.filename or "upload.txt",
        content=content,
        content_type=file.content_type,
        title=title,
        source_url=source_url,
        actor_id=admin_user.id,
        ip_address=get_client_ip(request),
    )
    return DocumentOut.model_validate(doc)


@router.post("/seed-samples", response_model=list[DocumentOut])
def seed_sample_documents(
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    docs = document_service.seed_sample_documents(
        db,
        uploaded_by=admin_user.id,
        ip_address=get_client_ip(request),
    )
    return [DocumentOut.model_validate(d) for d in docs]


@router.get("", response_model=list[DocumentOut])
def list_documents(
    q: str | None = None,
    status_filter: str | None = None,
    file_type: str | None = None,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    document_service.ensure_default_knowledge_base(db)
    stmt = select(Document).order_by(Document.created_at.desc())
    if status_filter:
        stmt = stmt.where(Document.processing_status == status_filter)
    if file_type:
        stmt = stmt.where(Document.file_type == file_type.strip().lower())
    docs = list(db.scalars(stmt))
    if q and q.strip():
        needle = q.strip().lower()
        docs = [d for d in docs if needle in d.title.lower() or needle in d.filename.lower()]
    return [DocumentOut.model_validate(d) for d in docs]


@router.get("/{document_id}/status", response_model=DocumentStatusOut)
def get_document_status(
    document_id: UUID,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return DocumentStatusOut.model_validate(doc)


@router.get("/{document_id}", response_model=DocumentDetailOut)
def get_document(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Allow verified users (customers viewing citations & admins) to read indexed document details."""
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    if current_user.role != "admin" and doc.processing_status != "indexed":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    preview = document_service.get_document_preview(doc, db=db)
    base = DocumentOut.model_validate(doc).model_dump()
    return DocumentDetailOut(**base, preview_text=preview)


@router.get("/{document_id}/download")
def download_document(
    document_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    if current_user.role != "admin" and doc.processing_status != "indexed":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    if document_service.ensure_source_file(doc):
        return FileResponse(path=str(Path(doc.file_path)), filename=doc.filename)
    fallback_text = document_service.get_document_preview(doc, max_chars=200000, db=db)
    if fallback_text:
        return Response(
            content=fallback_text,
            media_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{Path(doc.filename).stem}.txt"'},
        )
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document file unavailable.")


@router.delete("/{document_id}", response_model=MessageResponse)
def delete_document(
    document_id: UUID,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    document_service.delete_document(
        db,
        document_id=document_id,
        actor_id=admin_user.id,
        ip_address=get_client_ip(request),
    )
    return MessageResponse(message="Document and its vector embeddings deleted successfully.")


@router.post("/{document_id}/reprocess", response_model=DocumentOut)
def reprocess_document(
    document_id: UUID,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    doc = document_service.reprocess_document(
        db,
        document_id=document_id,
        actor_id=admin_user.id,
        ip_address=get_client_ip(request),
    )
    return DocumentOut.model_validate(doc)
