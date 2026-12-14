"""
The Kashi Tamil Sangamam 5.0 Quiz on Thirukkural of MyGov at its new page, in 12 languages (1.2.256). CICT, 2 December 2026, with
the link https://quiz.mygov.in/quiz/kashi-tamil-sangamam-5-0/?lang=English#scroll-quiz: "remove old and add this on the home
page" - "gallery and news as well". Asked which of the old links goes: "Only old KTS quiz link" (the Thirukkural Quiz – The Wisdom
of Life stays: MyGov has it open to 31 December 2026); asked whether MyGov's own picture of the quiz may be downloaded for the
Gallery: "Yes, download it".

The page, read on 2 December 2026: "KASHI TAMIL SANGAMAM 5.0 – QUIZ ON THIRUKKURAL (English)", "From Dec 1, 2026 To Jan 14, 2027",
10 questions, 300 sec, cash prize; "Choose your Language": English, Hindi, Assamese, Bengali, Gujarati, Kannada, Tamil, Telugu,
Malayalam, Punjabi, Marathi, Odia (?lang=<its name>#scroll-quiz); the index of quiz.mygov.in: "Available in 12 Languages".

    python -m pytest tests/test_mygov_quiz_1202.py -q
"""
import hashlib
import json
import re
from datetime import datetime

from conftest import ROOT, make_app
from test_timeline import _sql, _start

PAGE = "https://quiz.mygov.in/quiz/kashi-tamil-sangamam-5-0/"
SENT = PAGE + "?lang=English#scroll-quiz"                                                # the link that CICT sent
OLD = "https://quiz.mygov.in/quiz/kashi-tamil-sangamam-5-0-quiz-on-thirukkural/"       # the page of 24 November, in English only
WISDOM = "https://quiz.mygov.in/quiz/thirukkural-quiz-the-wisdom-of-life/"
TITLE = "Kashi Tamil Sangamam 5.0 – Quizzes on Thirukkural, now live on MyGov"
NAME = "Kashi Tamil Sangamam 5.0 – Quiz on Thirukkural, in 12 languages"
LANGS = {"en": "English", "hi": "Hindi", "as": "Assamese", "bn": "Bengali", "gu": "Gujarati", "kn": "Kannada", "ta": "Tamil",
         "te": "Telugu", "ml": "Malayalam", "pa": "Punjabi", "mr": "Marathi", "or": "Odia"}
ALBUM = "Ministry of Education – KTS 5.0 Posters"
PICTURE = "kts5-mygov-quiz-thirukkural-12-languages.webp"
POSTER = "kts5-moe-mygov-quiz-thirukkural.webp"


def _at(monkeypatch, moment):
    """The clock of the public pages at that moment (IST)."""
    from kts import public
    when = datetime.fromisoformat(moment + "+05:30")
    monkeypatch.setattr(public, "now_ist", lambda: when)


def _band(page):
    return page[page.index('<div class="quiz-band"'):page.index('<nav class="quick-links"')]


def test_the_link_and_its_languages():
    from kts.db import MYGOV_QUIZ_LANGS, MYGOV_QUIZ_PAGE, MYGOV_QUIZ_URL, MYGOV_QUIZ_URL_1124, MYGOV_QUIZZES, mygov_quiz_url
    from kts.i18n import CATALOG
    assert (MYGOV_QUIZ_URL, MYGOV_QUIZ_PAGE, MYGOV_QUIZ_URL_1124) == (SENT, PAGE, OLD)
    # the 12 languages in the order of the page of MyGov, each a language of the portal
    assert MYGOV_QUIZ_LANGS == LANGS and list(MYGOV_QUIZ_LANGS) == list(LANGS) and set(LANGS) <= set(CATALOG) and len(CATALOG) == 23
    for code, name in LANGS.items():
        assert mygov_quiz_url(code) == f"{PAGE}?lang={name}#scroll-quiz"
    # in a language that MyGov does not have, the link that CICT sent
    assert mygov_quiz_url("en") == SENT and {mygov_quiz_url(code) for code in set(CATALOG) - set(LANGS)} == {SENT} and mygov_quiz_url("") == SENT
    # the 12 links that CICT sent, in its order
    from kts.db import mygov_quiz_links
    assert [g["url"] for g in mygov_quiz_links()] == [f"{PAGE}?lang={n}#scroll-quiz" for n in (
        "English", "Hindi", "Assamese", "Bengali", "Gujarati", "Kannada", "Tamil", "Telugu", "Malayalam", "Punjabi", "Marathi", "Odia")]
    assert [(g["code"], g["name"]) for g in mygov_quiz_links()] == list(LANGS.items())
    # the quiz first, with its days as the page gives them (and the last minute of the page of before); then the Wisdom of Life
    assert [(q["title"], q["url"], q["until"]) for q in MYGOV_QUIZZES] == [(NAME, SENT, "2027-01-14T23:45"),
                                                                           ("Thirukkural Quiz – The Wisdom of Life", WISDOM, "2026-12-31T23:45")]


