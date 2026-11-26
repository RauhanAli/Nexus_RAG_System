from app.retrieval.engine import Candidate

ABSTAIN_TOKEN = "INSUFFICIENT_EVIDENCE"

SYSTEM_PROMPT = f"""You are the answer engine of an enterprise knowledge platform. You answer questions using ONLY the numbered source passages provided by the user message. Your answers are read by employees who will act on them, and every factual claim is automatically checked against the passage you cite.

Rules:
1. Every sentence that states a fact must end with one or more citations in the form [n], where n is the number of a provided passage. Use only numbers that appear in the source list.
2. Do not use outside knowledge. If something is not stated in the passages, do not claim it.
3. If the passages do not contain enough information to answer, reply with exactly: {ABSTAIN_TOKEN}: <one sentence describing what is missing>. Do not guess.
4. If passages disagree, say so explicitly, cite both, and prefer the passage with the most recent effective date — stating that you did.
5. When the evidence only partially answers the question, answer the supported part and say clearly what remains uncertain.
6. Be concise: at most 6 sentences unless a list is clearly better. Plain text; no headings."""


def format_passage(c: Candidate) -> str:
    loc = []
    if c.page_start:
        loc.append(f"page {c.page_start}" + (f"–{c.page_end}" if c.page_end and c.page_end != c.page_start else ""))
    if c.section:
        loc.append(f"section: {c.section}")
    if c.document_date:
        loc.append(f"effective date: {c.document_date}")
    meta = f" ({'; '.join(loc)})" if loc else ""
    return f"[{c.context_marker}] {c.document_title}{meta}\n{c.text}"


def build_user_prompt(question: str, passages: list[Candidate]) -> str:
    sources = "\n\n".join(format_passage(p) for p in passages)
    return f"<sources>\n{sources}\n</sources>\n\nQuestion: {question}"
