"""
The Quiz on Thirukkural of MyGov, highlighted on the home page (1.2.215). CICT, 25 November 2026: "Kashi Tamil Sangamam 5.0 – Quiz
on Thirukkural on MyGov, 24 November – 12 December 2026 Highlighting link on Home page". A band of its own under the band of the
Academic Orientation - deep green, large bold white letters, a blinking NEW - that opens the quiz on quiz.mygov.in; its words are
the title of the pinned notice (1.2.213), and it is there while that notice is published and the quiz runs (to 12 December 2026,
11:45 PM IST).

    python -m pytest tests/test_quiz_band_1125.py -q
"""
import re
from datetime import datetime

from conftest import ROOT, make_app
from test_timeline import _sql

QUIZ = "https://quiz.mygov.in/quiz/kashi-tamil-sangamam-5-0-quiz-on-thirukkural/"
WISDOM = "https://quiz.mygov.in/quiz/thirukkural-quiz-the-wisdom-of-life/"      # the second quiz of MyGov (1.2.249)
TITLE = "Kashi Tamil Sangamam 5.0 – Quizzes on Thirukkural, now live on MyGov"      # the words of 30 November 2026 (1.2.249)


def _at(monkeypatch, moment):
    """The clock of the public pages at that moment (IST)."""
    from kts import public
    when = datetime.fromisoformat(moment + "+05:30")
    monkeypatch.setattr(public, "now_ist", lambda: when)


def _contrast(a, b):
    """The contrast of two colours as WCAG 2 counts it."""
    def lum(h):
        r, g, bl = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
        f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4  # noqa: E731
        return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(bl)
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _band(page):
    if '<div class="quiz-band"' not in page:
        return None
    return page[page.index('<div class="quiz-band"'):page.index('<nav class="quick-links"')]


def test_the_band_on_the_home_page(monkeypatch):
    _at(monkeypatch, "2026-12-01T10:00:00")
    app = make_app(ADMIN_PASSWORD=None)
    client = app.test_client()
    page = client.get("/?lang=en").get_data(as_text=True)
    band = _band(page)
    assert band is not None
    # the title of the notice, large and bold
    head = re.search(r'<span class="quiz-head" lang="en" dir="auto" style="([^"]+)"><span aria-hidden="true">🏆 </span>(.*?)</span>', band, flags=re.S)
    assert head and head.group(2) == TITLE and "color:#fff;font-weight:800;font-size:1.4rem" in head.group(1)
    # under it the two quizzes, each leading to its own page on quiz.mygov.in in a new tab, with its last date (1.2.249)
    links = re.findall(r'<a class="quiz-link" href="([^"]+)" target="_blank" rel="noopener" lang="en" dir="ltr" style="([^"]+)">'
                       r'<span aria-hidden="true">📌 </span>([^<]+) <span aria-hidden="true">↗</span></a> · Last date: <bdi>([^<]+)</bdi>', band)
    assert [(u, name, day) for u, _style, name, day in links] == [(WISDOM, "Thirukkural Quiz – The Wisdom of Life", "31 Dec 2026"),
                                                                 (QUIZ, "Kashi Tamil Sangamam 5.0 – Quiz on Thirukkural", "14 Jan 2027")]
    assert all("color:#ffd166;font-weight:700" in style for _u, style, _n, _d in links) and band.count('class="quiz-item"') == 2
    # deep green, on which the white of the title and the gold of the links are read with ease (7.1:1 and 4.9:1 at its lightest)
    assert "background:linear-gradient(90deg,#0b5132,#0e6540)" in band and '<span class="new-badge">NEW</span>' in band
    assert _contrast("#ffffff", "#0e6540") > 7 and _contrast("#ffd166", "#0e6540") > 4.5
    # the keyboard sees where it is on the two bands: a white outline, in the style sheet (its version 54)
    css = (ROOT / "static" / "css" / "portal.css").read_text(encoding="utf-8")
    assert ".acad-band a:focus-visible, .quiz-band a:focus-visible { outline: 3px solid #fff; outline-offset: 3px;" in css
    assert '<link rel="stylesheet" href="/static/css/portal.css?v=59">' in page and "<style" not in page
    # ... and a link to the notice, for what the quizzes are
    nid = _sql(app, "SELECT id FROM notices WHERE title = ?", (TITLE,))[0][0]
    assert f'<a class="quiz-notice" href="/notices/{nid}"' in band and "Read more" in band
    assert band.count('class="quiz-notice"') == 1 and band.count('class="quiz-link"') == 2 and band.count('class="quiz-head"') == 1
    # under the band of the Academic Orientation, above the quick links and the hero
    at = [page.index(mark) for mark in ('class="nodal-attention"', 'class="acad-band"', 'class="quiz-band"', 'class="quick-links"', 'class="hero"')]
    assert at == sorted(at)
    # in another language the title stays as the notice has it and the names of the quizzes as MyGov has them, in English; the rest
    # in the language
    from kts.i18n import CATALOG
    tamil = _band(client.get("/?lang=ta").get_data(as_text=True))
    assert TITLE in tamil and CATALOG["ta"]["common.read_more"] in tamil and CATALOG["ta"]["circ.new"] in tamil
    assert "Thirukkural Quiz – The Wisdom of Life" in tamil and f"· {CATALOG['ta']['paper.due']}: <bdi>" in tamil
    for code in CATALOG:
        other = _band(client.get(f"/?lang={code}").get_data(as_text=True))
        assert other is not None and other.count('class="quiz-link"') == 2 and f'href="{WISDOM}"' in other and f'href="{QUIZ}"' in other, code
    # on the home page only
    assert _band(client.get("/programme?lang=en").get_data(as_text=True)) is None


