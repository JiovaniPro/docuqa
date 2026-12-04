from app.ingest import chunk_pages, clean

LONG = " ".join(f"mot{i}" for i in range(600))  # environ 3 800 caractères sans paragraphe


def test_chunks_respect_max_size():
    chunks = chunk_pages([LONG])
    assert len(chunks) > 1
    assert all(len(content) <= 1000 for _, _, content in chunks)


def test_consecutive_chunks_overlap():
    chunks = chunk_pages([LONG])
    for (_, _, before), (_, _, after) in zip(chunks, chunks[1:]):
        assert after.split()[0] in before.split()


def test_page_numbers_and_positions():
    chunks = chunk_pages(["première page", "", "troisième page " + LONG])
    assert chunks[0] == (1, 0, "première page")
    assert {page for page, _, _ in chunks} == {1, 3}  # la page vide ne produit rien
    assert [position for _, position, _ in chunks] == list(range(len(chunks)))
    assert "première" not in "".join(c for page, _, c in chunks if page == 3)


def test_clean():
    assert clean("a  \t b c \r\n\n\n\n d\x00") == "a b c\n\nd"
