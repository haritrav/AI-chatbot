"""Customer dashboard overview, profile, settings, and account deletion endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import Conversation, Message, RefreshSession, SupportTicket, User
from app.schemas.auth import (
    ChangePasswordRequest,
    MessageResponse,
    UpdateNotificationPreferencesRequest,
    UpdateProfileRequest,
    UserOut,
)
from app.security.dependencies import (
    ACCESS_COOKIE_NAME,
    CSRF_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    get_current_user,
)
from app.security.passwords import hash_password, validate_password_strength, verify_password
from app.security.rate_limit import get_client_ip
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/api", tags=["Customer Profile & Dashboard"])


@router.get("/dashboard/overview")
def get_customer_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    total_conversations = (
        db.scalar(select(func.count(Conversation.id)).where(Conversation.user_id == current_user.id))
        or 0
    )
    active_tickets = (
        db.scalar(
            select(func.count(SupportTicket.id)).where(
                SupportTicket.user_id == current_user.id,
                SupportTicket.status.in_(["open", "in_progress", "waiting_for_customer"]),
            )
        )
        or 0
    )

    recent_convs = list(
        db.scalars(
            select(Conversation)
            .where(Conversation.user_id == current_user.id)
            .order_by(Conversation.updated_at.desc())
            .limit(5)
        )
    )
    recent_qa = []
    for conv in recent_convs:
        msgs = list(
            db.scalars(
                select(Message)
                .where(Message.conversation_id == conv.id)
                .order_by(Message.created_at.desc())
                .limit(2)
            )
        )
        assistant_m = next((m for m in msgs if m.sender == "assistant"), None)
        user_m = next((m for m in msgs if m.sender == "user"), None)
        if assistant_m:
            recent_qa.append(
                {
                    "conversation_id": str(conv.id),
                    "question": user_m.content if user_m else conv.title,
                    "answer_preview": assistant_m.content[:180],
                    "citations": assistant_m.citations,
                    "created_at": assistant_m.created_at.isoformat(),
                }
            )

    return {
        "customer_name": current_user.full_name,
        "total_conversations": int(total_conversations),
        "active_tickets": int(active_tickets),
        "recently_answered_questions": recent_qa,
    }


@router.patch("/users/profile", response_model=UserOut)
def update_profile(
    payload: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    current_user.full_name = payload.full_name.strip()
    current_user.phone = payload.phone.strip() if payload.phone else None
    current_user.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(current_user)
    return UserOut.model_validate(current_user)


@router.post("/users/change-password", response_model=MessageResponse)
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )
    if payload.new_password != payload.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password and confirmation do not match.",
        )
    errors = validate_password_strength(payload.new_password)
    if errors:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=" ".join(errors))

    current_user.password_hash = hash_password(payload.new_password)
    current_user.updated_at = datetime.now(timezone.utc)
    now = datetime.now(timezone.utc)
    db.execute(
        update(RefreshSession)
        .where(RefreshSession.user_id == current_user.id, RefreshSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    db.commit()

    record_audit_log(
        db,
        actor_id=current_user.id,
        action="password_changed",
        target_type="user",
        target_id=str(current_user.id),
        ip_address=get_client_ip(request),
    )
    return MessageResponse(message="Password updated successfully.")


@router.patch("/users/notifications", response_model=UserOut)
def update_notifications(
    payload: UpdateNotificationPreferencesRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    current_user.notification_preferences = {
        "email_ticket_updates": payload.email_ticket_updates,
        "email_security_alerts": payload.email_security_alerts,
    }
    current_user.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(current_user)
    return UserOut.model_validate(current_user)


@router.delete("/users/me", response_model=MessageResponse)
def delete_my_account(
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role == "admin":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Administrator accounts must be deprovisioned by another administrator.",
        )
    user_id = current_user.id
    db.delete(current_user)
    db.commit()

    response.delete_cookie(ACCESS_COOKIE_NAME, path="/")
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/api/auth")
    response.delete_cookie(CSRF_COOKIE_NAME, path="/")

    record_audit_log(
        db,
        actor_id=None,
        action="customer_account_deleted",
        target_type="user",
        target_id=str(user_id),
        ip_address=get_client_ip(request),
    )
    return MessageResponse(message="Your account and associated personal data have been deleted.")
