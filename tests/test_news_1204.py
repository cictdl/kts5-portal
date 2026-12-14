"""
KTS 5.0 in the news, the Gallery and the reels, brought up to 4 December 2026 (1.2.260). CICT, 4 December 2026: "update kts 5.0
Ministry of education videos in youtube , news, pib, Kashi tamil sangamam and cict in news, videos and gallery". Eight shorts and
five videos more (the live broadcast of the sixth day the first of the broadcasts), a card of the news for each, for CICT's Telegram
posts, for the two releases of the Press Information Bureau of 3 December and for the reports of the press; CICT's reel of 4 December
among the reels of the Programme.

    python -m pytest tests/test_news_1204.py -q
"""
import datetime as dt
import json
import re
from html import unescape

from conftest import ROOT, make_app

SHORTS = json.loads((ROOT / "data" / "shorts.json").read_text(encoding="utf-8"))
VIDEOS = json.loads((ROOT / "data" / "videos.json").read_text(encoding="utf-8"))
NEWS = json.loads((ROOT / "data" / "news.json").read_text(encoding="utf-8"))
REELS = json.loads((ROOT / "data" / "reels.json").read_text(encoding="utf-8"))
NEW_SHORTS = [  # id, channel, day, hour, seconds - the newest first
    ("ncZjcdiTT7E", "kts", "2026-12-04", "13:48", 129), ("7_EwaZ_voTM", "moe", "2026-12-04", "13:28", 129),
    ("R1Z60c8VMGQ", "moe", "2026-12-03", "22:45", 50), ("bO3OZsjzw18", "kts", "2026-12-03", "20:20", 81),
    ("9raX9zio460", "kts", "2026-12-03", "16:08", 68), ("mxadwg9md50", "kts", "2026-12-03", "14:27", 93),
    ("fzgWD93my4c", "kts", "2026-12-03", "12:33", 90), ("qYER0wf89lg", "kts", "2026-12-03", "11:51", 83),
]
NEW_VIDEOS = [  # id, channel, day, hour, seconds
    ("e6gw24PUoBU", "live", "2026-12-03", "15:34", 9105), ("G605BUZRtUk", "moe", "2026-12-04", "12:18", 90),
    ("zNsx9Zf-MnA", "moe", "2026-12-03", "20:44", 84), ("PP-t8peloto", "kts", "2026-12-03", "20:49", 84),
    ("ln0TdTQPnrw", "kts", "2026-12-03", "16:51", 41),
]
TELEGRAM = ["2032", "2035"]
PIB = {
    "pib-2026-12-03-kts5-day6-namo-ghat": "2345307",
    "pib-2026-12-03-kts5-day6-media-batch": "2345356",
}
PLAYS = r'data-yt="([A-Za-z0-9_-]{11})"'
DAYS = ("2026-12-03", "2026-12-04")
TOTAL, BY_DAY, SOCIAL_FIRST, SOCIAL_LAST, ARTICLES = 1198, [56, 60], 196, 212, 812


def clock(hour):
    """ "14:08" as the news page writes an hour: "2:08 PM"."""
    h, m = int(hour[:2]), hour[3:]
    return f"{(h - 1) % 12 + 1}:{m} {'AM' if h < 12 else 'PM'}"


def test_the_shorts_and_their_covers():
    from PIL import Image
    by_id = {s["id"]: s for s in SHORTS}
    assert len(SHORTS) == len(by_id) == 216
    assert [sum(1 for s in SHORTS if s["channel"] == key) for key in ("moe", "cict", "kts")] == [65, 16, 135]
    for vid, channel, day, hour, seconds in NEW_SHORTS:
        s = by_id[vid]
        assert (s["channel"], s["date"], s["time"], s["seconds"], s["lang"]) == (channel, day, hour, seconds, "en"), vid
        data = (ROOT / "static" / "img" / "shorts" / f"{vid}.webp").read_bytes()
        assert data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) < 60_000 and b"EXIF" not in data, vid
        with Image.open(ROOT / "static" / "img" / "shorts" / f"{vid}.webp") as im:
            assert im.size == (270, 480), vid
    for key in ("moe", "cict", "kts"):
        when = [(s["date"], s["time"]) for s in SHORTS if s["channel"] == key]
        assert when == sorted(when, reverse=True), key
    assert [s["id"] for s in SHORTS if s["channel"] == "moe"][20:22] == [v for v, c, *_ in NEW_SHORTS if c == "moe"]
    assert [s["id"] for s in SHORTS if s["channel"] == "kts"][49:55] == [v for v, c, *_ in NEW_SHORTS if c == "kts"]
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


