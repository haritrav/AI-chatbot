"""Support ticket and human handoff API endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import SupportTicket, TicketNote, User
from app.schemas.support import TicketCreateRequest, TicketNoteOut, TicketOut, TicketUpdateRequest
from app.security.dependencies import get_current_user, require_admin
from app.security.rate_limit import get_client_ip
from app.services.security_service import security_service
from app.services.ticket_service import ticket_service

router = APIRouter(prefix="/api/tickets", tags=["Support Tickets"])


def _serialize_ticket(db: Session, ticket: SupportTicket, include_internal: bool) -> TicketOut:
    customer = db.get(User, ticket.user_id)
    agent = db.get(User, ticket.assigned_agent) if ticket.assigned_agent else None
    notes_stmt = select(TicketNote).where(TicketNote.ticket_id == ticket.id).order_by(TicketNote.created_at.asc())
    if not include_internal:
        notes_stmt = notes_stmt.where(TicketNote.is_internal.is_(False))
    notes = list(db.scalars(notes_stmt))

    note_outs: list[TicketNoteOut] = []
    for n in notes:
        author = db.get(User, n.author_id) if n.author_id else None
        note_outs.append(
            TicketNoteOut(
                id=n.id,
                ticket_id=n.ticket_id,
                author_id=n.author_id,
                author_name=author.full_name if author else "System",
                content=n.content,
                is_internal=n.is_internal,
                created_at=n.created_at,
            )
        )

    return TicketOut(
        id=ticket.id,
        ticket_number=ticket.ticket_number,
        user_id=ticket.user_id,
        customer_name=customer.full_name if customer else None,
        customer_email=customer.email if customer else None,
        conversation_id=ticket.conversation_id,
        category=ticket.category,
        issue=ticket.issue,
        summary=ticket.summary,
        priority=ticket.priority,
        status=ticket.status,
        assigned_agent=ticket.assigned_agent,
        assigned_agent_name=agent.full_name if agent else None,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
        notes=note_outs,
    )


@router.post("", response_model=TicketOut, status_code=status.HTTP_201_CREATED)
def create_ticket(
    payload: TicketCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ticket = ticket_service.create_ticket(
        db,
        user=current_user,
        conversation_id=payload.conversation_id,
        category=payload.category,
        issue=payload.issue,
        summary=payload.summary,
        priority=payload.priority,
        ip_address=get_client_ip(request),
    )
    return _serialize_ticket(db, ticket, include_internal=current_user.role == "admin")


@router.get("", response_model=list[TicketOut])
def list_tickets(
    status_filter: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(SupportTicket).order_by(SupportTicket.created_at.desc())
    if current_user.role != "admin":
        stmt = stmt.where(SupportTicket.user_id == current_user.id)
    if status_filter:
        stmt = stmt.where(SupportTicket.status == status_filter)
    tickets = list(db.scalars(stmt))
    include_internal = current_user.role == "admin"
    return [_serialize_ticket(db, t, include_internal=include_internal) for t in tickets]


@router.get("/{ticket_id}", response_model=TicketOut)
def get_ticket(
    ticket_id: UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ticket = db.get(SupportTicket, ticket_id)
    if not ticket:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Support ticket not found.")
    if current_user.role != "admin" and ticket.user_id != current_user.id:
        security_service.record_event(
            db,
            user_id=current_user.id,
            session_id=str(current_user.id),
            ip_address=get_client_ip(request),
            event_type="unauthorized_information_access",
            activity_classification="malicious",
            detection_reason="Customer attempted to view another customer's support ticket.",
            action_taken="blocked_cross_customer_access",
            details={"target_ticket_id": str(ticket_id)},
        )
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    return _serialize_ticket(db, ticket, include_internal=current_user.role == "admin")


@router.patch("/{ticket_id}", response_model=TicketOut)
def update_ticket(
    ticket_id: UUID,
    payload: TicketUpdateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    ticket = ticket_service.update_ticket(
        db,
        ticket_id=ticket_id,
        actor=admin_user,
        status_value=payload.status,
        priority=payload.priority,
        assigned_agent=payload.assigned_agent,
        note=payload.note,
        is_internal=payload.is_internal,
        ip_address=get_client_ip(request),
    )
    return _serialize_ticket(db, ticket, include_internal=True)
