"""
The Kashi Tamil Sangamam 5.0 Quiz on Thirukkural of MyGov (1.2.213). CICT, 24 November 2026, with the poster of the Ministry of
Education and MyGov and the text of its post: "add this"; asked where: "Pinned notice", "Poster in the Gallery", "In the news".
The quiz: quiz.mygov.in, 24 November 2026, 12:00 AM - 12 December 2026, 11:45 PM; 10 questions in 300 seconds, in English; open to
all Indian citizens; a participation certificate, Rs 1,000 to each of 10 winners (MyGov's terms).

    python -m pytest tests/test_mygov_quiz_1124.py -q
"""
import json

from conftest import ROOT, make_app
from test_timeline import _sql, _start

QUIZ = "https://quiz.mygov.in/quiz/kashi-tamil-sangamam-5-0/?lang=English#scroll-quiz"      # the quiz in 12 languages: the link that CICT sent (1.2.256)
PAGE = "https://quiz.mygov.in/quiz/kashi-tamil-sangamam-5-0/"
OLD = "https://quiz.mygov.in/quiz/kashi-tamil-sangamam-5-0-quiz-on-thirukkural/"      # its page of 24 November, linked up to 1.2.255
TITLE = "Kashi Tamil Sangamam 5.0 – Quizzes on Thirukkural, now live on MyGov"      # the words of 30 November 2026 (1.2.249)
MARK = "seed.notice.mygov_quiz"
ALBUM = "Ministry of Education – KTS 5.0 Posters"


def test_the_notice():
    from kts.db import MYGOV_QUIZ_NOTICE
    assert MYGOV_QUIZ_NOTICE[0] == TITLE
    body = MYGOV_QUIZ_NOTICE[1]
    # since 1.2.249 the two quizzes with their last dates, as the Ministry's post of 30 November 2026 and the pages of MyGov give them
    for words in ("Thirukkural Quiz – The Wisdom of Life", "last date: 31 December 2026, 11:45 PM", "Kashi Tamil Sangamam 5.0 – Quiz on Thirukkural",
                  "1 December 2026 to 14 January 2027", "https://quiz.mygov.in/quiz/thirukkural-quiz-the-wisdom-of-life/",
                  "Open to all Indian citizens", "10 questions in 300 seconds", "a participation certificate", "₹1,000", PAGE, "MyGov"):
        assert words in body, words
    # (1.2.256: the Kashi Tamil Sangamam 5.0 quiz at its page in 12 languages, with the days that page gives)
    assert len(body) < 1300 and "12 December" not in body and OLD not in body
    app = make_app(ADMIN_PASSWORD=None)
    client = app.test_client()
    rows = _sql(app, "SELECT title, category, lang, pinned, published, attachment, link FROM notices WHERE title = ?", (TITLE,))
    assert rows == [(TITLE, "general", "en", 1, 1, "", QUIZ)]
    page = client.get("/notices?lang=en").get_data(as_text=True)
    assert TITLE in page and "Pinned" in page[page.index(TITLE) - 400:page.index(TITLE)]
    nid = _sql(app, "SELECT id FROM notices WHERE title = ?", (TITLE,))[0][0]
    one = client.get(f"/notices/{nid}?lang=en").get_data(as_text=True)
    assert f'href="{QUIZ}"' in one and "Open to all Indian citizens" in one
    # the newest notice: the home page names it among the latest (the others put in on an earlier day, as on the live site)
    _sql(app, "UPDATE notices SET created_at = '2026-11-22T06:00:00+00:00' WHERE title != ?", (TITLE,))
    assert TITLE in client.get("/?lang=en").get_data(as_text=True)


def test_a_live_database_takes_the_notice_once():
    app = make_app(ADMIN_PASSWORD=None)
    _sql(app, "DELETE FROM notices WHERE title = ?", (TITLE,))
    _sql(app, "DELETE FROM settings WHERE key = ?", (MARK,))
    _sql(app, "UPDATE notices SET created_at = '2026-11-22T06:00:00+00:00'")
    again = _start(app)
    first = _sql(again, "SELECT title FROM notices WHERE published = 1 ORDER BY pinned DESC, created_at DESC, id DESC LIMIT 1")
    assert first == [(TITLE,)] and _sql(again, "SELECT value FROM settings WHERE key = ?", (MARK,)) == [("1",)]
    # once: a notice that CICT takes off stays off
    _sql(again, "DELETE FROM notices WHERE title = ?", (TITLE,))
    third = _start(again)
    assert _sql(third, "SELECT COUNT(*) FROM notices WHERE title = ?", (TITLE,)) == [(0,)]


def test_the_poster_in_the_gallery():
    seeds = [s for s in json.loads((ROOT / "data" / "gallery.json").read_text(encoding="utf-8")) if s["key"] == "moe-mygov-quiz-poster"]
    assert len(seeds) == 1
    s = seeds[0]
    assert s["album"] == ALBUM and s["taken_on"] == "2026-11-24" and s["sort_order"] == 90
    assert s["caption"].startswith("Ministry of Education and MyGov: the Kashi Tamil Sangamam 5.0 Quiz on Thirukkural")
    data = (ROOT / "data" / "gallery" / s["file"]).read_bytes()
    assert data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) < 200_000 and b"EXIF" not in data and b"XMP " not in data
    from PIL import Image
    with Image.open(ROOT / "data" / "gallery" / s["file"]) as im:
        assert im.size == (526, 526)
    # since 1.2.256 MyGov's picture of the quiz in 12 languages stands in its place (tests/test_mygov_quiz_1202.py): the poster,
    # which names the days of then, is off the public Gallery and kept in the Console
    client = make_app(ADMIN_PASSWORD=None).test_client()
    album = client.get("/gallery?lang=en&album=" + ALBUM).get_data(as_text=True)
    assert album.count('<figure class="photo">') == 9 and f"/files/gallery/{s['file']}" not in album
    assert client.get(f"/files/gallery/{s['file']}").status_code == 404


def test_in_the_news():
    # since 1.2.256 the card is of 1 December 2026, the quiz in its 12 languages (tests/test_mygov_quiz_1202.py): the card of
    # 24 November, which led to the page of before, is no longer there
    news = json.loads((ROOT / "data" / "news.json").read_text(encoding="utf-8"))
    assert not [n for n in news if n["key"] == "mygov-2026-11-24-kts5-quiz"] and OLD not in json.dumps(news)
    item = next(n for n in news if n["key"] == "mygov-2026-12-01-kts5-quiz")
    assert item["date"] == "2026-12-01" and item["kind"] == "article" and item["source"] == "MyGov" and item["versions"][0]["url"] == QUIZ
    assert [n["date"] for n in news] == sorted(n["date"] for n in news)
    page = make_app(ADMIN_PASSWORD=None).test_client().get("/in-the-news?lang=en").get_data(as_text=True)
    day = page[page.index(">24 Nov 2026</h2>"):page.index(">22 Nov 2026</h2>")]
    assert '<span class="pill">MyGov</span>' not in day and "QUIZ ON THIRUKKURAL" not in day
    day = page[page.index(">01 Dec 2026</h2>"):page.index(">30 Nov 2026</h2>")]
    assert '<span class="pill">MyGov</span>' in day and "KASHI TAMIL SANGAMAM 5.0 – QUIZ ON THIRUKKURAL (English)" in day and "quiz.mygov.in ↗" in day
