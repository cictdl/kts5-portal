"""
Release 1.2.244 (30 November 2026): the news of the first three days of Kashi Tamil Sangamam 5.0 (28-30 November 2026) on "KTS 5.0 in
the news" - the press releases of the Press Information Bureau in their languages, the reports of the press, the posts of the
official accounts - and the new shorts and videos of the official channels in the Gallery.

CICT, 30 November 2026: "Ministry of Education, Central Institute of Classical Tamil ..., Kashi Tamil Sangamam ... Kashi Tamil
Sangamam 5.0. update all the news in portal news and gallery".
"""
import datetime as dt
import json
import re
from html import unescape
from pathlib import Path

from conftest import make_app

ROOT = Path(__file__).resolve().parent.parent
NEWS = json.loads((ROOT / "data" / "news.json").read_text(encoding="utf-8"))
SHORTS = json.loads((ROOT / "data" / "shorts.json").read_text(encoding="utf-8"))
VIDEOS = json.loads((ROOT / "data" / "videos.json").read_text(encoding="utf-8"))
DAYS = ("2026-11-28", "2026-11-29", "2026-11-30")
# the cards that release 1.2.259 put on these days (the releases of the Press Information Bureau of 30 November, CICT's post of that
# evening, the reports of the press read on 3 December)
LATER = ["akashvaninews-2026-11-30-kts5-2", "amarujala-2026-11-30-kts5-2", "amarujala-2026-11-30-kts5-3", "amarujala-2026-11-30-kts5-4", "bhaskarhindi-2026-11-30-kts5", "bhaskarhindi-2026-11-30-kts5-2", "dainikjagran-2026-11-30-kts5", "dainikjagran-2026-11-30-kts5-2", "ddindia-2026-11-30-kts5", "ddindia-2026-11-30-kts5-2", "ddnews-2026-11-30-kts5", "ddnews-2026-11-30-kts5-2", "dinamalarkalvimalar-2026-11-30-kts5", "dinamalarkalvimalar-2026-11-30-kts5-2", "dinamalarkalvimalar-2026-11-30-kts5-3", "etvbharat-2026-11-30-kts5", "etvbharattamilnadu-2026-11-30-kts5", "gstv-2026-11-30-kts5", "hindustan-2026-11-30-kts5-3", "hindustan-2026-11-30-kts5-4", "hindustan-2026-11-30-kts5-5", "hindustan-2026-11-30-kts5-6", "hindusthansamachar-2026-11-28-kts5-10", "hindusthansamachar-2026-11-28-kts5-11", "hindusthansamachar-2026-11-28-kts5-12", "hindusthansamachar-2026-11-28-kts5-13", "hindusthansamachar-2026-11-28-kts5-8", "hindusthansamachar-2026-11-28-kts5-9", "hindusthansamachar-2026-11-29-kts5-5", "hindusthansamachar-2026-11-29-kts5-6", "hindusthansamachar-2026-11-30-kts5", "hindusthansamachar-2026-11-30-kts5-2", "hindusthansamachar-2026-11-30-kts5-3", "hindusthansamachar-2026-11-30-kts5-4", "inanews-2026-11-30-kts5", "janwarta-2026-11-30-kts5", "navbharatlive-2026-11-30-kts5", "navbharatlive-2026-11-30-kts5-2", "news18hindi-2026-11-30-kts5", "pib-2026-11-30-kts5-nbt-namo-ghat", "pib-2026-11-30-kts5-prayagraj", "singraulimirror-2026-11-30-kts5", "social-2026-11-30-174", "socialnewsxyz-2026-11-30-kts5", "suryaa-2026-11-30-kts5", "suryaa-2026-11-30-kts5-2", "suryaa-2026-11-30-kts5-3", "thehawk-2026-11-30-kts5", "theprint-2026-11-30-kts5", "therightnews-2026-11-30-kts5"]
# the reports of these days that release 1.2.277 found (the earlier searches had missed them)
ADDED_1277 = ["bharatexpress-2026-11-28-kts5", "gujaratmitra-2026-11-28-kts5", "hindusthansamachar-2026-11-28-kts5-14", "hindusthansamachar-2026-11-28-kts5-15", "hindusthansamachar-2026-11-28-kts5-16", "hindusthansamachar-2026-11-28-kts5-17", "hindusthansamachar-2026-11-28-kts5-18", "hindusthansamachar-2026-11-28-kts5-19", "hindusthansamachar-2026-11-28-kts5-20", "hindusthansamachar-2026-11-28-kts5-21", "hindusthansamachar-2026-11-28-kts5-22", "hindusthansamachar-2026-11-28-kts5-23", "hindusthansamachar-2026-11-28-kts5-24", "hindusthansamachar-2026-11-29-kts5-10", "hindusthansamachar-2026-11-29-kts5-11", "hindusthansamachar-2026-11-29-kts5-12", "hindusthansamachar-2026-11-29-kts5-13", "hindusthansamachar-2026-11-29-kts5-7", "hindusthansamachar-2026-11-29-kts5-8", "hindusthansamachar-2026-11-29-kts5-9", "hindutamilthisai-2026-11-29-kts5-2", "kannadaprabha-2026-11-29-kts5", "publictv-2026-11-28-kts5", "publictv-2026-11-28-kts5-2", "publictv-2026-11-28-kts5-3", "socialnewsxyz-2026-11-28-kts5", "suryaa-2026-11-28-kts5", "uni-2026-11-28-kts5-2", "uni-2026-11-28-kts5-3", "uni-2026-11-28-kts5-4", "uni-2026-11-28-kts5-5", "uni-2026-11-30-kts5", "vishwavani-2026-11-28-kts5"]
NEW = [x for x in NEWS if x["date"] in DAYS and x["key"] not in ("social-2026-11-28-101", "social-2026-11-28-106", "social-2026-11-28-107")
       and x["key"] not in LATER and x["key"] not in ADDED_1277]
