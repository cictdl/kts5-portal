"""
KTS 5.0 in the news: the live stream of the inauguration on Doordarshan National (1.2.234). CICT, 28 November 2026:
"https://www.youtube.com/watch?v=0bV8uPVhtbg this link put on the news". A card of its own on 28 November, as the posts of the official
accounts before it.

    python -m pytest tests/test_live_news_1128.py -q
"""
import json

from conftest import ROOT, make_app

URL = "https://www.youtube.com/watch?v=0bV8uPVhtbg"
TITLE = "DD National live: the Hon'ble Vice-President, Shri C. P. Radhakrishnan, inaugurates Kashi Tamil Sangamam 5.0 in Varanasi"
QUOTE = ("Hon'ble Vice President of India Shri C. P. Radhakrishnan inaugurates the 5th edition of Kashi Tamil Sangamam in Varanasi, "
         "celebrating the enduring cultural, linguistic and civilisational bonds between Kashi and Tamil Nadu.")


def test_the_card():
    news = json.loads((ROOT / "data" / "news.json").read_text(encoding="utf-8"))
    (card,) = [n for n in news if URL in json.dumps(n)]
    assert card == {"key": "social-2026-11-28-101", "date": "2026-11-28", "kind": "social", "source": "DD National", "gov": True,
                    "title": TITLE, "quote": QUOTE, "quote_lang": "en",
                    "links": [{"site": "YouTube", "account": "DoordarshanNational", "date": "2026-11-28", "kind": "video", "url": URL}],
                    "versions": [{"lang": "en", "title": TITLE, "url": URL, "time": "9:40 AM"}]}
    # the first of its day; since 1.2.239 the Ministry's own stream (12:30 PM) after it; since 1.2.240 the post of the Hon'ble Prime
    # Minister on X (5:23 PM), the last
    # ... and since 1.2.244 the reports and the posts of the day about them, each in the place of its hour
    three = (card["key"], "social-2026-11-28-106", "social-2026-11-28-107")
    assert tuple(n["key"] for n in news if n["key"] in three) == three and all(n["date"] == "2026-11-28" for n in news if n["key"] in three)
    assert news[-1]["date"] == "2026-12-14" and [n["date"] for n in news] == sorted(n["date"] for n in news)
    assert len({n["key"] for n in news}) == len(news) == 1198      # 832 since 1.2.259; 410 since 1.2.257; 409 since 1.2.255; 391 since 1.2.254; 390 since 1.2.253; 379 since 1.2.246; 378 since 1.2.244; 163: three reports of Hindu Tamil Thisai, 1.2.235; 168 since 1.2.239


def test_on_the_page():
    client = make_app(ADMIN_PASSWORD=None).test_client()
    for code in ("en", "ta", "hi"):
        page = client.get(f"/in-the-news?lang={code}").get_data(as_text=True)
        at = page.index(f'href="{URL}"')
        block = page[page.rindex('<div class="card news-social"', 0, at):page.index("</div>", at)]
        # an official account (saffron), its handle and hour; the headline; the stream's own words; the button "YouTube ▶"
        assert '<span class="pill saffron">DD National</span> <span lang="en" dir="ltr">@DoordarshanNational</span> · 9:40 AM' in block, code
        assert f'<h3 style="margin:0;line-height:1.4" lang="en" dir="ltr"><a href="{URL}" target="_blank" rel="noopener">{TITLE.replace("&#39;", "&#39;").replace(chr(39), "&#39;")}</a></h3>' in block, code
        assert QUOTE.replace("'", "&#39;") in block and "YouTube ▶" in block, code
        # 28 November first, the latest of the days
        assert page.index(URL) < page.index("PRID=2342468"), code
