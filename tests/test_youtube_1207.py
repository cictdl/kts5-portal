"""
The shorts, the videos and the news of KTS 5.0 brought up to 7 December 2026 (1.2.263). CICT, 7 December 2026:
"https://www.youtube.com/@Eduminofindia and https://www.youtube.com/@KashiTamilSangamam update latest", then "KTS 5.0 in the news
update latest". Twenty-seven shorts and seven videos more (the live broadcasts of the seventh, eighth and ninth day among them), a
card of the news for each and for CICT's Telegram posts of 4 to 6 December.

    python -m pytest tests/test_youtube_1207.py -q
"""
import datetime as dt
import json
import re
from html import unescape

from conftest import ROOT, make_app

SHORTS = json.loads((ROOT / "data" / "shorts.json").read_text(encoding="utf-8"))
VIDEOS = json.loads((ROOT / "data" / "videos.json").read_text(encoding="utf-8"))
NEWS = json.loads((ROOT / "data" / "news.json").read_text(encoding="utf-8"))
MOE = ["PqUE5XEZxeo", "-IOqQCMn1us", "VCbzfV6qqKQ", "AModghFWYWA", "qDvpqOcYHYU", "6HzENqrjdv4", "0Q1GG7gMJsE", "zilS-j2evQs", "Oq0svwH9Z6A",
       "vKRGq0hli8w", "AQUswahKUH0"]                                    # the Ministry's eleven shorts, the newest first
KTS = ["JNHiZ-mi3Jo", "6PHAfbO46O4", "PoJvoGsJ0XA", "utRju03rH7c", "LrfiMNns7RQ", "XpNsWpkdlFE", "Z0OMTFLTlrU", "J4PNuN1k6yk", "JVN78mwte2M",
       "KYjvQtSmmpw", "BZW6upSCl5M", "eeCZlS-CImc", "ROvSSmXoKO8", "PI_XKZfYeIg", "oDJWCQaDIFo", "HSmfLCEiAyI"]      # the channel's sixteen
LIVE = [("zF3YFfKoHLA", "2026-12-06", "15:05", 10720, 9, "ninth"), ("Nu9mvc_LoLc", "2026-12-05", "14:57", 10665, 8, "eighth"),
        ("TiuVSj2rE1o", "2026-12-04", "15:08", 7490, 7, "seventh")]
KTS_VIDEOS = [("UtRsDOsa6oY", "2026-12-05", "18:02", 57), ("RpVrcwxAXtg", "2026-12-05", "15:24", 22), ("Mk-cnKatoqk", "2026-12-04", "20:50", 106),
              ("lAzrs4fOZNo", "2026-12-04", "17:48", 90)]
TELEGRAM = ["2040", "2046", "2047", "2051", "2056", "2060", "2064", "2067", "2082", "2084"]
PLAYS = r'data-yt="([A-Za-z0-9_-]{11})"'
SOCIAL_FIRST, SOCIAL_LAST = 213, 256


def clock(hour):
    h, m = int(hour[:2]), hour[3:]
    return f"{(h - 1) % 12 + 1}:{m} {'AM' if h < 12 else 'PM'}"


