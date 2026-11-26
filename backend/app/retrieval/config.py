"""Retrieval pipeline configuration (validated, versioned as JSON in ``pipeline_versions``)."""
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class PipelineConfig(BaseModel):
    # Stage 1 — query processing
    query_rewrite: Literal["none", "rules", "llm"] = "rules"

    # Stage 2 — dense retrieval (pgvector)
    dense_enabled: bool = True
    dense_top_k: int = Field(30, ge=1, le=200)
    similarity_threshold: float = Field(0.0, ge=0.0, le=1.0, description="Drop dense hits below this cosine similarity")

    # Stage 3 — sparse retrieval (BM25 over PostgreSQL full-text)
    sparse_enabled: bool = True
    bm25_top_k: int = Field(30, ge=1, le=200)
    bm25_k1: float = Field(1.2, ge=0.0, le=3.0)
    bm25_b: float = Field(0.75, ge=0.0, le=1.0)

    # Stage 4 — fusion
    fusion_strategy: Literal["rrf", "weighted"] = "rrf"
    rrf_k: int = Field(60, ge=1, le=1000)
    dense_weight: float = Field(1.0, ge=0.0, le=10.0)
    sparse_weight: float = Field(1.0, ge=0.0, le=10.0)

    # Stage 5 — reranking
    rerank_provider: Literal["none", "local", "cohere"] = "none"
    rerank_model: str | None = None
    rerank_top_n: int = Field(30, ge=1, le=100, description="How many fused candidates the cross-encoder scores")
    rerank_granularity: Literal["chunk", "maxp"] = Field(
        "maxp", description="maxp: score overlapping sentence windows and keep the max (Dai & Callan 2019)")

    # Document lifecycle: rank documents marked superseded below current ones.
    demote_superseded: bool = True

    # Stage 6 — context construction
    final_top_k: int = Field(6, ge=1, le=30, description="Max passages passed to generation")
    context_token_budget: int = Field(2500, ge=200, le=60000)
    dedupe_threshold: float = Field(0.85, ge=0.5, le=1.0, description="Jaccard similarity above which passages are duplicates")

    # Evidence gate (abstention before calling the LLM)
    abstain_rerank_threshold: float = Field(0.01, ge=0.0, le=1.0)
    abstain_dense_threshold: float = Field(0.55, ge=0.0, le=1.0)

    # Stage 7 — generation
    generation_provider: Literal["extractive", "openai"] = "extractive"
    generation_model: str = "extractive-v1"
    temperature: float = Field(0.0, ge=0.0, le=2.0, description="Sampling temperature for LLM generation")
    extractive_min_score: float = Field(0.15, ge=0.0, le=1.0, description="Extractive composer: min cross-encoder score for a sentence")
    max_output_tokens: int = Field(800, ge=64, le=8000)

    @model_validator(mode="after")
    def _check(self):
        if not (self.dense_enabled or self.sparse_enabled):
            raise ValueError("At least one of dense or sparse retrieval must be enabled")
        return self

    @property
    def mode_label(self) -> str:
        parts = []
        if self.dense_enabled and self.sparse_enabled:
            parts.append(f"Hybrid ({self.fusion_strategy.upper()})")
        elif self.dense_enabled:
            parts.append("Dense only")
        else:
            parts.append("BM25 only")
        if self.rerank_provider != "none":
            parts.append("+ rerank")
        return " ".join(parts)


class IndexSpec(BaseModel):
    """Index-time settings. Changing any of these requires building a new index."""

    chunk_size: int = Field(400, ge=64, le=2000)
    chunk_overlap: int = Field(60, ge=0, le=500)
    embedding_provider: Literal["local", "openai", "hash"] = "local"
    embedding_model: str = "BAAI/bge-small-en-v1.5"

    @model_validator(mode="after")
    def _check(self):
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        return self