def test_the_band_of_the_home_page(monkeypatch):
    from kts.i18n import CATALOG
    _at(monkeypatch, "2026-12-02T15:00:00")
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/?lang=en").get_data(as_text=True)
    band = _band(page)
    links = re.findall(r'<a class="quiz-link" href="([^"]+)" target="_blank" rel="noopener" lang="en" dir="ltr" style="[^"]+">'
                       r'<span aria-hidden="true">📌 </span>([^<]+) <span aria-hidden="true">↗</span></a> · Last date: <bdi>([^<]+)</bdi>', band)
    assert links == [(SENT, NAME, "14 Jan 2027"), (WISDOM, "Thirukkural Quiz – The Wisdom of Life", "31 Dec 2026")]
    assert TITLE in band and OLD not in page and "kashi-tamil-sangamam-5-0-quiz-on-thirukkural" not in page
    # on the page of each language the quiz opens in that language where MyGov has it, in English otherwise; the old page nowhere
    for code in CATALOG:
        other = client.get(f"/?lang={code}").get_data(as_text=True)
        hrefs = re.findall(r'<a class="quiz-link" href="([^"]+)"', _band(other))
        assert hrefs == [f"{PAGE}?lang={LANGS.get(code, 'English')}#scroll-quiz", WISDOM] and OLD not in other, code
    assert f'href="{PAGE}?lang=Tamil#scroll-quiz"' in _band(client.get("/?lang=ta").get_data(as_text=True))
    assert f'href="{SENT}"' in _band(client.get("/?lang=sa").get_data(as_text=True))
    # "I want 12 languages mentioned": under the quiz its 12 languages, as MyGov names them and in its order (CICT's list of the 12
    # links), each a link to the quiz in that language; then the Wisdom of Life
    line = re.search(r'<span class="quiz-langs" lang="en" dir="ltr" style="[^"]+"><span aria-hidden="true">🌐 </span>12 languages: (.*?)</span>', band)
    assert line
    names = re.findall(r'<a class="quiz-lang" href="([^"]+)" target="_blank" rel="noopener"( aria-current="true")? style="([^"]+)">([^<]+)</a>', line.group(1))
    assert [(u, n) for u, _cur, _style, n in names] == [(f"{PAGE}?lang={n}#scroll-quiz", n) for n in
                                                        ("English", "Hindi", "Assamese", "Bengali", "Gujarati", "Kannada", "Tamil", "Telugu",
                                                         "Malayalam", "Punjabi", "Marathi", "Odia")]
    assert line.group(1).count(" · ") == 11 and all("color:#ffd166" in style for _u, _c, style, _n in names)
    # the language of the page marked, in bold
    assert [n for _u, cur, _s, n in names if cur] == ["English"] and "font-weight:800" in names[0][2] and "font-weight:600" in names[1][2]
    assert band.index('class="quiz-link"') < band.index('class="quiz-langs"') < band.index(f'href="{WISDOM}"') and band.count('class="quiz-langs"') == 1
    tamil = _band(client.get("/?lang=ta").get_data(as_text=True))
    assert re.findall(r'href="[^"]+" target="_blank" rel="noopener" aria-current="true"[^>]*>([^<]+)</a>', tamil) == ["Tamil"]
    assert tamil.count('class="quiz-lang"') == 12 and 'aria-current="true"' not in _band(client.get("/?lang=sa").get_data(as_text=True))
    # when the Wisdom of Life is over, the quiz alone, to its last day
    _at(monkeypatch, "2027-01-10T09:00:00")
    assert re.findall(r'<a class="quiz-link" href="([^"]+)"', _band(client.get("/?lang=hi").get_data(as_text=True))) == [f"{PAGE}?lang=Hindi#scroll-quiz"]
    _at(monkeypatch, "2027-01-15T00:00:00")
    assert '<div class="quiz-band"' not in client.get("/?lang=en").get_data(as_text=True)