def test_the_shorts_and_their_covers():
    from PIL import Image
    by_id = {s["id"]: s for s in SHORTS}
    assert len(SHORTS) == len(by_id) == 216
    assert [sum(1 for s in SHORTS if s["channel"] == key) for key in ("moe", "cict", "kts")] == [65, 16, 135]
    assert [s["id"] for s in SHORTS if s["channel"] == "moe"][9:20] == MOE and [s["id"] for s in SHORTS if s["channel"] == "kts"][33:49] == KTS
    for vid in MOE + KTS:
        s = by_id[vid]
        assert "2026-12-04" <= s["date"] <= "2026-12-07" and 0 < s["seconds"] <= 180 and s["lang"] == "en", vid
        assert s["title"] == s["title"].strip() and "#" not in s["title"] and not any(ord(ch) > 0x2100 for ch in s["title"]), vid
        data = (ROOT / "static" / "img" / "shorts" / f"{vid}.webp").read_bytes()
        assert data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) < 60_000 and b"EXIF" not in data, vid
        with Image.open(ROOT / "static" / "img" / "shorts" / f"{vid}.webp") as im:
            assert im.size == (270, 480), vid
    # the titles as YouTube gives them, an emoji and a hashtag taken out
    assert by_id["vKRGq0hli8w"]["title"] == "A mindful start to the day at Namo Ghat!"
    assert by_id["JNHiZ-mi3Jo"]["title"] == "Watch the highlights of Day 9 (Dec 6th) of Kashi Tamil Sangamam"
    for key in ("moe", "cict", "kts"):
        when = [(s["date"], s["time"]) for s in SHORTS if s["channel"] == key]
        assert when == sorted(when, reverse=True), key
    assert sorted(p.stem for p in (ROOT / "static" / "img" / "shorts").glob("*")) == sorted(by_id)
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/gallery/shorts?lang=en").get_data(as_text=True)
    main = page[page.index("<main"):page.index("</main>")]
    assert re.findall(PLAYS, main) == [s["id"] for s in SHORTS]
    assert 'KTS 5.0 shorts on YouTube <span class="muted">216</span></a>' in main and "<iframe" not in page and "ytimg" not in page
    front = client.get("/gallery?lang=en").get_data(as_text=True)
    start = front.index('<section class="gv-block sh-block sh-strip"')
    strip = front[start:front.index("</section>", start)]
    assert re.findall(PLAYS, strip) == ["mZ2YLrb6Og8", "uU9MmQ0c7l8", "BoAIyLIiCTc", "9RcTYqjDWJ0", "IoBF0E2tvg8", "AFuBDXaSfDo"]
    assert '<a href="/gallery/shorts">All 216 shorts →</a>' in strip


def test_the_videos_and_the_three_broadcasts():
    from PIL import Image
    by_id = {v["id"]: v for v in VIDEOS}
    assert len(VIDEOS) == len(by_id) == 57
    assert [v["channel"] for v in VIDEOS] == ["live"] * 16 + ["moe"] * 8 + ["cict"] * 3 + ["kts"] * 29 + ["ddtamil"]
    for n, (vid, day, hour, seconds, number, _word) in enumerate(LIVE):
        assert VIDEOS[n + 6] == {"id": vid, "channel": "live", "date": day, "time": hour, "seconds": seconds,
                             "title": f"LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day {number}", "lang": "en"}
    assert [(v["id"], v["date"], v["time"], v["seconds"]) for v in VIDEOS if v["channel"] == "kts"][10:14] == KTS_VIDEOS
    for vid in [row[0] for row in LIVE + KTS_VIDEOS]:
        data = (ROOT / "static" / "img" / "videos" / f"{vid}.webp").read_bytes()
        assert data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) < 60_000 and b"EXIF" not in data, vid
        with Image.open(ROOT / "static" / "img" / "videos" / f"{vid}.webp") as im:
            assert im.size == (480, 270), vid
    assert sorted(p.stem for p in (ROOT / "static" / "img" / "videos").glob("*")) == sorted(by_id)
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/gallery/videos?lang=en").get_data(as_text=True)
    main = page[page.index("<main"):page.index("</main>")]
    assert re.findall(PLAYS, main) == [v["id"] for v in VIDEOS] and 'KTS 5.0 videos on YouTube <span class="muted">57</span></a>' in main
    start = main.index('<section class="sh-chan" id="videos-live"')
    live = main[start:main.index("</section>", start)]
    cards = live.split('<div class="gv-card vd-card">')[1:]
    assert len(cards) == 16 and "<bdi>16 videos</bdi>" in live
    assert [re.search(r'<span class="gv-len" dir="ltr">([^<]+)</span>', c).group(1) for c in cards[6:9]] == ["2:58:40", "2:57:45", "2:04:50"]
    front = client.get("/gallery?lang=en").get_data(as_text=True)
    start = front.index('<section class="gv-block sh-block vd-strip"')
    strip = front[start:front.index("</section>", start)]
    assert re.findall(PLAYS, strip) == ["_UIDK6dOH24", "oRB3ICr5Lqk", "RF2dJpjVI9U"] and '<a href="/gallery/videos">All 57 videos →</a>' in strip


