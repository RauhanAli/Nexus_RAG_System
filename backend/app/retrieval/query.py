"""Stage 1 — query processing: normalize, optionally rewrite, always keep the original."""
import re
import unicodedata
from dataclasses import dataclass

# Workspace-agnostic enterprise abbreviations. Expansion is additive (keeps the acronym).
ABBREVIATIONS = {
    "pto": "paid time off",
    "sso": "single sign-on",
    "mfa": "multi-factor authentication",
    "2fa": "two-factor authentication",
    "sla": "service level agreement",
    "slo": "service level objective",
    "pii": "personally identifiable information",
    "wfh": "work from home",
    "oncall": "on-call",
    "rto": "recovery time objective",
    "rpo": "recovery point objective",
    "dpa": "data processing agreement",
    "gdpr": "general data protection regulation",
    "vpn": "virtual private network",
    "hr": "human resources",
    "p1": "priority 1 severity",
}
FILLER = re.compile(
    r"^(hey|hi|hello)?[\s,]*(can|could|would) you (please )?(tell me|explain|let me know|help me understand)\s*|"
    r"^(please )?(tell me|explain|i want to know|i'd like to know)\s*|\bplease\b",
    re.I,
)


@dataclass
class ProcessedQuery:
    original: str
    normalized: str
    rewritten: str | None
    method: str
    expansions: list[str]

    @property
    def effective(self) -> str:
        return self.rewritten or self.normalized


def normalize_query(q: str) -> str:
    q = unicodedata.normalize("NFKC", q)
    q = re.sub(r"\s+", " ", q).strip()
    return q[:2000]


def rules_rewrite(normalized: str) -> tuple[str | None, list[str]]:
    q = FILLER.sub("", normalized).strip(" ?,.") or normalized
    expansions = []
    for word in re.findall(r"[A-Za-z0-9]+", q):
        exp = ABBREVIATIONS.get(word.lower())
        if exp and exp not in q.lower():
            expansions.append(f"{word} → {exp}")
            q = f"{q} ({exp})"
    if q.strip() == normalized.strip(" ?,."):
        return None, []
    return q, expansions


def process_query(q: str, mode: str) -> ProcessedQuery:
    normalized = normalize_query(q)
    if mode == "rules":
        rewritten, expansions = rules_rewrite(normalized)
        return ProcessedQuery(q, normalized, rewritten, "rules", expansions)
    # "llm" rewriting is attempted by the engine when a provider is configured; falls back to none.
    return ProcessedQuery(q, normalized, None, "none", [])
