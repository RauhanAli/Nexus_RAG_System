"""Cross-encoder reranking providers."""
from __future__ import annotations

import math
import threading
from functools import lru_cache
from typing import Protocol

from app.config import get_settings
from app.core.errors import ProviderUnavailable


class Reranker(Protocol):
    name: str
    model: str

    def score(self, query: str, passages: list[str]) -> list[float]: ...


def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


_lock = threading.Lock()


@lru_cache(maxsize=2)
def _cross_encoder(model: str):
    from fastembed.rerank.cross_encoder import TextCrossEncoder

    with _lock:
        return TextCrossEncoder(model, cache_dir=str(get_settings().model_cache_dir))


class LocalCrossEncoder:
    """MS MARCO MiniLM cross-encoder. Returns relevance probabilities (sigmoid of logits)."""

    name = "local"

    def __init__(self, model: str = "Xenova/ms-marco-MiniLM-L-6-v2"):
        self.model = model

    def score(self, query: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        return [sigmoid(float(s)) for s in _cross_encoder(self.model).rerank(query, passages, batch_size=32)]


class CohereReranker:
    name = "cohere"

    def __init__(self, model: str = "rerank-v3.5"):
        self.key = get_settings().cohere_api_key
        if not self.key:
            raise ProviderUnavailable("Cohere reranking requires COHERE_API_KEY")
        self.model = model

    def score(self, query: str, passages: list[str]) -> list[float]:
        import httpx

        r = httpx.post(
            "https://api.cohere.com/v2/rerank",
            headers={"Authorization": f"Bearer {self.key}"},
            json={"model": self.model, "query": query, "documents": passages},
            timeout=30,
        )
        r.raise_for_status()
        scores = [0.0] * len(passages)
        for item in r.json()["results"]:
            scores[item["index"]] = float(item["relevance_score"])
        return scores


def get_reranker(provider: str, model: str | None) -> Reranker | None:
    if provider in ("none", "", None):
        return None
    if provider == "local":
        return LocalCrossEncoder(model or "Xenova/ms-marco-MiniLM-L-6-v2")
    if provider == "cohere":
        return CohereReranker(model or "rerank-v3.5")
    raise ProviderUnavailable(f"Unknown rerank provider '{provider}'")
