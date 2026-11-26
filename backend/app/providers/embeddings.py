"""Embedding providers."""
from __future__ import annotations

import hashlib
import re
import threading
from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

import numpy as np

from app.config import get_settings
from app.core.errors import ProviderUnavailable
from app.providers.catalog import EMBEDDING_MODELS


@dataclass
class EmbeddingResult:
    vectors: list[list[float]]
    tokens: int = 0


class EmbeddingProvider(Protocol):
    name: str
    model: str
    dim: int

    def embed_documents(self, texts: list[str]) -> EmbeddingResult: ...
    def embed_query(self, text: str) -> EmbeddingResult: ...


def _normalize(m: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(m, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return m / n


class HashEmbedding:
    """Deterministic signed feature hashing of word unigrams/bigrams + char trigrams.

    Not semantic. Used as a fast, dependency-free baseline and in unit tests.
    """

    name = "hash"

    def __init__(self, model: str = "feature-hash-v1", dim: int = 384):
        self.model, self.dim = model, dim

    def _vec(self, text: str) -> np.ndarray:
        v = np.zeros(self.dim, dtype=np.float32)
        words = re.findall(r"[a-z0-9]+", text.lower())
        feats = words + [f"{a}_{b}" for a, b in zip(words, words[1:])]
        for w in words:
            p = f"#{w}#"
            feats += [p[i : i + 3] for i in range(len(p) - 2)]
        for f in feats:
            h = int.from_bytes(hashlib.blake2b(f.encode(), digest_size=8).digest(), "little")
            v[h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
        return v

    def embed_documents(self, texts: list[str]) -> EmbeddingResult:
        if not texts:
            return EmbeddingResult([])
        return EmbeddingResult(_normalize(np.stack([self._vec(t) for t in texts])).tolist())

    def embed_query(self, text: str) -> EmbeddingResult:
        return self.embed_documents([text])


_model_lock = threading.Lock()


@lru_cache(maxsize=4)
def _fastembed_model(model: str):
    from fastembed import TextEmbedding

    with _model_lock:
        return TextEmbedding(model, cache_dir=str(get_settings().model_cache_dir))


class LocalEmbedding:
    """ONNX sentence-embedding models via fastembed (CPU, no API key)."""

    name = "local"

    def __init__(self, model: str, dim: int):
        self.model, self.dim = model, dim

    def embed_documents(self, texts: list[str]) -> EmbeddingResult:
        if not texts:
            return EmbeddingResult([])
        m = _fastembed_model(self.model)
        return EmbeddingResult([v.tolist() for v in m.passage_embed(texts, batch_size=32)])

    def embed_query(self, text: str) -> EmbeddingResult:
        m = _fastembed_model(self.model)
        return EmbeddingResult([next(iter(m.query_embed(text))).tolist()])


class OpenAIEmbedding:
    name = "openai"

    def __init__(self, model: str, dim: int):
        key = get_settings().openai_api_key
        if not key:
            raise ProviderUnavailable("OpenAI embeddings require OPENAI_API_KEY")
        from openai import OpenAI

        self.client = OpenAI(api_key=key, timeout=60)
        self.model, self.dim = model, dim

    def _embed(self, texts: list[str]) -> EmbeddingResult:
        vectors, tokens = [], 0
        for i in range(0, len(texts), 256):
            r = self.client.embeddings.create(model=self.model, input=texts[i : i + 256], dimensions=self.dim)
            vectors += [d.embedding for d in r.data]
            tokens += r.usage.total_tokens
        return EmbeddingResult(vectors, tokens)

    def embed_documents(self, texts: list[str]) -> EmbeddingResult:
        return self._embed(texts) if texts else EmbeddingResult([])

    def embed_query(self, text: str) -> EmbeddingResult:
        return self._embed([text])


def model_dim(provider: str, model: str) -> int:
    for m in EMBEDDING_MODELS.get(provider, []):
        if m["model"] == model:
            return m["dim"]
    raise ProviderUnavailable(f"Unknown embedding model {provider}:{model}")


def get_embedder(provider: str, model: str) -> EmbeddingProvider:
    dim = model_dim(provider, model)
    if provider == "hash":
        return HashEmbedding(model, dim)
    if provider == "local":
        return LocalEmbedding(model, dim)
    if provider == "openai":
        return OpenAIEmbedding(model, dim)
    raise ProviderUnavailable(f"Unknown embedding provider '{provider}'")
