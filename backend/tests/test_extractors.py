import io

import pytest

from app.ingestion.extractors import ExtractionError, detect_type, extract, fetch_url, validate_content


def make_pdf(pages: list[str]) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for i, t in enumerate(pages, start=1):
        c.drawString(72, 760, "ACME Corp confidential header")
        c.drawString(72, 700, t)
        c.drawString(72, 40, f"Page {i} of {len(pages)}")
        c.showPage()
    c.save()
    return buf.getvalue()


def test_pdf_pages_and_running_headers_removed():
    ex = extract("pdf", make_pdf([f"Body text for page {i}." for i in range(1, 5)]))
    assert ex.page_count == 4
    pages = {b.page for b in ex.blocks}
    assert pages == {1, 2, 3, 4}
    joined = " ".join(b.text for b in ex.blocks)
    assert "Body text for page 3." in joined
    assert "confidential header" not in joined and "Page 2 of 4" not in joined


def test_docx_headings_become_sections():
    import docx

    d = docx.Document()
    d.add_heading("Policy", 1)
    d.add_heading("Passwords", 2)
    d.add_paragraph("Passwords must be at least 14 characters.")
    buf = io.BytesIO()
    d.save(buf)
    ex = extract("docx", buf.getvalue())
    body = [b for b in ex.blocks if not b.is_heading][0]
    assert body.section == "Policy › Passwords"
    assert ex.title == "Policy"
    assert "unavailable" in ex.metadata["page_numbers"]


def test_markdown_front_matter_and_heading_path():
    md = b"---\ntitle: Guide\neffective_date: 2026-01-01\n---\n# Guide\n## API\n### Limits\nSixty per minute.\n"
    ex = extract("md", md)
    assert ex.metadata["effective_date"] == "2026-01-01"
    assert ex.blocks[-1].section == "Guide › API › Limits"


def test_csv_rows_render_header_value_pairs():
    ex = extract("csv", b"city,cap\nLondon,280\nBerlin,190\n")
    assert ex.blocks[0].text == "Row 2 — city: London; cap: 280"
    assert ex.metadata["row_count"] == 2


def test_txt_paragraphs():
    assert [b.text for b in extract("txt", b"one\n\ntwo\n").blocks] == ["one", "two"]


def test_type_detection_and_content_validation():
    assert detect_type("Report.PDF") == "pdf"
    assert detect_type("notes.markdown") == "md"
    with pytest.raises(ExtractionError):
        detect_type("malware.exe")
    with pytest.raises(ExtractionError):
        validate_content("pdf", b"not a pdf")
    with pytest.raises(ExtractionError):
        validate_content("txt", b"\x00\x01binary")
    with pytest.raises(ExtractionError):
        validate_content("txt", b"")


def test_corrupt_pdf_raises_extraction_error():
    with pytest.raises(ExtractionError):
        extract("pdf", b"%PDF-1.4 this is garbage")


def test_ssrf_guard_blocks_private_addresses():
    for url in ("http://127.0.0.1/admin", "http://localhost:8000/", "http://169.254.169.254/latest/meta-data", "file:///etc/passwd"):
        with pytest.raises(ExtractionError):
            fetch_url(url)
