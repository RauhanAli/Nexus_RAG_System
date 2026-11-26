"""Small text utilities shared by query processing, dedupe, extractive generation and citation checks."""
import re

STOPWORDS = frozenset(
    """a an and are as at be been but by can could did do does for from had has have how i if in into is it its
    me my of on or our should so than that the their them then there these they this to was we were what when
    where which who whom why will with would you your about after also any all may must not no per via""".split()
)
_WORD = re.compile(r"[a-z0-9][a-z0-9\-']*")


def stem(w: str) -> str:
    """Tiny suffix stripper — enough for overlap scoring; real stemming happens in Postgres FTS."""
    for suf in ("ations", "ation", "ingly", "ings", "ing", "ness", "ments", "ment", "ies", "ied", "es", "ed", "ly", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)] + ("y" if suf in ("ies", "ied") else "")
    return w


def content_terms(text: str) -> list[str]:
    return [stem(w.strip("-'")) for w in _WORD.findall(text.lower()) if w not in STOPWORDS and len(w) > 1]


def shingles(text: str, n: int = 3) -> set[tuple[str, ...]]:
    words = _WORD.findall(text.lower())
    return {tuple(words[i : i + n]) for i in range(max(1, len(words) - n + 1))}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])|\n+")


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT.split(text) if s.strip()]
