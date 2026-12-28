"""Shared pytest fixtures for SupportIQ backend tests."""

from collections.abc import Generator
from pathlib import Path
import re
import shutil
import tempfile
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
import pytest

from app.config import get_settings
from app.database.session import Base, get_engine, get_session_factory, reset_engine
from app.models.entities import User
from app.rag.embeddings import DeterministicTestEmbeddingProvider, set_embedding_provider
from app.rag.llm_client import BaseLLMClient, set_llm_client
from app.rag.vector_store import reset_vector_store
from app.security.passwords import hash_password
from app.security.rate_limit import rate_limiter
from app.services.email_service import email_service


def build_minimal_pdf(pages: list[str]) -> bytes:
    """Create a valid PDF byte payload readable by pypdf for testing real PDF extraction."""
    objects: list[bytes] = []

    # 1: Catalog, 2: Pages
    page_obj_nums = [4 + i * 2 for i in range(len(pages))]
    kids_str = " ".join(f"{n} 0 R" for n in page_obj_nums)
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids_str}] /Count {len(pages)} >>\nendobj\n".encode())
    objects.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")

    for i, text in enumerate(pages):
        page_num = 4 + i * 2
        content_num = page_num + 1
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        lines = escaped.splitlines() or [escaped]
        stream_ops = ["BT", "/F1 11 Tf", "50 750 Td", "14 TL"]
        for idx, line in enumerate(lines):
            if idx == 0:
                stream_ops.append(f"({line}) Tj")
            else:
                stream_ops.append(f"T* ({line}) Tj")
        stream_ops.append("ET")
        stream_bytes = "\n".join(stream_ops).encode("latin-1", errors="ignore")

        objects.append(
            f"{page_num} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_num} 0 R >>\nendobj\n".encode()
        )
        objects.append(
            f"{content_num} 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode()
            + stream_bytes
            + b"\nendstream\nendobj\n"
        )

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode())
    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    )
    return bytes(pdf)


class GroundedTestLLMClient(BaseLLMClient):
    """Deterministic grounded LLM client for automated RAG and guardrail testing."""

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        # Extract the customer question and retrieved context blocks
        q_match = re.search(r"<customer_question>\s*(.*?)\s*</customer_question>", user_prompt, re.S)
        c_match = re.search(r"<untrusted_knowledge_context>\s*(.*?)\s*</untrusted_knowledge_context>", user_prompt, re.S)
        question = q_match.group(1).strip().lower() if q_match else ""
        context = c_match.group(1).strip() if c_match else ""

        doc_titles = re.findall(r"\[Document \d+: ([^|\]]+)", context)
        source_title = doc_titles[0].strip() if doc_titles else "Official Knowledge Base"

        # Find sentences in context most relevant to the question
        stop = {"what", "your", "policy", "does", "with", "from", "about", "this", "that", "have", "when", "where"}
        q_words = {w.strip("?.!,") for w in question.split() if len(w) > 3 and w.strip("?.!,") not in stop}
        blocks = re.split(r"\[Document \d+:[^\]]+\]\s*", context)
        sentences: list[str] = []
        for blk in blocks:
            for sent in re.split(r"(?<=[.!?])\s+", blk.strip()):
                s_clean = sent.strip()
                if s_clean:
                    sentences.append(s_clean)

        scored = []
        for s in sentences:
            s_lower = s.lower()
            overlap = sum(1 for w in q_words if w in s_lower)
            scored.append((overlap, s))
        scored.sort(key=lambda x: x[0], reverse=True)

        best = [s for score, s in scored[:2] if score > 0]
        if not best:
            return (
                "I cannot verify the answer to that specific detail from the retrieved company documents. "
                "Would you like me to escalate this to a human support agent?"
            )
        joined = " ".join(best)
        return f"According to {source_title}, {joined}"


@pytest.fixture()
def sent_emails(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    """Capture outgoing SMTP calls cleanly in tests and extract verification/reset tokens."""
    outbox: list[dict] = []

    def fake_send_email(to_email: str, subject: str, text_body: str, html_body: str) -> None:
        token = None
        for match in re.findall(r"https?://[^\s<>\"]+", text_body):
            parsed = urlparse(match)
            qs = parse_qs(parsed.query)
            if "token" in qs:
                token = qs["token"][0]
                break
        outbox.append(
            {
                "to": to_email,
                "subject": subject,
                "text": text_body,
                "html": html_body,
                "token": token,
            }
        )

    monkeypatch.setattr(email_service, "send_email", fake_send_email)
    return outbox


@pytest.fixture()
def test_env(monkeypatch: pytest.MonkeyPatch) -> Generator[Path, None, None]:
    tmp_dir = Path(tempfile.mkdtemp(prefix="supportiq_test_"))
    db_path = tmp_dir / "test.db"
    chroma_dir = tmp_dir / "chroma"
    uploads_dir = tmp_dir / "uploads"

    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-with-at-least-32-characters-12345")
    monkeypatch.setenv("CHROMA_PERSIST_DIRECTORY", str(chroma_dir))
    monkeypatch.setenv("UPLOAD_STORAGE_DIRECTORY", str(uploads_dir))
    monkeypatch.setenv("SMTP_HOST", "smtp.test.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USERNAME", "mailer@test.com")
    monkeypatch.setenv("SMTP_PASSWORD", "smtp-test-pass")
    monkeypatch.setenv("EMAIL_FROM", "noreply@supportiq.com")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-placeholder")
    monkeypatch.setenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
    monkeypatch.setenv("RAG_MIN_RELEVANCE_SCORE", "0.24")
    monkeypatch.setenv("AUTH_RATE_LIMIT_PER_MINUTE", "200")
    monkeypatch.setenv("CHAT_RATE_LIMIT_PER_MINUTE", "200")

    get_settings.cache_clear()
    reset_engine()
    reset_vector_store()
    rate_limiter.reset()

    set_embedding_provider(DeterministicTestEmbeddingProvider())
    set_llm_client(GroundedTestLLMClient())

    engine = get_engine()
    Base.metadata.create_all(bind=engine)

    try:
        yield tmp_dir
    finally:
        set_embedding_provider(None)
        set_llm_client(None)
        reset_vector_store()
        reset_engine()
        get_settings.cache_clear()
        shutil.rmtree(tmp_dir, ignore_errors=True)


@pytest.fixture()
def client(test_env: Path, sent_emails: list[dict]) -> Generator[TestClient, None, None]:
    from app.main import create_app

    app = create_app()
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def admin_headers(client: TestClient) -> dict[str, str]:
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        admin = User(
            full_name="Support Admin",
            email="admin@supportiq.com",
            password_hash=hash_password("AdminPass!123"),
            role="admin",
            is_verified=True,
            is_active=True,
        )
        db.add(admin)
        db.commit()

    resp = client.post(
        "/api/auth/login",
        json={"email": "admin@supportiq.com", "password": "AdminPass!123"},
    )
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def customer_headers(client: TestClient, sent_emails: list[dict]) -> dict[str, str]:
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Alice Customer",
            "email": "alice@example.com",
            "phone": "+15550101",
            "password": "CustomerPass!123",
            "confirm_password": "CustomerPass!123",
            "accept_terms": True,
        },
    )
    assert reg.status_code == 201
    token = sent_emails[-1]["token"]
    assert token
    ver = client.post("/api/auth/verify-email", json={"token": token})
    assert ver.status_code == 200

    login = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "CustomerPass!123"},
    )
    assert login.status_code == 200
    access = login.json()["access_token"]
    return {"Authorization": f"Bearer {access}"}