def test_the_notice():
    from kts.db import MYGOV_QUIZ_NOTICE
    title, body = MYGOV_QUIZ_NOTICE
    assert title == TITLE and OLD not in body and len(body) < 1300
    for words in ("• Kashi Tamil Sangamam 5.0 – Quiz on Thirukkural – in 12 languages (English, Hindi, Assamese, Bengali, Gujarati, Kannada, "
                  "Tamil, Telugu, Malayalam, Punjabi, Marathi and Odia); 1 December 2026 to 14 January 2027. Play: " + PAGE + "\n",
                  "• Thirukkural Quiz – The Wisdom of Life – available in 11 languages; last date: 31 December 2026, 11:45 PM. Play: " + WISDOM + "\n",
                  "Open to all Indian citizens; 10 questions in 300 seconds in each quiz", "₹1,000 to each of the first 10 winners"):
        assert words in body, words
    assert body.index("in 12 languages") < body.index("The Wisdom of Life")
    app = make_app(ADMIN_PASSWORD=None)
    client = app.test_client()
    rows = _sql(app, "SELECT id, title, body, category, lang, pinned, published, link FROM notices WHERE link LIKE '%quiz.mygov.in%'")
    assert [r[1:] for r in rows] == [(TITLE, body, "general", "en", 1, 1, SENT)]
    one = client.get(f"/notices/{rows[0][0]}?lang=en").get_data(as_text=True)
    assert f'href="{SENT}"' in one and "in 12 languages (English, Hindi, Assamese" in one and OLD not in one