PRESS = [x for x in NEW if x["kind"] == "press"]
REPORTS = [x for x in NEW if x["kind"] == "article"]
POSTS = [x for x in NEW if x["kind"] == "social"]
clock = lambda text: dt.datetime.strptime(text, "%I:%M %p")  # noqa: E731


def test_the_cards_of_the_three_days():
    assert len(NEWS) == len({x["key"] for x in NEWS}) == 1198 and len(NEW) == 219      # 219 since 1.2.253 (the shorts up to 30 November, 11:27 PM)
    assert (len(PRESS), len(REPORTS), len(POSTS)) == (9, 166, 44)
    assert [sum(1 for x in NEW if x["date"] == d) for d in DAYS] == [125, 71, 23]      # (a short of 29 November was put up again on 30 November: its card with it, 1.2.253)
    assert [x["date"] for x in NEWS] == sorted(x["date"] for x in NEWS)
    for day in DAYS:                                             # each day in the order of its hours; no time: after the others
        cards = [x for x in NEWS if x["date"] == day]
        timed = [x for x in cards if x["versions"][0].get("time")]
        assert [clock(x["versions"][0]["time"]) for x in timed] == sorted(clock(x["versions"][0]["time"]) for x in timed), day
        assert cards[:len(timed)] == timed, day
    # no address twice on the page
    urls = [v["url"] for x in NEWS for v in x["versions"]] + [l["url"] for x in NEWS for l in x.get("links", [])[1:]]
    urls = [u for u in urls if "youtube.com" not in u and "x.com/ANI" not in u]
    assert len(urls) == len(set(urls))
    for x in NEW:
        for v in x["versions"]:
            assert v["title"] == v["title"].strip() and v["url"].startswith("https://") and "\n" not in v["title"]
            assert "time" not in v or re.fullmatch(r"\d{1,2}:\d\d [AP]M", v["time"]), v
        codes = [v["lang"] for v in x["versions"]]
        assert len(codes) == len(set(codes)) and codes == sorted(codes, key=lambda c: (c != "en", c)), x["key"]


