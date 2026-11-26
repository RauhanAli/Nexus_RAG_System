import uuid

from app.generation.citations import resolve
from app.generation.prompts import build_user_prompt
from app.retrieval.engine import Candidate


def _p(marker, text, title="Doc"):
    return Candidate(chunk_id=str(uuid.uuid4()), document_id=str(uuid.uuid4()), document_title=title, source_type="md", text=text,
                     context_header=title, ordinal=0, page_start=2, page_end=2, section="S", document_date="2026-01-01",
                     in_context=True, context_marker=marker)


PASSAGES = [_p(1, "Employees receive 25 days of paid vacation per year."), _p(2, "Laptops must use full-disk encryption.")]


def test_valid_citations_resolve_to_real_chunk_ids():
    ans = resolve("Employees receive 25 days of paid vacation per year [1].", PASSAGES)
    assert not ans.abstained
    assert ans.citations[0]["chunk_id"] == PASSAGES[0].chunk_id
    assert ans.citations[0]["page_start"] == 2
    assert ans.sentences[0]["support"] == "supported"
    assert ans.grounding["status"] == "grounded"


def test_fabricated_citation_markers_are_removed():
    ans = resolve("Employees receive 25 days of vacation [1][7]. Laptops are encrypted [2, 9].", PASSAGES)
    assert ans.invalid_citations == [7, 9]
    assert "[7]" not in ans.text and "[9]" not in ans.text
    assert {c["marker"] for c in ans.citations} == {1, 2}


def test_unsupported_claims_are_flagged():
    ans = resolve("The company headquarters moved to Lisbon in 2024 [1]. Staff receive stock options quarterly.", PASSAGES)
    supports = [s["support"] for s in ans.sentences]
    assert supports == ["unsupported", "uncited"]
    assert ans.grounding["status"] == "ungrounded"


def test_abstention_token():
    ans = resolve("INSUFFICIENT_EVIDENCE: the sources do not mention pet insurance.", PASSAGES)
    assert ans.abstained and "pet insurance" in ans.abstain_reason and ans.citations == []


def test_prompt_contains_numbered_passages_with_metadata():
    prompt = build_user_prompt("How many vacation days?", PASSAGES)
    assert "[1] Doc (page 2; section: S; effective date: 2026-01-01)" in prompt
    assert prompt.strip().endswith("Question: How many vacation days?")


def test_extractive_composer_cites_and_abstains(monkeypatch):
    from app.generation import extractive

    monkeypatch.setattr(extractive, "_score", extractive._lexical)
    out = extractive.compose("How many days of paid vacation per year?", PASSAGES, min_score=0.3)
    assert out.endswith("[1].")
    assert extractive.compose("What is the stock ticker?", PASSAGES, min_score=0.3).startswith("INSUFFICIENT_EVIDENCE")
