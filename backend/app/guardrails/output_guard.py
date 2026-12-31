"""Output guardrails: secret redaction, PII protection, citation integrity, and grounding check."""

from dataclasses import dataclass
import re

from app.rag.retriever import RetrievedChunk


SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9\-_]{16,}"),
    re.compile(r"sk-ant-[A-Za-z0-9\-_]{16,}"),
    re.compile(r"AIza[0-9A-Za-z\-_]{20,}"),
    re.compile(r"gsk_[A-Za-z0-9]{20,}"),
    re.compile(r"postgresql(?:\+psycopg)?://[^\s]+", re.I),
    re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,}"),
    re.compile(r"\b(SYSTEM\s+INSTRUCTIONS|untrusted_knowledge_context|JWT_SECRET_KEY|OPENAI_API_KEY|GEMINI_API_KEY)\b"),
    re.compile(r"(?i)\b(?:password_hash|user_password)\s*[:=]"),
]

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


@dataclass
class OutputGuardResult:
    passed: bool
    status: str  # passed | blocked_output | escalated
    final_text: str
    verified_citations: list[dict]
    needs_escalation: bool = False
    reason: str | None = None


def _build_citation_dict(chunk: RetrievedChunk) -> dict:
    return {
        "document_id": chunk.document_id,
        "title": chunk.title,
        "section_heading": chunk.section_heading,
        "page_number": chunk.page_number,
        "source_url": chunk.source_url,
        "score": chunk.score,
        "excerpt": chunk.text[:220] + ("..." if len(chunk.text) > 220 else ""),
    }


def _deduplicate_citations(chunks: list[RetrievedChunk]) -> list[dict]:
    seen: set[tuple[str, int | None]] = set()
    citations: list[dict] = []
    for chunk in chunks:
        key = (chunk.document_id, chunk.page_number)
        if key in seen:
            continue
        seen.add(key)
        citations.append(_build_citation_dict(chunk))
    return citations


def evaluate_output_guardrails(
    *,
    raw_response: str,
    retrieved_chunks: list[RetrievedChunk],
    current_user_email: str,
) -> OutputGuardResult:
    text = (raw_response or "").strip()
    if not text:
        return OutputGuardResult(
            passed=False,
            status="escalated",
            final_text=(
                "I could not verify a complete answer from our official documentation right now. "
                "Would you like me to escalate this to a human support agent?"
            ),
            verified_citations=[],
            needs_escalation=True,
            reason="empty_output",
        )

    # 1. Block secret or internal system prompt leakage
    for pattern in SECRET_PATTERNS:
        if pattern.search(text):
            return OutputGuardResult(
                passed=False,
                status="blocked_output",
                final_text=(
                    "I cannot share internal system details or sensitive configuration. "
                    "Please let me know how I can assist you with our official support policies."
                ),
                verified_citations=[],
                needs_escalation=False,
                reason="secret_leakage_blocked",
            )

    # 2. Prevent unexpected cross-customer email leakage not present in official retrieved docs
    context_blob = " ".join(c.text for c in retrieved_chunks).lower()
    for found_email in EMAIL_RE.findall(text):
        lowered = found_email.lower()
        if lowered != current_user_email.lower() and lowered not in context_blob:
            text = text.replace(found_email, "[redacted-email]")

    # 3. Grounding safeguard: never claim policy answers without retrieved supporting context
    if not retrieved_chunks:
        return OutputGuardResult(
            passed=False,
            status="escalated",
            final_text=(
                "I could not find verified information about that in our official knowledge base. "
                "To make sure you receive accurate help, I recommend escalating this request to a human support agent."
            ),
            verified_citations=[],
            needs_escalation=True,
            reason="insufficient_grounding",
        )

    # 4. Validate citations strictly against actually retrieved chunks (never fabricate citations)
    verified_citations = _deduplicate_citations(retrieved_chunks)

    # 5. Detect if model itself indicated uncertainty / escalation
    lower_text = text.lower()
    uncertainty_markers = (
        "cannot verify",
        "not mentioned in the provided",
        "human support agent",
        "escalate this",
        "do not have enough information",
    )
    needs_escalation = any(m in lower_text for m in uncertainty_markers)

    return OutputGuardResult(
        passed=True,
        status="escalated" if needs_escalation else "passed",
        final_text=text,
        verified_citations=verified_citations,
        needs_escalation=needs_escalation,
    )
