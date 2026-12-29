"""Chat and conversation history endpoints with strict customer isolation."""

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.session import get_db
from app.models.entities import Conversation, Message, User
from app.rag.pipeline import run_support_rag_pipeline
from app.schemas.auth import MessageResponse
from app.schemas.support import (
    ChatRequest,
    ChatResponse,
    CitationOut,
    ConversationDetailOut,
    ConversationOut,
    MessageOut,
)
from app.security.dependencies import get_current_user
from app.security.rate_limit import get_client_ip, rate_limiter
from app.services.document_service import document_service

router = APIRouter(prefix="/api", tags=["Chat & Conversations"])


@router.post("/chat", response_model=ChatResponse)
def send_chat_message(
    payload: ChatRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    rate_limiter.check(f"chat:{current_user.id}:{get_client_ip(request)}", settings.CHAT_RATE_LIMIT_PER_MINUTE)
    document_service.ensure_default_knowledge_base(db)

    if payload.conversation_id is not None:
        conversation = db.get(Conversation, payload.conversation_id)
        if not conversation or conversation.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found.",
            )
    else:
        title_preview = payload.message.strip().splitlines()[0][:64]
        conversation = Conversation(
            user_id=current_user.id,
            title=title_preview or "Support Conversation",
            status="active",
        )
        db.add(conversation)
        db.flush()

    history_rows = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at.asc())
        )
    )
    history = [(m.sender, m.content) for m in history_rows if m.sender in {"user", "assistant"}]

    user_msg = Message(
        conversation_id=conversation.id,
        sender="user",
        content=payload.message.strip(),
        citations=[],
        guardrail_status="passed",
    )
    db.add(user_msg)
    db.flush()

    result = run_support_rag_pipeline(
        question=payload.message,
        current_user_email=current_user.email,
        history=history,
    )

    assistant_msg = Message(
        conversation_id=conversation.id,
        sender="assistant",
        content=result.answer,
        citations=result.citations,
        guardrail_status=result.guardrail_status,
        latency_ms=result.latency_ms,
    )
    db.add(assistant_msg)
    conversation.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user_msg)
    db.refresh(assistant_msg)
    db.refresh(conversation)

    return ChatResponse(
        conversation_id=conversation.id,
        conversation_title=conversation.title,
        user_message=MessageOut.model_validate(user_msg),
        assistant_message=MessageOut.model_validate(assistant_msg),
        citations=[CitationOut(**c) for c in result.citations],
        guardrail_status=result.guardrail_status,
        needs_escalation=result.needs_escalation,
    )


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversations = list(
        db.scalars(
            select(Conversation)
            .where(Conversation.user_id == current_user.id)
            .order_by(Conversation.updated_at.desc())
        )
    )
    results: list[ConversationOut] = []
    for conv in conversations:
        msgs = list(
            db.scalars(
                select(Message)
                .where(Message.conversation_id == conv.id)
                .order_by(Message.created_at.desc())
            )
        )
        preview = msgs[0].content[:120] if msgs else None
        results.append(
            ConversationOut(
                id=conv.id,
                user_id=conv.user_id,
                title=conv.title,
                status=conv.status,
                created_at=conv.created_at,
                updated_at=conv.updated_at,
                last_message_preview=preview,
                message_count=len(msgs),
            )
        )
    return results


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailOut)
def get_conversation(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation = db.get(Conversation, conversation_id)
    if not conversation or conversation.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
    msgs = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at.asc())
        )
    )
    return ConversationDetailOut(
        id=conversation.id,
        user_id=conversation.user_id,
        title=conversation.title,
        status=conversation.status,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        messages=[MessageOut.model_validate(m) for m in msgs],
    )


@router.delete("/conversations/{conversation_id}", response_model=MessageResponse)
def delete_conversation(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation = db.get(Conversation, conversation_id)
    if not conversation or conversation.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
    db.delete(conversation)
    db.commit()
    return MessageResponse(message="Conversation deleted.")
