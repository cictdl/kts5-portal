"""
The speech of the Hon'ble Prime Minister on KTS 5.0 on the home page (1.2.264). CICT, 7 December 2026:
"https://www.youtube.com/shorts/pPDZAIoSbN8 Prime Minister's Speech on KTS 5.0 give link on the home page". The short on YouTube
(the channel of Dinamalar, 6 December 2026): one small line under the Prime Minister's post on X - who and when, "Speech on Kashi
Tamil Sangamam 5.0" in the language of the page, and a link that opens the short on YouTube in a new tab - while the Console's
switch home.pm_speech shows it.

    python -m pytest tests/test_pm_speech_1207.py -q
"""
import json
import re
from html import unescape

from conftest import ROOT, make_app
from test_reserve_1111 import LANGS

URL = "https://www.youtube.com/shorts/pPDZAIoSbN8"
EN = "Speech on Kashi Tamil Sangamam 5.0"
TA = "காசி தமிழ்ச் சங்கமம் 5.0 குறித்த உரை"


def _block(page):
    if '<aside class="home-speech"' not in page:
        return None
    start = page.index('<aside class="home-speech"')
    return page[start:page.index("</aside>", start)]


def _text(block):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", "", block))).strip()


def test_the_data_of_the_short():
    data = json.loads((ROOT / "data" / "home_speech.json").read_text(encoding="utf-8"))
    assert data == {"site": "YouTube", "channel": "Dinamalar", "handle": "Dinamalardaily", "id": "pPDZAIoSbN8", "url": URL,
                    "date": "2026-12-06", "time": "7:20 PM", "seconds": 82, "title": "காசி தமிழ் சங்கத்தில் திருக்குறள் ஒலிக்கிறது"}


def test_one_small_line_on_the_home_page():
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/?lang=en").get_data(as_text=True)
    block = _block(page)
    assert block is not None
    assert _text(block) == f"Hon’ble Prime Minister Shri Narendra Modi · 06 Dec 2026: {EN} ▶ YouTube · Dinamalar ↗"
    # small: one paragraph of small letters, no picture, no heading; one link, which opens the short on YouTube in a new tab
    assert block.count("<p ") == 1 and "font-size:.9rem" in block and "<img" not in block and "<h" not in block
    assert re.findall(r'<a class="home-speech-link" href="([^"]+)" target="_blank" rel="noopener" lang="en" dir="ltr"', block) == [URL]
    assert block.count("<a ") == 1 and page.count(URL) == 1 and 'aria-label="YouTube · Dinamalar"' in block
    # nothing of YouTube on the portal
    assert "youtube.com/embed" not in block and "<iframe" not in block and "ytimg" not in block
    # under the post on X, above the quick links and the hero
    at = [page.index(mark) for mark in ('class="home-photo"', 'class="home-post"', 'class="home-speech"', 'class="quick-links"', 'class="hero"')]
    assert at == sorted(at)
    # on the home page only
    assert _block(client.get("/programme?lang=en").get_data(as_text=True)) is None


def test_the_words_in_every_language():
    from kts.i18n import CATALOG
    assert CATALOG["en"]["set.pm_speech"] == EN and CATALOG["ta"]["set.pm_speech"] == TA
    assert CATALOG["hi"]["set.pm_speech"] == "काशी तमिल संगमम 5.0 पर संबोधन"
    client = make_app(ADMIN_PASSWORD=None).test_client()
    for code in LANGS:
        words = CATALOG[code]["set.pm_speech"]
        assert words and words == words.strip() and "5.0" in words and not any(ord(ch) < 32 for ch in words), code
        block = _block(client.get(f"/?lang={code}").get_data(as_text=True))
        assert block is not None and f'href="{URL}"' in block, code
        block = unescape(block)
        assert f'<span class="home-post-by">{CATALOG[code]["set.pm_quote_by"]}</span>' in block, code
        assert f'<span class="home-speech-what" style="color:var(--ink)">{words}</span> <a class="home-speech-link" ' in block, code
        if code != "en":
            assert EN not in block and "Hon’ble Prime Minister Shri Narendra Modi" not in block, code
        # the link: a left-to-right island of its own after the words (on a right-to-left page it follows them)
        assert re.search(r'<span aria-hidden="true">▶</span> YouTube · Dinamalar <span aria-hidden="true">↗</span></a></p>\s*</div>\s*$', block), code


def test_the_switch_of_the_console():
    from kts.admin import SETTING_GROUPS
    from kts.db import DEFAULT_SETTINGS, set_setting
    assert DEFAULT_SETTINGS["home.pm_speech"] == "1"
    site = {k: (label, kind) for k, label, kind in dict(SETTING_GROUPS)["Site"]}
    assert site["home.pm_speech"][1] == "bool" and site["home.pm_speech"][0].startswith("Show the link to the speech of the Hon’ble Prime Minister")
    app = make_app(ADMIN_PASSWORD=None)
    client = app.test_client()
    with app.app_context():
        set_setting("home.pm_speech", "0")
    page = client.get("/?lang=en").get_data(as_text=True)
    assert _block(page) is None and URL not in page and '<aside class="home-post"' in page
    with app.app_context():
        set_setting("home.pm_speech", "1")
        set_setting("home.pm_post", "0")      # without the post on X the line stays
    page = client.get("/?lang=en").get_data(as_text=True)
    assert _block(page) is not None and '<aside class="home-post"' not in page
