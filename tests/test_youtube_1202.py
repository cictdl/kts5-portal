"""
The shorts and the videos of KTS 5.0 on YouTube, brought up to 2 December 2026 (1.2.255). CICT, 2 December 2026: "update Central
Institute of Classical Tamil videos related to kts5.0 Kashi Tamil Sangamam 5.0 and Ministry of education". Ten shorts more (six of
the Kashi Tamil Sangamam channel, four of the Ministry of Education's); the live broadcast of the fourth day; the videos of the
Kashi Tamil Sangamam channel in a group of their own (the ten of this edition); a card of the news for each that had none; CICT's
reel of 2 December among the reels of the Programme; the line under the title of the videos names the four channels.

    python -m pytest tests/test_youtube_1202.py -q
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
NEW = [  # id, channel, day, hour, seconds
    ("UiQKMZaoM-Q", "kts", "2026-12-02", "10:22", 107), ("_PtHCLQ0tr0", "moe", "2026-12-02", "09:44", 107),
    ("B27iaCflTTk", "moe", "2026-12-01", "23:13", 68), ("u3LcLRd7__Y", "kts", "2026-12-01", "22:08", 71),
    ("J6AIq00mv08", "kts", "2026-12-01", "19:04", 55), ("MXpYcTz7ukc", "moe", "2026-12-01", "18:24", 55),
    ("vilZrl8f1VM", "kts", "2026-12-01", "16:55", 62), ("Y9ia43s2Zm4", "kts", "2026-12-01", "14:50", 30),
    ("wNzvCW1ugT0", "moe", "2026-12-01", "14:34", 24), ("8q2paAYuSr0", "kts", "2026-12-01", "13:35", 101),
]
DAY4 = "j9-nTkg7PGQ"
KTS = [  # the videos of the Kashi Tamil Sangamam channel, the newest first: id, day, hour, seconds, the key of its card
    ("QGOqI8RE5a4", "2026-12-01", "20:26", 51, "social-2026-12-01-168"),("JQ4VxbhbV-A", "2026-11-28", "15:11", 22, "social-2026-11-28-113"),
    ("vDZ09CFUHkw", "2026-11-28", "12:16", 48, "social-2026-11-28-111"), ("O-DhrF5h3qU", "2026-11-28", "10:57", 48, "social-2026-11-28-109"),
    ("rpPRm_U_9-M", "2026-11-27", "13:20", 67, "social-2026-11-27-160"), ("suXNNt22fBU", "2026-11-26", "12:58", 23, "social-2026-11-26-159"),
    ("-3rHwZDqRhU", "2026-11-22", "18:42", 97, "social-2026-11-22-158"), ("ANqXm-9Nb3A", "2026-11-16", "15:19", 124, "social-2026-11-16-157"),
    ("C-GPel0BKYw", "2026-11-15", "13:54", 56, "social-2026-11-15-156"), ("s_ltfoi3cCw", "2026-11-10", "11:46", 34, "social-2026-11-10-155"),
]
PLAYS = r'data-yt="([A-Za-z0-9_-]{11})"'
LANGS = sorted(p.stem for p in (ROOT / "data" / "i18n").glob("*.json"))


def clock(hour):
    """ "14:08" as the news page writes an hour: "2:08 PM"."""
    h, m = int(hour[:2]), hour[3:]
    return f"{(h - 1) % 12 + 1}:{m} {'AM' if h < 12 else 'PM'}"


def test_the_shorts_and_their_covers():
    from PIL import Image
    by_id = {s["id"]: s for s in SHORTS}
    assert len(SHORTS) == len(by_id) == 216      # 128 since 1.2.259
    assert [sum(1 for s in SHORTS if s["channel"] == key) for key in ("moe", "cict", "kts")] == [65, 16, 135]      # since 1.2.259
    for vid, channel, day, hour, seconds in NEW:
        s = by_id[vid]
        assert (s["channel"], s["date"], s["time"], s["seconds"], s["lang"]) == (channel, day, hour, seconds, "en"), vid
        assert s["title"] == s["title"].strip() and "#" not in s["title"], vid
        path = ROOT / "static" / "img" / "shorts" / f"{vid}.webp"
        data = path.read_bytes()
        assert data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) < 60_000 and b"EXIF" not in data and b"XMP " not in data, vid
        with Image.open(path) as im:
            assert im.size == (270, 480), vid
    for key in ("moe", "cict", "kts"):                                     # the newest first within its channel
        when = [(s["date"], s["time"]) for s in SHORTS if s["channel"] == key]
        assert when == sorted(when, reverse=True), key
    assert [s["id"] for s in SHORTS if s["channel"] == "moe"][26:30] == ["_PtHCLQ0tr0", "B27iaCflTTk", "MXpYcTz7ukc", "wNzvCW1ugT0"]      # (four newer, 1.2.259)
    assert [s["id"] for s in SHORTS if s["channel"] == "kts"][61:63] == ["UiQKMZaoM-Q", "u3LcLRd7__Y"]      # (six newer, 1.2.259)
    assert sorted(p.stem for p in (ROOT / "static" / "img" / "shorts").glob("*")) == sorted(by_id)
    raw = (ROOT / "data" / "shorts.json").read_bytes().decode("utf-8")
    assert raw == json.dumps(SHORTS, ensure_ascii=False, indent=1) + "\n" and "\r" not in raw
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/gallery/shorts?lang=en").get_data(as_text=True)
    main = page[page.index("<main"):page.index("</main>")]
    assert re.findall(PLAYS, main) == [s["id"] for s in SHORTS]
    heads = re.findall(r'<h3 id="shorts-(moe|cict|kts)-h"[^>]*><span lang="en" dir="ltr">[^<]+</span>.*?<bdi>(\d+) shorts</bdi>', main)
    assert heads == [("moe", "65"), ("cict", "16"), ("kts", "135")]      # since 1.2.259
    assert 'KTS 5.0 shorts on YouTube <span class="muted">216</span></a>' in main and "<iframe" not in page and "ytimg" not in page
    # the six latest on the page of all the albums
    front = client.get("/gallery?lang=en").get_data(as_text=True)
    start = front.index('<section class="gv-block sh-block sh-strip"')
    strip = front[start:front.index("</section>", start)]
    assert re.findall(PLAYS, strip) == ["mZ2YLrb6Og8", "uU9MmQ0c7l8", "BoAIyLIiCTc", "9RcTYqjDWJ0", "IoBF0E2tvg8", "AFuBDXaSfDo"]      # (six newer, 1.2.259)
    assert '<a href="/gallery/shorts">All 216 shorts →</a>' in strip


def test_the_videos_and_their_covers():
    from PIL import Image
    from kts.gallery import VIDEO_CHANNELS
    assert [c["key"] for c in VIDEO_CHANNELS] == ["live", "moe", "cict", "kts", "ddtamil"]
    assert VIDEO_CHANNELS[3] == {"key": "kts", "name": "Kashi Tamil Sangamam", "account": "KashiTamilSangamam",
                                 "url": "https://www.youtube.com/@KashiTamilSangamam/videos"}
    assert len(VIDEOS) == len({v["id"] for v in VIDEOS}) == 57      # 39 since 1.2.263; 32 since 1.2.260; 27 since 1.2.259; 21 since 1.2.257
    assert [v["channel"] for v in VIDEOS] == ["live"] * 16 + ["moe"] * 8 + ["cict"] * 3 + ["kts"] * 29 + ["ddtamil"]      # since 1.2.259
    # the broadcast of the fourth day, the first of the broadcasts: 1 December 2026 from 3:31 PM, 2 hours 42 minutes
    assert VIDEOS[11] == {"id": DAY4, "channel": "live", "date": "2026-12-01", "time": "15:31", "seconds": 9760,
                         "title": "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 4", "lang": "en"}
    assert [v["id"] for v in VIDEOS[10:16]] == ["xW5MQFW7GVQ", DAY4, "5_KRQWoIvJk", "GigwEukhUVs", "0jtJlP6POBk", "AiCjCUD29Ng"]
    # the ten of the Kashi Tamil Sangamam channel, the newest first
    kts = [v for v in VIDEOS if v["channel"] == "kts"]
    assert [v["id"] for v in kts[10:19]] == ["UtRsDOsa6oY", "RpVrcwxAXtg", "Mk-cnKatoqk", "lAzrs4fOZNo", "PP-t8peloto", "ln0TdTQPnrw", "fN8Fe9AXopg", "F92u65PIFWU", "d50zyPJ913k"]      # three of 2 December before them (1.2.259)
    kts = kts[19:]
    assert [(v["id"], v["date"], v["time"], v["seconds"]) for v in kts] == [row[:4] for row in KTS]
    assert all(v["lang"] == "en" and v["title"] == v["title"].strip() for v in kts)
    assert kts[0]["title"] == "Kashi Meets Tamil Nadu: A Celebration of Culture at Namo Ghat | KTS 5.0"
    assert kts[6]["title"] == "Kashi Tamil Sangamam 5.0 Theme Song | Celebrating India's Shared Heritage"
    assert kts[9]["title"] == "Kashi and Tamil Nadu: A Heritage That Connects Generations | KTS 5.0"
    for v in [VIDEOS[0]] + kts:
        path = ROOT / "static" / "img" / "videos" / f"{v['id']}.webp"
        data = path.read_bytes()
        assert data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) < 60_000 and b"EXIF" not in data and b"XMP " not in data, v["id"]
        with Image.open(path) as im:
            assert im.size == (480, 270), v["id"]
    assert sorted(p.stem for p in (ROOT / "static" / "img" / "videos").glob("*")) == sorted(v["id"] for v in VIDEOS)
    assert not {v["id"] for v in VIDEOS} & {s["id"] for s in SHORTS} and all(v["seconds"] > 0 for v in VIDEOS if v["id"] != "xW5MQFW7GVQ")      # (the fifth day's: no length while it is on)
    raw = (ROOT / "data" / "videos.json").read_bytes().decode("utf-8")
    assert raw == json.dumps(VIDEOS, ensure_ascii=False, indent=1) + "\n" and "\r" not in raw


def test_the_page_of_the_videos():
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/gallery/videos?lang=en").get_data(as_text=True)
    main = page[page.index("<main"):page.index("</main>")]
    order = [main.index(f'id="videos-{key}"') for key in ("live", "moe", "cict", "kts", "ddtamil")]
    assert order == sorted(order)
    assert re.findall(PLAYS, main) == [v["id"] for v in VIDEOS] and main.count('<div class="gv-card vd-card">') == 57
    assert 'KTS 5.0 videos on YouTube <span class="muted">57</span></a>' in main
    assert ("from the YouTube channels of the Ministry of Education, of CICT, of Kashi Tamil Sangamam and of DD Tamil News. Press ▶ to play "
            "one here; nothing of YouTube loads before that.") in main
    # the broadcasts: five, that of the fourth day the first, with its length
    start = main.index('<section class="sh-chan" id="videos-live"')
    live = main[start:main.index("</section>", start)]
    cards = live.split('<div class="gv-card vd-card">')[1:]
    # (since 1.2.257 the broadcast of the fifth day the first, with no length while it is on)
    assert len(cards) == 16 and "<bdi>16 videos</bdi>" in live and "Valedictory Function of Kashi Tamil Sangamam 5.0" in unescape(cards[0])      # (1.2.263)
    cards = cards[9:]      # (and four newer since 1.2.275)
    assert "Varanasi l Day 6" in unescape(cards[0]) and "2:31:45" in cards[0]      # (1.2.260)
    cards = cards[1:]
    assert "Namo Ghat, Varanasi l Day 5" in unescape(cards[0]) and "2:37:30" in cards[0]      # (over since 1.2.259)
    cards = cards[1:]
    assert "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 4" in unescape(cards[0]) and "<bdi>01 Dec 2026</bdi>" in cards[0]
    assert [re.search(r'<span class="gv-len" dir="ltr">([^<]+)</span>', c).group(1) for c in cards] == ["2:42:40", "1:23:05", "2:27:27", "1:25:05",
                                                                                                         "1:43:08"]
    # the group of the Kashi Tamil Sangamam channel: its name, its address, ten videos
    start = main.index('<section class="sh-chan" id="videos-kts"')
    group = main[start:main.index("</section>", start)]
    assert ('<h3 id="videos-kts-h" style="margin:0 0 10px"><span lang="en" dir="ltr">Kashi Tamil Sangamam</span> <span class="small muted">'
            '<span lang="en" dir="ltr">· <a href="https://www.youtube.com/@KashiTamilSangamam/videos" target="_blank" rel="noopener">'
            '@KashiTamilSangamam</a></span> · <bdi>29 videos</bdi></span></h3>') in group
    assert re.findall(PLAYS, group) == ["_UIDK6dOH24", "RF2dJpjVI9U", "pdHyfig34CM", "6ClBSLLn8LI", "cb1Y8lA_cR4", "0Q_yx99Q5N0", "cJ8k7OlpI5Q", "eJgGYIrrxOg", "hcleCZdz6VQ", "RCqWMlKgHAw", "UtRsDOsa6oY", "RpVrcwxAXtg", "Mk-cnKatoqk", "lAzrs4fOZNo", "PP-t8peloto", "ln0TdTQPnrw", "fN8Fe9AXopg", "F92u65PIFWU", "d50zyPJ913k"] + [row[0] for row in KTS]      # (1.2.259)
    assert re.findall(r'<span class="gv-len" dir="ltr">([^<]+)</span>', group) == ["5:38", "1:23", "0:50", "1:27", "1:31", "1:53", "0:36", "1:11", "2:19", "1:26", "0:57", "0:22", "1:46", "1:30", "1:24", "0:41", "1:18", "2:05", "1:27", "0:51", "0:22", "0:48", "0:48", "1:07", "0:23", "1:37", "2:04", "0:56", "0:34"]
    for vid, *_rest in KTS:
        assert f'<img src="/static/img/videos/{vid}.webp" alt="" width="480" height="270" loading="lazy">' in group
        assert group.count(f'href="https://www.youtube.com/watch?v={vid}"') == 2            # the cover and "Watch on YouTube"
    assert "Kashi Tamil Sangamam 5.0 Theme Song | Celebrating India&#39;s Shared Heritage" in group and "<bdi>10 Nov 2026</bdi>" in group
    # nothing of YouTube loads with the page
    assert "<iframe" not in page and "ytimg" not in page and "youtube.com/embed" not in page and "youtube-nocookie" not in page
    # the three latest on the page of all the albums: the report of DD Tamil News, the video of that evening, the broadcast
    front = client.get("/gallery?lang=en").get_data(as_text=True)
    start = front.index('<section class="gv-block sh-block vd-strip"')
    strip = front[start:front.index("</section>", start)]
    assert re.findall(PLAYS, strip) == ["_UIDK6dOH24", "oRB3ICr5Lqk", "RF2dJpjVI9U"]      # (three newer since 1.2.259)
    assert '<a href="/gallery/videos">All 57 videos →</a>' in strip


def test_the_line_under_the_title_in_23_languages():
    from kts.i18n import CATALOG
    en = CATALOG["en"]
    assert en["vd.lead"] == ("Videos of Kashi Tamil Sangamam 5.0 from the YouTube channels of the Ministry of Education, of CICT, of Kashi Tamil "
                             "Sangamam and of DD Tamil News. Press ▶ to play one here; nothing of YouTube loads before that.")
    assert len(LANGS) == 23 and sorted(CATALOG) == LANGS
    client = make_app(ADMIN_PASSWORD=None).test_client()
    for code in LANGS:
        c = CATALOG[code]
        lead = c["vd.lead"]
        # the name of the Sangamam as the language writes it: the three words before "5.0"
        name = " ".join(lead[:lead.index(" 5.0")].split(" ")[-3:])
        assert name in c["site.name"], code
        # the four in their order: the Ministry, CICT, the Sangamam, DD Tamil News - before the ▶ of the next sentence
        at = lead.index("CICT")
        stem = name[:-1]                                    # (its last letter changes with an ending in some languages)
        assert lead.count("CICT") == 1 and lead.count("DD Tamil News") == 1 and lead.count(stem) == 2, code
        assert at < lead.index(stem, at) < lead.index("DD Tamil News") < lead.index("▶") and lead.count("▶") == 1, code
        assert "{" not in lead and "  " not in lead and lead == lead.strip() and (code == "en" or lead != en["vd.lead"]), code
        assert "DD Tamil" not in c["sh.lead"], code                                           # the line of the shorts is as it was
        page = unescape(client.get(f"/gallery/videos?lang={code}").get_data(as_text=True))
        assert f'<p class="dim gv-lead">{unescape(lead)}</p>' in page, code
        assert unescape(c["vd.count"].replace("{n}", "29")) in page and unescape(c["vd.count"].replace("{n}", "16")) in page, code      # six broadcasts since 1.2.257


def test_the_cards_of_the_news():
    by_key = {x["key"]: x for x in NEWS}
    assert len(NEWS) == len(by_key) == 1198 and [x["date"] for x in NEWS] == sorted(x["date"] for x in NEWS)
    assert [sum(1 for x in NEWS if x["date"] == d) for d in ("2026-11-30", "2026-12-01", "2026-12-02")] == [66, 77, 84]      # (1.2.259)      # 3: the broadcast of the fifth day (1.2.257)      # 14: the quiz of MyGov in 12 languages (1.2.256)
    for vid, channel, day, hour, _seconds in NEW:
        (card,) = [x for x in NEWS if vid in json.dumps(x)]
        url = f"https://www.youtube.com/shorts/{vid}"
        source = "Ministry of Education" if channel == "moe" else "Kashi Tamil Sangamam"
        assert (card["date"], card["kind"], card["source"]) == (day, "social", source) and card["key"].startswith(f"social-{day}-"), vid
        assert (card.get("gov") is True) == (channel == "moe") == card["title"].startswith("The Ministry of Education"), vid
        assert card["links"] == [{"site": "YouTube", "account": "Eduminofindia" if channel == "moe" else "KashiTamilSangamam", "date": day,
                                  "kind": "video", "url": url}], vid
        assert card["versions"] == [{"lang": "en", "title": card["title"], "url": url, "time": clock(hour)}], vid
        assert card["quote"] and "#" not in card["quote"] and "http" not in card["quote"] and len(card["title"]) <= 120, vid
        assert card["quote_lang"] == "en" and card["title"][-1] not in ".!" and "#" not in card["title"], vid
    # the broadcast of the fourth day: a card without a quote, as those of the days before
    title = "The Ministry of Education live: the cultural performances of the fourth day at Namo Ghat, Varanasi"
    url = f"https://www.youtube.com/watch?v={DAY4}"
    assert by_key["social-2026-12-01-164"] == {
        "key": "social-2026-12-01-164", "date": "2026-12-01", "kind": "social", "source": "Ministry of Education", "gov": True, "title": title,
        "links": [{"site": "YouTube", "account": "Eduminofindia", "date": "2026-12-01", "kind": "video", "url": url}],
        "versions": [{"lang": "en", "title": title, "url": url, "time": "3:31 PM"}]}
    # the videos of the Kashi Tamil Sangamam channel: those of 28 November had their cards (1.2.244), the seven others have them now
    for vid, day, hour, _seconds, key in KTS:
        (card,) = [x for x in NEWS if vid in json.dumps(x)]
        url = f"https://www.youtube.com/watch?v={vid}"
        assert card["key"] == key and (card["date"], card["kind"], card["source"]) == (day, "social", "Kashi Tamil Sangamam") and "gov" not in card, vid
        assert card["links"] == [{"site": "YouTube", "account": "KashiTamilSangamam", "date": day, "kind": "video", "url": url}], vid
        assert card["versions"] == [{"lang": "en", "title": card["title"], "url": url, "time": clock(hour)}], vid
        assert card["quote"] and card["quote_lang"] == "en" and len(card["title"]) <= 120, vid
    assert by_key["social-2026-11-22-158"]["title"] == "The theme song of Kashi Tamil Sangamam 5.0"
    assert by_key["social-2026-11-10-155"]["title"] == "Kashi and Tamil Nadu: a heritage that connects generations"
    # the numbers of the new cards follow those of before, in the order of their days and hours: 155 to 172
    new = sorted((x for x in NEWS if x["key"].startswith("social-") and 154 < int(x["key"].rsplit("-", 1)[1]) <= 172),      # (173: 1.2.257)
                 key=lambda x: int(x["key"].rsplit("-", 1)[1]))
    assert [int(x["key"].rsplit("-", 1)[1]) for x in new] == list(range(155, 173))
    when = [(x["date"], dt.datetime.strptime(x["versions"][0]["time"], "%I:%M %p")) for x in new]
    assert when == sorted(when) and [x["key"] for x in NEWS if x["date"] == "2026-12-02" and x["kind"] == "social"][:2] == ["social-2026-12-02-171", "social-2026-12-02-172"]      # (the first posts of their day)
    # every short and every video on one card
    for row in SHORTS + VIDEOS:
        assert sum(1 for x in NEWS if row["id"] in json.dumps(x)) == 1, row["id"]
    # each day that got a card in the order of its hours (a card without an hour stands after the others)
    for day in ("2026-11-10", "2026-11-15", "2026-11-16", "2026-11-22", "2026-11-26", "2026-11-27", "2026-12-01", "2026-12-02"):
        cards = [x for x in NEWS if x["date"] == day]
        timed = [x for x in cards if x["versions"][0].get("time")]
        times = [dt.datetime.strptime(x["versions"][0]["time"], "%I:%M %p") for x in timed]
        assert times == sorted(times) and cards[:len(timed)] == timed, day
    raw = (ROOT / "data" / "news.json").read_bytes().decode("utf-8")
    assert raw == json.dumps(NEWS, ensure_ascii=False, indent=2).replace("\n", "\r\n") + "\r\n"
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = unescape(client.get("/in-the-news?lang=en").get_data(as_text=True))
    assert page.index(">02 Dec 2026</h2>") < page.index(">01 Dec 2026</h2>") < page.index(">30 Nov 2026</h2>")
    assert page.index(">16 Nov 2026</h2>") < page.index(">15 Nov 2026</h2>") < page.index(">10 Nov 2026</h2>")
    assert title in page and "Thirukkural 35: what dharma is, in two lines of Thiruvalluvar" in page
    assert "The theme song of Kashi Tamil Sangamam 5.0" in page and page.count('<div class="card news-') == 1198
    assert page.count("The Ministry of Education live: the cultural performances of the") == 14      # the seventh, eighth and ninth, 1.2.263; the sixth day since 1.2.260; the fifth day since 1.2.257


def test_the_reel_of_cict():
    assert len(REELS) == len({r["id"] for r in REELS}) == 111      # 110 since 1.2.259
    assert REELS[-3] == {"id": "FTPWvSySCgs", "lang": "Tamil", "native": "தமிழ்", "presenter": "CICT",
                         "topic": "பயன்நிறைந்த சொற்கள் குறித்துத் திருக்குறள் கூறுவது என்ன?",
                         "topic_en": "What does the Thirukkural say about meaningful words?"}
    tamil = [r for r in REELS if r["lang"] == "Tamil"]
    assert len(tamil) == 62 and REELS[-62:] == tamil and [r["id"] for r in tamil[-4:-2]] == ["hIDBiinyB-8", "FTPWvSySCgs"]      # (one more, 1.2.259)
    raw = (ROOT / "data" / "reels.json").read_bytes().decode("utf-8")
    assert raw.count("\r\n") == raw.count("\n") == 113 and raw.endswith('as described by Thiruvalluvar"}\r\n]\r\n')      # a reel to a line; one more, 1.2.259
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/programme?lang=en").get_data(as_text=True)
    assert 'href="https://www.youtube.com/shorts/FTPWvSySCgs"' in page or "FTPWvSySCgs" in page
    assert "What does the Thirukkural say about meaningful words?" in unescape(page)
    assert "பயன்நிறைந்த சொற்கள் குறித்துத் திருக்குறள் கூறுவது என்ன?" in unescape(client.get("/programme?lang=ta").get_data(as_text=True))