def test_the_press_releases_in_their_languages():
    assert [x["key"] for x in PRESS] == [
        "pib-2026-11-28-kts5-vp-inaugurates", "pib-2026-11-28-kts5-exhibition", "pib-2026-11-28-kts5-pm-welcome",
        "pib-2026-11-28-kts5-inauguration", "pib-2026-11-29-kts5-jipmer", "pib-2026-11-29-kts5-exhibition-day2",
        "pib-2026-11-29-kts5-exhibition-attraction", "pib-2026-11-29-kts5-competitions", "pib-2026-11-29-kts5-day2-delegates"]
    assert [len(x["versions"]) for x in PRESS] == [11, 1, 13, 9, 2, 1, 2, 10, 6] and sum(len(x["versions"]) for x in PRESS) == 55
    assert [x["versions"][0]["time"] for x in PRESS] == ["3:46 PM", "5:13 PM", "5:42 PM", "6:51 PM", "4:29 PM", "5:56 PM", "6:44 PM",
                                                         "7:47 PM", "8:28 PM"]
    for x in PRESS:
        assert x["source"] == "Press Information Bureau" and len({v["time"] for v in x["versions"]}) == 1
        for v in x["versions"]:
            assert set(v) == {"lang", "office", "ministry", "title", "subtitle", "time", "url"}
            assert re.fullmatch(r"https://www\.pib\.gov\.in/PressReleasePage\.aspx\?PRID=2343\d{3}", v["url"])
            assert v["office"].startswith("PIB ") and v["ministry"] and "*" not in v["title"]
    first = PRESS[0]["versions"]
    assert [v["lang"] for v in first] == ["en", "as", "bn", "hi", "kn", "ml", "mr", "or", "ta", "te", "ur"]
    assert first[0]["title"] == "Vice-President inaugurates fifth edition of Kashi Tamil Sangamam in Varanasi"
    assert first[0]["ministry"] == "Vice President's Secretariat" and first[0]["office"] == "PIB Delhi"
    assert first[0]["subtitle"] == "Kashi and Tamil Nadu share a civilisational bond spanning thousands of years: Vice-President"
    assert [v["lang"] for v in PRESS[2]["versions"]] == ["en", "as", "bn", "gu", "hi", "ml", "mni", "mr", "or", "pa", "ta", "te", "ur"]
    assert PRESS[2]["versions"][0]["ministry"] == "Prime Minister's Office"
    assert PRESS[7]["versions"][0]["title"] == "Over 100 students participate in Thirukkural based competitions at Namo Ghat"
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = unescape(client.get("/in-the-news?lang=en").get_data(as_text=True))
    (card,) = [c for c in page.split('<div class="card news-') if "PRID=2343027" in c]
    assert card.startswith('press"') and "PIB Delhi" in card and "Vice President's Secretariat" in card and "3:46 PM" in card
    assert card.count('href="https://www.pib.gov.in/PressReleasePage.aspx?PRID=') == 12      # the headline and the eleven languages
    assert 'lang="mni-Beng"' in page and "মৈতৈলোন্" in page                                    # the Manipuri page of the Prime Minister's release
    ta = unescape(client.get("/in-the-news?lang=ta").get_data(as_text=True))
    assert "வாரணாசியில் காசி தமிழ் சங்கமம் 5.0-ஐ குடியரசுத் துணைத்தலைவர் தொடங்கி வைத்தார்" in ta and "PIB Chennai" in ta
    assert 'href="https://www.pib.gov.in/PressReleasePage.aspx?PRID=2343081"' in ta
    assert "PRID=2343075" not in page and "PRID=2343464" not in page and "PRID=2343416" not in page     # the three pages left out


