"""Persistent ChromaDB vector store wrapper with metadata filtering and document cleanup."""

from pathlib import Path
from typing import Any

import chromadb

from app.config import get_settings
from app.rag.chunker import DocumentChunk
from app.rag.embeddings import get_embedding_provider


class ChromaVectorStore:
    """Manages persistent ChromaDB collections for knowledge-base chunks."""

    def __init__(self, persist_directory: str | None = None, collection_name: str | None = None) -> None:
        settings = get_settings()
        self.persist_directory = persist_directory or settings.CHROMA_PERSIST_DIRECTORY
        self.collection_name = collection_name or settings.CHROMA_COLLECTION_NAME
        Path(self.persist_directory).mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=self.persist_directory)
        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def upsert_chunks(self, chunks: list[DocumentChunk]) -> int:
        if not chunks:
            return 0
        embedder = get_embedding_provider()
        texts = [c.text for c in chunks]
        embeddings = embedder.embed_documents(texts)
        self._collection.upsert(
            ids=[c.chunk_id for c in chunks],
            documents=texts,
            metadatas=[c.metadata for c in chunks],
            embeddings=embeddings,
        )
        return len(chunks)

    def delete_document(self, document_id: str) -> None:
        self._collection.delete(where={"document_id": document_id})

    def query(
        self,
        query_text: str,
        *,
        top_k: int = 4,
        where: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        count = self._collection.count()
        if count == 0:
            return []

        embedder = get_embedding_provider()
        query_embedding = embedder.embed_query(query_text)
        n_results = min(top_k, count)

        kwargs: dict[str, Any] = {
            "query_embeddings": [query_embedding],
            "n_results": n_results,
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where

        raw = self._collection.query(**kwargs)
        docs = raw.get("documents", [[]])[0]
        metas = raw.get("metadatas", [[]])[0]
        dists = raw.get("distances", [[]])[0]

        results: list[dict[str, Any]] = []
        for doc_text, meta, dist in zip(docs, metas, dists):
            # Cosine distance in Chroma is in [0, 2]; convert to similarity in [0, 1]
            similarity = max(0.0, min(1.0, 1.0 - float(dist)))
            results.append(
                {
                    "text": doc_text,
                    "metadata": meta or {},
                    "distance": float(dist),
                    "score": round(similarity, 4),
                }
            )
        return results

    def count(self) -> int:
        return self._collection.count()


_vector_store: ChromaVectorStore | None = None


def get_vector_store() -> ChromaVectorStore:
    global _vector_store
    if _vector_store is None:
        _vector_store = ChromaVectorStore()
    return _vector_store


def reset_vector_store() -> None:
    global _vector_store
    _vector_store = None
