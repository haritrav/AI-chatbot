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
    SecurityEvent,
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
    SecurityDashboardSummaryOut,
    SecurityEventOut,
    SecurityEventReviewRequest,
    SecurityUserRestrictRequest,
    SecurityUserRestoreRequest,
)
from app.security.dependencies import require_admin
from app.security.rate_limit import get_client_ip
from app.services.audit_service import record_audit_log
from app.services.security_service import sanitize_security_text, security_service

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

    security_summary = _build_security_summary(db)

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
        security_summary=security_summary,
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
                "rating": conv.rating,
                "feedback_comment": conv.feedback_comment,
                "feedback_submitted_at": conv.feedback_submitted_at.isoformat() if conv.feedback_submitted_at else None,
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
        rating=conv.rating,
        feedback_comment=conv.feedback_comment,
        feedback_submitted_at=conv.feedback_submitted_at,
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


def _build_security_summary(db: Session) -> SecurityDashboardSummaryOut:
    now = datetime.now(timezone.utc)
    security_service.purge_expired_events(db, commit=True, now=now)
    events = list(db.scalars(select(SecurityEvent)))
    active_events = [e for e in events if e.review_status != "false_positive"]
    restricted_count = (
        db.scalar(
            select(func.count(User.id)).where(
                User.restricted_until.is_not(None),
                User.restricted_until > now,
            )
        )
        or 0
    )
    return SecurityDashboardSummaryOut(
        total_suspicious_events=len(active_events),
        low_risk_events=sum(1 for e in active_events if e.risk_classification == "low"),
        medium_risk_events=sum(1 for e in active_events if e.risk_classification == "medium"),
        high_risk_events=sum(1 for e in active_events if e.risk_classification == "high"),
        critical_incidents=sum(1 for e in active_events if e.risk_classification == "critical"),
        blocked_requests=sum(1 for e in active_events if "blocked" in (e.action_taken or "")),
        rate_limited_requests=sum(1 for e in active_events if e.action_taken == "rate_limited"),
        events_awaiting_review=sum(1 for e in active_events if e.review_status == "pending"),
        restricted_users_count=int(restricted_count),
    )


def _serialize_security_event(db: Session, ev: SecurityEvent) -> SecurityEventOut:
    target_user = db.get(User, ev.user_id) if ev.user_id else None
    return SecurityEventOut(
        id=ev.id,
        user_id=ev.user_id,
        user_email=target_user.email if target_user else None,
        user_name=target_user.full_name if target_user else None,
        session_id=ev.session_id,
        ip_address=ev.ip_address,
        event_type=ev.event_type,
        activity_classification=ev.activity_classification,
        risk_points=ev.risk_points,
        risk_score=ev.risk_score,
        risk_classification=ev.risk_classification,
        detection_reason=ev.detection_reason,
        action_taken=ev.action_taken,
        review_status=ev.review_status,
        investigation_notes=ev.investigation_notes,
        reviewed_by=ev.reviewed_by,
        reviewed_at=ev.reviewed_at,
        details=ev.details or {},
        created_at=ev.created_at,
    )


@router.get("/security/summary", response_model=SecurityDashboardSummaryOut)
def get_security_summary(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return _build_security_summary(db)


@router.get("/security/events", response_model=list[SecurityEventOut])
def list_security_events(
    risk_classification: str | None = None,
    review_status: str | None = None,
    event_type: str | None = None,
    q: str | None = None,
    limit: int = 100,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    stmt = select(SecurityEvent).order_by(SecurityEvent.created_at.desc()).limit(min(max(limit, 1), 250))
    if risk_classification:
        stmt = stmt.where(SecurityEvent.risk_classification == risk_classification)
    if review_status:
        stmt = stmt.where(SecurityEvent.review_status == review_status)
    if event_type:
        stmt = stmt.where(SecurityEvent.event_type == event_type)
    rows = list(db.scalars(stmt))
    serialized = [_serialize_security_event(db, r) for r in rows]
    if q and q.strip():
        needle = q.strip().lower()
        serialized = [
            item
            for item in serialized
            if needle in item.event_type.lower()
            or needle in item.detection_reason.lower()
            or (item.user_email and needle in item.user_email.lower())
            or (item.user_name and needle in item.user_name.lower())
        ]
    return serialized


@router.patch("/security/events/{event_id}", response_model=SecurityEventOut)
def review_security_event(
    event_id: UUID,
    payload: SecurityEventReviewRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    ev = db.get(SecurityEvent, event_id)
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Security event not found.")
    ev.review_status = payload.review_status
    if payload.investigation_notes is not None:
        ev.investigation_notes = sanitize_security_text(payload.investigation_notes, max_len=1000)
    ev.reviewed_by = admin_user.id
    ev.reviewed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(ev)

    record_audit_log(
        db,
        actor_id=admin_user.id,
        action=f"security_event_{payload.review_status}",
        target_type="security_event",
        target_id=str(ev.id),
        details={
            "event_type": ev.event_type,
            "review_status": ev.review_status,
            "has_notes": bool(ev.investigation_notes),
        },
        ip_address=get_client_ip(request),
    )
    return _serialize_security_event(db, ev)


@router.post("/security/users/{user_id}/restrict", response_model=UserOut)
def restrict_user_temporarily(
    user_id: UUID,
    payload: SecurityUserRestrictRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    if target.id == admin_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot restrict your own administrator account.",
        )
    updated = security_service.apply_temporary_restriction(
        db,
        user=target,
        minutes=payload.minutes,
        reason=payload.reason,
        actor_id=admin_user.id,
        ip_address=get_client_ip(request),
    )
    return UserOut.model_validate(updated)


@router.post("/security/users/{user_id}/restore", response_model=UserOut)
def restore_restricted_user(
    user_id: UUID,
    payload: SecurityUserRestoreRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    updated = security_service.restore_user_access(
        db,
        user=target,
        actor_id=admin_user.id,
        ip_address=get_client_ip(request),
        reason=payload.reason,
    )
    if payload.resolve_events:
        from sqlalchemy import update

        db.execute(
            update(SecurityEvent)
            .where(
                SecurityEvent.user_id == target.id,
                SecurityEvent.review_status.in_(["pending", "confirmed"]),
            )
            .values(
                review_status="resolved",
                reviewed_by=admin_user.id,
                reviewed_at=datetime.now(timezone.utc),
                investigation_notes=sanitize_security_text(payload.reason, max_len=1000),
            )
        )
        db.commit()
    return UserOut.model_validate(updated)
