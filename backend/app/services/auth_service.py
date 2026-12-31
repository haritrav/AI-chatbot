"""Authentication service handling registration, email verification, login, refresh, logout, and password reset."""

from datetime import datetime, timedelta, timezone
import uuid

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import ConfigurationError, get_settings
from app.models.entities import (
    EmailVerificationToken,
    PasswordResetToken,
    RefreshSession,
    User,
)
from app.security.passwords import hash_password, validate_password_strength, verify_password
from app.security.tokens import create_access_token, generate_opaque_token, hash_opaque_token
from app.services.audit_service import record_audit_log
from app.services.email_service import email_service, mask_email
from app.services.security_service import build_dedup_key, security_service


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


class AuthService:
    """Encapsulates all authentication workflows."""

    def register_customer(
        self,
        db: Session,
        *,
        full_name: str,
        email: str,
        phone: str | None,
        password: str,
        confirm_password: str,
        accept_terms: bool,
        ip_address: str | None = None,
    ) -> tuple[User, str, str]:
        settings = get_settings()
        normalized_email = email.strip().lower()

        if not accept_terms:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You must accept the Terms and Conditions to register.",
            )
        if password != confirm_password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password and confirmation do not match.",
            )
        strength_errors = validate_password_strength(password)
        if strength_errors:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=" ".join(strength_errors),
            )

        existing = db.scalar(select(User).where(User.email == normalized_email))
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email address already exists.",
            )

        # Ensure SMTP credentials are configured before creating an account that cannot be verified
        settings.require_smtp_credentials()

        user = User(
            full_name=full_name.strip(),
            email=normalized_email,
            phone=phone,
            password_hash=hash_password(password),
            role="customer",  # Public signup is strictly restricted to customer role
            is_verified=False,
            is_active=True,
        )
        db.add(user)
        db.flush()

        raw_token = generate_opaque_token(32)
        expires_at = datetime.now(timezone.utc) + timedelta(
            minutes=settings.EMAIL_VERIFICATION_EXPIRE_MINUTES
        )
        verif_row = EmailVerificationToken(
            user_id=user.id,
            token_hash=hash_opaque_token(raw_token),
            expires_at=expires_at,
        )
        db.add(verif_row)
        db.commit()
        db.refresh(user)

        try:
            email_service.send_verification_email(user.email, user.full_name, raw_token)
        except ConfigurationError:
            raise
        except Exception as exc:
            # Roll back unverified user if initial email delivery fails so user can retry cleanly
            db.delete(verif_row)
            db.delete(user)
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Unable to deliver verification email: {exc}",
            ) from exc

        record_audit_log(
            db,
            actor_id=user.id,
            action="user_registered",
            target_type="user",
            target_id=str(user.id),
            ip_address=ip_address,
        )
        return user, mask_email(user.email), raw_token

    def verify_email(self, db: Session, token: str, ip_address: str | None = None) -> User:
        token_hash = hash_opaque_token(token.strip())
        record = db.scalar(
            select(EmailVerificationToken).where(EmailVerificationToken.token_hash == token_hash)
        )
        if not record:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid email verification link.",
            )
        if record.used_at is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This verification link has already been used.",
            )
        now = datetime.now(timezone.utc)
        if _ensure_utc(record.expires_at) < now:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This verification link has expired. Please request a new one.",
            )

        user = db.get(User, record.user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Account associated with this verification link was not found.",
            )

        user.is_verified = True
        record.used_at = now
        # Invalidate any other outstanding unused verification tokens for this user
        db.execute(
            update(EmailVerificationToken)
            .where(
                EmailVerificationToken.user_id == user.id,
                EmailVerificationToken.used_at.is_(None),
            )
            .values(used_at=now)
        )
        db.commit()
        db.refresh(user)

        record_audit_log(
            db,
            actor_id=user.id,
            action="email_verified",
            target_type="user",
            target_id=str(user.id),
            ip_address=ip_address,
        )
        return user

    def resend_verification(self, db: Session, email: str) -> None:
        settings = get_settings()
        settings.require_smtp_credentials()
        normalized_email = email.strip().lower()
        user = db.scalar(select(User).where(User.email == normalized_email))
        # Always return generic success for unknown or already-verified emails to limit enumeration
        if not user or user.is_verified or not user.is_active:
            return

        now = datetime.now(timezone.utc)
        db.execute(
            update(EmailVerificationToken)
            .where(
                EmailVerificationToken.user_id == user.id,
                EmailVerificationToken.used_at.is_(None),
            )
            .values(used_at=now)
        )
        raw_token = generate_opaque_token(32)
        verif_row = EmailVerificationToken(
            user_id=user.id,
            token_hash=hash_opaque_token(raw_token),
            expires_at=now + timedelta(minutes=settings.EMAIL_VERIFICATION_EXPIRE_MINUTES),
        )
        db.add(verif_row)
        db.commit()

        email_service.send_verification_email(user.email, user.full_name, raw_token)

    def authenticate_user(
        self,
        db: Session,
        *,
        email: str,
        password: str,
        remember_me: bool,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> tuple[User, str, str, str, int]:
        settings = get_settings()
        normalized_email = email.strip().lower()
        user = db.scalar(select(User).where(User.email == normalized_email))

        # Generic credential failure message to reduce account enumeration
        if not user or not verify_password(password, user.password_hash):
            recent_failures = security_service.count_recent_failed_logins(
                db, email=normalized_email, ip_address=ip_address, window_minutes=15
            )
            attempt_num = recent_failures + 1
            email_prefix = build_dedup_key("email", normalized_email)[:16]
            if attempt_num >= 2:
                security_service.record_event(
                    db,
                    user_id=user.id if user else None,
                    session_id=str(user.id) if user else normalized_email,
                    ip_address=ip_address,
                    event_type="repeated_failed_login",
                    activity_classification="malicious"
                    if attempt_num >= settings.SECURITY_FAILED_LOGIN_LOCKOUT_THRESHOLD
                    else "suspicious",
                    detection_reason=(
                        f"Repeated failed login attempts detected ({attempt_num} failures in 15 minutes)."
                    ),
                    action_taken=(
                        "temporary_restriction"
                        if attempt_num >= settings.SECURITY_FAILED_LOGIN_LOCKOUT_THRESHOLD and user
                        else "monitored"
                    ),
                    dedup_key=f"{email_prefix}:login:{attempt_num}",
                    details={"attempt_count": attempt_num},
                )
            else:
                security_service.record_event(
                    db,
                    user_id=user.id if user else None,
                    session_id=str(user.id) if user else normalized_email,
                    ip_address=ip_address,
                    event_type="failed_login",
                    activity_classification="suspicious",
                    detection_reason="Failed login attempt detected.",
                    action_taken="monitored",
                    dedup_key=f"{email_prefix}:login:{attempt_num}",
                    details={"attempt_count": attempt_num},
                )

            if user and attempt_num >= settings.SECURITY_FAILED_LOGIN_LOCKOUT_THRESHOLD:
                security_service.apply_temporary_restriction(
                    db,
                    user=user,
                    minutes=settings.SECURITY_TEMP_RESTRICTION_MINUTES,
                    reason="Temporary security restriction after repeated failed login attempts.",
                    actor_id=user.id,
                    ip_address=ip_address,
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=(
                        "For your account's security, additional verification or recovery is required before continuing. "
                        "Please reset your password or wait before trying again."
                    ),
                )

            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This account has been disabled. Please contact support.",
            )
        if not user.is_verified:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Please verify your email before logging in.",
            )
        security_service.check_user_not_restricted(db, user)

        access_token = create_access_token(str(user.id), user.role, user.email)
        raw_refresh = generate_opaque_token(48)
        csrf_token = generate_opaque_token(24)

        ttl_days = (
            settings.REFRESH_TOKEN_REMEMBER_DAYS
            if remember_me
            else settings.REFRESH_TOKEN_EXPIRE_DAYS
        )
        refresh_session = RefreshSession(
            user_id=user.id,
            token_hash=hash_opaque_token(raw_refresh),
            remember_me=remember_me,
            expires_at=datetime.now(timezone.utc) + timedelta(days=ttl_days),
            ip_address=ip_address,
            user_agent=user_agent,
        )
        db.add(refresh_session)
        db.commit()

        record_audit_log(
            db,
            actor_id=user.id,
            action="user_login",
            target_type="user",
            target_id=str(user.id),
            ip_address=ip_address,
        )
        return user, access_token, raw_refresh, csrf_token, ttl_days * 86400

    def refresh_access_token(
        self,
        db: Session,
        raw_refresh_token: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> tuple[User, str, str, str, int]:
        settings = get_settings()
        token_hash = hash_opaque_token(raw_refresh_token)
        session = db.scalar(
            select(RefreshSession).where(RefreshSession.token_hash == token_hash)
        )
        now = datetime.now(timezone.utc)
        if not session or session.revoked_at is not None or _ensure_utc(session.expires_at) < now:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session expired or revoked. Please log in again.",
            )

        user = db.get(User, session.user_id)
        if not user or not user.is_active or not user.is_verified:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Account is inactive or unverified.",
            )

        # Rotate refresh token on each refresh
        session.revoked_at = now
        new_raw_refresh = generate_opaque_token(48)
        ttl_days = (
            settings.REFRESH_TOKEN_REMEMBER_DAYS
            if session.remember_me
            else settings.REFRESH_TOKEN_EXPIRE_DAYS
        )
        new_session = RefreshSession(
            user_id=user.id,
            token_hash=hash_opaque_token(new_raw_refresh),
            remember_me=session.remember_me,
            expires_at=now + timedelta(days=ttl_days),
            ip_address=ip_address,
            user_agent=user_agent,
        )
        db.add(new_session)
        db.commit()

        access_token = create_access_token(str(user.id), user.role, user.email)
        csrf_token = generate_opaque_token(24)
        return user, access_token, new_raw_refresh, csrf_token, ttl_days * 86400

    def logout(self, db: Session, raw_refresh_token: str | None) -> None:
        if not raw_refresh_token:
            return
        token_hash = hash_opaque_token(raw_refresh_token)
        session = db.scalar(
            select(RefreshSession).where(RefreshSession.token_hash == token_hash)
        )
        if session and session.revoked_at is None:
            session.revoked_at = datetime.now(timezone.utc)
            db.commit()

    def request_password_reset(self, db: Session, email: str) -> None:
        settings = get_settings()
        settings.require_smtp_credentials()
        normalized_email = email.strip().lower()
        user = db.scalar(select(User).where(User.email == normalized_email))
        # Always succeed silently to prevent email enumeration
        if not user or not user.is_active:
            return

        now = datetime.now(timezone.utc)
        db.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used_at.is_(None),
            )
            .values(used_at=now)
        )
        raw_token = generate_opaque_token(32)
        reset_row = PasswordResetToken(
            user_id=user.id,
            token_hash=hash_opaque_token(raw_token),
            expires_at=now + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES),
        )
        db.add(reset_row)
        db.commit()

        email_service.send_password_reset_email(user.email, user.full_name, raw_token)

    def reset_password(
        self,
        db: Session,
        *,
        token: str,
        new_password: str,
        confirm_password: str,
        ip_address: str | None = None,
    ) -> None:
        if new_password != confirm_password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Passwords do not match.",
            )
        strength_errors = validate_password_strength(new_password)
        if strength_errors:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=" ".join(strength_errors),
            )

        token_hash = hash_opaque_token(token.strip())
        record = db.scalar(
            select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
        )
        now = datetime.now(timezone.utc)
        if not record or record.used_at is not None or _ensure_utc(record.expires_at) < now:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid, used, or expired password reset link.",
            )

        user = db.get(User, record.user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found.",
            )

        user.password_hash = hash_password(new_password)
        user.restricted_until = None
        user.restriction_reason = None
        record.used_at = now

        # Revoke all existing refresh sessions so compromised sessions cannot persist
        db.execute(
            update(RefreshSession)
            .where(RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.commit()

        from app.models.entities import SecurityEvent

        db.execute(
            update(SecurityEvent)
            .where(
                SecurityEvent.user_id == user.id,
                SecurityEvent.event_type.in_(["failed_login", "repeated_failed_login"]),
                SecurityEvent.review_status == "pending",
            )
            .values(review_status="resolved", investigation_notes="Cleared after legitimate password reset.")
        )
        db.commit()

        record_audit_log(
            db,
            actor_id=user.id,
            action="password_reset",
            target_type="user",
            target_id=str(user.id),
            ip_address=ip_address,
        )


auth_service = AuthService()