def test_the_videos_and_the_broadcast_of_the_sixth_day():
    from PIL import Image
    by_id = {v["id"]: v for v in VIDEOS}
    assert len(VIDEOS) == len(by_id) == 57
    assert [v["channel"] for v in VIDEOS] == ["live"] * 16 + ["moe"] * 8 + ["cict"] * 3 + ["kts"] * 29 + ["ddtamil"]
    assert VIDEOS[9] == {"id": "e6gw24PUoBU", "channel": "live", "date": "2026-12-03", "time": "15:34", "seconds": 9105,
                         "title": "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 6", "lang": "en"}
    for vid, channel, day, hour, seconds in NEW_VIDEOS:
        v = by_id[vid]
        assert (v["channel"], v["date"], v["time"], v["seconds"], v["lang"]) == (channel, day, hour, seconds, "en"), vid
        data = (ROOT / "static" / "img" / "videos" / f"{vid}.webp").read_bytes()
        assert data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) < 60_000 and b"EXIF" not in data, vid
        with Image.open(ROOT / "static" / "img" / "videos" / f"{vid}.webp") as im:
            assert im.size == (480, 270), vid
    assert [v["id"] for v in VIDEOS if v["channel"] == "moe"][2:4] == ["G605BUZRtUk", "zNsx9Zf-MnA"]
    assert [v["id"] for v in VIDEOS if v["channel"] == "kts"][14:16] == ["PP-t8peloto", "ln0TdTQPnrw"]
    assert sorted(p.stem for p in (ROOT / "static" / "img" / "videos").glob("*")) == sorted(by_id)
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/gallery/videos?lang=en").get_data(as_text=True)
    main = page[page.index("<main"):page.index("</main>")]
    assert re.findall(PLAYS, main) == [v["id"] for v in VIDEOS] and 'KTS 5.0 videos on YouTube <span class="muted">57</span></a>' in main
    start = main.index('<section class="sh-chan" id="videos-live"')
    live = main[start:main.index("</section>", start)]
    first = live.split('<div class="gv-card vd-card">')[10]
    assert "Varanasi l Day 6" in unescape(first) and '<span class="gv-len" dir="ltr">2:31:45</span>' in first and "<bdi>16 videos</bdi>" in live
    front = client.get("/gallery?lang=en").get_data(as_text=True)
    start = front.index('<section class="gv-block sh-block vd-strip"')
    strip = front[start:front.index("</section>", start)]
    assert re.findall(PLAYS, strip) == ["_UIDK6dOH24", "oRB3ICr5Lqk", "RF2dJpjVI9U"] and '<a href="/gallery/videos">All 57 videos →</a>' in strip


def test_the_cards_of_the_shorts_videos_and_posts():
    for vid, channel, day, hour, _seconds in NEW_SHORTS + NEW_VIDEOS:
        (card,) = [x for x in NEWS if vid in json.dumps(x)]
        form = "shorts/" if any(vid == s[0] for s in NEW_SHORTS) else "watch?v="
        url = f"https://www.youtube.com/{form}{vid}"
        source = {"moe": "Ministry of Education", "live": "Ministry of Education", "kts": "Kashi Tamil Sangamam"}[channel]
        assert (card["date"], card["kind"], card["source"]) == (day, "social", source) and card["key"].startswith(f"social-{day}-"), vid
        assert (card.get("gov") is True) == (channel in ("moe", "live")) == card["title"].startswith("The Ministry of Education"), vid
        assert card["links"] == [{"site": "YouTube", "account": "KashiTamilSangamam" if channel == "kts" else "Eduminofindia", "date": day,
                                  "kind": "video", "url": url}], vid
        assert card["versions"] == [{"lang": "en", "title": card["title"], "url": url, "time": clock(hour)}], vid
        assert len(card["title"]) <= 120 and card["title"][-1] not in ".!" and "#" not in card["title"], vid
        if channel == "live":
            assert "quote" not in card and card["title"] == "The Ministry of Education live: the cultural performances of the sixth day at Namo Ghat, Varanasi"
        else:
            assert card["quote"] and "#" not in card["quote"] and "http" not in card["quote"] and card["quote_lang"] == "en", vid
    for post in TELEGRAM:
        url = f"https://t.me/Classicaltamil/{post}"
        (card,) = [x for x in NEWS if url in json.dumps(x)]
        assert card["kind"] == "social" and card["source"] == "CICT" and "gov" not in card and card["title"].startswith("CICT"), post
        assert card["links"] == [{"site": "Telegram", "account": "Classicaltamil", "date": card["date"], "kind": "post", "url": url}], post
    new = sorted((x for x in NEWS if x["key"].startswith("social-") and int(x["key"].rsplit("-", 1)[1]) >= SOCIAL_FIRST and int(x["key"].rsplit("-", 1)[1]) <= SOCIAL_LAST),
                 key=lambda x: int(x["key"].rsplit("-", 1)[1]))
    assert [int(x["key"].rsplit("-", 1)[1]) for x in new] == list(range(SOCIAL_FIRST, SOCIAL_LAST + 1))
    when = [(x["date"], dt.datetime.strptime(x["versions"][0]["time"], "%I:%M %p")) for x in new]
    assert when == sorted(when)
    for row in SHORTS + VIDEOS:
        assert sum(1 for x in NEWS if row["id"] in json.dumps(x)) == 1, row["id"]


