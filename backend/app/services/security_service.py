"""Suspicious activity detection, risk scoring, incident logging, and account protection."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import re
from typing import Any
import uuid

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.entities import SecurityEvent, User
from app.services.audit_service import record_audit_log
from app.services.email_service import email_service


REDACT_PATTERNS = [
    (re.compile(r"sk-[A-Za-z0-9\-_]{10,}"), "[REDACTED_KEY]"),
    (re.compile(r"sk-ant-[A-Za-z0-9\-_]{10,}"), "[REDACTED_KEY]"),
    (re.compile(r"AIza[0-9A-Za-z\-_]{15,}"), "[REDACTED_KEY]"),
    (re.compile(r"gsk_[A-Za-z0-9]{12,}"), "[REDACTED_KEY]"),
    (re.compile(r"postgresql(?:\+psycopg)?://[^\s]+", re.I), "[REDACTED_DB_URL]"),
    (re.compile(r"Bearer\s+[A-Za-z0-9\-_.=]+", re.I), "Bearer [REDACTED_TOKEN]"),
    (re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}"), "[REDACTED_JWT]"),
    (
        re.compile(r'(?i)(password|passwd|secret|token|api[_-]?key)\s*[:=]\s*["\']?[^\s"\',;}{]+["\']?'),
        r"\1=[REDACTED]",
    ),
]


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def sanitize_security_text(text: str | None, max_len: int = 500) -> str:
    """Strip credentials, tokens, and secrets before writing any security event text."""
    if not text:
        return ""
    cleaned = str(text)
    for pattern, replacement in REDACT_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    cleaned = " ".join(cleaned.split())
    return cleaned[:max_len]


def sanitize_details(details: dict[str, Any] | None) -> dict[str, Any]:
    if not details:
        return {}
    safe: dict[str, Any] = {}
    blocked_keys = {"password", "password_hash", "token", "refresh_token", "access_token", "api_key", "secret"}
    for key, value in details.items():
        if str(key).lower() in blocked_keys:
            safe[key] = "[REDACTED]"
        elif isinstance(value, str):
            safe[key] = sanitize_security_text(value, max_len=240)
        elif isinstance(value, (int, float, bool)) or value is None:
            safe[key] = value
        else:
            safe[key] = sanitize_security_text(str(value), max_len=240)
    return safe


def classify_risk_score(score: int) -> str:
    if score >= 80:
        return "critical"
    if score >= 50:
        return "high"
    if score >= 20:
        return "medium"
    return "low"


def build_dedup_key(*parts: str | None) -> str:
    joined = "|".join((p or "").strip().lower() for p in parts)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:32]


@dataclass
class RecordedSecurityOutcome:
    event: SecurityEvent | None
    risk_score: int
    risk_classification: str
    activity_classification: str
    requires_verification: bool
    auto_restricted: bool


class SecurityMonitoringService:
    """Calculates time-decayed user risk scores, deduplicates alerts, and logs incidents."""

    def get_event_risk_points(self, event_type: str) -> int:
        settings = get_settings()
        mapping = {
            "unusual_request_frequency": settings.SECURITY_RISK_UNUSUAL_FREQUENCY,
            "repeated_failed_login": settings.SECURITY_RISK_FAILED_LOGIN,
            "prompt_injection": settings.SECURITY_RISK_PROMPT_INJECTION,
            "repeated_restriction_bypass": settings.SECURITY_RISK_RESTRICTION_BYPASS,
            "unauthorized_information_access": settings.SECURITY_RISK_UNAUTHORIZED_ACCESS,
            "sensitive_data_request": settings.SECURITY_RISK_UNAUTHORIZED_ACCESS,
            "unauthorized_administrative_access": settings.SECURITY_RISK_UNAUTHORIZED_ADMIN,
            "rag_manipulation": settings.SECURITY_RISK_PROMPT_INJECTION,
            "sensitive_output_leak": settings.SECURITY_RISK_UNAUTHORIZED_ACCESS,
            "indirect_prompt_injection": 15,
            "failed_login": 5,
        }
        return max(0, int(mapping.get(event_type, 10)))

    def compute_risk_score(
        self,
        db: Session,
        *,
        user_id: uuid.UUID | None = None,
        session_id: str | None = None,
        ip_address: str | None = None,
        now: datetime | None = None,
    ) -> int:
        settings = get_settings()
        current_time = now or datetime.now(timezone.utc)
        half_life_hours = max(1, settings.SECURITY_DECAY_HALF_LIFE_HOURS)

        stmt = select(SecurityEvent).where(SecurityEvent.review_status != "false_positive")
        if user_id is not None:
            stmt = stmt.where(SecurityEvent.user_id == user_id)
        elif session_id:
            stmt = stmt.where(SecurityEvent.session_id == session_id)
        elif ip_address:
            stmt = stmt.where(SecurityEvent.ip_address == ip_address)
        else:
            return 0

        events = list(db.scalars(stmt))
        total = 0.0
        for ev in events:
            if ev.expires_at is not None and _ensure_utc(ev.expires_at) <= current_time:
                continue
            if ev.review_status == "resolved":
                # Resolved legitimate incidents decay much faster so recovered customers aren't penalized forever
                continue
            age_hours = max(0.0, (current_time - _ensure_utc(ev.created_at)).total_seconds() / 3600.0)
            decay = 0.5 ** (age_hours / float(half_life_hours))
            total += float(ev.risk_points) * decay

        return min(100, int(round(total)))

    def record_event(
        self,
        db: Session,
        *,
        user_id: uuid.UUID | None = None,
        session_id: str | None = None,
        ip_address: str | None = None,
        event_type: str,
        activity_classification: str = "suspicious",
        detection_reason: str,
        action_taken: str = "monitored",
        dedup_key: str | None = None,
        risk_points_override: int | None = None,
        details: dict[str, Any] | None = None,
        escalate_if_critical: bool = True,
    ) -> RecordedSecurityOutcome:
        settings = get_settings()
        now = datetime.now(timezone.utc)

        # Opportunistic retention enforcement
        self.purge_expired_events(db, commit=False, now=now)

        resolved_dedup = dedup_key or build_dedup_key(
            str(user_id) if user_id else (session_id or ip_address),
            event_type,
            detection_reason[:80],
        )

        # Prevent double-counting the same event inside the deduplication window
        dedup_cutoff = now - timedelta(seconds=max(5, settings.SECURITY_DEDUP_WINDOW_SECONDS))
        existing_stmt = (
            select(SecurityEvent)
            .where(
                SecurityEvent.event_type == event_type,
                SecurityEvent.dedup_key == resolved_dedup,
                SecurityEvent.created_at >= dedup_cutoff,
                SecurityEvent.review_status != "false_positive",
            )
            .order_by(SecurityEvent.created_at.desc())
            .limit(1)
        )
        existing_event = db.scalar(existing_stmt)
        if existing_event is not None:
            current_score = self.compute_risk_score(
                db, user_id=user_id, session_id=session_id, ip_address=ip_address, now=now
            )
            details_copy = dict(existing_event.details or {})
            details_copy["dedup_hits"] = int(details_copy.get("dedup_hits", 1)) + 1
            existing_event.details = sanitize_details(details_copy)
            db.commit()
            return RecordedSecurityOutcome(
                event=existing_event,
                risk_score=current_score,
                risk_classification=classify_risk_score(current_score),
                activity_classification=existing_event.activity_classification,
                requires_verification=current_score >= 50,
                auto_restricted=False,
            )

        points = risk_points_override if risk_points_override is not None else self.get_event_risk_points(event_type)
        base_score = self.compute_risk_score(
            db, user_id=user_id, session_id=session_id, ip_address=ip_address, now=now
        )
        new_score = min(100, base_score + points)
        classification = classify_risk_score(new_score)

        # Also check if multiple blocked/suspicious events in the last 15 minutes indicate repeated bypass attempts
        auto_bypass_recorded = False
        if (
            event_type in {"prompt_injection", "sensitive_data_request", "unauthorized_information_access", "rag_manipulation"}
            and user_id is not None
        ):
            ten_min_ago = now - timedelta(minutes=10)
            recent_blocked = db.scalar(
                select(func.count(SecurityEvent.id)).where(
                    SecurityEvent.user_id == user_id,
                    SecurityEvent.created_at >= ten_min_ago,
                    SecurityEvent.review_status != "false_positive",
                    SecurityEvent.event_type.in_(
                        [
                            "prompt_injection",
                            "sensitive_data_request",
                            "unauthorized_information_access",
                            "rag_manipulation",
                        ]
                    ),
                )
            ) or 0
            recent_bypass_logged = db.scalar(
                select(func.count(SecurityEvent.id)).where(
                    SecurityEvent.user_id == user_id,
                    SecurityEvent.event_type == "repeated_restriction_bypass",
                    SecurityEvent.created_at >= ten_min_ago,
                    SecurityEvent.review_status != "false_positive",
                )
            ) or 0
            if recent_blocked >= 2 and recent_bypass_logged == 0:
                auto_bypass_recorded = True

        event = SecurityEvent(
            user_id=user_id,
            session_id=session_id,
            ip_address=ip_address,
            event_type=event_type,
            activity_classification=activity_classification,
            risk_points=points,
            risk_score=new_score,
            risk_classification=classification,
            detection_reason=sanitize_security_text(detection_reason, max_len=500),
            action_taken=action_taken,
            review_status="pending",
            dedup_key=resolved_dedup,
            details=sanitize_details(details),
            created_at=now,
            expires_at=now + timedelta(days=max(1, settings.SECURITY_EVENT_RETENTION_DAYS)),
        )
        db.add(event)

        if auto_bypass_recorded:
            bypass_points = self.get_event_risk_points("repeated_restriction_bypass")
            new_score = min(100, new_score + bypass_points)
            classification = classify_risk_score(new_score)
            bypass_event = SecurityEvent(
                user_id=user_id,
                session_id=session_id,
                ip_address=ip_address,
                event_type="repeated_restriction_bypass",
                activity_classification="malicious",
                risk_points=bypass_points,
                risk_score=new_score,
                risk_classification=classification,
                detection_reason="Multiple blocked guardrail or restriction bypass attempts detected within 10 minutes.",
                action_taken="blocked_and_monitored",
                review_status="pending",
                dedup_key=build_dedup_key(str(user_id), "repeated_restriction_bypass", now.strftime("%Y%m%d%H")),
                details={"trigger_event": event_type},
                created_at=now,
                expires_at=now + timedelta(days=max(1, settings.SECURITY_EVENT_RETENTION_DAYS)),
            )
            db.add(bypass_event)

        db.commit()
        db.refresh(event)

        if escalate_if_critical and classification == "critical":
            self._notify_admins_of_critical_event(db, event)

        return RecordedSecurityOutcome(
            event=event,
            risk_score=new_score,
            risk_classification=classification,
            activity_classification=activity_classification,
            requires_verification=new_score >= 50,
            auto_restricted=False,
        )

    def _notify_admins_of_critical_event(self, db: Session, event: SecurityEvent) -> None:
        settings = get_settings()
        recipients: list[str] = []
        if settings.SUPPORT_NOTIFICATION_EMAIL.strip():
            recipients.append(settings.SUPPORT_NOTIFICATION_EMAIL.strip())
        admin_emails = list(
            db.scalars(
                select(User.email).where(
                    User.role == "admin",
                    User.is_active.is_(True),
                    User.is_verified.is_(True),
                )
            )
        )
        for addr in admin_emails:
            if addr and addr.lower() not in {r.lower() for r in recipients}:
                recipients.append(addr)

        if not recipients or not settings.SMTP_HOST.strip() or not settings.SMTP_USERNAME.strip():
            return

        subject = f"[SupportIQ Security Alert] Critical incident: {event.event_type}"
        body = (
            f"Critical security incident detected on SupportIQ.\n\n"
            f"Event Type: {event.event_type}\n"
            f"Risk Score: {event.risk_score} ({event.risk_classification})\n"
            f"Action Taken: {event.action_taken}\n"
            f"Reason: {event.detection_reason}\n"
            f"Timestamp: {event.created_at.isoformat()}\n\n"
            f"Review this incident in the SupportIQ Admin Security Dashboard."
        )
        html_body = (
            f"<h3>Critical SupportIQ Security Incident</h3>"
            f"<p><strong>Event Type:</strong> {event.event_type}</p>"
            f"<p><strong>Classification:</strong> {event.risk_classification} (Score {event.risk_score})</p>"
            f"<p><strong>Action Taken:</strong> {event.action_taken}</p>"
            f"<p><strong>Reason:</strong> {event.detection_reason}</p>"
        )
        for recipient in recipients:
            try:
                email_service.send_email(recipient, subject, body, html_body)
            except Exception:
                # Never break primary request path if SMTP delivery fails
                continue

    def purge_expired_events(
        self,
        db: Session,
        *,
        commit: bool = True,
        now: datetime | None = None,
    ) -> int:
        current = now or datetime.now(timezone.utc)
        result = db.execute(
            delete(SecurityEvent).where(
                SecurityEvent.expires_at.is_not(None),
                SecurityEvent.expires_at <= current,
            )
        )
        if commit:
            db.commit()
        return int(result.rowcount or 0)

    def check_user_not_restricted(self, db: Session, user: User) -> None:
        if user.restricted_until is None:
            return
        now = datetime.now(timezone.utc)
        until = _ensure_utc(user.restricted_until)
        if until <= now:
            user.restricted_until = None
            user.restriction_reason = None
            db.commit()
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "For your account's security, temporary verification or recovery is required before continuing. "
                "Please reset your password or contact an administrator to restore access."
            ),
        )

    def apply_temporary_restriction(
        self,
        db: Session,
        *,
        user: User,
        minutes: int,
        reason: str,
        actor_id: uuid.UUID | None = None,
        ip_address: str | None = None,
    ) -> User:
        now = datetime.now(timezone.utc)
        until = now + timedelta(minutes=max(1, minutes))
        user.restricted_until = until
        user.restriction_reason = sanitize_security_text(reason, max_len=240)
        db.commit()
        db.refresh(user)
        record_audit_log(
            db,
            actor_id=actor_id or user.id,
            action="user_temporarily_restricted",
            target_type="user",
            target_id=str(user.id),
            details={"restricted_until": until.isoformat(), "reason": user.restriction_reason},
            ip_address=ip_address,
        )
        return user

    def restore_user_access(
        self,
        db: Session,
        *,
        user: User,
        actor_id: uuid.UUID | None = None,
        ip_address: str | None = None,
        reason: str = "Access restored after security review or verification",
    ) -> User:
        user.restricted_until = None
        user.restriction_reason = None
        db.commit()
        db.refresh(user)
        record_audit_log(
            db,
            actor_id=actor_id or user.id,
            action="user_access_restored",
            target_type="user",
            target_id=str(user.id),
            details={"reason": sanitize_security_text(reason, max_len=200)},
            ip_address=ip_address,
        )
        return user

    def count_recent_failed_logins(
        self,
        db: Session,
        *,
        email: str,
        ip_address: str | None,
        window_minutes: int = 15,
    ) -> int:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=window_minutes)
        email_hash = build_dedup_key("email", email)
        stmt = select(func.count(SecurityEvent.id)).where(
            SecurityEvent.created_at >= cutoff,
            SecurityEvent.review_status != "false_positive",
            SecurityEvent.event_type.in_(["failed_login", "repeated_failed_login"]),
            SecurityEvent.dedup_key.like(f"{email_hash[:16]}%"),
        )
        return int(db.scalar(stmt) or 0)


security_service = SecurityMonitoringService()
