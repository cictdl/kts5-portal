"""
The manuscripts search of CICT in the Digital repository (1.2.245, 30 November 2026). CICT: "செவ்வியல் சுவடித் தேடல் (Online
Classical Tamil Manuscripts Search Engine) put under Digital repository https://suvadi.cict.in/search". An entry that every
installation carries (data/resources.json), under "Corpus and archives", with CICT's own description in Tamil and in English.

    python -m pytest tests/test_suvadi_1130.py -q
"""
import json
import sqlite3

from markupsafe import escape

from conftest import ROOT, make_app

SEEDS = json.loads((ROOT / "data" / "resources.json").read_text(encoding="utf-8"))
URL = "https://suvadi.cict.in/search"
TITLE = "செவ்வியல் சுவடித் தேடல் · Online Classical Tamil Manuscripts Search Engine"
TAMIL = ("ஆய்வாளர்கள் எளிதாகச் செவ்வியல் சுவடிகளைப் படிப்பதற்கும், பாடவேறுபாடு கண்டறிவதற்கும் ஏற்றவாறு இணைய வழிச் சுவடித் தேடலில் "
         "பாடலின் எண்ணிட்டுத் தேடும் வசதியும் பாடலின் குறிப்பிட்ட ஏதெனும் ஒரு சொல்லைக் கொண்டு தேடும் முறையும் உருவாக்கப்பட்டுள்ளது.")
ENGLISH = ("To enable researchers to easily read classical manuscripts and identify textual variations, an online manuscript search "
           "has been developed with the facility to search by entering the song number and a method to search using any specific "
           "word from the song.")
CARD = '<div class="card res-card">'


def _restart(app):
    """The portal started again on the same database and the same folders."""
    return make_app(**{name: app.config[name] for name in ("INSTANCE_DIR", "DATABASE", "UPLOAD_DIR")})


def _rows(app):
    from kts.db import query
    with app.app_context():
        return [dict(r) for r in query("SELECT * FROM resources ORDER BY id")]


def unseen(text):
    """The characters of a text that are not seen: control characters, the soft hyphen, the zero-width marks."""
    return [c for c in text if ord(c) < 32 or ord(c) in (0xAD, 0xFEFF) or 0x200B <= ord(c) <= 0x200F]


def test_the_entry_of_the_seed_file():
    assert len(SEEDS) == 160 and SEEDS[-1]["key"] == "suvadi-search"
    entry = SEEDS[-1]
    assert entry == {"key": "suvadi-search", "title": TITLE, "category": "corpus", "lang": "", "description": TAMIL + " " + ENGLISH,
                     "url": URL, "featured": 1, "sort_order": 25}
    # CICT's words as they stand on the page of the search, without the soft hyphens of that page or any other unseen mark
    assert not unseen(entry["title"] + entry["description"])
    # with the two other entries of its kind, between them
    corpus = sorted((s["sort_order"], s["key"]) for s in SEEDS if s["category"] == "corpus")
    assert corpus == [(20, "palm-leaf-ground-truth"), (25, "suvadi-search"), (30, "digital-archives")]
    assert all(s["featured"] == 1 for s in SEEDS if s["category"] == "corpus")
    # the file as the releases before left it: CRLF, one entry in three lines
    raw = (ROOT / "data" / "resources.json").read_bytes()
    assert raw.count(b"\n") == raw.count(b"\r\n") and raw.endswith(b'"featured": 1, "sort_order": 25}\r\n]\r\n')


def test_a_new_installation_shows_it_under_corpus_and_archives():
    app = make_app(ADMIN_PASSWORD=None)
    client = app.test_client()
    row = [r for r in _rows(app) if r["url"] == URL]
    assert len(row) == 1 and row[0]["published"] == 1 and row[0]["featured"] == 1 and row[0]["category"] == "corpus"
    page = client.get("/resources?lang=en").get_data(as_text=True)
    assert 'href="/resources?cat=corpus&amp;l=&amp;q=" class="">Corpus and archives <span class="muted">3</span></a>' in page
    assert page.count(CARD) == 160
    tab = client.get("/resources?cat=corpus&lang=en").get_data(as_text=True)
    assert tab.count(CARD) == 3
    assert tab.index("Thirukkural Palm-Leaf Manuscript Ground Truth Corpus") < tab.index(TITLE) < tab.index("<bdi>Digital Archives</bdi>")
    card = tab[tab.index(CARD, tab.index(TITLE) - 400):]
    card = card[:card.index("</div>\n    </div>") if "</div>\n    </div>" in card else 3000]
    assert '<span class="cat">Corpus and archives · ★</span>' in card
    assert f'<h3><a href="/resources/{row[0]["id"]}"><bdi>{TITLE}</bdi></a></h3>' in card
    assert f'<div class="desc" dir="auto">{escape(TAMIL)} {escape(ENGLISH)}</div>' in card
    assert '<span dir="ltr">suvadi.cict.in/search</span>' in card
    # the card opens the search on CICT's own site
    r = client.get(f"/resources/{row[0]['id']}")
    assert r.status_code == 302 and r.headers["Location"] == URL
    # under every language of the page and of the filter (an entry of no one language)
    for code in ("ta", "hi", "ur"):
        assert TITLE in client.get(f"/resources?cat=corpus&lang={code}").get_data(as_text=True), code
        assert TITLE in client.get(f"/resources?cat=corpus&l={code}&lang=en").get_data(as_text=True), code
    assert TITLE not in client.get("/resources?cat=app&lang=en").get_data(as_text=True)