def test_the_releases_of_the_press_information_bureau():
    by_key = {x["key"]: x for x in NEWS}
    for key, prid in PIB.items():
        card = by_key[key]
        assert card["kind"] == "press" and card["date"] == "2026-12-03" and card["source"] == "Press Information Bureau"
        assert card["versions"][0]["url"] == f"https://www.pib.gov.in/PressReleasePage.aspx?PRID={prid}" and card["versions"][0]["lang"] == "en"
        langs = [v["lang"] for v in card["versions"]]
        assert langs == sorted(langs, key=lambda code: (code != "en", code)) and len(set(langs)) == len(langs) >= 8, key
    assert len(by_key["pib-2026-12-03-kts5-day6-namo-ghat"]["versions"]) == 9 and len(by_key["pib-2026-12-03-kts5-day6-media-batch"]["versions"]) == 8


def test_the_days_of_the_news():
    assert len(NEWS) == len({x["key"] for x in NEWS}) == TOTAL and [x["date"] for x in NEWS] == sorted(x["date"] for x in NEWS)
    assert [sum(1 for x in NEWS if x["date"] == d) for d in DAYS] == BY_DAY
    assert sum(1 for x in NEWS if x["kind"] == "article") == ARTICLES
    for day in DAYS:
        cards = [x for x in NEWS if x["date"] == day]
        timed = [x for x in cards if x["versions"][0].get("time")]
        times = [dt.datetime.strptime(x["versions"][0]["time"], "%I:%M %p") for x in timed]
        assert times == sorted(times) and cards[:len(timed)] == timed, day
    raw = (ROOT / "data" / "news.json").read_bytes().decode("utf-8")
    assert raw == json.dumps(NEWS, ensure_ascii=False, indent=2).replace("\n", "\r\n") + "\r\n"
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = unescape(client.get("/in-the-news?lang=en").get_data(as_text=True))
    assert page.index(">04 Dec 2026</h2>") < page.index(">03 Dec 2026</h2>") < page.index(">02 Dec 2026</h2>")
    assert page.count('<div class="card news-') == TOTAL
    assert "Day 6 of Kashi Tamil Sangamam 5.0 – Over 350 students participate in creative activities at Namo Ghat" in page


def test_the_reel_of_cict():
    assert len(REELS) == len({r["id"] for r in REELS}) == 111
    assert REELS[-1] == {"id": "Us-g4JTGH1M", "lang": "Tamil", "native": "தமிழ்", "presenter": "CICT",
                         "topic": "திருவள்ளுவர் கூறும் கடவுள்வாழ்த்து", "topic_en": "The invocation to the divine as described by Thiruvalluvar"}
    tamil = [r for r in REELS if r["lang"] == "Tamil"]
    assert len(tamil) == 62 and REELS[-62:] == tamil and [r["id"] for r in tamil[-2:]] == ["HKJu8gicmmo", "Us-g4JTGH1M"]
    raw = (ROOT / "data" / "reels.json").read_bytes().decode("utf-8")
    assert raw.count("\r\n") == raw.count("\n") == 113 and raw.endswith('as described by Thiruvalluvar"}\r\n]\r\n')
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/programme?lang=en").get_data(as_text=True)
    assert "Us-g4JTGH1M" in page and "The invocation to the divine as described by Thiruvalluvar" in unescape(page)
    assert "111 short videos in 29 languages" in page
