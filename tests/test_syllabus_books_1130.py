"""
The study books in Maithili and in Bodo, new editions (1.2.250). CICT, 30 November 2026, with the files "KTS5_CICT_Thirukkural
Payilvom_Maithili.pdf" and "KTS5_CICT_Thirukkural Payilvom_Bodo.pdf": "add new files. replace bodo". The Maithili book of 30
November 2026 (65 pages; its cover says "(Maithili)" - the book before said "(Marathi)" - and names Dr. Arjun Kumar); the Bodo book
of 12 November 2026 (68 pages; its cover names its own translator, संगिता रामसियारि - the book before named the translator of the
Hindi book, and its card named none).

    python -m pytest tests/test_syllabus_books_1130.py -q
"""
import hashlib
import json
from pathlib import Path

from conftest import make_app

ROOT = Path(__file__).resolve().parent.parent
FOLDER = ROOT / "static" / "syllabus"
BOOKS = {
    # language: bytes, sha256, pages, the day of the file, words of the cover, words that are no longer on it
    "mai": (1023187, "7524c6e05099b930573f5fe6fd76612eeb5cf1e991d15811cbbd58fa02c2e153", 65, "D:20261130",
            ("(Maithili)", "Thirukkural Payilvom", "Translator", "Dr. Arjun Kumar", "2026"), ("(Marathi)", "Arun Kumar")),
    "brx": (956680, "604bc747f46b38e0207bd4ead1922c43e45ca1b9c93b15770f8bf4907de0b3ba", 68, "D:20261112",
            ("(Bodo)", "Kashi Tamil Sangamam 5.0", "Translator", "Central Institute of Classical Tamil, Chennai", "2026"), ("सरस्व",)),
}
ACTIVE = ("/JS", "/JavaScript", "/OpenAction", "/AA", "/Launch", "/EmbeddedFile", "/RichMedia", "/SubmitForm", "/URI")


def test_the_two_books():
    import fitz
    from PIL import Image
    for lang, (size, digest, pages, day, there, gone) in BOOKS.items():
        name = f"KTS5-Thirukkural-Payilvom-{lang}"
        data = (FOLDER / f"{name}.pdf").read_bytes()
        assert len(data) == size and hashlib.sha256(data).hexdigest() == digest, lang
        doc = fitz.open(FOLDER / f"{name}.pdf")
        assert doc.page_count == pages and not doc.is_encrypted and doc.embfile_count() == 0, lang
        assert doc.metadata["modDate"].startswith(day) and doc.metadata["author"] == "CICT", lang
        cover = doc[0].get_text()
        assert all(w in cover for w in there) and not any(w in cover for w in gone), lang
        # the last of the 108 Thirukkural on the last page, and every page with its words
        assert "108." in doc[pages - 1].get_text() and all(p.get_text().strip() for p in doc), lang
        # nothing active in the file: no script, no action, no launch, no embedded file, no link
        assert sum(len(p.get_links()) for p in doc) == 0, lang
        for xref in range(1, doc.xref_length()):
            obj = doc.xref_object(xref, compressed=True)
            for key in ACTIVE:
                at = obj.find(key)
                assert at == -1 or obj[at + len(key):at + len(key) + 1].isalnum(), (lang, xref, key)
        doc.close()
        # its cover in the list, from the new first page
        thumb = (FOLDER / "thumbs" / f"{name}.jpg").read_bytes()
        assert thumb[:3] == b"\xff\xd8\xff" and 5_000 < len(thumb) < 60_000 and b"Exif" not in thumb, lang
        with Image.open(FOLDER / "thumbs" / f"{name}.jpg") as im:
            assert im.size == (360, 466), lang


def test_the_list_and_the_page():
    rows = {r["lang"]: r for r in json.loads((ROOT / "data" / "syllabus.json").read_text(encoding="utf-8"))}
    assert len(rows) == 23
    assert rows["mai"] == {"lang": "mai", "pages": 65, "translator": "Dr. Arjun Kumar"}
    assert rows["brx"] == {"lang": "brx", "pages": 68, "translator": "संगिता रामसियारि"}
    # every translation names its translator now; the Tamil book is the original
    assert [lang for lang, r in rows.items() if not r["translator"]] == ["ta"]
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/syllabus?lang=en").get_data(as_text=True)
    books = page[page.index('id="books"'):]
    assert books.count('class="card syl-book"') == 23 and books.count("The original, in Tamil") == 1
    mai = books[books.index('id="book-mai"'):books.index('id="book-ml"')]
    assert "मैथिली" in mai and "Maithili" in mai and "Translator: <bdi>Dr. Arjun Kumar</bdi>" in mai and "Arun Kumar" not in mai
    assert "65 pages · PDF · 999 KB" in mai
    brx = books[books.index('id="book-brx"'):books.index('id="book-doi"')]
    assert "बड़ो" in brx and "Bodo" in brx and "Translator: <bdi>संगिता रामसियारि</bdi>" in brx
    assert "68 pages · PDF · 934 KB" in brx
    for lang in BOOKS:
        name = f"KTS5-Thirukkural-Payilvom-{lang}"
        card = books[books.index(f'id="book-{lang}"'):]
        assert f'href="/static/syllabus/{name}.pdf" download' in card and f'src="/static/syllabus/thumbs/{name}.jpg"' in card, lang
        r = client.get(f"/static/syllabus/{name}.pdf")
        assert r.status_code == 200 and r.data == (FOLDER / f"{name}.pdf").read_bytes(), lang
        r.close()
        # in its own language the book is framed, with the link to it at the top
        own = client.get(f"/syllabus?lang={lang}").get_data(as_text=True)
        assert f'<div class="card syl-book" id="book-{lang}"' in own and f'<a href="#book-{lang}">' in own, lang
    # the places of the books are as they were
    assert books.index('id="book-as"') < books.index('id="book-brx"') < books.index('id="book-doi"')
    assert books.index('id="book-kok"') < books.index('id="book-mai"') < books.index('id="book-ml"')
