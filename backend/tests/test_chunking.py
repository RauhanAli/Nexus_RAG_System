from app.ingestion.chunking import chunk_blocks, normalize_blocks, normalize_text
from app.ingestion.extractors import Block
from app.providers.tokens import count_tokens


def _blocks():
    paras = [f"Sentence {i} about topic {i % 3} with several extra words to pad it out nicely." for i in range(60)]
    return [Block("Intro", section="Intro", is_heading=True)] + [
        Block(" ".join(paras[i : i + 4]), page=1 + i // 20, section="Intro") for i in range(0, 60, 4)
    ]


def test_chunks_are_exact_slices_and_respect_size():
    full, chunks = chunk_blocks(_blocks(), chunk_size=80, chunk_overlap=20)
    assert len(chunks) > 3
    for c in chunks:
        assert full[c.char_start : c.char_end] == c.text
        assert c.token_count <= 80
        assert c.token_count == count_tokens(c.text)


def test_overlap_repeats_trailing_content():
    _, chunks = chunk_blocks(_blocks(), chunk_size=80, chunk_overlap=25)
    overlaps = sum(1 for a, b in zip(chunks, chunks[1:]) if b.char_start < a.char_end)
    assert overlaps >= len(chunks) // 2


def test_zero_overlap_has_no_overlap():
    _, chunks = chunk_blocks(_blocks(), chunk_size=80, chunk_overlap=0)
    assert all(b.char_start >= a.char_end for a, b in zip(chunks, chunks[1:]))


def test_page_numbers_preserved():
    _, chunks = chunk_blocks(_blocks(), chunk_size=80, chunk_overlap=0)
    assert chunks[0].page_start == 1
    assert chunks[-1].page_end == 3
    assert all(c.page_start <= c.page_end for c in chunks)


def test_heading_boundaries_start_new_chunks():
    blocks = [
        Block("Vacation", section="Vacation", is_heading=True),
        Block("Employees get twenty five days of vacation every year. " * 6, section="Vacation"),
        Block("Security", section="Security", is_heading=True),
        Block("All laptops are encrypted and lock after five minutes. " * 6, section="Security"),
    ]
    _, chunks = chunk_blocks(blocks, chunk_size=150, chunk_overlap=0)  # sections ~80 tokens > 35% fill
    assert [c.section for c in chunks] == ["Vacation", "Security"]
    assert chunks[1].text.startswith("Security")


def test_oversized_sentence_is_split_recursively():
    huge = Block("word " * 2000)
    _, chunks = chunk_blocks([huge], chunk_size=100, chunk_overlap=10)
    assert len(chunks) >= 15 and all(c.token_count <= 100 for c in chunks)


def test_invalid_parameters():
    import pytest

    with pytest.raises(ValueError):
        chunk_blocks(_blocks(), chunk_size=100, chunk_overlap=100)
    with pytest.raises(ValueError):
        chunk_blocks(_blocks(), chunk_size=10, chunk_overlap=0)


def test_normalization():
    assert normalize_text("exam-\nple­ text\x07  here") == "example text here"
    assert normalize_text("soft wrapped\nline continues") == "soft wrapped line continues"
    assert normalize_text("- item one\n- item two") == "- item one\n- item two"
    assert normalize_blocks([Block("   "), Block("x")])[0].text == "x"
