import math

import pytest

from app.evaluation import metrics as M

RANKED = ["d3", "d1", "d7", "d2", "d9"]
REL = {"d1", "d2"}


def test_precision_recall_hit():
    assert M.precision_at_k(RANKED, REL, 1) == 0.0
    assert M.precision_at_k(RANKED, REL, 5) == pytest.approx(2 / 5)
    assert M.recall_at_k(RANKED, REL, 2) == pytest.approx(0.5)
    assert M.recall_at_k(RANKED, REL, 5) == pytest.approx(1.0)
    assert M.hit_at_k(RANKED, REL, 1) == 0.0 and M.hit_at_k(RANKED, REL, 2) == 1.0
    assert M.recall_at_k(RANKED, set(), 5) == 0.0


def test_mrr():
    assert M.reciprocal_rank(RANKED, REL) == pytest.approx(0.5)
    assert M.reciprocal_rank(RANKED, {"zz"}) == 0.0
    assert M.reciprocal_rank(RANKED, {"d9"}, k=4) == 0.0


def test_ndcg_graded_known_value():
    grades = {"d1": 3, "d2": 1}
    dcg = (2**3 - 1) / math.log2(3) + (2**1 - 1) / math.log2(5)
    idcg = (2**3 - 1) / math.log2(2) + (2**1 - 1) / math.log2(3)
    assert M.ndcg_at_k(RANKED, grades, 5) == pytest.approx(dcg / idcg)
    assert M.ndcg_at_k(["d1", "d2"], grades, 2) == pytest.approx(1.0)
    assert M.ndcg_at_k(RANKED, {}, 5) == 0.0


def test_dedupe_documents_preserves_first_occurrence():
    assert M.dedupe_documents(["a", "b", "a", "c", "b"]) == ["a", "b", "c"]


def test_evidence_hit_whitespace_insensitive():
    chunks = ["Intro.", "Passwords must be  at least\n14 characters long."]
    assert M.evidence_hit_at_k(chunks, ["Passwords must be at least 14 characters"], 2) == 1.0
    assert M.evidence_hit_at_k(chunks, ["Passwords must be at least 14 characters"], 1) == 0.0


def test_token_f1():
    assert M.token_f1("25 days of paid vacation [1]", "Employees get 25 days of paid vacation") > 0.7
    assert M.token_f1("unrelated words", "25 days vacation") == 0.0


def test_percentile():
    assert M.percentile([1, 2, 3, 4, 5], 0.5) == 3
    assert M.percentile([10, 20], 0.95) == pytest.approx(19.5)
    assert M.percentile([], 0.95) == 0.0
