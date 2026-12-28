"""Public contact form endpoint."""

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import ContactMessage
from app.schemas.auth import MessageResponse
from app.schemas.support import ContactRequest
from app.security.rate_limit import get_client_ip, rate_limiter

router = APIRouter(prefix="/api", tags=["Public"])


@router.post("/contact", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
def submit_contact_form(
    payload: ContactRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    ip = get_client_ip(request)
    rate_limiter.check(f"contact:{ip}", max_requests=10, window_seconds=60)
    entry = ContactMessage(
        name=payload.name.strip(),
        email=str(payload.email).strip().lower(),
        subject=payload.subject.strip(),
        message=payload.message.strip(),
    )
    db.add(entry)
    db.commit()
    return MessageResponse(message="Thank you for reaching out. Our team has received your message.")
