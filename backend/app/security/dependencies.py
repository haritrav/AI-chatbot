"""FastAPI authentication, RBAC, and CSRF protection dependencies."""

import secrets
import uuid

import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import User
from app.security.tokens import decode_access_token
from app.services.security_service import security_service

ACCESS_COOKIE_NAME = "supportiq_access_token"
REFRESH_COOKIE_NAME = "supportiq_refresh_token"
CSRF_COOKIE_NAME = "supportiq_csrf_token"


def _extract_access_token(request: Request) -> tuple[str | None, bool]:
    """Return (token, came_from_cookie)."""
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        return auth_header.split(" ", 1)[1].strip(), False
    cookie_token = request.cookies.get(ACCESS_COOKIE_NAME)
    if cookie_token:
        return cookie_token, True
    return None, False


def verify_csrf_if_cookie_auth(request: Request) -> None:
    """Enforce double-submit CSRF token validation on state-changing cookie-authenticated requests."""
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    auth_header = request.headers.get("Authorization")
    if auth_header and auth_header.lower().startswith("bearer "):
        return
    has_auth_cookie = bool(
        request.cookies.get(ACCESS_COOKIE_NAME) or request.cookies.get(REFRESH_COOKIE_NAME)
    )
    if not has_auth_cookie:
        return
    csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME)
    csrf_header = request.headers.get("X-CSRF-Token")
    if not csrf_cookie or not csrf_header or not secrets.compare_digest(csrf_cookie, csrf_header):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed.",
        )


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    verify_csrf_if_cookie_auth(request)
    token, _ = _extract_access_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    try:
        payload = decode_access_token(token)
        user_id = uuid.UUID(str(payload.get("sub")))
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
        )

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is unavailable or disabled.",
        )
    if not user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your email before accessing this resource.",
        )
    security_service.check_user_not_restricted(db, user)
    return user


def require_admin(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    if current_user.role != "admin":
        from app.security.rate_limit import get_client_ip

        security_service.record_event(
            db,
            user_id=current_user.id,
            session_id=str(current_user.id),
            ip_address=get_client_ip(request),
            event_type="unauthorized_administrative_access",
            activity_classification="malicious",
            detection_reason=f"Customer attempted to access restricted administrator endpoint {request.url.path}.",
            action_taken="blocked_unauthorized_admin",
            details={"path": request.url.path, "method": request.method},
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator access required.",
        )
    return current_user
