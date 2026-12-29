"""Configurable embedding provider (OpenAI API or local ONNX / injected provider)."""

from abc import ABC, abstractmethod
import hashlib
import math
import os
from typing import Sequence

from openai import OpenAI

from app.config import ConfigurationError, get_settings


class EmbeddingProvider(ABC):
    @abstractmethod
    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        ...

    @abstractmethod
    def embed_query(self, text: str) -> list[float]:
        ...


class OpenAIEmbeddingProvider(EmbeddingProvider):
    """Generates embeddings using OpenAI or OpenAI-compatible (e.g. Gemini) embeddings APIs."""

    def __init__(self, api_key: str, model: str, base_url: str | None = None, batch_size: int = 50) -> None:
        if not api_key.strip():
            raise ConfigurationError(
                "An API key is required for remote embedding generation."
            )
        self.client = OpenAI(
            api_key=api_key,
            base_url=base_url.strip() if base_url and base_url.strip() else None,
            timeout=30.0,
        )
        self.model = model
        self.batch_size = batch_size

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        items = list(texts)
        vectors: list[list[float]] = []
        for idx in range(0, len(items), self.batch_size):
            batch = items[idx : idx + self.batch_size]
            response = self.client.embeddings.create(model=self.model, input=batch)
            vectors.extend(item.embedding for item in response.data)
        return vectors

    def embed_query(self, text: str) -> list[float]:
        response = self.client.embeddings.create(model=self.model, input=[text])
        return response.data[0].embedding


class LocalOnnxEmbeddingProvider(EmbeddingProvider):
    """Uses ChromaDB's built-in lightweight ONNX all-MiniLM-L6-v2 embedder."""

    def __init__(self) -> None:
        if os.getenv("VERCEL"):
            os.environ.setdefault("HOME", "/tmp")
            os.environ.setdefault("XDG_CACHE_HOME", "/tmp/.cache")
        from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

        self._fn = DefaultEmbeddingFunction()

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        return [list(map(float, vec)) for vec in self._fn(list(texts))]

    def embed_query(self, text: str) -> list[float]:
        return list(map(float, self._fn([text])[0]))


class DeterministicTestEmbeddingProvider(EmbeddingProvider):
    """Deterministic lexical-hash embedding provider used only when explicitly injected in tests."""

    def __init__(self, dim: int = 128) -> None:
        self.dim = dim

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        tokens = [t.strip(".,!?;:\"'()[]{}").lower() for t in text.split()]
        for tok in tokens:
            if not tok:
                continue
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % self.dim
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vec[idx] += sign
            # Also add character trigram hashes for partial/morphological matching
            for i in range(max(0, len(tok) - 2)):
                tri = tok[i : i + 3]
                td = hashlib.md5(tri.encode("utf-8")).digest()
                tidx = int.from_bytes(td[:4], "big") % self.dim
                vec[tidx] += 0.35
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


_custom_provider: EmbeddingProvider | None = None


def set_embedding_provider(provider: EmbeddingProvider | None) -> None:
    """Override active embedding provider (used by automated test suites)."""
    global _custom_provider
    _custom_provider = provider


def get_embedding_provider() -> EmbeddingProvider:
    if _custom_provider is not None:
        return _custom_provider

    settings = get_settings()
    model = settings.EMBEDDING_MODEL.strip()
    if model.startswith("gemini-embedding-"):
        if not settings.GEMINI_API_KEY.strip():
            raise ConfigurationError(
                "GEMINI_API_KEY is required when using a Gemini embedding model."
            )
        return OpenAIEmbeddingProvider(
            api_key=settings.GEMINI_API_KEY,
            model=model,
            base_url=settings.GEMINI_BASE_URL,
        )
    if model.startswith("text-embedding-"):
        if model == "text-embedding-004" and settings.GEMINI_API_KEY.strip():
            return OpenAIEmbeddingProvider(
                api_key=settings.GEMINI_API_KEY,
                model=model,
                base_url=settings.GEMINI_BASE_URL,
            )
        if not settings.OPENAI_API_KEY.strip():
            raise ConfigurationError(
                "OPENAI_API_KEY is required when using an OpenAI embedding model."
            )
        return OpenAIEmbeddingProvider(
            api_key=settings.OPENAI_API_KEY,
            model=model,
            base_url=settings.OPENAI_BASE_URL or None,
        )
    if model in {"local", "all-MiniLM-L6-v2", "onnx"}:
        return LocalOnnxEmbeddingProvider()
    raise ConfigurationError(
        f"Unsupported EMBEDDING_MODEL '{model}'. Use 'gemini-embedding-001' (free Gemini tier), 'text-embedding-3-small' (OpenAI), or 'all-MiniLM-L6-v2' (local ONNX)."
    )
