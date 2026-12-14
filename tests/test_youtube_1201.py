"""
The shorts and the videos of KTS 5.0 on YouTube, brought up to 1 December 2026 (1.2.253). CICT, 1 December 2026: "update: KTS 5.0
videos on YouTube, shorts, reels of CICT, Ministry of education and Kashi Tamil Sangamam". Eleven shorts more (eight of the Kashi
Tamil Sangamam channel, three of the Ministry of Education's), each with its cover and its card of the news; two shorts that the
Kashi Tamil Sangamam channel took off YouTube and put up again have their new addresses; the live broadcast of the third day has its
length.

    python -m pytest tests/test_youtube_1201.py -q
"""
import json
import re
from html import unescape

from conftest import ROOT, make_app

SHORTS = json.loads((ROOT / "data" / "shorts.json").read_text(encoding="utf-8"))
VIDEOS = json.loads((ROOT / "data" / "videos.json").read_text(encoding="utf-8"))
NEWS = json.loads((ROOT / "data" / "news.json").read_text(encoding="utf-8"))
NEW = [  # id, channel, day, hour, seconds
    ("qpXPCNtBSig", "kts", "2026-12-01", "11:03", 49), ("7vCi21Wr_U4", "kts", "2026-12-01", "10:01", 87),
    ("YcQ8rB1DeB4", "moe", "2026-11-30", "23:27", 87), ("7S3MJmZA0fs", "kts", "2026-11-30", "20:48", 78),
    ("jymo6oIRcXw", "kts", "2026-11-30", "19:25", 76), ("8OCxaVHLNUw", "kts", "2026-11-30", "17:48", 60),
    ("Iapql-6vjwQ", "moe", "2026-11-30", "17:04", 76), ("T35ZUZJKm5o", "kts", "2026-11-30", "15:44", 23),
    ("u2IDEWX7jYE", "kts", "2026-11-30", "13:17", 43), ("igN_r0zxMms", "moe", "2026-11-30", "13:05", 43),
    ("mgXfE-30nXk", "kts", "2026-11-30", "12:35", 71),
]
AGAIN = {"6DwgymHDmDM": ("iCCidF3Zxxo", "14:12", 69, "Pankaj Kumar Sharma on Thirukkural and Ek Bharat, Shreshtha Bharat | KTS 5.0"),
         "eVqccwEuBMY": ("C3GmofRUr7Q", "14:08", 67, "From Rameswaram to Kashi: A Cultural Connection Beyond Distance | Deepavashini | KTS 5.0")}
PLAYS = r'data-yt="([A-Za-z0-9_-]{11})"'


def test_the_shorts_and_their_covers():
    from PIL import Image
    by_id = {s["id"]: s for s in SHORTS}
    assert len(SHORTS) == len(by_id) == 216      # 128 since 1.2.259; 118 since 1.2.255
    assert [sum(1 for s in SHORTS if s["channel"] == key) for key in ("moe", "cict", "kts")] == [65, 16, 135]      # since 1.2.259
    for vid, channel, day, hour, seconds in NEW:
        s = by_id[vid]
        assert (s["channel"], s["date"], s["time"], s["seconds"], s["lang"]) == (channel, day, hour, seconds, "en"), vid
        assert s["title"] == s["title"].strip() and "#" not in s["title"], vid
    # two that the Kashi Tamil Sangamam channel took off YouTube and put up again on 30 November: the new address, day and hour
    for vid, (gone, hour, seconds, title) in AGAIN.items():
        assert gone not in by_id and by_id[vid] == {"id": vid, "channel": "kts", "date": "2026-11-30", "time": hour, "seconds": seconds,
                                                     "title": title, "lang": "en"}
        assert not (ROOT / "static" / "img" / "shorts" / f"{gone}.webp").exists() and gone not in json.dumps(NEWS)
    # the newest first within its channel
    for key in ("moe", "cict", "kts"):
        when = [(s["date"], s["time"]) for s in SHORTS if s["channel"] == key]
        assert when == sorted(when, reverse=True), key
    assert [s["id"] for s in SHORTS[30:33]] == ["YcQ8rB1DeB4", "Iapql-6vjwQ", "igN_r0zxMms"]      # (four and six newer before them since 1.2.255, more since 1.2.259)
    assert [s["id"] for s in SHORTS[148:155]] == ["qpXPCNtBSig", "7vCi21Wr_U4", "7S3MJmZA0fs", "jymo6oIRcXw", "8OCxaVHLNUw", "T35ZUZJKm5o",
                                                "6DwgymHDmDM"]
    # a cover for each short, and no cover without its short
    folder = ROOT / "static" / "img" / "shorts"
    assert sorted(p.stem for p in folder.glob("*.webp")) == sorted(by_id)
    for vid in [n[0] for n in NEW] + list(AGAIN):
        data = (folder / f"{vid}.webp").read_bytes()
        assert data[:4] == b"RIFF" and data[8:12] == b"WEBP" and 5000 < len(data) < 60000 and b"EXIF" not in data and b"XMP " not in data, vid
        with Image.open(folder / f"{vid}.webp") as im:
            assert im.size == (270, 480), vid


