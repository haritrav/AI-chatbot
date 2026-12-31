"""Authentication, verification, password reset, and session tests."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.database.session import get_session_factory
from app.models.entities import EmailVerificationToken, User


def test_registration_and_verification_flow(client: TestClient, sent_emails: list[dict]):
    # 1. Invalid email rejected
    bad_email = client.post(
        "/api/auth/register",
        json={
            "full_name": "Bad Email",
            "email": "not-an-email",
            "password": "StrongPass!123",
            "confirm_password": "StrongPass!123",
            "accept_terms": True,
        },
    )
    assert bad_email.status_code == 422

    # 2. Successful registration
    res = client.post(
        "/api/auth/register",
        json={
            "full_name": "John Doe",
            "email": "john@example.com",
            "phone": "+1234567890",
            "password": "StrongPass!123",
            "confirm_password": "StrongPass!123",
            "accept_terms": True,
        },
    )
    assert res.status_code == 201
    data = res.json()
    assert data["masked_email"].startswith("j")
    assert len(sent_emails) == 1
    token = sent_emails[0]["token"]
    assert token

    # 3. Duplicate email rejected
    dup = client.post(
        "/api/auth/register",
        json={
            "full_name": "John Clone",
            "email": "john@example.com",
            "password": "StrongPass!123",
            "confirm_password": "StrongPass!123",
            "accept_terms": True,
        },
    )
    assert dup.status_code == 409

    # 4. Unverified account cannot log in
    unverified_login = client.post(
        "/api/auth/login",
        json={"email": "john@example.com", "password": "StrongPass!123"},
    )
    assert unverified_login.status_code == 403
    assert "verify your email" in unverified_login.json()["detail"].lower()

    # 5. Verify email succeeds & token is single-use
    ver = client.post("/api/auth/verify-email", json={"token": token})
    assert ver.status_code == 200
    reused = client.post("/api/auth/verify-email", json={"token": token})
    assert reused.status_code == 400

    # 6. Incorrect password fails with generic message
    bad_pw = client.post(
        "/api/auth/login",
        json={"email": "john@example.com", "password": "WrongPassword!1"},
    )
    assert bad_pw.status_code == 401

    # 7. Verified login succeeds and returns customer role
    good_login = client.post(
        "/api/auth/login",
        json={"email": "john@example.com", "password": "StrongPass!123", "remember_me": True},
    )
    assert good_login.status_code == 200
    body = good_login.json()
    assert body["user"]["role"] == "customer"
    assert body["user"]["is_verified"] is True

    # 8. Customer cannot access admin route
    admin_attempt = client.get(
        "/api/admin/dashboard",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert admin_attempt.status_code == 403


def test_expired_verification_link_and_resend(client: TestClient, sent_emails: list[dict]):
    res = client.post(
        "/api/auth/register",
        json={
            "full_name": "Sara Lee",
            "email": "sara@example.com",
            "password": "StrongPass!123",
            "confirm_password": "StrongPass!123",
            "accept_terms": True,
        },
    )
    assert res.status_code == 201
    old_token = sent_emails[0]["token"]

    # Force expiration in DB
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        row = db.scalar(select(EmailVerificationToken))
        assert row is not None
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.commit()

    expired = client.post("/api/auth/verify-email", json={"token": old_token})
    assert expired.status_code == 400
    assert "expired" in expired.json()["detail"].lower()

    # Resend verification creates fresh valid link
    resend = client.post("/api/auth/resend-verification", json={"email": "sara@example.com"})
    assert resend.status_code == 200
    assert len(sent_emails) == 2
    new_token = sent_emails[1]["token"]
    assert new_token != old_token

    verified = client.post("/api/auth/verify-email", json={"token": new_token})
    assert verified.status_code == 200


def test_password_reset_and_logout_revocation(client: TestClient, sent_emails: list[dict]):
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Reset User",
            "email": "reset@example.com",
            "password": "OldPassword!123",
            "confirm_password": "OldPassword!123",
            "accept_terms": True,
        },
    )
    client.post("/api/auth/verify-email", json={"token": sent_emails[0]["token"]})

    # Log in using cookie session
    login = client.post(
        "/api/auth/login",
        json={"email": "reset@example.com", "password": "OldPassword!123"},
    )
    assert login.status_code == 200
    csrf = login.json()["csrf_token"]

    # Forgot password sends reset link
    forgot = client.post("/api/auth/forgot-password", json={"email": "reset@example.com"})
    assert forgot.status_code == 200
    reset_token = sent_emails[-1]["token"]
    assert reset_token

    # Reset password succeeds and invalidates old refresh sessions
    reset_res = client.post(
        "/api/auth/reset-password",
        json={
            "token": reset_token,
            "new_password": "NewPassword!456",
            "confirm_password": "NewPassword!456",
        },
    )
    assert reset_res.status_code == 200

    # Old refresh session must now fail
    refresh_after_reset = client.post("/api/auth/refresh", headers={"X-CSRF-Token": csrf})
    assert refresh_after_reset.status_code == 401

    # Login with new password works, then logout revokes refresh token
    new_login = client.post(
        "/api/auth/login",
        json={"email": "reset@example.com", "password": "NewPassword!456"},
    )
    assert new_login.status_code == 200
    new_csrf = new_login.json()["csrf_token"]

    logout_res = client.post("/api/auth/logout", headers={"X-CSRF-Token": new_csrf})
    assert logout_res.status_code == 200
    refresh_after_logout = client.post("/api/auth/refresh", headers={"X-CSRF-Token": new_csrf})
    assert refresh_after_logout.status_code == 401


def test_cross_origin_csrf_hydration_and_enforcement(client: TestClient, sent_emails: list[dict]):
    client.post(
        "/api/auth/register",
        json={
            "full_name": "CSRF User",
            "email": "csrfuser@example.com",
            "password": "StrongPassword!123",
            "confirm_password": "StrongPassword!123",
            "accept_terms": True,
        },
    )
    client.post("/api/auth/verify-email", json={"token": sent_emails[-1]["token"]})
    login = client.post(
        "/api/auth/login",
        json={"email": "csrfuser@example.com", "password": "StrongPassword!123"},
    )
    assert login.status_code == 200

    # Cookie-only /api/me exposes X-CSRF-Token and /api/auth/csrf returns the matching token
    me_res = client.get("/api/auth/me")
    assert me_res.status_code == 200
    csrf_res = client.get("/api/auth/csrf")
    assert csrf_res.status_code == 200
    fetched_csrf = csrf_res.json()["csrf_token"]
    assert fetched_csrf
    assert me_res.headers.get("X-CSRF-Token") == fetched_csrf

    # Cookie-authenticated POST without X-CSRF-Token is rejected
    bad_refresh = client.post("/api/auth/refresh")
    assert bad_refresh.status_code == 403
    assert "CSRF" in bad_refresh.json()["detail"]

    # Cookie-authenticated POST with fetched X-CSRF-Token succeeds
    good_refresh = client.post("/api/auth/refresh", headers={"X-CSRF-Token": fetched_csrf})
    assert good_refresh.status_code == 200


def test_smtp_email_headers_from_and_reply_to(test_env, monkeypatch):
    import smtplib
    from app.config import get_settings
    from app.services.email_service import EmailService

    monkeypatch.setenv("EMAIL_FROM", "admin@supportiq.com")
    monkeypatch.setenv("SUPPORT_NOTIFICATION_EMAIL", "admin@supportiq.com")
    get_settings.cache_clear()

    sent_messages = []

    class DummySMTP:
        def __init__(self, host, port, timeout=15):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def starttls(self):
            pass

        def login(self, user, password):
            self.logged_in_user = user

        def send_message(self, msg):
            sent_messages.append(msg)

    monkeypatch.setattr(smtplib, "SMTP", DummySMTP)
    try:
        EmailService().send_verification_email("newuser@example.com", "New User", "token-1234567890")
        assert len(sent_messages) == 1
        assert sent_messages[0]["From"] == "SupportIQ <admin@supportiq.com>"
        assert sent_messages[0]["Reply-To"] == "admin@supportiq.com"
        assert sent_messages[0]["To"] == "newuser@example.com"
    finally:
        get_settings.cache_clear()
