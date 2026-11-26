import uuid

import pytest

from app.retrieval.engine import Candidate, rerank_scores, windows
from app.retrieval.fusion import rrf, weighted

A, B, C, D = (uuid.UUID(int=i) for i in range(1, 5))


def test_rrf_formula():
    fused = rrf([([A, B, C], 1.0), ([C, A, D], 1.0)], k=60)
    scores = {f.chunk_id: f.score for f in fused}
    assert scores[A] == pytest.approx(1 / 61 + 1 / 62)
    assert scores[C] == pytest.approx(1 / 63 + 1 / 61)
    assert scores[D] == pytest.approx(1 / 63)
    assert [f.chunk_id for f in fused][:2] == [A, C]
    assert [f.rank for f in fused] == [1, 2, 3, 4]


def test_rrf_weights_and_k():
    fused = rrf([([A], 2.0), ([B], 1.0)], k=1)
    assert fused[0].chunk_id == A and fused[0].score == pytest.approx(1.0)


def test_rrf_empty_lists():
    assert rrf([([], 1.0), ([], 1.0)]) == []


def test_weighted_minmax_fusion():
    fused = weighted([({A: 0.9, B: 0.5}, 1.0), ({B: 12.0, C: 2.0}, 1.0)])
    scores = {f.chunk_id: f.score for f in fused}
    assert scores[A] == pytest.approx(1.0) and scores[B] == pytest.approx(1.0) and scores[C] == pytest.approx(0.0)


class FakeReranker:
    name, model = "fake", "fake"

    def score(self, query, passages):
        return [1.0 if "needle" in p else 0.1 for p in passages]


def _cand(text):
    return Candidate(chunk_id=str(uuid.uuid4()), document_id="d", document_title="T", source_type="md", text=text,
                     context_header="T", ordinal=0, page_start=None, page_end=None, section=None, document_date=None)


def test_maxp_finds_relevant_window_in_long_chunk():
    long = " ".join(f"Filler sentence number {i}." for i in range(20)) + " The needle is here. " + "More filler. " * 5
    cands = [_cand(long), _cand("Short irrelevant passage.")]
    chunk_scores, n1 = rerank_scores(FakeReranker(), "q", cands, "chunk")
    maxp_scores, n2 = rerank_scores(FakeReranker(), "q", cands, "maxp")
    assert maxp_scores[0] == 1.0 and maxp_scores[1] == 0.1
    assert n2 > n1


def test_windows_cover_all_sentences():
    text = "A one. B two. C three. D four. E five. F six."
    ws = windows(text, size=3, stride=2)
    for s in ["A one.", "F six."]:
        assert any(s in w for w in ws)


def test_rrf_ties_do_not_depend_on_chunk_ids():
    import uuid

    from app.retrieval.fusion import rrf

    for _ in range(20):
        a, b, c = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        # a is dense #1, b is BM25 #1: identical RRF scores. Dense list comes first, so a wins.
        out = rrf([([a, c], 1.0), ([b, c], 1.0)], k=60)
        assert out[0].chunk_id == c  # in both lists
        assert [f.chunk_id for f in out[1:]] == [a, b]