def test_the_gallery():
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/gallery/shorts?lang=en").get_data(as_text=True)
    main = page[page.index("<main"):page.index("</main>")]
    assert re.findall(PLAYS, main) == [s["id"] for s in SHORTS]
    assert '<span aria-hidden="true">▶ </span>KTS 5.0 shorts on YouTube <span class="muted">216</span></a>' in main
    heads = re.findall(r'<h3 id="shorts-(moe|cict|kts)-h"[^>]*><span lang="en" dir="ltr">[^<]+</span>.*?<bdi>(\d+) shorts</bdi>', main)
    assert heads == [("moe", "65"), ("cict", "16"), ("kts", "135")]      # since 1.2.259
    for vid, _channel, _day, _hour, _seconds in NEW:
        assert f'<img src="/static/img/shorts/{vid}.webp" alt="" width="270" height="480" loading="lazy">' in main, vid
        assert main.count(f'href="https://www.youtube.com/shorts/{vid}"') == 2, vid       # the cover and "Watch on YouTube"
    assert "<bdi>01 Dec 2026</bdi>" in main and "iCCidF3Zxxo" not in page and "C3GmofRUr7Q" not in page
    assert "<iframe" not in page and "ytimg" not in page                                  # nothing of YouTube loads with the page
    # the six latest on the page of all the albums
    front = client.get("/gallery?lang=en").get_data(as_text=True)
    start = front.index('<section class="gv-block sh-block sh-strip"')
    strip = front[start:front.index("</section>", start)]
    assert re.findall(PLAYS, strip) == ["mZ2YLrb6Og8", "uU9MmQ0c7l8", "BoAIyLIiCTc", "9RcTYqjDWJ0", "IoBF0E2tvg8", "AFuBDXaSfDo"]      # the six of 1.2.259
    assert '<a href="/gallery/shorts">All 216 shorts →</a>' in strip


def test_the_broadcast_of_the_third_day_is_over():
    live = [v for v in VIDEOS if v["channel"] == "live"][12:]      # (the broadcast of the fourth day before it since 1.2.255, of the fifth since 1.2.257)
    assert (live[0]["id"], live[0]["date"], live[0]["time"], live[0]["seconds"]) == ("5_KRQWoIvJk", "2026-11-30", "15:45", 4985)
    assert all(v["seconds"] > 0 for v in VIDEOS) and len(VIDEOS) == 57      # (the fifth day's over since 1.2.259)
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/gallery/videos?lang=en").get_data(as_text=True)
    start = page.index('<section class="sh-chan" id="videos-live"')
    cards = page[start:page.index("</section>", start)].split('<div class="gv-card vd-card">')[1:]
    assert [re.search(r'<span class="gv-len" dir="ltr">([^<]+)</span>', c).group(1) for c in cards[11:]] == ["2:42:40", "1:23:05", "2:27:27", "1:25:05", "1:43:08"]


