"""Human handoff and support ticket management service."""

from datetime import datetime, timezone
import secrets
import sys
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import ConfigurationError
from app.models.entities import Conversation, Message, SupportTicket, TicketNote, User
from app.services.audit_service import record_audit_log
from app.services.email_service import email_service


def _generate_ticket_number(db: Session) -> str:
    for _ in range(10):
        candidate = f"SUP-{secrets.randbelow(900000) + 100000}"
        exists = db.scalar(select(SupportTicket.id).where(SupportTicket.ticket_number == candidate))
        if not exists:
            return candidate
    return f"SUP-{uuid.uuid4().hex[:8].upper()}"


def _summarize_conversation(messages: list[Message], fallback_issue: str) -> str:
    if not messages:
        return f"Customer requested human assistance regarding: {fallback_issue}"
    lines = []
    for msg in messages[-6:]:
        prefix = "Customer" if msg.sender == "user" else "AI"
        snippet = msg.content.replace("\n", " ").strip()[:180]
        lines.append(f"{prefix}: {snippet}")
    return " | ".join(lines)


class TicketService:
    """Handles escalation to human support and ticket lifecycle."""

    def create_ticket(
        self,
        db: Session,
        *,
        user: User,
        conversation_id: uuid.UUID | None,
        category: str,
        issue: str,
        summary: str | None,
        priority: str,
        ip_address: str | None = None,
    ) -> SupportTicket:
        conversation: Conversation | None = None
        conv_messages: list[Message] = []

        if conversation_id is not None:
            conversation = db.get(Conversation, conversation_id)
            if not conversation or conversation.user_id != user.id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Conversation not found.",
                )
            conv_messages = list(
                db.scalars(
                    select(Message)
                    .where(Message.conversation_id == conversation.id)
                    .order_by(Message.created_at.asc())
                )
            )
            conversation.status = "escalated"
            conversation.updated_at = datetime.now(timezone.utc)

        final_summary = (summary or "").strip() or _summarize_conversation(conv_messages, issue)
        ticket = SupportTicket(
            ticket_number=_generate_ticket_number(db),
            user_id=user.id,
            conversation_id=conversation.id if conversation else None,
            category=category.strip() or "general",
            issue=issue.strip(),
            summary=final_summary,
            priority=priority,
            status="open",
        )
        db.add(ticket)
        db.commit()
        db.refresh(ticket)

        admin_emails = list(
            db.scalars(
                select(User.email).where(
                    User.role == "admin",
                    User.is_active.is_(True),
                    User.is_verified.is_(True),
                )
            )
        )

        # Best-effort support agent/admin notification when SMTP is configured
        try:
            email_service.send_ticket_escalation_notification(
                ticket_number=ticket.ticket_number,
                customer_email=user.email,
                issue=ticket.issue,
                summary=ticket.summary,
                recipient_emails=admin_emails,
            )
        except (ConfigurationError, RuntimeError) as exc:
            print(f"[SupportIQ TicketEmailError] {exc}", file=sys.stderr, flush=True)

        record_audit_log(
            db,
            actor_id=user.id,
            action="ticket_created",
            target_type="support_ticket",
            target_id=str(ticket.id),
            details={"ticket_number": ticket.ticket_number, "category": ticket.category},
            ip_address=ip_address,
        )
        return ticket

    def update_ticket(
        self,
        db: Session,
        *,
        ticket_id: uuid.UUID,
        actor: User,
        status_value: str | None,
        priority: str | None,
        assigned_agent: uuid.UUID | None,
        note: str | None,
        is_internal: bool,
        ip_address: str | None = None,
    ) -> SupportTicket:
        ticket = db.get(SupportTicket, ticket_id)
        if not ticket:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Support ticket not found.")

        if actor.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only support administrators can update ticket status or assignment.",
            )

        if assigned_agent is not None:
            agent = db.get(User, assigned_agent)
            if not agent or agent.role != "admin" or not agent.is_active:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Assigned agent must be an active administrator account.",
                )
            ticket.assigned_agent = assigned_agent

        if status_value is not None:
            ticket.status = status_value
            if status_value in {"resolved", "closed"} and ticket.conversation_id:
                conv = db.get(Conversation, ticket.conversation_id)
                if conv:
                    conv.status = "closed"

        if priority is not None:
            ticket.priority = priority

        if note and note.strip():
            ticket_note = TicketNote(
                ticket_id=ticket.id,
                author_id=actor.id,
                content=note.strip(),
                is_internal=is_internal,
            )
            db.add(ticket_note)

        ticket.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(ticket)

        record_audit_log(
            db,
            actor_id=actor.id,
            action="ticket_updated",
            target_type="support_ticket",
            target_id=str(ticket.id),
            details={"status": ticket.status, "priority": ticket.priority},
            ip_address=ip_address,
        )
        return ticket


ticket_service = TicketService()
