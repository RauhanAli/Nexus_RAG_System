"""Format-specific text extraction into structure-preserving blocks.

Extractors emit ``Block`` objects rather than one big string so that page numbers and the
heading hierarchy survive into chunking.
"""
from __future__ import annotations

import csv
import io
import ipaddress
import re
import socket
from collections import Counter
from dataclasses import dataclass, field
from urllib.parse import urlparse

from app.config import get_settings


class ExtractionError(Exception):
    pass


@dataclass
class Block:
    text: str
    page: int | None = None
    section: str | None = None  # heading path, e.g. "Leave › Parental leave"
    is_heading: bool = False


@dataclass
class Extracted:
    blocks: list[Block]
    title: str | None = None
    metadata: dict = field(default_factory=dict)
    page_count: int | None = None


SUPPORTED = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain",
    "md": "text/markdown",
    "csv": "text/csv",
    "url": "text/html",
}
MAGIC = {"pdf": b"%PDF-", "docx": b"PK\x03\x04"}


def detect_type(filename: str) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    ext = {"markdown": "md", "text": "txt"}.get(ext, ext)
    if ext not in SUPPORTED or ext == "url":
        raise ExtractionError(f"Unsupported file type '.{ext}'. Supported: pdf, docx, txt, md, csv")
    return ext


def validate_content(kind: str, data: bytes) -> None:
    """Reject files whose bytes do not match their declared type."""
    if not data:
        raise ExtractionError("File is empty")
    magic = MAGIC.get(kind)
    if magic and not data.startswith(magic):
        raise ExtractionError(f"File content does not look like a valid .{kind} file")
    if kind in ("txt", "md", "csv"):
        if b"\x00" in data[:8192]:
            raise ExtractionError("Binary content found in a text file")


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def _paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]


# ----------------------------------------------------------------------------- formats


def extract_txt(data: bytes) -> Extracted:
    return Extracted([Block(p) for p in _paragraphs(_decode(data))])


_MD_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


def extract_markdown(data: bytes) -> Extracted:
    text = _decode(data)
    meta: dict = {}
    # YAML-ish front matter: key: value lines between --- fences.
    fm = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if fm:
        for line in fm.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip().strip('"')
        text = text[fm.end():]
    blocks: list[Block] = []
    stack: list[tuple[int, str]] = []
    title = meta.get("title")
    buf: list[str] = []
    in_code = False

    def section() -> str | None:
        return " › ".join(h for _, h in stack) or None

    def flush() -> None:
        for p in _paragraphs("\n".join(buf)):
            blocks.append(Block(p, section=section()))
        buf.clear()

    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
            buf.append(line)
            continue
        m = None if in_code else _MD_HEADING.match(line)
        if m:
            flush()
            level, heading = len(m.group(1)), m.group(2).strip()
            if level == 1 and not title:
                title = heading
            stack = [(lv, h) for lv, h in stack if lv < level] + [(level, heading)]
            blocks.append(Block(heading, section=section(), is_heading=True))
        else:
            buf.append(line)
    flush()
    return Extracted(blocks, title=title, metadata=meta)


def extract_docx(data: bytes) -> Extracted:
    import docx  # python-docx

    try:
        d = docx.Document(io.BytesIO(data))
    except Exception as e:  # corrupt zip, not a docx, etc.
        raise ExtractionError(f"Could not open DOCX: {e}") from e
    blocks: list[Block] = []
    stack: list[tuple[int, str]] = []
    cp = d.core_properties
    title = cp.title or None
    for p in d.paragraphs:
        t = p.text.strip()
        if not t:
            continue
        style = (p.style.name if p.style is not None else "") or ""
        m = re.match(r"Heading (\d)", style)
        if m or style == "Title":
            level = int(m.group(1)) if m else 0
            if level <= 1 and not title:
                title = t
            stack = [(lv, h) for lv, h in stack if lv < level] + [(level, t)]
            blocks.append(Block(t, section=" › ".join(h for _, h in stack), is_heading=True))
        else:
            blocks.append(Block(t, section=" › ".join(h for _, h in stack) or None))
    for table in d.tables:
        rows = [" | ".join(c.text.strip() for c in row.cells) for row in table.rows]
        if rows:
            blocks.append(Block("\n".join(rows), section="Tables"))
    meta = {k: str(v) for k, v in {"author": cp.author, "created": cp.created, "modified": cp.modified}.items() if v}
    meta["page_numbers"] = "unavailable (DOCX has no fixed pagination)"
    return Extracted(blocks, title=title, metadata=meta)