def test_the_cards_of_the_shorts_videos_and_posts():
    for vid in MOE + KTS + [row[0] for row in KTS_VIDEOS]:
        (card,) = [x for x in NEWS if vid in json.dumps(x)]
        moe = vid in MOE
        url = f"https://www.youtube.com/{'watch?v=' if vid in [r[0] for r in KTS_VIDEOS] else 'shorts/'}{vid}"
        assert card["kind"] == "social" and card["source"] == ("Ministry of Education" if moe else "Kashi Tamil Sangamam"), vid
        assert (card.get("gov") is True) == moe == card["title"].startswith("The Ministry of Education: "), vid
        assert card["links"] == [{"site": "YouTube", "account": "Eduminofindia" if moe else "KashiTamilSangamam", "date": card["date"],
                                  "kind": "video", "url": url}], vid
        assert card["quote"] and "#" not in card["quote"] and "http" not in card["quote"] and card["quote_lang"] == "en", vid
        assert len(card["title"]) <= 120 and card["title"][-1] not in ".!" and "#" not in card["title"], vid
    for vid, day, hour, _seconds, _number, word in LIVE:
        (card,) = [x for x in NEWS if vid in json.dumps(x)]
        title = f"The Ministry of Education live: the cultural performances of the {word} day at Namo Ghat, Varanasi"
        url = f"https://www.youtube.com/watch?v={vid}"
        assert {k: v for k, v in card.items() if k != "key"} == {
            "date": day, "kind": "social", "source": "Ministry of Education", "gov": True, "title": title,
            "links": [{"site": "YouTube", "account": "Eduminofindia", "date": day, "kind": "video", "url": url}],
            "versions": [{"lang": "en", "title": title, "url": url, "time": clock(hour)}]}, vid
    for post in TELEGRAM:
        url = f"https://t.me/Classicaltamil/{post}"
        (card,) = [x for x in NEWS if url in json.dumps(x)]
        assert card["kind"] == "social" and card["source"] == "CICT" and "gov" not in card and card["title"].startswith("CICT: "), post
        assert card["links"] == [{"site": "Telegram", "account": "Classicaltamil", "date": card["date"], "kind": "post", "url": url}], post
        assert card["quote_lang"] == "en" and len(card["title"]) <= 120, post
    new = sorted((x for x in NEWS if x["key"].startswith("social-") and SOCIAL_FIRST <= int(x["key"].rsplit("-", 1)[1]) <= SOCIAL_LAST),
                 key=lambda x: int(x["key"].rsplit("-", 1)[1]))
    assert [int(x["key"].rsplit("-", 1)[1]) for x in new] == list(range(SOCIAL_FIRST, SOCIAL_LAST + 1))
    when = [(x["date"], dt.datetime.strptime(x["versions"][0]["time"], "%I:%M %p")) for x in new]
    assert when == sorted(when)
    for row in SHORTS + VIDEOS:
        assert sum(1 for x in NEWS if row["id"] in json.dumps(x)) == 1, row["id"]


def test_the_days_of_the_news():
    assert len(NEWS) == len({x["key"] for x in NEWS}) and [x["date"] for x in NEWS] == sorted(x["date"] for x in NEWS)
    for day in ("2026-12-04", "2026-12-05", "2026-12-06", "2026-12-07"):
        cards = [x for x in NEWS if x["date"] == day]
        timed = [x for x in cards if x["versions"][0].get("time")]
        times = [dt.datetime.strptime(x["versions"][0]["time"], "%I:%M %p") for x in timed]
        assert cards and times == sorted(times) and cards[:len(timed)] == timed, day
    raw = (ROOT / "data" / "news.json").read_bytes().decode("utf-8")
    assert raw == json.dumps(NEWS, ensure_ascii=False, indent=2).replace("\n", "\r\n") + "\r\n"
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = unescape(client.get("/in-the-news?lang=en").get_data(as_text=True))
    assert page.index(">07 Dec 2026</h2>") < page.index(">06 Dec 2026</h2>") < page.index(">05 Dec 2026</h2>") < page.index(">04 Dec 2026</h2>")
    assert page.count('<div class="card news-') == len(NEWS)
    assert "KTS Connections, episode 2: the saint who rode a lion, the story of Kumaraguruparar" in page
    assert "CICT: Thirukkural training in 23 languages for 1,000 students of 1,000 higher educational institutions" in page