def test_the_reports_of_the_press():
    assert len({x["source"] for x in REPORTS}) == 72 and sum(len(x["versions"]) for x in REPORTS) == 194
    by_lang = {}
    for x in REPORTS:
        assert set(x) == {"key", "date", "kind", "source", "versions"} and re.fullmatch(r"[a-z0-9]+-2026-11-(28|29|30)-kts5(-\d+)?", x["key"])
        for v in x["versions"]:
            assert set(v) <= {"lang", "byline", "title", "time", "url"} and {"lang", "title", "url"} <= set(v)
            assert v.get("byline", "x") and v.get("time", "x")                               # no empty byline, no empty time: left out
            by_lang[v["lang"]] = by_lang.get(v["lang"], 0) + 1
    assert by_lang == {"hi": 74, "en": 61, "ta": 25, "as": 5, "pa": 5, "bn": 4, "gu": 4, "or": 4, "ur": 4, "te": 3, "kn": 2,
                       "mr": 2, "ml": 1}, by_lang
    # an agency's report in several languages is one card
    agency = [x for x in REPORTS if x["source"] == "Hindusthan Samachar"]
    assert len(agency) == 11 and sorted(len(x["versions"]) for x in agency) == [1, 1, 1, 1, 2, 2, 2, 4, 5, 7, 7]
    seven = next(x for x in agency if [v["lang"] for v in x["versions"]] == ["as", "bn", "gu", "mr", "or", "pa", "ur"])
    assert all("hindusthansamachar.in/" in v["url"] for v in seven["versions"]) and "byline" not in seven["versions"][0]
    etv = next(x for x in REPORTS if x["source"] == "ETV Bharat" and len(x["versions"]) == 3)
    assert [v["lang"] for v in etv["versions"]] == ["en", "hi", "ta"]
    assert etv["versions"][0]["title"] == "Kashi Tamil Sangamam: Hindi Speakers Learn Tamil, Thirukkural At Ganga Ghats In Uttar Pradesh"
    counts = {s: sum(1 for x in REPORTS if x["source"] == s) for s in ("Hindustan", "Amar Ujala", "Akashvani News", "The Times of India",
                                                                       "Dainik Jagran", "Hindu Tamil Thisai", "The Hindu", "PMINDIA")}
    assert counts == {"Hindustan": 15, "Amar Ujala": 10, "Akashvani News": 9, "The Times of India": 8, "Dainik Jagran": 8,
                      "Hindu Tamil Thisai": 4, "The Hindu": 1, "PMINDIA": 1}, counts
    # a headline about the praise or the politics of a State, or not about the Sangamam, is not on the page; nor a copy
    page_data = json.dumps(NEWS, ensure_ascii=False)
    for gone in ("राम राज्य", "रामराज्य", "योगी महाराज", "Yogi is at the helm", "third-largest economy under Yogi", "theopenpress.in",
                 "dainikjagranmpcg", "தேசியத்தின் பக்கம்", "vice-president-radhakrishnan-cp-radhakrishnan-yogi-adityana", "varta24live", "haribhoomi", ".amp.html"):
        assert gone not in page_data, gone
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = unescape(client.get("/in-the-news?lang=en").get_data(as_text=True))
    for x in REPORTS:                                              # each report with its link, in English where it has it
        shown = next((v for v in x["versions"] if v["lang"] == "en"), x["versions"][0])
        assert f'href="{shown["url"]}"' in page, x["key"]
    assert '<span class="pill">The Hindu</span> <bdi>Mayank Kumar</bdi> · 10:58 PM</p>' in page
    # a report without a time: its byline with no dot after it; without a byline too, nothing after the name of the source
    assert '<span class="pill">ThePrint Hindi</span> <bdi>भाषा</bdi></p>' in page and '<span class="pill">PMINDIA</span> </p>' in page
    assert '<span class="pill">Tehelka</span> <bdi>Nilesh Mathur</bdi></p>' in page and "</bdi> · </p>" not in page
    (card,) = [c for c in page.split('<div class="card news-') if seven["versions"][0]["url"] in c]
    assert '<span class="pill">Hindusthan Samachar</span>' in card and "<b>Read it in:</b>" in card
    assert card.count("hindusthansamachar.in/") == 8             # the headline and the seven languages
    hi = unescape(client.get("/in-the-news?lang=hi").get_data(as_text=True))
    assert "काशी तमिल संगमम् 5.0 के दूसरे दिन छात्र प्रतिनिधियों ने काशी के ऐतिहासिक स्थलों का भ्रमण किया" in hi
    ur = client.get("/in-the-news?lang=ur")
    assert ur.status_code == 200 and "کاشی تمل سنگمم 5.0 کے دوسرے دن" in unescape(ur.get_data(as_text=True))