def test_the_cards_of_the_home_page_stay_as_they_were():
    # the home page shows the first six of the chosen entries in the order of sort_order: this one, at 25, is not one of them
    app = make_app(ADMIN_PASSWORD=None)
    home = app.test_client().get("/?lang=en").get_data(as_text=True)
    assert "Manuscripts Search Engine" not in home and "சுவடித் தேடல்" not in home
    first = sorted((s for s in SEEDS if s["featured"]), key=lambda s: s["sort_order"])
    assert first.index(SEEDS[-1]) >= 6
    assert "Kural Bridge" in home and "Tirukkural Multilingual (Android)" in home


def test_the_search_of_the_portal_finds_it():
    app = make_app(ADMIN_PASSWORD=None)
    client = app.test_client()
    rid = next(r["id"] for r in _rows(app) if r["url"] == URL)
    # (the words of the query are marked in the title of a hit, so the title is looked for where no word of the query stands)
    for q, title in (("Manuscripts Search Engine", "Online Classical Tamil "), ("சுவடித் தேடல்", "Online Classical Tamil Manuscripts Search Engine"),
                     ("textual variations", TITLE)):
        found = client.get("/search", query_string={"lang": "en", "q": q}).get_data(as_text=True)
        assert f'href="/resources/{rid}"' in found and title in found, q
        assert "Corpus and archives" in found, q
    # and the search box of the repository itself
    page = client.get("/resources", query_string={"lang": "en", "q": "manuscript search"}).get_data(as_text=True)
    assert page.count(CARD) == 1 and TITLE in page


def test_the_live_database_gets_it_once():
    # a database of 1.2.244 has neither the entry nor its mark: the next start puts it in, a later start does not double it,
    # and one that the Console deletes afterwards stays deleted
    app = make_app(ADMIN_PASSWORD=None)
    conn = sqlite3.connect(str(app.config["DATABASE"]))
    conn.execute("DELETE FROM resources WHERE url = ?", (URL,))
    conn.execute("DELETE FROM settings WHERE key = 'seed.resource.suvadi-search'")
    conn.commit()
    conn.close()
    before = _rows(app)
    assert len(before) == 159 and URL not in [r["url"] for r in before]
    app = _restart(app)
    rows = _rows(app)
    assert len(rows) == 160 and [r["url"] for r in rows[:159]] == [r["url"] for r in before] and rows[-1]["url"] == URL
    assert rows[-1]["title"] == TITLE and rows[-1]["sort_order"] == 25 and rows[-1]["featured"] == 1 and rows[-1]["published"] == 1
    assert len(_rows(_restart(app))) == 160
    conn = sqlite3.connect(str(app.config["DATABASE"]))
    conn.execute("DELETE FROM resources WHERE url = ?", (URL,))
    conn.commit()
    conn.close()
    assert URL not in [r["url"] for r in _rows(_restart(app))]


def test_an_entry_the_console_made_with_the_same_address_is_kept():
    # where CICT has entered the search in the Console itself before this release, that entry stays as it is and no second comes
    app = make_app(ADMIN_PASSWORD=None)
    conn = sqlite3.connect(str(app.config["DATABASE"]))
    conn.execute("DELETE FROM resources WHERE url = ?", (URL,))
    conn.execute("DELETE FROM settings WHERE key = 'seed.resource.suvadi-search'")
    conn.execute("INSERT INTO resources(title, category, url, created_at, updated_at) VALUES(?,?,?,?,?)",
                 ("Manuscripts search", "link", URL, "2026-11-30T00:00:00+00:00", "2026-11-30T00:00:00+00:00"))
    conn.commit()
    conn.close()
    rows = [r for r in _rows(_restart(app)) if r["url"] == URL]
    assert len(rows) == 1 and rows[0]["title"] == "Manuscripts search" and rows[0]["category"] == "link"
