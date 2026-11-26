"""Retrieval and answer metrics computed from ground-truth labels (no model involved).

Ranking unit: documents. The ranked chunk list is collapsed to documents by first
occurrence, so the labels stay valid across chunking configurations and experiments can
compare chunk sizes fairly. Passage-level "evidence hit" uses verbatim evidence snippets.
"""
from __future__ import annotations

import math
import re
from collections import Counter

from app.retrieval.text import content_terms

KS = (1, 3, 5, 10)


def dedupe_documents(chunk_doc_ids: list[str]) -> list[str]:
    return list(dict.fromkeys(chunk_doc_ids))


def precision_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    return sum(1 for d in ranked[:k] if d in relevant) / k


def recall_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    return sum(1 for d in ranked[:k] if d in relevant) / len(relevant) if relevant else 0.0


def hit_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    return 1.0 if any(d in relevant for d in ranked[:k]) else 0.0


def reciprocal_rank(ranked: list[str], relevant: set[str], k: int = 10) -> float:
    for i, d in enumerate(ranked[:k], start=1):
        if d in relevant:
            return 1.0 / i
    return 0.0


def ndcg_at_k(ranked: list[str], grades: dict[str, float], k: int) -> float:
    """nDCG with exponential gain (2^rel − 1) / log2(i + 1)."""
    dcg = sum((2 ** grades.get(d, 0) - 1) / math.log2(i + 1) for i, d in enumerate(ranked[:k], start=1))
    ideal = sorted(grades.values(), reverse=True)[:k]
    idcg = sum((2**g - 1) / math.log2(i + 1) for i, g in enumerate(ideal, start=1))
    return dcg / idcg if idcg > 0 else 0.0


def first_relevant_rank(ranked: list[str], relevant: set[str]) -> int | None:
    return next((i for i, d in enumerate(ranked, start=1) if d in relevant), None)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower()).strip()


def contains_evidence(chunk_text: str, snippet: str) -> bool:
    c, s = _norm(chunk_text), _norm(snippet)
    if s in c:
        return True
    terms = set(content_terms(snippet))
    return bool(terms) and len(terms & set(content_terms(chunk_text))) / len(terms) >= 0.8


def evidence_hit_at_k(chunk_texts: list[str], evidence: list[str], k: int) -> float:
    if not evidence:
        return 0.0
    return 1.0 if any(contains_evidence(t, e) for t in chunk_texts[:k] for e in evidence) else 0.0


def token_f1(prediction: str, reference: str) -> float:
    """SQuAD-style token F1 between generated and reference answers (deterministic)."""
    p = content_terms(re.sub(r"\[\d+\]", "", prediction))
    r = content_terms(reference)
    if not p or not r:
        return 0.0
    common = sum((Counter(p) & Counter(r)).values())
    if common == 0:
        return 0.0
    prec, rec = common / len(p), common / len(r)
    return 2 * prec * rec / (prec + rec)


def retrieval_metrics(ranked_docs: list[str], grades: dict[str, float], chunk_texts: list[str], evidence: list[str]) -> dict:
    relevant = set(grades)
    m: dict[str, float | int | None] = {}
    for k in KS:
        m[f"precision@{k}"] = precision_at_k(ranked_docs, relevant, k)
        m[f"recall@{k}"] = recall_at_k(ranked_docs, relevant, k)
        m[f"hit@{k}"] = hit_at_k(ranked_docs, relevant, k)
        m[f"ndcg@{k}"] = ndcg_at_k(ranked_docs, grades, k)
    m["mrr@10"] = reciprocal_rank(ranked_docs, relevant, 10)
    m["first_relevant_rank"] = first_relevant_rank(ranked_docs, relevant)
    if evidence:
        for k in (1, 5, 10):
            m[f"evidence_hit@{k}"] = evidence_hit_at_k(chunk_texts, evidence, k)
    return m


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    v = sorted(values)
    idx = (len(v) - 1) * p
    lo, hi = math.floor(idx), math.ceil(idx)
    return v[lo] + (v[hi] - v[lo]) * (idx - lo)


def mean(values: list[float]) -> float | None:
    vals = [x for x in values if x is not None]
    return sum(vals) / len(vals) if vals else None
