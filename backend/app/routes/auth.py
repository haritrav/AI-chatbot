"""Authentication API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
import secrets
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.session import get_db
from app.models.entities import User
from app.schemas.auth import (
    AuthResponse,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    RegisterResponse,
    ResendVerificationRequest,
    ResetPasswordRequest,
    UserOut,
    VerifyEmailRequest,
)
from app.security.dependencies import (
    ACCESS_COOKIE_NAME,
    CSRF_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    get_current_user,
    verify_csrf_if_cookie_auth,
)
from app.security.rate_limit import get_client_ip, rate_limiter
from app.services.auth_service import auth_service
from app.services.security_service import security_service

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _set_auth_cookies(
    response: Response,
    *,
    access_token: str,
    refresh_token: str,
    csrf_token: str,
    refresh_max_age: int,
) -> None:
    settings = get_settings()
    secure = settings.COOKIE_SECURE
    samesite = "none" if secure else "lax"

    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=access_token,
        httponly=True,
        secure=secure,
        samesite=samesite,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
    )
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=secure,
        samesite=samesite,
        max_age=refresh_max_age,
        path="/api/auth",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=secure,
        samesite=samesite,
        max_age=refresh_max_age,
        path="/",
    )


def _clear_auth_cookies(response: Response) -> None:
    settings = get_settings()
    secure = settings.COOKIE_SECURE
    samesite = "none" if secure else "lax"
    response.delete_cookie(ACCESS_COOKIE_NAME, path="/", secure=secure, samesite=samesite)
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/api/auth", secure=secure, samesite=samesite)
    response.delete_cookie(CSRF_COOKIE_NAME, path="/", secure=secure, samesite=samesite)


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    ip = get_client_ip(request)
    rate_limiter.check(f"auth:register:{ip}", settings.AUTH_RATE_LIMIT_PER_MINUTE)

    _, masked_email, _ = auth_service.register_customer(
        db,
        full_name=payload.full_name,
        email=str(payload.email),
        phone=payload.phone,
        password=payload.password,
        confirm_password=payload.confirm_password,
        accept_terms=payload.accept_terms,
        ip_address=ip,
    )
    return RegisterResponse(
        message="Registration successful. Please verify your email address before logging in.",
        masked_email=masked_email,
        verification_expires_minutes=settings.EMAIL_VERIFICATION_EXPIRE_MINUTES,
    )


@router.post("/verify-email", response_model=MessageResponse)
def verify_email(
    payload: VerifyEmailRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    ip = get_client_ip(request)
    auth_service.verify_email(db, payload.token, ip_address=ip)
    return MessageResponse(message="Your email has been verified. You can now log in.")


@router.post("/resend-verification", response_model=MessageResponse)
def resend_verification(
    payload: ResendVerificationRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    ip = get_client_ip(request)
    rate_limiter.check(f"auth:resend:{ip}", settings.AUTH_RATE_LIMIT_PER_MINUTE)
    auth_service.resend_verification(db, str(payload.email))
    return MessageResponse(
        message="If an unverified account matches this email, a verification link has been sent."
    )


@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    ip = get_client_ip(request)
    try:
        rate_limiter.check(f"auth:login:{ip}", settings.AUTH_RATE_LIMIT_PER_MINUTE)
    except HTTPException:
        security_service.record_event(
            db,
            session_id=str(payload.email).lower(),
            ip_address=ip,
            event_type="unusual_request_frequency",
            activity_classification="suspicious",
            detection_reason="Excessive login requests exceeded authentication rate limit.",
            action_taken="rate_limited",
            details={"endpoint": "/api/auth/login"},
        )
        raise

    user, access_token, refresh_token, csrf_token, refresh_max_age = auth_service.authenticate_user(
        db,
        email=str(payload.email),
        password=payload.password,
        remember_me=payload.remember_me,
        ip_address=ip,
        user_agent=request.headers.get("user-agent"),
    )
    _set_auth_cookies(
        response,
        access_token=access_token,
        refresh_token=refresh_token,
        csrf_token=csrf_token,
        refresh_max_age=refresh_max_age,
    )
    return AuthResponse(
        access_token=access_token,
        csrf_token=csrf_token,
        user=UserOut.model_validate(user),
    )


@router.post("/refresh", response_model=AuthResponse)
def refresh_token(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    verify_csrf_if_cookie_auth(request)
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    if not raw_refresh:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token missing.",
        )

    user, access_token, new_refresh, csrf_token, refresh_max_age = auth_service.refresh_access_token(
        db,
        raw_refresh,
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    _set_auth_cookies(
        response,
        access_token=access_token,
        refresh_token=new_refresh,
        csrf_token=csrf_token,
        refresh_max_age=refresh_max_age,
    )
    return AuthResponse(
        access_token=access_token,
        csrf_token=csrf_token,
        user=UserOut.model_validate(user),
    )


@router.post("/logout", response_model=MessageResponse)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    verify_csrf_if_cookie_auth(request)
    raw_refresh = request.cookies.get(REFRESH_COOKIE_NAME)
    auth_service.logout(db, raw_refresh)
    _clear_auth_cookies(response)
    return MessageResponse(message="Logged out successfully.")


@router.post("/forgot-password", response_model=MessageResponse)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    settings = get_settings()
    ip = get_client_ip(request)
    rate_limiter.check(f"auth:forgot:{ip}", settings.AUTH_RATE_LIMIT_PER_MINUTE)
    auth_service.request_password_reset(db, str(payload.email))
    return MessageResponse(
        message="If an account exists for that email address, a password reset link has been sent."
    )


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    ip = get_client_ip(request)
    auth_service.reset_password(
        db,
        token=payload.token,
        new_password=payload.new_password,
        confirm_password=payload.confirm_password,
        ip_address=ip,
    )
    return MessageResponse(
        message="Your password has been reset. Please log in with your new password."
    )


@router.get("/csrf")
def get_csrf_token(request: Request, response: Response):
    """Issue or return the double-submit CSRF token for authorized CORS frontend origins."""
    settings = get_settings()
    token = request.cookies.get(CSRF_COOKIE_NAME)
    if not token:
        token = secrets.token_urlsafe(32)
        secure = settings.COOKIE_SECURE
        samesite = "none" if secure else "lax"
        response.set_cookie(
            key=CSRF_COOKIE_NAME,
            value=token,
            httponly=False,
            secure=secure,
            samesite=samesite,
            max_age=settings.REFRESH_TOKEN_REMEMBER_DAYS * 86400,
            path="/",
        )
    response.headers["X-CSRF-Token"] = token
    return {"csrf_token": token}


@router.get("/me", response_model=UserOut)
def get_me(
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
):
    csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME)
    if csrf_cookie:
        response.headers["X-CSRF-Token"] = csrf_cookie
    return UserOut.model_validate(current_user)
