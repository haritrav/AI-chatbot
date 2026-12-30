"""RAG tests: PDF/DOCX/TXT ingestion, chunking, embeddings, ChromaDB retrieval, and citations."""

from io import BytesIO
from pathlib import Path

from docx import Document as DocxDocument
from fastapi.testclient import TestClient

from app.rag.chunker import chunk_sections
from app.rag.loaders import load_document_sections
from app.rag.retriever import retriever
from app.rag.vector_store import get_vector_store
from tests.conftest import build_minimal_pdf


def test_pdf_docx_txt_loading_and_chunking(tmp_path: Path):
    # PDF
    pdf_path = tmp_path / "refund.pdf"
    pdf_bytes = build_minimal_pdf([
        "Refund Policy\nCustomers can request a refund within 30 calendar days of purchase.",
        "Shipping Rules\nStandard delivery takes 3 to 5 business days across all regions.",
    ])
    pdf_path.write_bytes(pdf_bytes)
    pdf_sections = load_document_sections(pdf_path, "pdf")
    assert len(pdf_sections) == 2
    assert "30 calendar days" in pdf_sections[0].text
    assert pdf_sections[0].page_number == 1
    assert pdf_sections[1].page_number == 2

    chunks = chunk_sections(
        pdf_sections,
        document_id="doc-1",
        document_title="Refund Policy",
        source_url="https://support.example.com/refunds",
        upload_version=1,
        chunk_size=120,
        chunk_overlap=20,
    )
    assert len(chunks) >= 2
    assert chunks[0].metadata["document_id"] == "doc-1"
    assert chunks[0].metadata["document_title"] == "Refund Policy"

    # DOCX
    docx_path = tmp_path / "guide.docx"
    d = DocxDocument()
    d.add_heading("Returns", level=1)
    d.add_paragraph("Returns require the original order confirmation number.")
    d.save(str(docx_path))
    docx_sections = load_document_sections(docx_path, "docx")
    assert len(docx_sections) == 1
    assert docx_sections[0].section_heading == "Returns"


