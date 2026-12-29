"""Persistent ChromaDB vector store wrapper with PostgreSQL hydration for serverless runtimes."""

from pathlib import Path
from typing import Any

import chromadb

from app.config import IS_VERCEL, get_settings
from app.rag.chunker import DocumentChunk
from app.rag.embeddings import get_embedding_provider


class ChromaVectorStore:
    """Manages persistent ChromaDB collections with PostgreSQL cold-start hydration."""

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

    def _recreate_collection(self) -> None:
        self._client.delete_collection(name=self.collection_name)
        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def _safe_upsert(
        self,
        *,
        ids: list[str],
        documents: list[str],
        metadatas: list[dict[str, Any]],
        embeddings: list[list[float]],
    ) -> None:
        try:
            self._collection.upsert(
                ids=ids,
                documents=documents,
                metadatas=metadatas,
                embeddings=embeddings,
            )
        except Exception as exc:
            if "dimension" in str(exc).lower():
                self._recreate_collection()
                self._collection.upsert(
                    ids=ids,
                    documents=documents,
                    metadatas=metadatas,
                    embeddings=embeddings,
                )
            else:
                raise

    def upsert_chunks(
        self,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]] | None = None,
    ) -> int:
        if not chunks:
            return 0
        texts = [c.text for c in chunks]
        if embeddings is None:
            embedder = get_embedding_provider()
            embeddings = embedder.embed_documents(texts)
        self._safe_upsert(
            ids=[c.chunk_id for c in chunks],
            documents=texts,
            metadatas=[c.metadata for c in chunks],
            embeddings=embeddings,
        )
        return len(chunks)

    def delete_document(self, document_id: str) -> None:
        self._collection.delete(where={"document_id": document_id})

    def sync_from_database(self) -> None:
        """Hydrate ephemeral /tmp ChromaDB from PostgreSQL document_chunks on serverless cold starts."""
        settings = get_settings()
        if not settings.resolved_database_url:
            return
        if self._collection.count() > 0 and not IS_VERCEL:
            return

        try:
            from sqlalchemy import select
            from app.database.session import get_session_factory
            from app.models.entities import Document, DocumentChunkRecord

            SessionLocal = get_session_factory()
            with SessionLocal() as db:
                rows = list(
                    db.scalars(
                        select(DocumentChunkRecord)
                        .join(Document, DocumentChunkRecord.document_id == Document.id)
                        .where(Document.processing_status == "indexed")
                        .order_by(DocumentChunkRecord.document_id, DocumentChunkRecord.chunk_index)
                    )
                )
        except Exception:
            return

        if not rows:
            if IS_VERCEL and self._collection.count() > 0:
                existing_ids = self._collection.get(include=[]).get("ids", [])
                if existing_ids:
                    self._collection.delete(ids=existing_ids)
            return

        db_ids = {r.id for r in rows}
        existing_ids = set(self._collection.get(include=[]).get("ids", []))

        stale_ids = list(existing_ids - db_ids)
        if stale_ids:
            self._collection.delete(ids=stale_ids)

        missing_rows = [r for r in rows if r.id not in existing_ids and r.embedding]
        if missing_rows:
            self._safe_upsert(
                ids=[r.id for r in missing_rows],
                documents=[r.text for r in missing_rows],
                metadatas=[r.chunk_metadata for r in missing_rows],
                embeddings=[[float(x) for x in r.embedding] for r in missing_rows],
            )

    def query(
        self,
        query_text: str,
        *,
        top_k: int = 4,
        where: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        self.sync_from_database()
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