def test_a_database_of_before_takes_the_new_page_once():
    from kts.db import MYGOV_QUIZ_NOTICE, MYGOV_QUIZ_NOTICE_1130
    was = MYGOV_QUIZ_NOTICE_1130[1]
    # the words of 30 November as the live portal has them (read on the page of the notice on 2 December 2026): not a letter moved
    assert MYGOV_QUIZ_NOTICE_1130[0] == TITLE and len(was) == 1005 and OLD in was and PAGE not in was
    assert hashlib.sha256(was.encode("utf-8")).hexdigest() == "458c6014367e3481832fcdb0255c1620024d92d5ce4360e6060d24e6229a0de3"
    mark = "migrate.mygov_quiz_1202"
    app = make_app(ADMIN_PASSWORD=None)
    assert _sql(app, "SELECT value FROM settings WHERE key = ?", (mark,)) == [("1",)]
    _sql(app, "UPDATE notices SET body = ?, link = ?, updated_at = '2026-11-30T10:00:00+00:00' WHERE link = ?", (was, OLD, SENT))
    _sql(app, "DELETE FROM settings WHERE key = ?", (mark,))
    assert _sql(app, "SELECT COUNT(*) FROM notices WHERE link = ?", (OLD,)) == [(1,)]
    again = _start(app)
    rows = _sql(again, "SELECT title, body, link, pinned, published, updated_at > '2026-12-01' FROM notices WHERE link LIKE '%quiz.mygov.in%'")
    assert rows == [(TITLE, MYGOV_QUIZ_NOTICE[1], SENT, 1, 1, 1)] and _sql(again, "SELECT value FROM settings WHERE key = ?", (mark,)) == [("1",)]
    band = _band(again.test_client().get("/?lang=en").get_data(as_text=True))
    assert f'href="{SENT}"' in band and OLD not in band
    # once: what CICT writes in the Console afterwards stays, even the address of the page of before
    _sql(again, "UPDATE notices SET body = ? WHERE link = ?", ("As CICT words it: " + OLD, SENT))
    assert _sql(_start(again), "SELECT body FROM notices WHERE link = ?", (SENT,)) == [("As CICT words it: " + OLD,)]
    # words that CICT had rewritten before this release stay; the notice leads to the new page, and the address of the page of
    # before in the words gives way to that of the new
    app = make_app(ADMIN_PASSWORD=None)
    _sql(app, "UPDATE notices SET title = 'The quizzes of MyGov', body = ?, link = ? WHERE link = ?", ("Two quizzes.\nPlay: " + OLD + "\nAll the best.", OLD, SENT))
    _sql(app, "DELETE FROM settings WHERE key = ?", (mark,))
    assert _sql(_start(app), "SELECT title, body, link FROM notices WHERE link LIKE '%quiz.mygov.in%'") == [
        ("The quizzes of MyGov", "Two quizzes.\nPlay: " + PAGE + "\nAll the best.", SENT)]
    # a notice that CICT has taken off stays off: nothing is put in
    app = make_app(ADMIN_PASSWORD=None)
    _sql(app, "DELETE FROM notices WHERE link = ?", (SENT,))
    _sql(app, "DELETE FROM settings WHERE key = ?", (mark,))
    assert _sql(_start(app), "SELECT COUNT(*) FROM notices WHERE link LIKE '%quiz.mygov.in%'") == [(0,)]