def test_admin_pdf_upload_retrieval_and_citation_pipeline(
    client: TestClient,
    admin_headers: dict[str, str],
    customer_headers: dict[str, str],
):
    pdf_bytes = build_minimal_pdf([
        "Refund Eligibility Policy\nEligible customers can submit refund requests through their account within 30 calendar days of purchase. Approved refunds take 5 to 7 business days.",
    ])
    upload = client.post(
        "/api/documents/upload",
        headers=admin_headers,
        data={"title": "Refund Policy.pdf"},
        files={"file": ("Refund Policy.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload.status_code == 201
    doc = upload.json()
    assert doc["processing_status"] == "indexed"
    assert doc["chunk_count"] >= 1

    # Duplicate upload rejected
    dup = client.post(
        "/api/documents/upload",
        headers=admin_headers,
        data={"title": "Refund Policy.pdf"},
        files={"file": ("Refund Policy.pdf", pdf_bytes, "application/pdf")},
    )
    assert dup.status_code == 409

    # Relevant retrieval
    relevant = retriever.retrieve("How many days do I have to request a refund?")
    assert len(relevant) >= 1
    assert relevant[0].title == "Refund Policy.pdf"

    # Irrelevant retrieval filtered out cleanly
    irrelevant = retriever.retrieve("quantum astrophysics dark matter equations", min_score=0.55)
    assert irrelevant == []

    # Customer asks chat question and gets grounded answer + real citation
    chat = client.post(
        "/api/chat",
        headers=customer_headers,
        json={"message": "How can I request a refund and how long does it take?"},
    )
    assert chat.status_code == 200
    body = chat.json()
    assert body["guardrail_status"] == "passed"
    assert len(body["citations"]) >= 1
    assert body["citations"][0]["title"] == "Refund Policy.pdf"
    assert body["citations"][0]["document_id"] == doc["id"]

    # Customer can view cited document detail
    doc_view = client.get(f"/api/documents/{doc['id']}", headers=customer_headers)
    assert doc_view.status_code == 200
    assert "30 calendar days" in doc_view.json()["preview_text"]

    # Simulate ephemeral /tmp ChromaDB wipe on serverless cold start -> auto-hydrates from PostgreSQL
    store = get_vector_store()
    store.delete_document(doc["id"])
    assert store.count() == 0
    hydrated = retriever.retrieve("How many days do I have to request a refund?")
    assert len(hydrated) >= 1
    assert hydrated[0].title == "Refund Policy.pdf"

    # Delete document removes chunks from ChromaDB and PostgreSQL
    deleted = client.delete(f"/api/documents/{doc['id']}", headers=admin_headers)
    assert deleted.status_code == 200
    assert get_vector_store().count() == 0


def test_csv_dataset_loading_and_chunking(tmp_path: Path):
    csv_path = tmp_path / "support_dataset.csv"
    csv_path.write_text(
        "flags,instruction,category,intent,response\n"
        'B,"How do I cancel an order?",ORDER,cancel_order,"Go to Orders & Returns in your account portal and select Cancel Order."\n',
        encoding="utf-8",
    )
    sections = load_document_sections(csv_path, "csv")
    assert len(sections) == 1
    assert sections[0].section_heading == "ORDER - cancel_order"
    assert "Orders & Returns" in sections[0].text


def test_json_dataset_loading_and_chunking(tmp_path: Path):
    json_path = tmp_path / "faq_dataset.json"
    json_path.write_text(
        '{"question": "What is your return policy?", "answer": "You can return products within 30 days for a full refund."}\n'
        '{"question": "What payment methods do you accept?", "answer": "We accept major credit cards, debit cards, and PayPal."}\n',
        encoding="utf-8",
    )
    sections = load_document_sections(json_path, "json")
    assert len(sections) == 1
    assert "30 days" in sections[0].text
    assert "PayPal" in sections[0].text


def test_admin_csv_upload_and_chat_retrieval(
    client: TestClient,
    admin_headers: dict[str, str],
    customer_headers: dict[str, str],
):
    csv_bytes = (
        b"question,answer\n"
        b'"How can I track my order?","Log into your account and open Order History to track your shipment."\n'
        b'"What is your return policy?","Returns are accepted within 30 days of purchase for a full refund."\n'
    )
    upload = client.post(
        "/api/documents/upload",
        headers=admin_headers,
        data={"title": "dataset"},
        files={"file": ("dataset.csv", csv_bytes, "text/csv")},
    )
    assert upload.status_code == 201
    doc = upload.json()
    assert doc["file_type"] == "csv"
    assert doc["processing_status"] == "indexed"
    assert doc["chunk_count"] >= 1

    chat = client.post(
        "/api/chat",
        headers=customer_headers,
        json={"message": "How can I track my order?"},
    )
    assert chat.status_code == 200
    body = chat.json()
    assert body["guardrail_status"] == "passed"
    assert len(body["citations"]) >= 1
    assert body["citations"][0]["title"] == "dataset"

    # Reprocess succeeds even if ephemeral /tmp disk file was wiped on a serverless cold start
    import uuid
    detail = client.get(f"/api/documents/{doc['id']}", headers=admin_headers).json()
    from app.models.entities import Document as DocModel
    from app.database.session import get_session_factory
    with get_session_factory()() as db_sess:
        db_doc = db_sess.get(DocModel, uuid.UUID(detail["id"]))
        if db_doc:
            Path(db_doc.file_path).unlink(missing_ok=True)
    reproc = client.post(f"/api/documents/{doc['id']}/reprocess", headers=admin_headers)
    assert reproc.status_code == 200
    assert reproc.json()["processing_status"] == "indexed"
    assert reproc.json()["chunk_count"] >= 1

    # Concurrent deletion / missing document returns clean 404 instead of ObjectDeletedError 500
    deleted = client.delete(f"/api/documents/{doc['id']}", headers=admin_headers)
    assert deleted.status_code == 200
    assert client.post(f"/api/documents/{doc['id']}/reprocess", headers=admin_headers).status_code == 404
    assert client.delete(f"/api/documents/{doc['id']}", headers=admin_headers).status_code == 404


def test_all_supported_formats_validation_security_and_rag_boundaries(
    client: TestClient,
    admin_headers: dict[str, str],
    customer_headers: dict[str, str],
):
    from app.config import get_settings

    # 1. Unauthorized & customer access must be blocked on admin document endpoints
    client.cookies.clear()
    assert client.post("/api/documents/upload", files={"file": ("a.txt", b"hello", "text/plain")}).status_code == 401
    assert client.post(
        "/api/documents/upload",
        headers=customer_headers,
        files={"file": ("a.txt", b"hello", "text/plain")},
    ).status_code == 403

    # 2. Empty, invalid extension, MIME mismatch, invalid CSV, invalid JSON, and oversized rejections
    assert client.post(
        "/api/documents/upload",
        headers=admin_headers,
        files={"file": ("empty.txt", b"", "text/plain")},
    ).status_code == 400
    assert client.post(
        "/api/documents/upload",
        headers=admin_headers,
        files={"file": ("script.exe", b"MZ...", "application/octet-stream")},
    ).status_code == 400
    assert client.post(
        "/api/documents/upload",
        headers=admin_headers,
        files={"file": ("spoof.csv", b"question,answer\nhi,there", "image/png")},
    ).status_code == 400
    assert client.post(
        "/api/documents/upload",
        headers=admin_headers,
        files={"file": ("bad.csv", b"question,answer\n", "text/csv")},
    ).status_code == 400
    assert client.post(
        "/api/documents/upload",
        headers=admin_headers,
        files={"file": ("bad.json", b"{not valid json", "application/json")},
    ).status_code == 400

    max_bytes = get_settings().max_upload_size_bytes
    assert client.post(
        "/api/documents/upload",
        headers=admin_headers,
        files={"file": ("huge.txt", b"a" * (max_bytes + 1), "text/plain")},
    ).status_code == 400

    # 3. Valid DOCX, TXT, and nested JSON uploads + status/filter/download/RAG verification
    docx_buf = BytesIO()
    d = DocxDocument()
    d.add_heading("Warranty Coverage", level=1)
    d.add_paragraph("Hardware warranties cover manufacturing defects for 24 months from delivery.")
    d.save(docx_buf)

    docx_up = client.post(
        "/api/documents/upload",
        headers=admin_headers,
        files={
            "file": (
                "warranty.docx",
                docx_buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert docx_up.status_code == 201
    docx_doc = docx_up.json()
    assert docx_doc["file_type"] == "docx"
    assert docx_doc["processing_status"] == "indexed"

    txt_up = client.post(
        "/api/documents/upload",
        headers=admin_headers,
        files={"file": ("sla.txt", b"# Support SLA\nPriority tickets receive a response within 2 hours.", "text/plain")},
    )
    assert txt_up.status_code == 201
    assert txt_up.json()["file_type"] == "txt"

    nested_json = (
        b'[{"faq": {"question": "Can I pause my subscription?", "answer": "Yes, pause billing anytime for up to 60 days."}}]'
    )
    json_up = client.post(
        "/api/documents/upload",
        headers=admin_headers,
        files={"file": ("nested_faq.json", nested_json, "application/json")},
    )
    assert json_up.status_code == 201
    json_doc = json_up.json()
    assert json_doc["file_type"] == "json"
    assert json_doc["processing_status"] == "indexed"

    # Status endpoint & file_type/status_filter queries
    st = client.get(f"/api/documents/{json_doc['id']}/status", headers=admin_headers)
    assert st.status_code == 200
    assert st.json()["processing_status"] == "indexed"

    filtered = client.get("/api/documents?file_type=json&status_filter=indexed", headers=admin_headers)
    assert filtered.status_code == 200
    assert [item["id"] for item in filtered.json()] == [json_doc["id"]]

    # Verify original file download restores even after /tmp file deletion
    import uuid as _uuid
    from app.models.entities import Document as DocModel
    from app.database.session import get_session_factory

    with get_session_factory()() as db_sess:
        rec = db_sess.get(DocModel, _uuid.UUID(docx_doc["id"]))
        if rec:
            Path(rec.file_path).unlink(missing_ok=True)
    dl = client.get(f"/api/documents/{docx_doc['id']}/download", headers=admin_headers)
    assert dl.status_code == 200
    assert dl.content == docx_buf.getvalue()

    # Verify chunk metadata fields in ChromaDB
    stored_metas = get_vector_store()._collection.get(where={"document_id": json_doc["id"]}, include=["metadatas"])["metadatas"]
    assert stored_metas
    assert stored_metas[0]["original_filename"] == "nested_faq.json"
    assert stored_metas[0]["file_type"] == "json"
    assert stored_metas[0]["document_name"] == json_doc["title"]
    assert stored_metas[0]["row_number"] == 1

    # RAG answers covered dataset query cleanly and does not hallucinate out-of-scope query
    covered = client.post(
        "/api/chat",
        headers=customer_headers,
        json={"message": "How many months does the hardware warranty cover defects?"},
    )
    assert covered.status_code == 200
    assert len(covered.json()["citations"]) >= 1

    uncovered = client.post(
        "/api/chat",
        headers=customer_headers,
        json={"message": "What is the exact GPS altitude of Jupiter's third moon?"},
    )
    assert uncovered.status_code == 200
    assert uncovered.json()["needs_escalation"] is True
    assert uncovered.json()["citations"] == []
    assert "do not know" in uncovered.json()["assistant_message"]["content"].lower()
    assert "escalate to human support" in uncovered.json()["assistant_message"]["content"].lower()

    unrelated_owner = client.post(
        "/api/chat",
        headers=customer_headers,
        json={"message": "who is the owner of this chatbot"},
    )
    assert unrelated_owner.status_code == 200
    assert unrelated_owner.json()["needs_escalation"] is True
    assert unrelated_owner.json()["citations"] == []
    assert "do not know" in unrelated_owner.json()["assistant_message"]["content"].lower()
    assert "escalate to human support" in unrelated_owner.json()["assistant_message"]["content"].lower()


def test_seed_sample_documents_endpoint(
    client: TestClient,
    admin_headers: dict[str, str],
    customer_headers: dict[str, str],
):
    res = client.post("/api/documents/seed-samples", headers=admin_headers)
    assert res.status_code == 200
    docs = res.json()
    assert len(docs) >= 15
    assert all(d["processing_status"] == "indexed" for d in docs)

    chat = client.post(
        "/api/chat",
        headers=customer_headers,
        json={"message": "How can I request a refund?"},
    )
    assert chat.status_code == 200
    body = chat.json()
    assert body["guardrail_status"] == "passed"
    assert len(body["citations"]) >= 1
    assert "refund" in body["assistant_message"]["content"].lower()