def test_the_cards_of_the_news():
    by_key = {x["key"]: x for x in NEWS}
    assert len(NEWS) == len(by_key) == 1198 and [x["date"] for x in NEWS] == sorted(x["date"] for x in NEWS)
    assert [sum(1 for x in NEWS if x["date"] == d) for d in ("2026-11-29", "2026-11-30", "2026-12-01")] == [82, 66, 77]      # (1.2.259)      # the report of DD Tamil News of 1 December, 9:00 PM (1.2.254); ten more (1.2.255); the quiz of MyGov (1.2.256)
    for vid, channel, day, hour, _seconds in NEW:
        (card,) = [x for x in NEWS if vid in json.dumps(x)]
        url = f"https://www.youtube.com/shorts/{vid}"
        source = "Ministry of Education" if channel == "moe" else "Kashi Tamil Sangamam"
        assert (card["date"], card["kind"], card["source"]) == (day, "social", source) and card["key"].startswith(f"social-{day}-"), vid
        assert (card.get("gov") is True) == (channel == "moe") == card["title"].startswith("The Ministry of Education"), vid
        assert card["links"] == [{"site": "YouTube", "account": "Eduminofindia" if channel == "moe" else "KashiTamilSangamam", "date": day,
                                  "kind": "video", "url": url}], vid
        h, m = int(hour[:2]), hour[3:]
        clock = f"{(h - 1) % 12 + 1}:{m} {'AM' if h < 12 else 'PM'}"
        assert card["versions"] == [{"lang": "en", "title": card["title"], "url": url, "time": clock}], vid
        assert card["quote"] and "#" not in card["quote"] and "http" not in card["quote"] and len(card["title"]) <= 120, vid
        assert card["quote_lang"] == ("ta" if re.search("[஀-௿]", card["quote"]) else "en"), vid
    # the numbers of the new cards follow those of before: 143 to 151 of 30 November, 152 and 153 of 1 December
    numbers = sorted(int(x["key"].rsplit("-", 1)[1]) for x in NEWS if x["kind"] == "social" and x["date"] >= "2026-11-30")
    assert [n for n in numbers if n <= 173][-25:] == list(range(143, 155)) + list(range(161, 174))      # (161 to 172: 1.2.255; 173: 1.2.257; 174 to 195: 1.2.259)
    assert [x["key"] for x in NEWS if x["date"] == "2026-12-01" and x["kind"] == "social"][:2] == ["social-2026-12-01-152", "social-2026-12-01-153"]      # (the posts; 1.2.259)
    # the two shorts that were put up again: their cards with the new address and hour; the first moved to 30 November with its short
    first = by_key["social-2026-11-30-135"]
    assert "social-2026-11-29-135" not in by_key and first["title"] == "Deepavashini, from Rameswaram to Kashi: a cultural connection beyond distance"
    assert (first["date"], first["links"][0]["date"], first["links"][0]["url"], first["versions"][0]["time"]) == (
        "2026-11-30", "2026-11-30", "https://www.youtube.com/shorts/eVqccwEuBMY", "2:08 PM")
    second = by_key["social-2026-11-30-141"]
    assert (second["links"][0]["url"], second["versions"][0]["url"], second["versions"][0]["time"]) == (
        "https://www.youtube.com/shorts/6DwgymHDmDM", "https://www.youtube.com/shorts/6DwgymHDmDM", "2:12 PM")
    # every short and every video on one card
    for row in SHORTS + VIDEOS:
        assert sum(1 for x in NEWS if row["id"] in json.dumps(x)) == 1, row["id"]
    # each of the three days in the order of its hours
    import datetime as dt
    for day in ("2026-11-29", "2026-11-30", "2026-12-01"):
        times = [dt.datetime.strptime(x["versions"][0]["time"], "%I:%M %p") for x in NEWS if x["date"] == day and x["versions"][0].get("time")]
        assert times == sorted(times), day
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = unescape(client.get("/in-the-news?lang=en").get_data(as_text=True))
    assert page.index(">01 Dec 2026</h2>") < page.index(">30 Nov 2026</h2>") < page.index(">29 Nov 2026</h2>")
    assert "The student delegates visit Triveni Sangam at Prayagraj" in page
    assert "Thirukkural 788: what true friendship looks like, in two lines of Thiruvalluvar" in page
    assert "கங்கைக் கரையில் ஒலிக்கும் குறள்: இனிய சொல்லும் நன்றியும்!" in page
    assert page.count('<div class="card news-') == 1198
