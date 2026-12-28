"""Administrator-only endpoints for overview metrics, user management, conversations, and AI analytics."""

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import (
    AuditLog,
    Conversation,
    Document,
    Message,
    SupportTicket,
    User,
)
from app.schemas.auth import UserOut
from app.schemas.support import (
    AdminAnalyticsOut,
    AdminDashboardOut,
    AdminUserUpdateRequest,
    AuditLogOut,
    CategoryCountOut,
    ConversationDetailOut,
    DailyConversationCountOut,
    FrequentlyAskedOut,
    GuardrailBreakdownOut,
    MessageOut,
)
from app.security.dependencies import require_admin
from app.security.rate_limit import get_client_ip
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/api/admin", tags=["Admin"])


@router.get("/dashboard", response_model=AdminDashboardOut)
def get_admin_dashboard(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    total_users = db.scalar(select(func.count(User.id))) or 0
    total_customers = db.scalar(select(func.count(User.id)).where(User.role == "customer")) or 0
    total_conversations = db.scalar(select(func.count(Conversation.id))) or 0
    total_documents = db.scalar(select(func.count(Document.id))) or 0
    indexed_documents = (
        db.scalar(select(func.count(Document.id)).where(Document.processing_status == "indexed")) or 0
    )
    total_tickets = db.scalar(select(func.count(SupportTicket.id))) or 0
    open_tickets = (
        db.scalar(
            select(func.count(SupportTicket.id)).where(
                SupportTicket.status.in_(["open", "in_progress", "waiting_for_customer"])
            )
        )
        or 0
    )
    resolved_tickets = (
        db.scalar(
            select(func.count(SupportTicket.id)).where(
                SupportTicket.status.in_(["resolved", "closed"])
            )
        )
        or 0
    )
    handoff_count = (
        db.scalar(select(func.count(Conversation.id)).where(Conversation.status == "escalated")) or 0
    )

    assistant_msgs = list(db.scalars(select(Message).where(Message.sender == "assistant")))
    total_ai_responses = len(assistant_msgs)
    passed_count = sum(1 for m in assistant_msgs if m.guardrail_status == "passed")
    escalated_msg_count = sum(1 for m in assistant_msgs if m.guardrail_status == "escalated")
    refusal_count = sum(
        1 for m in assistant_msgs if m.guardrail_status in {"blocked_input", "off_topic", "blocked_output"}
    )
    latencies = [m.latency_ms for m in assistant_msgs if m.latency_ms is not None]
    avg_latency = (sum(latencies) / len(latencies)) if latencies else None

    recent_audit = list(
        db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(10))
    )

    return AdminDashboardOut(
        total_users=int(total_users),
        total_customers=int(total_customers),
        total_conversations=int(total_conversations),
        total_documents=int(total_documents),
        indexed_documents=int(indexed_documents),
        total_tickets=int(total_tickets),
        open_tickets=int(open_tickets),
        resolved_tickets=int(resolved_tickets),
        handoff_count=int(handoff_count),
        avg_response_time_ms=round(float(avg_latency), 1) if avg_latency is not None else 0.0,
        total_ai_responses=total_ai_responses,
        successful_answer_rate=round((passed_count / total_ai_responses) * 100, 1) if total_ai_responses else 0.0,
        handoff_rate=round((escalated_msg_count / total_ai_responses) * 100, 1) if total_ai_responses else 0.0,
        refusal_rate=round((refusal_count / total_ai_responses) * 100, 1) if total_ai_responses else 0.0,
        recent_audit_logs=[
            AuditLogOut(
                id=str(log.id),
                action=log.action,
                target_type=log.target_type,
                target_id=log.target_id,
                details=log.details,
                created_at=log.created_at.isoformat(),
            )
            for log in recent_audit
        ],
    )


@router.get("/users", response_model=list[UserOut])
def list_users(
    q: str | None = None,
    role: str | None = None,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    stmt = select(User).order_by(User.created_at.desc())
    if role:
        stmt = stmt.where(User.role == role)
    users = list(db.scalars(stmt))
    if q and q.strip():
        needle = q.strip().lower()
        users = [
            u
            for u in users
            if needle in u.full_name.lower() or needle in u.email.lower()
        ]
    return [UserOut.model_validate(u) for u in users]


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: UUID,
    payload: AdminUserUpdateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if target.id == admin_user.id and payload.is_active is False:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot disable your own administrator account.",
        )
    if target.id == admin_user.id and payload.role == "customer":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot demote your own administrator account.",
        )

    if payload.is_active is not None:
        target.is_active = payload.is_active
    if payload.role is not None:
        target.role = payload.role
    db.commit()
    db.refresh(target)

    record_audit_log(
        db,
        actor_id=admin_user.id,
        action="admin_user_updated",
        target_type="user",
        target_id=str(target.id),
        details={"is_active": target.is_active, "role": target.role},
        ip_address=get_client_ip(request),
    )
    return UserOut.model_validate(target)


