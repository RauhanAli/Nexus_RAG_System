"""Stage 4 — result fusion.

Reciprocal Rank Fusion (Cormack et al., 2009):  RRF(d) = Σ_r  w_r / (k + rank_r(d))
Rank-based, so it needs no score calibration between cosine similarity and BM25 — the
main reason it is the default. ``weighted`` (min-max normalised convex combination) is
provided as the comparison baseline.
"""
import uuid
from dataclasses import dataclass


@dataclass
class Fused:
    chunk_id: uuid.UUID
    score: float
    rank: int


def rrf(rankings: list[tuple[list[uuid.UUID], float]], k: int = 60) -> list[Fused]:
    scores: dict[uuid.UUID, float] = {}
    # Exact ties (e.g. dense #1 vs BM25 #1) are broken by the best individual rank, then by
    # retriever order, so results do not depend on randomly generated chunk ids.
    best: dict[uuid.UUID, tuple[int, int]] = {}
    for li, (ids, weight) in enumerate(rankings):
        for rank, cid in enumerate(ids, start=1):
            scores[cid] = scores.get(cid, 0.0) + weight / (k + rank)
            best[cid] = min(best.get(cid, (rank, li)), (rank, li))
    ordered = sorted(scores.items(), key=lambda kv: (-round(kv[1], 12), best[kv[0]], str(kv[0])))
    return [Fused(cid, round(s, 8), i + 1) for i, (cid, s) in enumerate(ordered)]


def weighted(lists: list[tuple[dict[uuid.UUID, float], float]]) -> list[Fused]:
    scores: dict[uuid.UUID, float] = {}
    for raw, weight in lists:
        if not raw:
            continue
        lo, hi = min(raw.values()), max(raw.values())
        span = hi - lo
        for cid, s in raw.items():
            norm = 1.0 if span == 0 else (s - lo) / span
            scores[cid] = scores.get(cid, 0.0) + weight * norm
    ordered = sorted(scores.items(), key=lambda kv: (-kv[1], str(kv[0])))
    return [Fused(cid, round(s, 8), i + 1) for i, (cid, s) in enumerate(ordered)]
