"""Normalization and structure-aware recursive chunking.

Algorithm
---------
1. Normalize each block (NFKC, de-hyphenate line breaks, collapse whitespace) and join the
   blocks with blank lines into one canonical ``full_text``. Every chunk is an exact slice
   of ``full_text`` so character offsets are always valid.
2. Split blocks into *units*: sentences, or — for sentences longer than the budget —
   recursively smaller pieces (clause → words). Each unit keeps page + heading path.
3. Greedily pack units into chunks of at most ``chunk_size`` tokens. Prefer breaking at a
   heading boundary once a chunk is reasonably full, so chunks rarely straddle sections.
4. When a chunk is split mid-section, the next chunk starts with trailing units totalling
   at most ``chunk_overlap`` tokens.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from app.ingestion.extractors import Block
from app.providers.tokens import count_tokens

_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).replace("­", "")
    text = _CTRL.sub("", text)
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)  # hyphenated line breaks
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.split("\n")]
    # Keep line structure for lists/tables, but join soft-wrapped prose lines.
    out: list[str] = []
    for ln in lines:
        if not ln:
            continue
        if out and not re.match(r"^([-*•]|\d+[.)]|\|)", ln) and not re.search(r"[:.!?|]$", out[-1]):
            out[-1] = f"{out[-1]} {ln}"
        else:
            out.append(ln)
    return "\n".join(out)


def normalize_blocks(blocks: list[Block]) -> list[Block]:
    result = []
    for b in blocks:
        t = normalize_text(b.text)
        if t:
            result.append(Block(t, page=b.page, section=b.section, is_heading=b.is_heading))
    return result


@dataclass
class Unit:
    start: int
    end: int
    tokens: int
    page: int | None
    section: str | None
    block: int


@dataclass
class Chunk:
    ordinal: int
    text: str
    char_start: int
    char_end: int
    token_count: int
    page_start: int | None
    page_end: int | None
    section: str | None


_SENTENCE = re.compile(r"[^.!?\n]+(?:[.!?]+(?=\s|$)|\n|$)")
_SEPARATORS = [r"(?<=[;:,])\s+", r"\s+"]


def _split_span(text: str, offset: int, budget: int, level: int = 0) -> list[tuple[int, int]]:
    """Recursively split text[...] into spans of at most ``budget`` tokens."""
    if count_tokens(text) <= budget or level >= len(_SEPARATORS):
        if count_tokens(text) <= budget:
            return [(offset, offset + len(text))]
        # Last resort: hard split by characters (~4 chars/token).
        step = max(1, budget * 4)
        return [(offset + i, offset + min(len(text), i + step)) for i in range(0, len(text), step)]
    parts, pos = [], 0
    for m in re.finditer(_SEPARATORS[level], text):
        parts.append((pos, m.start()))
        pos = m.end()
    parts.append((pos, len(text)))
    spans: list[tuple[int, int]] = []
    cur_s, cur_e = None, None
    for s, e in parts:
        if s == e:
            continue
        if cur_s is None:
            cur_s, cur_e = s, e
        elif count_tokens(text[cur_s:e]) <= budget:
            cur_e = e
        else:
            spans.append((cur_s, cur_e))
            cur_s, cur_e = s, e
    if cur_s is not None:
        spans.append((cur_s, cur_e))
    out: list[tuple[int, int]] = []
    for s, e in spans:
        if count_tokens(text[s:e]) > budget:
            out += _split_span(text[s:e], offset + s, budget, level + 1)
        else:
            out.append((offset + s, offset + e))
    return out


def build_full_text(blocks: list[Block]) -> tuple[str, list[int]]:
    starts, parts, pos = [], [], 0
    for b in blocks:
        starts.append(pos)
        parts.append(b.text)
        pos += len(b.text) + 2
    return "\n\n".join(parts), starts


def chunk_blocks(blocks: list[Block], chunk_size: int, chunk_overlap: int) -> tuple[str, list[Chunk]]:
    if chunk_size < 32:
        raise ValueError("chunk_size must be >= 32 tokens")
    if not 0 <= chunk_overlap < chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and smaller than chunk_size")
    full, starts = build_full_text(blocks)

    units: list[Unit] = []
    for bi, (b, bstart) in enumerate(zip(blocks, starts)):
        for m in _SENTENCE.finditer(b.text):
            raw = m.group(0)
            lead = len(raw) - len(raw.lstrip())
            s_text = raw.strip()
            if not s_text:
                continue
            s_off = bstart + m.start() + lead
            for s, e in _split_span(s_text, s_off, chunk_size):
                units.append(Unit(s, e, count_tokens(full[s:e]), b.page, b.section, bi))

    chunks: list[Chunk] = []
    current: list[Unit] = []

    def tokens(us: list[Unit]) -> int:
        return count_tokens(full[us[0].start : us[-1].end]) if us else 0

    def emit(us: list[Unit]) -> None:
        if not us:
            return
        s, e = us[0].start, us[-1].end
        pages = [u.page for u in us if u.page is not None]
        sections = list(dict.fromkeys(u.section for u in us if u.section))
        # Drop ancestors ("Policy") when a descendant ("Policy › 1. Authentication") is present.
        sections = [x for x in sections if not any(o != x and o.startswith(x + " › ") for o in sections)]
        chunks.append(
            Chunk(
                ordinal=len(chunks),
                text=full[s:e],
                char_start=s,
                char_end=e,
                token_count=count_tokens(full[s:e]),
                page_start=min(pages) if pages else None,
                page_end=max(pages) if pages else None,
                section=" | ".join(sections[:3]) if sections else None,
            )
        )

    min_fill = int(chunk_size * 0.35)
    for u in units:
        heading_break = (
            current
            and u.section != current[-1].section
            and blocks[u.block].is_heading
            and tokens(current) >= min_fill
        )
        if current and (heading_break or tokens(current + [u]) > chunk_size):
            emit(current)
            if heading_break or chunk_overlap == 0:
                current = []
            else:
                tail: list[Unit] = []
                for prev in reversed(current):
                    if prev.section != u.section or tokens([prev] + tail) > chunk_overlap:
                        break
                    tail.insert(0, prev)
                current = tail
                if current and tokens(current + [u]) > chunk_size:
                    current = []
        current.append(u)
    emit(current)
    return full, chunks
