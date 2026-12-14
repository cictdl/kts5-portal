"""
The post of the Hon'ble Prime Minister on X on the home page, very small (1.2.240). CICT, 29 November 2026:
"https://x.com/narendramodi/status/2126645730068906275?s=08 add the tweet at the Home page. very small". The post of 28 November
2026, 5:23 PM (IST), on the commencement of Kashi Tamil Sangamam 5.0: one small line under the photographs of the release - who and
when, the sentence on the 50 languages in the Prime Minister's own words (Tamil on the Tamil page, English elsewhere) and a link to
the post on X - while the Console's switch home.pm_post shows it.

    python -m pytest tests/test_pm_post_1129.py -q
"""
import json
import re
from html import unescape

from conftest import ROOT, make_app
from test_reserve_1111 import LANGS

URL = "https://x.com/narendramodi/status/2126645730068906275"
EN = "It is wonderful that the translation of Thirukkural has been released in 50 languages, including 10 foreign languages."
TA = "10 வெளிநாட்டு மொழிகள் உட்பட 50 மொழிகளில் திருக்குறள் மொழிபெயர்க்கப்பட்டு வெளியிடப்பட்டிருப்பது அற்புதமானது."


def _block(page):
    if '<aside class="home-post"' not in page:
        return None
    start = page.index('<aside class="home-post"')
    return page[start:page.index("</aside>", start)]


def test_the_data_of_the_post():
    post = json.loads((ROOT / "data" / "home_post.json").read_text(encoding="utf-8"))
    assert post == {"site": "X", "account": "narendramodi", "url": URL, "date": "2026-11-28", "time": "5:23 PM", "quote": {"en": EN, "ta": TA}}
    # the day and the hour of a post on X are in its number (the milliseconds since 4 November 2010, 01:42:54.657 UTC)
    from datetime import datetime, timedelta, timezone
    posted = datetime.fromtimestamp(((int(URL.rsplit("/", 1)[1]) >> 22) + 1288834974657) / 1000, timezone.utc) + timedelta(hours=5, minutes=30)
    assert posted.strftime("%Y-%m-%d %I:%M %p").replace(" 0", " ") == f'{post["date"]} {post["time"]}'


def test_one_small_line_on_the_home_page():
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/?lang=en").get_data(as_text=True)
    block = _block(page)
    assert block is not None
    text = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", "", block))).strip()
    assert text == f"Hon’ble Prime Minister Shri Narendra Modi · 28 Nov 2026: “{EN}” X · @narendramodi ↗"
    # small: one paragraph of small letters, no picture, no heading, no frame; one link, which opens the post on X in a new tab
    assert block.count("<p ") == 1 and "font-size:.9rem" in block and "<img" not in block and "<h" not in block
    assert re.findall(r'<a class="home-post-link" href="([^"]+)" target="_blank" rel="noopener" lang="en" dir="ltr"', block) == [URL]
    assert block.count("<a ") == 1 and page.count(URL) == 1
    assert f'<span class="home-post-quote" lang="en" dir="auto" style="color:var(--ink)">“{EN}”</span>' in unescape(block)
    assert 'aria-label="X · @narendramodi"' in block
    # nothing of X on the portal
    assert "platform.twitter.com" not in page and "twitter-tweet" not in page and "<iframe" not in page
    # under the photographs of the release, above the quick links and the hero
    at = [page.index(mark) for mark in ('class="home-photo"', 'class="home-post"', 'class="quick-links"', 'class="hero"')]
    assert at == sorted(at)
    # on the home page only
    assert _block(client.get("/programme?lang=en").get_data(as_text=True)) is None


def test_the_words_of_the_prime_minister_in_tamil_on_the_tamil_page():
    from kts.i18n import CATALOG
    app = make_app(ADMIN_PASSWORD=None)
    client = app.test_client()
    tamil = unescape(_block(client.get("/?lang=ta").get_data(as_text=True)))
    assert f'<span class="home-post-quote" lang="ta" dir="auto" style="color:var(--ink)">“{TA}”</span>' in tamil and EN not in tamil
    for code in LANGS:
        block = _block(client.get(f"/?lang={code}").get_data(as_text=True))
        assert block is not None and f'href="{URL}"' in block, code
        block = unescape(block)
        if code != "ta":      # elsewhere his English, marked as English
            assert f'lang="en" dir="auto" style="color:var(--ink)">“{EN}”</span>' in block and TA not in block, code
        # who: as the portal names the Prime Minister in that language (the text of the catalogue)
        assert f'<span class="home-post-by">{CATALOG[code]["set.pm_quote_by"]}</span>' in block, code
        if code != "en":
            assert "Hon’ble Prime Minister Shri Narendra Modi" not in block, code
        # the sentence and the link in one left-to-right run: on a right-to-left page (Urdu, Kashmiri) the link follows the end of
        # the sentence and is not set into it (the review of 1.2.240)
        assert re.search(r'</bdi>: <span dir="ltr"><span class="home-post-quote" lang="(en|ta)" dir="auto"[^>]*>“[^<]+”</span> '
                         r'<a class="home-post-link" [^>]+>X · @narendramodi <span aria-hidden="true">↗</span></a></span></p>', block), code