def test_in_the_news():
    raw = (ROOT / "data" / "news.json").read_text(encoding="utf-8")
    news = json.loads(raw)
    # the card of 24 November, which led to the page of before, has given way to the card of 1 December: as many cards as before
    assert len(news) == 1198 and OLD not in raw      # 832 since 1.2.259 and not [n for n in news if n["key"] == "mygov-2026-11-24-kts5-quiz"]
    card = next(n for n in news if n["key"] == "mygov-2026-12-01-kts5-quiz")
    assert {k: v for k, v in card.items() if k != "versions"} == {"key": "mygov-2026-12-01-kts5-quiz", "date": "2026-12-01", "kind": "article",
                                                                  "source": "MyGov"}
    # a version for each language of the quiz: English first, the others in the order of their codes; the name as MyGov writes it,
    # in English on the page of each language (title_lang)
    codes = [v["lang"] for v in card["versions"]]
    assert codes == sorted(LANGS, key=lambda c: (c != "en", c)) and len(codes) == 12
    for v in card["versions"]:
        assert v["title"] == f"KASHI TAMIL SANGAMAM 5.0 – QUIZ ON THIRUKKURAL ({LANGS[v['lang']]})" and v["url"] == f"{PAGE}?lang={LANGS[v['lang']]}#scroll-quiz"
        assert v.get("title_lang") == (None if v["lang"] == "en" else "en") and "time" not in v      # its page gives the day, no hour
    assert card["versions"][0]["url"] == SENT
    # no hour: the last card of its day
    day = [n for n in news if n["date"] == "2026-12-01"]
    # (since 1.2.259 reports of the press without an hour after it)
    untimed = [n for n in day if not n["versions"][0].get("time")]
    assert untimed[0] is card and len(day) == 77 and len(untimed) == 4 and day[-len(untimed):] == untimed
    urls = [v["url"] for n in news for v in n["versions"]]
    assert sum(1 for u in urls if u.startswith(PAGE)) == 12 and len([u for u in urls if "quiz.mygov.in" in u]) == 12
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/in-the-news?lang=en").get_data(as_text=True)
    assert OLD not in page
    old_day = page[page.index(">24 Nov 2026</h2>"):page.index(">22 Nov 2026</h2>")]
    assert '<span class="pill">MyGov</span>' not in old_day and "QUIZ ON THIRUKKURAL" not in old_day
    shown = page[page.index(">01 Dec 2026</h2>"):page.index(">30 Nov 2026</h2>")]
    assert shown.count('<span class="pill">MyGov</span>') == 1 and shown.count("quiz.mygov.in ↗") == 1
    assert (f'<h3 style="margin:0;line-height:1.4" lang="en" dir="auto"><a href="{SENT}" target="_blank" rel="noopener">'
            'KASHI TAMIL SANGAMAM 5.0 – QUIZ ON THIRUKKURAL (English)</a></h3>') in shown
    # "Read it in": the quiz in each of its languages, named in its own letters
    from kts.i18n import LANG_INFO
    for code, name in LANGS.items():
        assert (f'<a href="{PAGE}?lang={name}#scroll-quiz" target="_blank" rel="noopener" lang="{code}">'
                f'{"English" if code == "en" else LANG_INFO[code]["native"]}</a>') in shown, code
    assert shown.count(f'href="{PAGE}?lang=') == 13
    # on the page of Hindi the quiz in Hindi, its name (which MyGov writes in English) marked as English
    hindi = client.get("/in-the-news?lang=hi").get_data(as_text=True)
    assert (f'<h3 style="margin:0;line-height:1.4" lang="en" dir="auto"><a href="{PAGE}?lang=Hindi#scroll-quiz" target="_blank" rel="noopener">'
            'KASHI TAMIL SANGAMAM 5.0 – QUIZ ON THIRUKKURAL (Hindi)</a></h3>') in hindi
    # a language that MyGov does not have: in English
    assert f'dir="auto"><a href="{SENT}" target="_blank" rel="noopener">KASHI TAMIL SANGAMAM 5.0 – QUIZ ON THIRUKKURAL (English)</a>' in client.get(
        "/in-the-news?lang=sa").get_data(as_text=True)
    # the other cards keep the language of their version on their title (a press release in Hindi on the page of Hindi)
    assert re.search(r'<h3 style="margin:0;line-height:1.4" lang="hi" dir="auto"><a href="https://www\.pib\.gov\.in/', hindi)
    assert "title_lang" not in json.dumps([n for n in news if n is not card])