def test_the_posts_of_the_official_accounts():
    assert [int(x["key"].rsplit("-", 1)[1]) for x in sorted(POSTS, key=lambda x: int(x["key"].rsplit("-", 1)[1]))] == list(range(108, 152))
    by = {s: [x for x in POSTS if x["source"] == s] for s in ("Kashi Tamil Sangamam", "Ministry of Education", "CICT")}
    assert {s: len(v) for s, v in by.items()} == {"Kashi Tamil Sangamam": 26, "Ministry of Education": 14, "CICT": 4}
    for x in POSTS:
        assert x["key"].startswith(f"social-{x['date']}-") and x["title"][-1] not in ".!" and "#" not in x["title"] and len(x["title"]) <= 120
        assert x["versions"] == [{"lang": "en", "title": x["title"], "url": x["links"][0]["url"], "time": x["versions"][0]["time"]}]
        assert (x.get("gov") is True) == (x["source"] == "Ministry of Education") == x["title"].startswith("The Ministry of Education")
        assert all(set(l) == {"site", "account", "date", "kind", "url"} and l["account"] for l in x["links"])
        if "quote" in x:
            assert x["quote"] and "#" not in x["quote"] and "http" not in x["quote"] and x["quote_lang"] in ("en", "hi", "ta")
    # the evenings shown live have no words of their own but their title: a card without a quote (the third since 1.2.246)
    live = [x for x in POSTS if "quote" not in x]
    assert [x["links"][0]["url"].rsplit("=", 1)[1] for x in live] == ["0jtJlP6POBk", "GigwEukhUVs", "5_KRQWoIvJk"]
    assert all(x["title"].startswith("The Ministry of Education live: the cultural performances of the ") for x in live)
    sites = {}
    for x in POSTS:
        for l in x["links"]:
            sites[l["site"]] = sites.get(l["site"], 0) + 1
    assert sites == {"YouTube": 39, "Telegram": 4, "Facebook": 3}
    reel = next(x for x in POSTS if any(l["kind"] == "reel" for l in x["links"]))
    assert reel["title"] == "The Ministry of Education: highlights of the second day of Kashi Tamil Sangamam 5.0"
    assert [(l["site"], l["account"]) for l in reel["links"]] == [("YouTube", "Eduminofindia"), ("Facebook", "EduMinOfIndia")]
    cict = by["CICT"][-1]
    assert [(l["site"], l["account"], l["date"]) for l in cict["links"]] == [("Telegram", "Classicaltamil", "2026-11-29"),
                                                                             ("Facebook", "chennaicict", "2026-11-29")]
    assert "visited CICT’s stall on 28 November 2026" in cict["quote"]
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/in-the-news?lang=en").get_data(as_text=True)
    for x in POSTS:
        for l in x["links"]:
            assert f'href="{l["url"]}"' in page, l["url"]
    assert unescape(page).count("The Ministry of Education live: the cultural performances of the") == 14      # the seventh, eighth and ninth, 1.2.263; the sixth, 1.2.260; with the fourth day, 1.2.255; the fifth, 1.2.257
    assert 'title="@EduMinOfIndia" href="https://www.facebook.com/reel/2407410060060745/"' in page


