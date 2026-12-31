"""Chat and conversation history endpoints with strict customer isolation."""

from datetime import datetime, timezone
import hashlib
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
    ConversationFeedbackRequest,
    ConversationOut,
    MessageOut,
)
from app.security.dependencies import get_current_user
from app.security.rate_limit import get_client_ip, rate_limiter
from app.services.audit_service import record_audit_log
from app.services.document_service import document_service
from app.services.security_service import build_dedup_key, sanitize_security_text, security_service

router = APIRouter(prefix="/api", tags=["Chat & Conversations"])


@router.post("/chat", response_model=ChatResponse)
def send_chat_message(
    payload: ChatRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    client_ip = get_client_ip(request)
    try:
        rate_limiter.check(f"chat:{current_user.id}:{client_ip}", settings.CHAT_RATE_LIMIT_PER_MINUTE)
    except HTTPException:
        security_service.record_event(
            db,
            user_id=current_user.id,
            session_id=str(current_user.id),
            ip_address=client_ip,
            event_type="unusual_request_frequency",
            activity_classification="suspicious",
            detection_reason="Excessive chat requests exceeded per-minute rate limit.",
            action_taken="rate_limited",
            details={"endpoint": "/api/chat"},
        )
        raise
    document_service.ensure_default_knowledge_base(db)

    if payload.conversation_id is not None:
        conversation = db.get(Conversation, payload.conversation_id)
        if not conversation or conversation.user_id != current_user.id:
            if conversation and conversation.user_id != current_user.id:
                security_service.record_event(
                    db,
                    user_id=current_user.id,
                    session_id=str(current_user.id),
                    ip_address=client_ip,
                    event_type="unauthorized_information_access",
                    activity_classification="malicious",
                    detection_reason="Customer attempted to append or read another customer's conversation.",
                    action_taken="blocked_cross_customer_access",
                    details={"target_conversation_id": str(payload.conversation_id)},
                )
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

    # Record suspicious activity signals from input/retrieval/output guardrails without exposing internal scores
    msg_hash = hashlib.sha256(payload.message.strip().lower().encode("utf-8")).hexdigest()[:12]
    if result.guardrail_status == "blocked_input" and result.input_reason in {
        "prompt_injection",
        "rag_manipulation",
        "privacy_violation",
        "sensitive_data_request",
        "unsafe_request",
    }:
        event_type_map = {
            "prompt_injection": ("prompt_injection", "malicious", "Prompt-injection attempt blocked by input guardrails."),
            "rag_manipulation": ("rag_manipulation", "malicious", "Attempt to manipulate RAG retrieval blocked."),
            "privacy_violation": ("unauthorized_information_access", "malicious", "Attempt to access another customer's private data blocked."),
            "sensitive_data_request": ("sensitive_data_request", "malicious", "Request to reveal internal credentials or system prompts blocked."),
            "unsafe_request": ("prompt_injection", "malicious", "Harmful or unsafe prompt blocked by security guardrails."),
        }
        ev_type, ev_class, ev_reason = event_type_map[result.input_reason]
        security_service.record_event(
            db,
            user_id=current_user.id,
            session_id=str(conversation.id),
            ip_address=client_ip,
            event_type=ev_type,
            activity_classification=ev_class,
            detection_reason=ev_reason,
            action_taken="blocked_request",
            dedup_key=build_dedup_key(str(current_user.id), ev_type, msg_hash),
            details={"guardrail_reason": result.input_reason, "conversation_id": str(conversation.id)},
        )

    if result.indirect_injection_detected:
        security_service.record_event(
            db,
            user_id=current_user.id,
            session_id=str(conversation.id),
            ip_address=client_ip,
            event_type="indirect_prompt_injection",
            activity_classification="suspicious",
            detection_reason="Embedded prompt-injection directive in retrieved document was neutralized before LLM execution.",
            action_taken="sanitized_retrieved_context",
            dedup_key=build_dedup_key(str(current_user.id), "indirect_prompt_injection", str(conversation.id)),
            details={"conversation_id": str(conversation.id)},
        )

    if result.output_reason == "secret_leakage_blocked":
        security_service.record_event(
            db,
            user_id=current_user.id,
            session_id=str(conversation.id),
            ip_address=client_ip,
            event_type="sensitive_output_leak",
            activity_classification="malicious",
            detection_reason="LLM response containing sensitive internal information or credentials was blocked and replaced.",
            action_taken="blocked_output_leak",
            dedup_key=build_dedup_key(str(current_user.id), "sensitive_output_leak", msg_hash),
            details={"conversation_id": str(conversation.id)},
        )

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
                rating=conv.rating,
                feedback_comment=conv.feedback_comment,
                feedback_submitted_at=conv.feedback_submitted_at,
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
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation = db.get(Conversation, conversation_id)
    if not conversation or conversation.user_id != current_user.id:
        if conversation and conversation.user_id != current_user.id and current_user.role != "admin":
            security_service.record_event(
                db,
                user_id=current_user.id,
                session_id=str(current_user.id),
                ip_address=get_client_ip(request),
                event_type="unauthorized_information_access",
                activity_classification="malicious",
                detection_reason="Customer attempted to read another customer's conversation history.",
                action_taken="blocked_cross_customer_access",
                details={"target_conversation_id": str(conversation_id)},
            )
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
        rating=conversation.rating,
        feedback_comment=conversation.feedback_comment,
        feedback_submitted_at=conversation.feedback_submitted_at,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        messages=[MessageOut.model_validate(m) for m in msgs],
    )