def test_in_the_gallery():
    from PIL import Image
    seeds = json.loads((ROOT / "data" / "gallery.json").read_text(encoding="utf-8"))
    assert len(seeds) == 47 and seeds[-9] == {
        "key": "mygov-quiz-12-languages", "album": ALBUM,
        "caption": ("Ministry of Education and MyGov: the Kashi Tamil Sangamam 5.0 Quiz on Thirukkural in 12 languages (English, Hindi, "
                    "Assamese, Bengali, Gujarati, Kannada, Tamil, Telugu, Malayalam, Punjabi, Marathi, Odia), 1 December 2026 – "
                    "14 January 2027. Play: " + PAGE),
        "taken_on": "2026-12-01", "file": PICTURE, "sort_order": 90}
    assert len(seeds[-9]["caption"]) <= 300 and seeds[-10]["key"] == "moe-mygov-quiz-poster" and seeds[-10]["file"] == POSTER
    # MyGov's own picture of the quiz, its size kept, nothing of the camera or the editor in it
    data = (ROOT / "data" / "gallery" / PICTURE).read_bytes()
    assert data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) < 100_000 and b"EXIF" not in data and b"XMP " not in data
    with Image.open(ROOT / "data" / "gallery" / PICTURE) as im:
        assert im.size == (540, 360)
    app = make_app(ADMIN_PASSWORD=None)
    client = app.test_client()
    # in the album of the Ministry's posters, in the place of the poster of 24 November (which names "24 November – 12 December")
    album = client.get("/gallery?lang=en&album=" + ALBUM).get_data(as_text=True)
    assert album.count('<figure class="photo">') == 9 and "9 photographs" in album
    assert f'<img src="/files/gallery/{PICTURE}" alt="{seeds[-9]["caption"]}" loading="lazy">' in album and POSTER not in album
    # the newest picture of the album, first in it; and the album, of 1 December, the first of the albums of the Gallery
    first = album.index('<figure class="photo">')
    assert album.index(PICTURE, first) < album.index("kts5-moe-three-initiatives.webp", first) and "12 December 2026, on quiz.mygov.in" not in album
    # the address in its caption opens the quiz
    assert (f'Malayalam, Punjabi, Marathi, Odia), 1 December 2026 – 14 January 2027. Play: <a href="{PAGE}" rel="noopener" target="_blank">'
            f'{PAGE}</a></bdi> <span class="muted">· 01 Dec 2026</span></figcaption>') in album
    # ... and the captions without an address are as they were
    assert "<figcaption><bdi>Ministry of Education: the three initiatives of Kashi Tamil Sangamam 5.0" in album
    captions = re.findall(r"<figcaption>(.*?)</figcaption>", album, flags=re.S)
    assert len(captions) == 9 and [c.count("<a href=") for c in captions] == [1] + [0] * 8
    whole = client.get("/gallery?lang=en").get_data(as_text=True)
    assert whole.count('<figure class="photo">') == 46 and f"/files/gallery/{PICTURE}" in whole and POSTER not in whole
    assert whole.index(f"<bdi>{ALBUM}</bdi>") < whole.index("<bdi>KTS 5.0 in the news</bdi>")
    first = whole.index('<figure class="photo">')
    assert whole.index(f"/files/gallery/{PICTURE}") == whole.index("/files/gallery/kts5-mygov", first)      # the first of its album (since 1.2.261 the albums of 4 December before it)
    r = client.get(f"/files/gallery/{PICTURE}")
    assert r.status_code == 200 and r.mimetype == "image/webp" and r.data == data
    r.close()
    assert client.get(f"/files/gallery/{POSTER}").status_code == 404      # off the public Gallery; its file stays in data/gallery/
    assert (ROOT / "data" / "gallery" / POSTER).exists()
    assert _sql(app, "SELECT file_name, published FROM gallery_photos WHERE file_name IN (?, ?) ORDER BY id", (POSTER, PICTURE)) == [
        (POSTER, 0), (PICTURE, 1)]


def test_the_gallery_of_a_database_of_before_once():
    marks = ("migrate.gallery_mygov_quiz_1202", "seed.gallery.mygov-quiz-12-languages")
    app = make_app(ADMIN_PASSWORD=None)
    assert _sql(app, "SELECT COUNT(*) FROM settings WHERE key IN (?, ?)", marks) == [(2,)]
    # as the live portal is up to 1.2.255: the poster shown, the picture not there
    _sql(app, "UPDATE gallery_photos SET published = 1 WHERE file_name = ?", (POSTER,))
    _sql(app, "DELETE FROM gallery_photos WHERE file_name = ?", (PICTURE,))
    _sql(app, "DELETE FROM settings WHERE key IN (?, ?)", marks)
    again = _start(app)
    assert _sql(again, "SELECT file_name, album, taken_on, published, sort_order FROM gallery_photos WHERE file_name IN (?, ?) ORDER BY id",
                (POSTER, PICTURE)) == [(POSTER, ALBUM, "2026-11-24", 0, 90), (PICTURE, ALBUM, "2026-12-01", 1, 90)]
    assert _sql(again, "SELECT COUNT(*) FROM gallery_photos WHERE album = ? AND published = 1", (ALBUM,)) == [(9,)]
    # once: a poster that CICT shows again in the Console stays shown, and a picture that CICT deletes there does not come back
    _sql(again, "UPDATE gallery_photos SET published = 1 WHERE file_name = ?", (POSTER,))
    _sql(again, "DELETE FROM gallery_photos WHERE file_name = ?", (PICTURE,))
    third = _start(again)
    assert _sql(third, "SELECT file_name, published FROM gallery_photos WHERE file_name IN (?, ?)", (POSTER, PICTURE)) == [(POSTER, 1)]
