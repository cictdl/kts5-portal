"""
The speech of the Hon'ble Prime Minister on KTS 5.0 on the page KTS 5.0 in the news too (1.2.265). CICT, 7 December 2026, asked
whether the short linked on the home page (1.2.264) should be on the news page as his post on X is: "yes add in news also".

    python -m pytest tests/test_pm_speech_news_1207.py -q
"""
import datetime as dt
import json
from html import unescape

from conftest import ROOT, make_app

URL = "https://www.youtube.com/shorts/pPDZAIoSbN8"
TITLE = "The Hon’ble Prime Minister’s speech on Kashi Tamil Sangamam 5.0"
NEWS = json.loads((ROOT / "data" / "news.json").read_text(encoding="utf-8"))


def test_the_card():
    (card,) = [x for x in NEWS if URL in json.dumps(x)]
    assert card == {"key": "social-2026-12-06-257", "date": "2026-12-06", "kind": "social", "source": "Dinamalar", "gov": False,
                    "title": TITLE, "quote": "காசி தமிழ் சங்கத்தில் திருக்குறள் ஒலிக்கிறது", "quote_lang": "ta",
                    "links": [{"site": "YouTube", "account": "Dinamalardaily", "date": "2026-12-06", "kind": "video", "url": URL}],
                    "versions": [{"lang": "en", "title": TITLE, "url": URL, "time": "7:20 PM"}]}
    # the same short as on the home page
    speech = json.loads((ROOT / "data" / "home_speech.json").read_text(encoding="utf-8"))
    assert (speech["url"], speech["date"], speech["time"], speech["title"]) == (URL, card["date"], "7:20 PM", card["quote"])
    # on its day at the place of its hour
    day = [x for x in NEWS if x["date"] == "2026-12-06"]
    at = day.index(card)
    clock = lambda x: dt.datetime.strptime(x["versions"][0]["time"], "%I:%M %p")  # noqa: E731
    assert len(day) == 48 and clock(day[at - 1]) <= clock(card) < clock(day[at + 1])
    assert len(NEWS) == len({x["key"] for x in NEWS}) == 1198


def test_on_the_news_page():
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = unescape(client.get("/in-the-news?lang=en").get_data(as_text=True))
    assert TITLE in page and page.count(f'href="{URL}"') >= 1 and "காசி தமிழ் சங்கத்தில் திருக்குறள் ஒலிக்கிறது" in page
    assert page.count('<div class="card news-') == 1198
    assert page.index(TITLE) < page.index(">05 Dec 2026</h2>")
    assert page.index(">06 Dec 2026</h2>") < page.index(TITLE)