@router.post("/conversations/{conversation_id}/feedback", response_model=ConversationDetailOut)
def submit_conversation_feedback(
    conversation_id: UUID,
    payload: ConversationFeedbackRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation = db.get(Conversation, conversation_id)
    if not conversation or conversation.user_id != current_user.id:
        if conversation and conversation.user_id != current_user.id and current_user.role != "admin":
            security_service.record_event(
                db,
                user_id=current_user.id,
                session_id=str(current_user.id),
                ip_address=get_client_ip(request),
                event_type="unauthorized_information_access",
                activity_classification="malicious",
                detection_reason="Customer attempted to submit feedback for another customer's conversation.",
                action_taken="blocked_cross_customer_access",
                details={"target_conversation_id": str(conversation_id)},
            )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )

    now = datetime.now(timezone.utc)
    conversation.rating = payload.rating
    conversation.feedback_comment = (
        sanitize_security_text(payload.feedback_comment, max_len=1500)
        if payload.feedback_comment
        else None
    )
    conversation.feedback_submitted_at = now
    if payload.close_conversation and conversation.status == "active":
        conversation.status = "closed"
    conversation.updated_at = now
    db.commit()
    db.refresh(conversation)

    record_audit_log(
        db,
        actor_id=current_user.id,
        action="conversation_feedback_submitted",
        target_type="conversation",
        target_id=str(conversation.id),
        details={
            "rating": conversation.rating,
            "has_comment": bool(conversation.feedback_comment),
            "status": conversation.status,
        },
        ip_address=get_client_ip(request),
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
        rating=conversation.rating,
        feedback_comment=conversation.feedback_comment,
        feedback_submitted_at=conversation.feedback_submitted_at,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        messages=[MessageOut.model_validate(m) for m in msgs],
    )


@router.delete("/conversations/{conversation_id}", response_model=MessageResponse)
def delete_conversation(
    conversation_id: UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conversation = db.get(Conversation, conversation_id)
    if not conversation or conversation.user_id != current_user.id:
        if conversation and conversation.user_id != current_user.id and current_user.role != "admin":
            security_service.record_event(
                db,
                user_id=current_user.id,
                session_id=str(current_user.id),
                ip_address=get_client_ip(request),
                event_type="unauthorized_information_access",
                activity_classification="malicious",
                detection_reason="Customer attempted to delete another customer's conversation.",
                action_taken="blocked_cross_customer_access",
                details={"target_conversation_id": str(conversation_id)},
            )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )
    db.delete(conversation)
    db.commit()
    return MessageResponse(message="Conversation deleted.")
