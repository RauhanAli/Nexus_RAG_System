"""Citation resolution and verification.

The model's citation text is never treated as evidence. Markers are resolved against the
passages that were actually sent; unknown markers are removed and reported, and each
cited sentence is checked for lexical support against the cited chunk text.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.generation.prompts import ABSTAIN_TOKEN
from app.retrieval.engine import Candidate
from app.retrieval.text import content_terms, split_sentences

MARKER = re.compile(r"\[(\d{1,3}(?:\s*[,;]\s*\d{1,3})*)\]")
SUPPORTED, PARTIAL = 0.6, 0.3


@dataclass
class ResolvedAnswer:
    text: str
    abstained: bool
    abstain_reason: str | None
    sentences: list[dict] = field(default_factory=list)
    citations: list[dict] = field(default_factory=list)
    invalid_citations: list[int] = field(default_factory=list)
    grounding: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def support_score(sentence: str, passage: str) -> float:
    """Fraction of the sentence's content terms that appear in the passage (term recall)."""
    s_terms = set(content_terms(MARKER.sub("", sentence)))
    if not s_terms:
        return 1.0
    return len(s_terms & set(content_terms(passage))) / len(s_terms)


def resolve(raw: str, passages: list[Candidate]) -> ResolvedAnswer:
    raw = (raw or "").strip()
    if raw.upper().startswith(ABSTAIN_TOKEN) or not raw:
        reason = raw.split(":", 1)[1].strip() if ":" in raw else "The model reported insufficient evidence"
        return ResolvedAnswer(text="", abstained=True, abstain_reason=reason, grounding={"status": "abstained"})

    by_marker = {p.context_marker: p for p in passages}
    invalid: set[int] = set()

    def clean(m: re.Match) -> str:
        nums = [int(n) for n in re.split(r"\s*[,;]\s*", m.group(1))]
        ok = [n for n in nums if n in by_marker]
        invalid.update(n for n in nums if n not in by_marker)
        return "".join(f"[{n}]" for n in ok)

    text = MARKER.sub(clean, raw)
    text = re.sub(r"[ \t]+([.,;:])", r"\1", text)

    sentences, used = [], {}
    for s in split_sentences(text):
        nums = [int(n) for grp in MARKER.findall(s) for n in re.split(r"\s*[,;]\s*", grp)]
        if not nums:
            plain = MARKER.sub("", s).strip()
            # Short connective sentences ("In summary:") are not factual claims.
            status = "uncited" if len(content_terms(plain)) >= 3 else "non_claim"
            sentences.append({"text": s, "citations": [], "support": status, "score": None})
            continue
        best = max(support_score(s, by_marker[n].text) for n in nums)
        status = "supported" if best >= SUPPORTED else "partial" if best >= PARTIAL else "unsupported"
        sentences.append({"text": s, "citations": nums, "support": status, "score": round(best, 3)})
        for n in nums:
            used.setdefault(n, by_marker[n])

    citations = [
        {
            "marker": n,
            "chunk_id": p.chunk_id,
            "document_id": p.document_id,
            "document_title": p.document_title,
            "page_start": p.page_start,
            "page_end": p.page_end,
            "section": p.section,
            "snippet": p.text[:500],
            "verified": True,  # resolved to a real retrieved chunk ID
        }
        for n, p in sorted(used.items())
    ]
    claims = [s for s in sentences if s["support"] != "non_claim"]
    supported = sum(1 for s in claims if s["support"] == "supported")
    grounding = {
        "status": "grounded" if claims and supported == len(claims) else "partially_grounded" if supported else "ungrounded",
        "claims": len(claims),
        "supported": supported,
        "partial": sum(1 for s in claims if s["support"] == "partial"),
        "unsupported": sum(1 for s in claims if s["support"] == "unsupported"),
        "uncited": sum(1 for s in claims if s["support"] == "uncited"),
        "invalid_markers_removed": len(invalid),
        "score": round(supported / len(claims), 3) if claims else 0.0,
    }
    return ResolvedAnswer(text=text, abstained=False, abstain_reason=None, sentences=sentences, citations=citations,
                          invalid_citations=sorted(invalid), grounding=grounding)
