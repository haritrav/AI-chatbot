"""Semantic retrieval with relevance threshold filtering and lexical reranking."""

from dataclasses import dataclass
import re
from typing import Any

from app.config import get_settings
from app.guardrails.input_guard import strip_indirect_injection_lines
from app.rag.vector_store import get_vector_store


TOKEN_RE = re.compile(r"[a-z0-9]{2,}")
STOP_WORDS = {
    "the", "and", "for", "with", "that", "this", "from", "your", "have", "can",
    "how", "what", "when", "where", "who", "why", "are", "you", "about", "into",
    "please", "help", "could", "would", "should", "does", "did", "is", "to", "of",
    "policy", "policies", "support", "company", "information", "question",
}


@dataclass
class RetrievedChunk:
    document_id: str
    title: str
    section_heading: str | None
    page_number: int | None
    source_url: str | None
    chunk_id: str
    text: str
    score: float
    indirect_injection_sanitized: bool = False


def _extract_query_tokens(query: str) -> set[str]:
    return {t for t in TOKEN_RE.findall(query.lower()) if t not in STOP_WORDS}


def _lexical_overlap_score(query: str, text: str) -> float:
    q_tokens = _extract_query_tokens(query)
    if not q_tokens:
        return 0.0
    t_tokens = set(TOKEN_RE.findall(text.lower()))
    overlap = len(q_tokens & t_tokens)
    return overlap / len(q_tokens)


class KnowledgeRetriever:
    """Retrieves and reranks relevant chunks above a configured relevance threshold."""

    def retrieve(
        self,
        query: str,
        *,
        top_k: int | None = None,
        min_score: float | None = None,
        where: dict[str, Any] | None = None,
        rerank: bool = True,
    ) -> list[RetrievedChunk]:
        settings = get_settings()
        k = top_k or settings.RAG_TOP_K
        threshold = min_score if min_score is not None else settings.RAG_MIN_RELEVANCE_SCORE

        store = get_vector_store()
        # Fetch slightly more candidates before threshold filtering & reranking
        candidates = store.query(query, top_k=max(k * 2, 6), where=where)
        if not candidates:
            return []

        scored: list[RetrievedChunk] = []
        has_meaningful_terms = bool(_extract_query_tokens(query))
        for item in candidates:
            meta = item["metadata"]
            semantic_score = item["score"]
            lexical_score = _lexical_overlap_score(query, item["text"]) if rerank else 0.0
            # Dense embeddings (e.g. Gemini 3072-dim) often yield ~0.50-0.70 cosine similarity
            # on completely unrelated questions; require keyword overlap unless semantic match is strong.
            if rerank and has_meaningful_terms and lexical_score == 0.0 and semantic_score < 0.78:
                continue
            combined = round((0.75 * semantic_score) + (0.25 * lexical_score), 4) if rerank else semantic_score
            if combined < threshold:
                continue
            raw_page = meta.get("page_number")
            page_num = int(raw_page) if isinstance(raw_page, (int, float)) and int(raw_page) > 0 else None
            safe_text, indirect_detected = strip_indirect_injection_lines(item["text"])
            scored.append(
                RetrievedChunk(
                    document_id=str(meta.get("document_id", "")),
                    title=str(meta.get("document_title", "Knowledge Base Document")),
                    section_heading=meta.get("section_heading") or None,
                    page_number=page_num,
                    source_url=meta.get("source_url") or None,
                    chunk_id=str(meta.get("chunk_id", "")),
                    text=safe_text,
                    score=combined,
                    indirect_injection_sanitized=indirect_detected,
                )
            )

        scored.sort(key=lambda c: c.score, reverse=True)
        return scored[:k]


retriever = KnowledgeRetriever()