def test_the_shorts_and_the_videos_of_the_gallery():
    assert len(SHORTS) == 216 and [s["channel"] for s in SHORTS] == ["moe"] * 65 + ["cict"] * 16 + ["kts"] * 135      # since 1.2.259
    assert len(VIDEOS) == 57 and [v["channel"] for v in VIDEOS] == ["live"] * 16 + ["moe"] * 8 + ["cict"] * 3 + ["kts"] * 29 + ["ddtamil"]      # since 1.2.259
    new_shorts = [s for s in SHORTS if s["date"] in DAYS]
    new_videos = [v for v in VIDEOS if v["date"] in DAYS and v["id"] != "AiCjCUD29Ng" and v["channel"] != "kts"]      # (those of the Kashi Tamil Sangamam channel: tests/test_youtube_1202.py)
    assert len(new_shorts) == 32 and [v["id"] for v in new_videos] == ["5_KRQWoIvJk", "GigwEukhUVs", "0jtJlP6POBk", "ASJUTtCPJOM"]
    for rows in (SHORTS, VIDEOS):                                  # the newest first within its channel
        for key in ("live", "moe", "cict", "kts"):
            when = [(r["date"], r["time"]) for r in rows if r["channel"] == key]
            assert when == sorted(when, reverse=True), key
    assert SHORTS[0]["id"] == "yCc10IIrbLc" and SHORTS[142]["id"] == "UiQKMZaoM-Q" and SHORTS[142]["title"].endswith("| KTS 5.0")      # (newer since 1.2.259)
    assert [v["lang"] for v in new_videos] == ["en", "en", "en", "hi"] and new_videos[3]["title"] == "विरासत से परिचय, संस्कृति से जुड़ाव!"
    for folder, rows in (("shorts", new_shorts), ("videos", new_videos)):
        for r in rows:
            data = (ROOT / "static" / "img" / folder / f"{r['id']}.webp").read_bytes()
            assert data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) < 60000, r["id"]
            assert sum(1 for x in NEWS if r["id"] in json.dumps(x)) == 1, r["id"]             # each on one card of the news
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/gallery/shorts?lang=en").get_data(as_text=True)
    main = page[page.index("<main"):page.index("</main>")]
    assert re.findall(r'data-yt="([A-Za-z0-9_-]{11})"', main) == [s["id"] for s in SHORTS]
    heads = re.findall(r'<h3 id="shorts-(moe|cict|kts)-h"[^>]*><span lang="en" dir="ltr">[^<]+</span>.*?<bdi>(\d+) shorts</bdi>', main)
    assert heads == [("moe", "65"), ("cict", "16"), ("kts", "135")]      # since 1.2.259
    page = client.get("/gallery/videos?lang=en").get_data(as_text=True)
    main = page[page.index("<main"):page.index("</main>")]
    assert re.findall(r'data-yt="([A-Za-z0-9_-]{11})"', main) == [v["id"] for v in VIDEOS]
    assert '<span class="gv-len" dir="ltr">2:27:27</span>' in main and '<span class="gv-len" dir="ltr">1:25:05</span>' in main
    front = client.get("/gallery?lang=en").get_data(as_text=True)
    assert '<a href="/gallery/shorts">All 216 shorts →</a>' in front and "All 57 videos" in front      # since 1.2.259
    latest = sorted(SHORTS, key=lambda s: (s["date"], s["time"]), reverse=True)[:6]
    strip = front[front.index('<section class="gv-block sh-block sh-strip"'):]
    assert re.findall(r'data-yt="([A-Za-z0-9_-]{11})"', strip[:strip.index("</section>")]) == [s["id"] for s in latest]
    assert [s["id"] for s in latest[:3]] == ["mZ2YLrb6Og8", "uU9MmQ0c7l8", "BoAIyLIiCTc"]      # (those of 1.2.259)
