"""
The release of the Press Information Bureau on the close of Kashi Tamil Sangamam 5.0 (1.2.276). CICT, 14 December 2026: the English
page (PRID 2348848, 12 December 2026, 7:00 PM, PIB Delhi) "add at the news", and its Urdu, Marathi, Hindi, Gujarati, Odia, Tamil
and Kannada pages. One card of eight pages on "KTS 5.0 in the news", the first of 12 December.

    python -m pytest tests/test_pib_close_1212.py -q
"""
import json
from html import unescape

from conftest import ROOT, make_app

NEWS = json.loads((ROOT / "data" / "news.json").read_text(encoding="utf-8"))
KEY = "pib-2026-12-12-kts5-concluding-ceremony"
PRIDS = {"en": "2348848", "gu": "2348902", "hi": "2348907", "kn": "2348950", "mr": "2348940", "or": "2348946", "ta": "2348869",
         "ur": "2348919"}
TITLE = "Raksha Mantri calls for practising the teachings of Thiruvalluvar in everyday life"


def test_the_card():
    (card,) = [x for x in NEWS if x["key"] == KEY]
    assert [x for x in NEWS if x["kind"] == "press" and x["date"] == "2026-12-12"][-1] is card and card["date"] == "2026-12-12" and card["kind"] == "press" and card["source"] == "Press Information Bureau"
    assert [v["lang"] for v in card["versions"]] == list(PRIDS)
    for v in card["versions"]:
        assert v["url"] == f"https://www.pib.gov.in/PressReleasePage.aspx?PRID={PRIDS[v['lang']]}" and v["time"] == "7:00 PM"
        assert v["title"] and v["ministry"] and v["office"].startswith("PIB ") and "fbclid" not in v["url"] and "reg=" not in v["url"]
    en = card["versions"][0]
    assert (en["title"], en["subtitle"], en["office"], en["ministry"]) == (
        TITLE, "India’s soul has always been rooted in togetherness: Shri Rajnath Singh", "PIB Delhi", "Ministry of Education")
    assert len(NEWS) == len({x["key"] for x in NEWS}) == 1198 and sum(1 for x in NEWS if x["kind"] == "press") == 41
    assert sum(1 for x in NEWS if "PRID=2348848" in json.dumps(x)) == 1


def test_on_the_news_page():
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = unescape(client.get("/in-the-news?lang=en").get_data(as_text=True))
    assert TITLE in page and "PRID=2348907" in page and "PRID=2348869" in page and "fbclid" not in page
    assert page.index(TITLE) < page.index("Highlights of the ninth day of Kashi Tamil Sangamam 5.0")      # the newest day first