def test_while_the_quizzes_run(monkeypatch):
    from kts.db import MYGOV_QUIZ_UNTIL, MYGOV_QUIZZES
    # the last minute of each as its page on quiz.mygov.in gives it: 31 December 2026 and 14 January 2027, 11:45 PM
    assert [(q["title"], q["url"], q["until"]) for q in MYGOV_QUIZZES] == [
        ("Thirukkural Quiz – The Wisdom of Life", WISDOM, "2026-12-31T23:45"),
        ("Kashi Tamil Sangamam 5.0 – Quiz on Thirukkural", QUIZ, "2027-01-14T23:45")]
    assert MYGOV_QUIZ_UNTIL == "2027-01-14T23:45"
    client = make_app(ADMIN_PASSWORD=None).test_client()
    for moment, names in (("2026-11-30T17:00:00", 2), ("2026-12-13T08:00:00", 2), ("2026-12-31T23:45:00", 2), ("2026-12-31T23:46:00", 1),
                          ("2027-01-14T23:45:00", 1), ("2027-01-14T23:46:00", 0), ("2027-02-01T00:00:00", 0)):
        _at(monkeypatch, moment)
        band = _band(client.get("/?lang=en").get_data(as_text=True))
        assert (band.count('class="quiz-link"') if band else 0) == names, moment
        if names == 1:      # the quiz that is over is no longer named
            assert WISDOM not in band and f'href="{QUIZ}"' in band and "14 Jan 2027" in band, moment


def test_it_follows_the_notice(monkeypatch):
    _at(monkeypatch, "2026-12-01T10:00:00")
    app = make_app(ADMIN_PASSWORD=None)
    client = app.test_client()
    # in the words of CICT, when CICT rewords the notice in the Console
    _sql(app, "UPDATE notices SET title = 'Play the Thirukkural quizzes on MyGov <now>' WHERE title = ?", (TITLE,))
    band = _band(client.get("/?lang=en").get_data(as_text=True))
    assert "Play the Thirukkural quizzes on MyGov &lt;now&gt;" in band and TITLE not in band and f'href="{QUIZ}"' in band
    # ... and in the language that the notice has then
    _sql(app, "UPDATE notices SET lang = 'ta' WHERE link = ?", (QUIZ,))
    assert '<span class="quiz-head" lang="ta" dir="auto"' in _band(client.get("/?lang=en").get_data(as_text=True))
    # taken off the notices, the band goes with it
    _sql(app, "UPDATE notices SET published = 0 WHERE link = ?", (QUIZ,))
    assert _band(client.get("/?lang=en").get_data(as_text=True)) is None
    _sql(app, "UPDATE notices SET published = 1 WHERE link = ?", (QUIZ,))
    assert _band(client.get("/?lang=en").get_data(as_text=True)) is not None
    # a notice set to appear later is not announced before its time
    _sql(app, "UPDATE notices SET publish_at = '2999-01-01T00:00:00+00:00' WHERE link = ?", (QUIZ,))
    assert _band(client.get("/?lang=en").get_data(as_text=True)) is None
    # deleted, no band and no error
    _sql(app, "DELETE FROM notices WHERE link = ?", (QUIZ,))
    r = client.get("/?lang=en")
    assert r.status_code == 200 and _band(r.get_data(as_text=True)) is None


def test_the_notice_of_24_november_takes_the_words_of_today_once():
    from kts.db import MYGOV_QUIZ_NOTICE, MYGOV_QUIZ_NOTICE_1124
    from test_timeline import _start
    old_title, old_body = MYGOV_QUIZ_NOTICE_1124
    assert old_title == "Kashi Tamil Sangamam 5.0 – Quiz on Thirukkural on MyGov, 24 November – 12 December 2026" and MYGOV_QUIZ_NOTICE[0] == TITLE
    # a database of before: the notice as it came on 24 November, and no mark of this release
    app = make_app(ADMIN_PASSWORD=None)
    _sql(app, "UPDATE notices SET title = ?, body = ? WHERE link = ?", (old_title, old_body, QUIZ))
    _sql(app, "DELETE FROM settings WHERE key = 'migrate.mygov_quizzes_1130'")
    again = _start(app)
    assert _sql(again, "SELECT title, body, pinned, published FROM notices WHERE link = ?", (QUIZ,)) == [(TITLE, MYGOV_QUIZ_NOTICE[1], 1, 1)]
    assert _sql(again, "SELECT value FROM settings WHERE key = 'migrate.mygov_quizzes_1130'") == [("1",)]
    # once: reworded in the Console afterwards, it keeps the words of the Console
    _sql(again, "UPDATE notices SET title = ?, body = ? WHERE link = ?", (old_title, old_body, QUIZ))
    assert _sql(_start(again), "SELECT title FROM notices WHERE link = ?", (QUIZ,)) == [(old_title,)]
    # a notice that CICT had reworded before this release keeps its words
    app = make_app(ADMIN_PASSWORD=None)
    _sql(app, "UPDATE notices SET title = 'The quiz of MyGov', body = ? WHERE link = ?", (old_body, QUIZ))
    _sql(app, "DELETE FROM settings WHERE key = 'migrate.mygov_quizzes_1130'")
    assert _sql(_start(app), "SELECT title FROM notices WHERE link = ?", (QUIZ,)) == [("The quiz of MyGov",)]