def test_the_switch_of_the_console():
    from kts.admin import SETTING_GROUPS
    from kts.db import DEFAULT_SETTINGS, set_setting
    assert DEFAULT_SETTINGS["home.pm_post"] == "1"
    site = {k: (label, kind) for k, label, kind in dict(SETTING_GROUPS)["Site"]}
    assert site["home.pm_post"][1] == "bool" and site["home.pm_post"][0].startswith("Show the post of the Hon’ble Prime Minister on X")
    app = make_app(ADMIN_PASSWORD=None)
    client = app.test_client()
    with app.app_context():
        set_setting("home.pm_post", "0")
    page = client.get("/?lang=en").get_data(as_text=True)
    assert _block(page) is None and URL not in page and '<section class="home-photo"' in page
    with app.app_context():
        set_setting("home.pm_post", "1")
        set_setting("home.photo", "0")      # without the photographs the line stays
    page = client.get("/?lang=en").get_data(as_text=True)
    assert _block(page) is not None and '<section class="home-photo"' not in page
    # the name on the line is not the Console's field of the card with the photograph: reworded or emptied there, the line keeps it
    with app.app_context():
        set_setting("home.pm_quote_by", "")
    assert '<span class="home-post-by">Hon’ble Prime Minister Shri Narendra Modi</span>' in unescape(_block(client.get("/?lang=en").get_data(as_text=True)))
    with app.app_context():
        set_setting("home.pm_quote_by", "The Prime Minister")
    block = unescape(_block(client.get("/?lang=hi").get_data(as_text=True)))
    assert "The Prime Minister" not in block and "माननीय प्रधानमंत्री श्री नरेंद्र मोदी" in block


def test_the_card_on_the_news_page():
    """Asked whether the post should be in the news too, CICT: "yes add in news also"."""
    news = json.loads((ROOT / "data" / "news.json").read_text(encoding="utf-8"))
    card = next(n for n in news if n["key"] == "social-2026-11-28-107")      # 28 November 2026, 5:23 PM (the last of its day until 1.2.244)
    title = "The Hon’ble Prime Minister on the commencement of Kashi Tamil Sangamam 5.0 and the Thirukkural in 50 languages"
    assert card["key"] == "social-2026-11-28-107" and card["date"] == "2026-11-28" and card["kind"] == "social" and card["gov"] is True
    assert card["source"] == "Hon’ble Prime Minister Shri Narendra Modi" and card["title"] == title and card["quote_lang"] == "en"
    assert card["links"] == [{"site": "X", "account": "narendramodi", "date": "2026-11-28", "kind": "post", "url": URL}]
    assert card["versions"] == [{"lang": "en", "title": title, "url": URL, "time": "5:23 PM"}]
    # three sentences of the post, as posted, the one of the home page the last of them
    assert card["quote"].startswith("The theme of this year’s Sangamam, ‘Thirukkural Payilvom’ (Let us learn the Thirukkural), is particularly special.")
    assert card["quote"].endswith(EN) and "#" not in card["quote"] and "http" not in card["quote"]
    assert len(news) == len({n["key"] for n in news}) == 1198 and sum(1 for n in news if URL in json.dumps(n)) == 1
    import datetime as dt
    times = [dt.datetime.strptime(n["versions"][0]["time"], "%I:%M %p") for n in news if n["date"] == "2026-11-28" and n["versions"][0].get("time")]
    assert times == sorted(times) and len(times) > 3      # three until 1.2.244
    page = unescape(make_app(ADMIN_PASSWORD=None).test_client().get("/in-the-news?lang=en").get_data(as_text=True))
    assert title in page and f'href="{URL}"' in page and 'title="@narendramodi"' in page and card["quote"] in page
    assert '<span class="pill saffron">Hon’ble Prime Minister Shri Narendra Modi</span>' in page
