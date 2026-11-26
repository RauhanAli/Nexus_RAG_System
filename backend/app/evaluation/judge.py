"""Model-judged generation metrics (RAGAS-style). These are *opinions of a model*, stored and
displayed separately from label-based retrieval metrics, and never presented as ground truth."""
from __future__ import annotations

import json
import re

from app.providers.llm import get_llm

JUDGE_SYSTEM = """You grade answers produced by a retrieval-augmented system. Score each criterion from 0.0 to 1.0 and return only a JSON object.

Criteria:
- faithfulness: fraction of the answer's claims that are directly supported by the provided context passages.
- answer_relevance: how directly and completely the answer addresses the question (ignore correctness).
- context_precision: fraction of the provided passages that are relevant to answering the question.
- context_recall: fraction of the reference answer's facts that can be found in the provided passages.

Return: {"faithfulness": x, "answer_relevance": x, "context_precision": x, "context_recall": x, "rationale": "<one sentence>"}"""

FIELDS = ("faithfulness", "answer_relevance", "context_precision", "context_recall")


def judge(provider: str, model: str, question: str, answer: str, reference: str, passages: list[str]) -> dict:
    ctx = "\n\n".join(f"[{i + 1}] {p}" for i, p in enumerate(passages))
    user = f"<question>{question}</question>\n<reference_answer>{reference or '(none)'}</reference_answer>\n<context>\n{ctx}\n</context>\n<answer>{answer}</answer>"
    r = get_llm(provider).complete(system=JUDGE_SYSTEM, user=user, model=model, temperature=0.0, max_tokens=400)
    m = re.search(r"\{.*\}", r.text, re.S)
    try:
        data = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        data = {}
    out = {k: max(0.0, min(1.0, float(data[k]))) for k in FIELDS if isinstance(data.get(k), (int, float))}
    out["rationale"] = str(data.get("rationale", ""))[:500]
    out["judge"] = f"{provider}:{model}"
    out["tokens"] = r.prompt_tokens + r.completion_tokens
    return out