@router.get("/conversations")
def list_all_conversations(
    q: str | None = None,
    status_filter: str | None = None,
    date_from: str | None = None,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    stmt = select(Conversation).order_by(Conversation.updated_at.desc())
    if status_filter:
        stmt = stmt.where(Conversation.status == status_filter)
    if date_from:
        try:
            dt = datetime.fromisoformat(date_from)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            stmt = stmt.where(Conversation.created_at >= dt)
        except ValueError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid date_from format.")

    conversations = list(db.scalars(stmt))
    items = []
    for conv in conversations:
        customer = db.get(User, conv.user_id)
        msgs = list(
            db.scalars(
                select(Message)
                .where(Message.conversation_id == conv.id)
                .order_by(Message.created_at.desc())
            )
        )
        preview = msgs[0].content[:140] if msgs else ""
        if q and q.strip():
            needle = q.strip().lower()
            haystack = f"{conv.title} {preview} {customer.email if customer else ''} {customer.full_name if customer else ''}".lower()
            if needle not in haystack:
                continue
        items.append(
            {
                "id": str(conv.id),
                "title": conv.title,
                "status": conv.status,
                "customer_name": customer.full_name if customer else "Unknown",
                "customer_email": customer.email if customer else "",
                "message_count": len(msgs),
                "last_message_preview": preview,
                "created_at": conv.created_at.isoformat(),
                "updated_at": conv.updated_at.isoformat(),
            }
        )
    return items


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailOut)
def get_admin_conversation_detail(
    conversation_id: UUID,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    conv = db.get(Conversation, conversation_id)
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    msgs = list(
        db.scalars(
            select(Message)
            .where(Message.conversation_id == conv.id)
            .order_by(Message.created_at.asc())
        )
    )
    return ConversationDetailOut(
        id=conv.id,
        user_id=conv.user_id,
        title=conv.title,
        status=conv.status,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[MessageOut.model_validate(m) for m in msgs],
    )


@router.get("/analytics", response_model=AdminAnalyticsOut)
def get_ai_analytics(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Compute real AI performance analytics from PostgreSQL records."""
    assistant_msgs = list(
        db.scalars(select(Message).where(Message.sender == "assistant").order_by(Message.created_at.asc()))
    )
    user_msgs = list(
        db.scalars(select(Message).where(Message.sender == "user").order_by(Message.created_at.desc()))
    )
    conversations = list(db.scalars(select(Conversation)))
    tickets = list(db.scalars(select(SupportTicket)))

    total_responses = len(assistant_msgs)
    passed_count = sum(1 for m in assistant_msgs if m.guardrail_status == "passed")
    handoff_count = sum(1 for m in assistant_msgs if m.guardrail_status == "escalated")
    refusal_count = sum(
        1 for m in assistant_msgs if m.guardrail_status in {"blocked_input", "off_topic", "blocked_output"}
    )

    latencies = [m.latency_ms for m in assistant_msgs if m.latency_ms is not None]
    avg_latency_ms = round(sum(latencies) / len(latencies), 1) if latencies else 0.0

    # Daily conversations over the last 14 days
    today = datetime.now(timezone.utc).date()
    daily_map: dict[str, int] = defaultdict(int)
    for conv in conversations:
        day_str = conv.created_at.astimezone(timezone.utc).date().isoformat()
        daily_map[day_str] += 1
    daily_conversations = []
    for offset in range(13, -1, -1):
        day = (today - timedelta(days=offset)).isoformat()
        daily_conversations.append({"date": day, "count": daily_map.get(day, 0)})

    # Frequently asked questions (top normalized customer queries)
    faq_counter = Counter(m.content.strip() for m in user_msgs if len(m.content.strip()) >= 6)
    frequently_asked = [
        {"question": q, "count": count} for q, count in faq_counter.most_common(8)
    ]

    # Unanswered / escalated categories from real support tickets
    cat_counter = Counter(t.category for t in tickets)
    unanswered_categories = [
        {"category": cat, "count": count} for cat, count in cat_counter.most_common(8)
    ]

    return AdminAnalyticsOut(
        total_ai_responses=total_responses,
        successful_answer_rate=round((passed_count / total_responses) * 100, 1) if total_responses else 0.0,
        handoff_rate=round((handoff_count / total_responses) * 100, 1) if total_responses else 0.0,
        refusal_rate=round((refusal_count / total_responses) * 100, 1) if total_responses else 0.0,
        avg_response_latency_ms=avg_latency_ms,
        daily_conversations=[DailyConversationCountOut(**item) for item in daily_conversations],
        frequently_asked_questions=[FrequentlyAskedOut(**item) for item in frequently_asked],
        unanswered_question_categories=[CategoryCountOut(**item) for item in unanswered_categories],
        guardrail_breakdown=GuardrailBreakdownOut(
            passed=passed_count,
            escalated=handoff_count,
            blocked_or_off_topic=refusal_count,
        ),
    )
