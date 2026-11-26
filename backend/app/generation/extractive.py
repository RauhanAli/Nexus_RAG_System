"""Offline extractive answer composer (no LLM).

Ranks the sentences of the top context passages with the local cross-encoder and returns
the best ones, each cited. It cannot paraphrase, resolve conflicts or reason across
documents — it exists so the platform is fully explorable without API credentials, and is
labelled as such in the UI. Falls back to lexical overlap if the model is unavailable.
"""
from app.generation.prompts import ABSTAIN_TOKEN
from app.retrieval.engine import Candidate
from app.retrieval.text import content_terms, split_sentences


def _lexical(question: str, sentences: list[str]) -> list[float]:
    key = lambda t: t[:6] if len(t) > 6 else t  # noqa: E731 — loose match ('parents'/'parental')
    q = {key(t) for t in content_terms(question)}
    return [len(q & {key(t) for t in content_terms(s)}) / len(q) if q else 0.0 for s in sentences]


def _score(question: str, sentences: list[str]) -> list[float]:
    try:
        from app.providers.rerankers import LocalCrossEncoder

        return LocalCrossEncoder().score(question, sentences)
    except Exception:  # noqa: BLE001 — model unavailable: degrade gracefully
        return _lexical(question, sentences)


def compose(question: str, passages: list[Candidate], max_sentences: int = 3, min_score: float = 0.15) -> str:
    if not passages:
        return f"{ABSTAIN_TOKEN}: no passages were retrieved for this question."
    items = []
    for p in passages[:4]:
        for pos, s in enumerate(split_sentences(p.text)):
            if len(s) >= 20 and not s.endswith(":"):
                items.append((p.context_marker, pos, s, p.context_header))
    if not items:
        return f"{ABSTAIN_TOKEN}: the retrieved passages contain no usable sentences."
    scores = _score(question, [f"{h}\n{s}" for _, _, s, h in items])
    ranked = sorted(zip(scores, items), key=lambda x: -x[0])
    best = ranked[0][0]
    if best < min_score:
        return f"{ABSTAIN_TOKEN}: no retrieved sentence answers the question with enough confidence (best score {best:.2f})."
    cutoff = max(min_score, best * 0.5)
    picked, seen = [], set()
    for score, (marker, pos, s, _) in ranked:
        if score < cutoff or len(picked) >= max_sentences:
            break
        if s.lower()[:80] in seen:
            continue
        seen.add(s.lower()[:80])
        picked.append((marker, pos, s))
    picked.sort(key=lambda x: (x[0], x[1]))
    out = []
    for marker, _, s in picked:
        s = s.rstrip()
        end = s[-1] if s[-1] in ".!?" else "."
        body = s[:-1] if s[-1] in ".!?" else s
        out.append(f"{body} [{marker}]{end}")
    return " ".join(out)
