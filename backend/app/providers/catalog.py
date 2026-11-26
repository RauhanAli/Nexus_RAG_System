"""Provider catalog: what exists, what it needs, and whether it is configured *right now*.

The UI renders this directly, so a provider without credentials is shown as unconfigured
instead of pretending to work.
"""
from app.config import get_settings

# Estimated list prices (USD per 1M tokens). Used only for *estimated* cost reporting.
PRICING: dict[str, tuple[float, float]] = {
    "openai:text-embedding-3-small": (0.02, 0.0),
    "openai:text-embedding-3-large": (0.13, 0.0),
    "openai:gpt-4.1-mini": (0.40, 1.60),
    "openai:gpt-4.1": (2.00, 8.00),
}

EMBEDDING_MODELS = {
    "local": [
        {"model": "BAAI/bge-small-en-v1.5", "dim": 384, "note": "ONNX, runs on CPU via fastembed"},
        {"model": "sentence-transformers/all-MiniLM-L6-v2", "dim": 384, "note": "ONNX, runs on CPU via fastembed"},
        {"model": "BAAI/bge-base-en-v1.5", "dim": 768, "note": "ONNX, larger and slower"},
    ],
    "openai": [
        {"model": "text-embedding-3-small", "dim": 1536, "note": "Requires OPENAI_API_KEY"},
        {"model": "text-embedding-3-large", "dim": 1536, "note": "Requested at 1536 dims (Matryoshka) to stay HNSW-indexable"},
    ],
    "hash": [
        {"model": "feature-hash-v1", "dim": 384, "note": "Deterministic lexical hashing. Baseline / tests only; not semantic."},
    ],
}

RERANK_MODELS = {
    "none": [],
    "local": [{"model": "Xenova/ms-marco-MiniLM-L-6-v2", "note": "Cross-encoder, ONNX on CPU"}],
    "cohere": [{"model": "rerank-v3.5", "note": "Requires COHERE_API_KEY"}],
}

GENERATION_MODELS = {
    "extractive": [{"model": "extractive-v1", "note": "Offline. Selects cited sentences from evidence; not an LLM."}],
    "openai": [{"model": "gpt-4.1-mini", "note": "Requires OPENAI_API_KEY"}, {"model": "gpt-4.1", "note": "Requires OPENAI_API_KEY"}],
}


def provider_status() -> dict[str, dict]:
    s = get_settings()
    return {
        "local": {"configured": True, "kind": ["embedding", "rerank"], "detail": "Local ONNX models (downloaded on first use)"},
        "hash": {"configured": True, "kind": ["embedding"], "detail": "Deterministic test embedder"},
        "extractive": {"configured": True, "kind": ["generation"], "detail": "Offline extractive answer composer"},
        "openai": {"configured": bool(s.openai_api_key), "kind": ["embedding", "generation", "judge"], "detail": "Set OPENAI_API_KEY"},
        "cohere": {"configured": bool(s.cohere_api_key), "kind": ["rerank"], "detail": "Set COHERE_API_KEY"},
        "none": {"configured": True, "kind": ["rerank"], "detail": "Reranking disabled"},
    }


def is_configured(provider: str) -> bool:
    return provider_status().get(provider, {}).get("configured", False)


def estimate_cost(provider: str, model: str, prompt_tokens: int, completion_tokens: int = 0) -> float:
    inp, out = PRICING.get(f"{provider}:{model}", (0.0, 0.0))
    return round(prompt_tokens / 1e6 * inp + completion_tokens / 1e6 * out, 6)