def _strip_repeating_lines(pages: list[str]) -> list[str]:
    """Drop running headers/footers: first/last lines repeated on most pages."""
    if len(pages) < 3:
        return pages
    edges: Counter[str] = Counter()
    for p in pages:
        lines = [ln.strip() for ln in p.splitlines() if ln.strip()]
        if len(lines) < 2:
            continue
        # Only the outermost lines, and only short ones, can be running headers/footers.
        for ln in {lines[0], lines[-1]}:
            if len(ln) <= 120:
                edges[re.sub(r"\d+", "#", ln)] += 1
    noisy = {ln for ln, c in edges.items() if c >= max(3, int(len(pages) * 0.6))}
    out = []
    for p in pages:
        lines = [ln for ln in p.splitlines() if ln.strip()]
        if lines and re.sub(r"\d+", "#", lines[0].strip()) in noisy:
            lines = lines[1:]
        if lines and re.sub(r"\d+", "#", lines[-1].strip()) in noisy:
            lines = lines[:-1]
        out.append("\n".join(lines))
    return out


def extract_pdf(data: bytes) -> Extracted:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ExtractionError("Encrypted PDFs are not supported")
        pages = [(pg.extract_text() or "") for pg in reader.pages]
    except (PdfReadError, ValueError, KeyError) as e:
        raise ExtractionError(f"Could not parse PDF: {e}") from e
    pages = _strip_repeating_lines(pages)
    blocks = []
    for i, page_text in enumerate(pages, start=1):
        for para in _paragraphs(page_text):
            blocks.append(Block(para, page=i))
    if not any(b.text.strip() for b in blocks):
        raise ExtractionError("No extractable text (scanned PDF? OCR is not enabled)")
    info = reader.metadata or {}
    meta = {k.strip("/").lower(): str(v) for k, v in dict(info).items() if v and isinstance(v, (str, int))}
    return Extracted(blocks, title=meta.get("title"), metadata=meta, page_count=len(pages))


def extract_csv(data: bytes) -> Extracted:
    text = _decode(data)
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(text), dialect))
    if not rows:
        raise ExtractionError("CSV has no rows")
    header, body = rows[0], rows[1:]
    blocks = []
    for n, row in enumerate(body, start=2):
        pairs = [f"{h.strip()}: {v.strip()}" for h, v in zip(header, row) if v.strip()]
        if pairs:
            blocks.append(Block(f"Row {n} — " + "; ".join(pairs)))
    return Extracted(blocks, metadata={"columns": header, "row_count": len(body)})


def extract_html(data: bytes, url: str | None = None) -> Extracted:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(data, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "aside", "noscript", "form", "svg"]):
        tag.decompose()
    title = soup.title.get_text(strip=True) if soup.title else None
    root = soup.find("main") or soup.find("article") or soup.body or soup
    blocks: list[Block] = []
    stack: list[tuple[int, str]] = []
    for el in root.find_all(["h1", "h2", "h3", "h4", "p", "li", "pre", "td", "blockquote"]):
        t = el.get_text(" ", strip=True)
        if not t:
            continue
        if el.name in ("h1", "h2", "h3", "h4"):
            level = int(el.name[1])
            stack = [(lv, h) for lv, h in stack if lv < level] + [(level, t)]
            blocks.append(Block(t, section=" › ".join(h for _, h in stack), is_heading=True))
        else:
            blocks.append(Block(t, section=" › ".join(h for _, h in stack) or None))
    if not blocks:
        raise ExtractionError("No readable content found at URL")
    return Extracted(blocks, title=title, metadata={"url": url} if url else {})


def extract(kind: str, data: bytes, *, url: str | None = None) -> Extracted:
    validate_content(kind, data) if kind != "url" else None
    fn = {
        "pdf": extract_pdf,
        "docx": extract_docx,
        "txt": extract_txt,
        "md": extract_markdown,
        "csv": extract_csv,
    }.get(kind)
    if kind == "url":
        return extract_html(data, url)
    if fn is None:
        raise ExtractionError(f"No extractor for '{kind}'")
    return fn(data)


# ----------------------------------------------------------------------------- URL fetching


def _assert_public_host(host: str) -> None:
    if get_settings().allow_private_urls:
        return
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as e:
        raise ExtractionError(f"Could not resolve host '{host}'") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ExtractionError("URL resolves to a private or reserved address; refusing to fetch (SSRF guard)")


def fetch_url(url: str, max_bytes: int = 5 * 1024 * 1024) -> tuple[bytes, str]:
    import httpx

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ExtractionError("Only http(s) URLs are supported")
    current = url
    with httpx.Client(timeout=15, follow_redirects=False, headers={"User-Agent": "NEXUS-Ingest/1.0"}) as client:
        for _ in range(5):  # manual redirects so every hop passes the SSRF guard
            _assert_public_host(urlparse(current).hostname or "")
            r = client.get(current)
            if r.is_redirect and r.headers.get("location"):
                current = str(r.url.join(r.headers["location"]))
                continue
            r.raise_for_status()
            ctype = r.headers.get("content-type", "")
            if "html" not in ctype and "text" not in ctype:
                raise ExtractionError(f"Unsupported content type at URL: {ctype or 'unknown'}")
            if len(r.content) > max_bytes:
                raise ExtractionError("Page exceeds the 5 MB limit")
            return r.content, current
    raise ExtractionError("Too many redirects")
