"""End-to-end integration tests covering all frontend-to-backend API contracts, CORS, RBAC, RAG, and sessions."""

from fastapi.testclient import TestClient
import pytest

from app.config import Settings
from tests.conftest import build_minimal_pdf


def test_cors_and_wildcard_rejection():
    # Explicit origins allowed
    s = Settings(CORS_ORIGINS="http://localhost:3000,https://supportiq.vercel.app")
    assert s.cors_origins_list == ["http://localhost:3000", "https://supportiq.vercel.app"]

    # Wildcard '*' must be rejected when credentialed auth is active
    with pytest.raises(ValueError, match="Wildcard"):
        Settings(CORS_ORIGINS="*")


def test_cors_preflight_headers(client: TestClient):
    res = client.options(
        "/api/auth/login",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Authorization, Content-Type, X-CSRF-Token",
        },
    )
    assert res.status_code == 200
    assert res.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert res.headers.get("access-control-allow-credentials") == "true"


def test_full_end_to_end_customer_and_admin_workflow(
    client: TestClient,
    admin_headers: dict[str, str],
    sent_emails: list[dict],
):
    # 1. Health check
    assert client.get("/api/health").json()["status"] == "ok"

    # 2. Unauthenticated access rejected (ensure no cookies on client)
    client.cookies.clear()
    assert client.get("/api/dashboard").status_code == 401
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/admin/dashboard").status_code == 401

    # 3. Admin uploads PDF document -> indexed in ChromaDB
    pdf_bytes = build_minimal_pdf([
        "Return & Refund Guide\nCustomers can request a full refund within 30 calendar days of delivery. Defective items qualify for free return shipping."
    ])
    upload = client.post(
        "/api/documents/upload",
        headers=admin_headers,
        data={"title": "Return Guide 2026"},
        files={"file": ("return_guide.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload.status_code == 201
    doc = upload.json()
    assert doc["processing_status"] == "indexed"
    assert doc["chunk_count"] >= 1

    # Admin lists documents
    docs_list = client.get("/api/documents", headers=admin_headers)
    assert docs_list.status_code == 200
    assert any(d["id"] == doc["id"] for d in docs_list.json())

    # 4. Customer registers, duplicate rejected, verifies email, logs in via cookies
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Emma Watson",
            "email": "emma@example.com",
            "phone": "+15551234",
            "password": "EmmaPassword!123",
            "confirm_password": "EmmaPassword!123",
            "accept_terms": True,
        },
    )
    assert reg.status_code == 201

    dup = client.post(
        "/api/auth/register",
        json={
            "full_name": "Emma Clone",
            "email": "emma@example.com",
            "password": "EmmaPassword!123",
            "confirm_password": "EmmaPassword!123",
            "accept_terms": True,
        },
    )
    assert dup.status_code == 409

    token = sent_emails[-1]["token"]
    assert token
    assert client.post("/api/auth/verify-email", json={"token": token}).status_code == 200

    login = client.post(
        "/api/auth/login",
        json={"email": "emma@example.com", "password": "EmmaPassword!123"},
    )
    assert login.status_code == 200
    login_data = login.json()
    csrf = login_data["csrf_token"]
    emma_headers = {"Authorization": f"Bearer {login_data['access_token']}"}

    # 5. Customer cannot access admin endpoints
    assert client.get("/api/admin/dashboard", headers=emma_headers).status_code == 403
    assert client.get("/api/admin/users", headers=emma_headers).status_code == 403
    assert client.get("/api/admin/analytics", headers=emma_headers).status_code == 403

    # 6. Profile fetch (/api/auth/me) and update (PATCH /api/users/me)
    me = client.get("/api/auth/me", headers=emma_headers)
    assert me.status_code == 200
    assert me.json()["email"] == "emma@example.com"

    upd_me = client.patch(
        "/api/users/me",
        headers=emma_headers,
        json={"full_name": "Emma W. Updated", "phone": "+15559999"},
    )
    assert upd_me.status_code == 200
    assert upd_me.json()["full_name"] == "Emma W. Updated"

    # 7. Real-time chat reaches RAG pipeline, retrieves ChromaDB chunks, returns citations
    chat_res = client.post(
        "/api/chat",
        headers=emma_headers,
        json={"message": "How many calendar days do I have to request a refund?"},
    )
    assert chat_res.status_code == 200
    chat_body = chat_res.json()
    conv_id = chat_body["conversation_id"]
    assert "30" in chat_body["assistant_message"]["content"]
    assert len(chat_body["citations"]) >= 1
    assert chat_body["citations"][0]["title"] == "Return Guide 2026"

    # 8. Conversation history & detail persist
    convs = client.get("/api/conversations", headers=emma_headers)
    assert convs.status_code == 200
    assert len(convs.json()) == 1

    conv_detail = client.get(f"/api/conversations/{conv_id}", headers=emma_headers)
    assert conv_detail.status_code == 200
    assert len(conv_detail.json()["messages"]) == 2

    # 9. Support ticket creation & admin update
    ticket_res = client.post(
        "/api/tickets",
        headers=emma_headers,
        json={
            "conversation_id": conv_id,
            "category": "refunds",
            "issue": "Need help processing return for order #441",
            "priority": "medium",
        },
    )
    assert ticket_res.status_code == 201
    ticket_id = ticket_res.json()["id"]

    # Customer dashboard (/api/dashboard) returns real counts, recent conversations, recent support activity
    cust_dash = client.get("/api/dashboard", headers=emma_headers)
    assert cust_dash.status_code == 200
    dash_json = cust_dash.json()
    assert dash_json["total_conversations"] == 1
    assert dash_json["active_tickets"] == 1
    assert len(dash_json["recent_conversations"]) == 1
    assert len(dash_json["recent_support_activity"]) == 1
    assert dash_json["recent_support_activity"][0]["ticket_number"].startswith("SUP-")

    # Admin updates ticket
    patch_ticket = client.patch(
        f"/api/tickets/{ticket_id}",
        headers=admin_headers,
        json={"status": "resolved", "note": "Return label sent to your email.", "is_internal": False},
    )
    assert patch_ticket.status_code == 200
    assert patch_ticket.json()["status"] == "resolved"

    # 10. Admin dashboard, users, and analytics reflect real DB totals
    admin_dash = client.get("/api/admin/dashboard", headers=admin_headers)
    assert admin_dash.status_code == 200
    ad = admin_dash.json()
    assert ad["total_users"] >= 2
    assert ad["total_customers"] >= 1
    assert ad["total_conversations"] == 1
    assert ad["indexed_documents"] == 1
    assert ad["resolved_tickets"] == 1
    assert ad["total_ai_responses"] == 1

    admin_users = client.get("/api/admin/users?q=emma", headers=admin_headers)
    assert admin_users.status_code == 200
    assert len(admin_users.json()) == 1

    admin_analytics = client.get("/api/admin/analytics", headers=admin_headers)
    assert admin_analytics.status_code == 200
    assert admin_analytics.json()["total_ai_responses"] == 1

    # 11. Refresh token rotation & logout invalidation
    refreshed = client.post("/api/auth/refresh", headers={"X-CSRF-Token": csrf})
    assert refreshed.status_code == 200
    new_csrf = refreshed.json()["csrf_token"]

    # Old refresh cookie/token was rotated; logout with current cookie + new CSRF
    logout = client.post("/api/auth/logout", headers={"X-CSRF-Token": new_csrf})
    assert logout.status_code == 200
    assert client.post("/api/auth/refresh", headers={"X-CSRF-Token": new_csrf}).status_code == 401

    # 12. Change password & verify old password fails
    # Log back in first
    relogin = client.post(
        "/api/auth/login",
        json={"email": "emma@example.com", "password": "EmmaPassword!123"},
    )
    assert relogin.status_code == 200
    relogin_headers = {"Authorization": f"Bearer {relogin.json()['access_token']}"}
    cp = client.post(
        "/api/users/change-password",
        headers=relogin_headers,
        json={
            "current_password": "EmmaPassword!123",
            "new_password": "EmmaNewPass!456",
            "confirm_password": "EmmaNewPass!456",
        },
    )
    assert cp.status_code == 200
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "emma@example.com", "password": "EmmaPassword!123"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/auth/login",
            json={"email": "emma@example.com", "password": "EmmaNewPass!456"},
        ).status_code
        == 200
    )

    # 13. Admin deletes document -> removed from DB & ChromaDB
    del_doc = client.delete(f"/api/documents/{doc['id']}", headers=admin_headers)
    assert del_doc.status_code == 200
    assert client.get("/api/documents", headers=admin_headers).json() == []


