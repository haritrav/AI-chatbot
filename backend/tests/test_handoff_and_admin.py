"""Human handoff, support ticket management, customer isolation, and admin analytics tests."""

from fastapi.testclient import TestClient


def test_human_handoff_ticket_lifecycle_and_isolation(
    client: TestClient,
    admin_headers: dict[str, str],
    customer_headers: dict[str, str],
    sent_emails: list[dict],
):
    # Customer starts a chat requesting human support
    chat = client.post(
        "/api/chat",
        headers=customer_headers,
        json={"message": "Please connect me to a human support agent about my double charge."},
    )
    assert chat.status_code == 200
    chat_data = chat.json()
    assert chat_data["needs_escalation"] is True
    conv_id = chat_data["conversation_id"]

    # Customer escalates conversation to a support ticket
    ticket_res = client.post(
        "/api/tickets",
        headers=customer_headers,
        json={
            "conversation_id": conv_id,
            "category": "billing",
            "issue": "Duplicate charge on order #9921",
            "priority": "high",
        },
    )
    assert ticket_res.status_code == 201
    ticket = ticket_res.json()
    assert ticket["ticket_number"].startswith("SUP-")
    assert ticket["status"] == "open"
    ticket_id = ticket["id"]

    # Escalation alert email must go to the admin account (not EMAIL_FROM or the customer)
    escalation_emails = [e for e in sent_emails if ticket["ticket_number"] in e["subject"]]
    assert len(escalation_emails) >= 1
    assert any(e["to"] == "admin@supportiq.com" for e in escalation_emails)
    assert all(e["to"] != "alice@supportiq.com" for e in escalation_emails)

    # Second customer registers & verifies -> must NOT see Alice's conversation or ticket
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Bob Intruder",
            "email": "bob@example.com",
            "password": "BobPassword!123",
            "confirm_password": "BobPassword!123",
            "accept_terms": True,
        },
    )
    client.post("/api/auth/verify-email", json={"token": sent_emails[-1]["token"]})
    bob_login = client.post(
        "/api/auth/login",
        json={"email": "bob@example.com", "password": "BobPassword!123"},
    )
    bob_headers = {"Authorization": f"Bearer {bob_login.json()['access_token']}"}

    assert client.get(f"/api/conversations/{conv_id}", headers=bob_headers).status_code == 404
    assert client.get(f"/api/tickets/{ticket_id}", headers=bob_headers).status_code == 403

    # Admin assigns and resolves ticket, adding both internal and public notes
    admin_me = client.get("/api/auth/me", headers=admin_headers).json()
    upd1 = client.patch(
        f"/api/tickets/{ticket_id}",
        headers=admin_headers,
        json={
            "assigned_agent": admin_me["id"],
            "status": "in_progress",
            "note": "Internal: verifying payment gateway log.",
            "is_internal": True,
        },
    )
    assert upd1.status_code == 200
    assert upd1.json()["status"] == "in_progress"

    upd2 = client.patch(
        f"/api/tickets/{ticket_id}",
        headers=admin_headers,
        json={
            "status": "resolved",
            "note": "Refund issued for the duplicate transaction.",
            "is_internal": False,
        },
    )
    assert upd2.status_code == 200
    assert upd2.json()["status"] == "resolved"

    # Customer only sees public note, never internal note
    alice_ticket = client.get(f"/api/tickets/{ticket_id}", headers=customer_headers).json()
    assert len(alice_ticket["notes"]) == 1
    assert "Internal:" not in alice_ticket["notes"][0]["content"]

    # Admin dashboard & analytics reflect real DB totals
    dash = client.get("/api/admin/dashboard", headers=admin_headers)
    assert dash.status_code == 200
    assert dash.json()["total_customers"] == 2
    assert dash.json()["resolved_tickets"] == 1

    analytics = client.get("/api/admin/analytics", headers=admin_headers)
    assert analytics.status_code == 200
    assert analytics.json()["total_ai_responses"] >= 1
    assert len(analytics.json()["daily_conversations"]) == 14