def test_unhandled_error_preserves_cors_headers():
    from app.main import create_app

    app = create_app()

    @app.get("/api/__test_error")
    def _boom():
        raise RuntimeError("Simulated unhandled failure")

    err_client = TestClient(app, raise_server_exceptions=False)
    res = err_client.get(
        "/api/__test_error",
        headers={"Origin": "http://localhost:3000"},
    )
    assert res.status_code == 500
    assert res.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert "Internal server error" in res.json()["detail"]


def test_conversation_feedback_and_rating_lifecycle(
    client: TestClient,
    admin_headers: dict[str, str],
    customer_headers: dict[str, str],
):
    pdf_bytes = build_minimal_pdf(["Refund Policy\nCustomers can request a refund within 30 days of purchase."])
    assert (
        client.post(
            "/api/documents/upload",
            headers=admin_headers,
            data={"title": "Refund Policy"},
            files={"file": ("refund_policy.pdf", pdf_bytes, "application/pdf")},
        ).status_code
        == 201
    )

    chat_res = client.post(
        "/api/chat",
        headers=customer_headers,
        json={"message": "How can I request a refund?"},
    )
    assert chat_res.status_code == 200
    conv_id = chat_res.json()["conversation_id"]

    # Out-of-range rating rejected cleanly
    invalid = client.post(
        f"/api/conversations/{conv_id}/feedback",
        headers=customer_headers,
        json={"rating": 6, "feedback_comment": "Too high"},
    )
    assert invalid.status_code == 422

    # Valid feedback saves rating, comment, submitted_at, and closes active conversation
    fb = client.post(
        f"/api/conversations/{conv_id}/feedback",
        headers=customer_headers,
        json={
            "rating": 5,
            "feedback_comment": "Quick and clear answer with exact citations!",
            "close_conversation": True,
        },
    )
    assert fb.status_code == 200
    body = fb.json()
    assert body["rating"] == 5
    assert body["feedback_comment"] == "Quick and clear answer with exact citations!"
    assert body["feedback_submitted_at"] is not None
    assert body["status"] == "closed"

    # Persisted across customer list/detail and admin monitoring endpoints
    cust_list = client.get("/api/conversations", headers=customer_headers).json()
    assert cust_list[0]["rating"] == 5
    assert cust_list[0]["feedback_comment"] == "Quick and clear answer with exact citations!"

    admin_list = client.get("/api/admin/conversations", headers=admin_headers).json()
    assert admin_list[0]["rating"] == 5
    assert admin_list[0]["feedback_comment"] == "Quick and clear answer with exact citations!"

    # Another customer/admin cannot submit feedback on another user's conversation via customer endpoint
    cross = client.post(
        f"/api/conversations/{conv_id}/feedback",
        headers=admin_headers,
        json={"rating": 1, "feedback_comment": "Hijack"},
    )
    assert cross.status_code == 404
