"""
KTS 5.0 in the news, the Gallery and the reels, brought up to 3 December 2026 (1.2.259). CICT, 3 December 2026: "update kts5.0
Ministry of education, all news, cict, on Youtube, News and reels and shorts", then "Kashi Tamil Sangamam youtube". Ten shorts and
six videos more (the Ministry of Education's, the Kashi Tamil Sangamam channel's, CICT's), the length of the broadcast of the fifth
day, a card of the news for each, for CICT's Telegram posts, for the releases of the Press Information Bureau of 30 November to
2 December and for the reports of the press; CICT's reel of 3 December among the reels of the Programme.

    python -m pytest tests/test_news_1203.py -q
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
    ("22Ndk3PmAWU", "moe", "2026-12-03", "09:33", 83), ("Pm9LMYDTA4Y", "moe", "2026-12-02", "23:05", 90),
    ("lgdQcLmVYlQ", "moe", "2026-12-02", "18:26", 71), ("lTDwsQ0x-eo", "kts", "2026-12-02", "18:08", 50),
    ("TDRjcV8KKi8", "kts", "2026-12-02", "17:25", 64), ("rWpRR_DDVr0", "kts", "2026-12-02", "16:54", 77),
    ("zEGWDVGLSKI", "kts", "2026-12-02", "13:48", 68), ("WhKWr8Fpooc", "moe", "2026-12-02", "13:11", 68),
    ("kcwuKDG9Eis", "kts", "2026-12-02", "13:08", 86), ("BGiDJJJL_-U", "kts", "2026-12-02", "12:19", 74),
]
NEW_VIDEOS = [  # id, channel, day, hour, seconds
    ("If0A5jaWFX4", "moe", "2026-12-02", "12:02", 87), ("YUJe4amIn0A", "cict", "2026-12-03", "10:46", 37),
    ("hKNvZilgaNo", "cict", "2026-12-03", "10:43", 43), ("fN8Fe9AXopg", "kts", "2026-12-02", "21:38", 78),
    ("F92u65PIFWU", "kts", "2026-12-02", "14:51", 125), ("d50zyPJ913k", "kts", "2026-12-02", "13:28", 87),
]
DAY5 = "xW5MQFW7GVQ"
TELEGRAM = ["1992", "1997", "2001", "2004", "2008", "2018", "2025", "2027"]
PIB = {  # key: the PRIDs of its pages, the English first where there is one
    "pib-2026-11-30-kts5-nbt-namo-ghat": ["2343970", "2343996", "2343993", "2344026", "2344204", "2344177", "2344028", "2344095", "2344045"],
    "pib-2026-11-30-kts5-prayagraj": ["2343994", "2344003", "2344008", "2344030", "2344209", "2344092", "2344361", "2344033", "2344057"],
    "pib-2026-12-01-kts5-pm-article": ["2344203", "2344347", "2344236", "2344255", "2344222", "2344261", "2344271", "2344238", "2344378", "2344327", "2344364", "2344232", "2344411", "2344257"],
    "pib-2026-12-01-kts5-ib-exhibition": ["2344424"],
    "pib-2026-12-01-kts5-media-delegation-iivr": ["2344431"],
    "pib-2026-12-01-kts5-ayodhya": ["2344460", "2344565", "2344527", "2344573", "2344510", "2344488", "2344551", "2344839", "2344925", "2344601", "2344505"],
    "pib-2026-12-01-kts5-cict-mou": ["2344484", "2344559", "2344544", "2344511", "2344542", "2344552", "2344631", "2344606", "2344911", "2344787", "2344525"],
    "pib-2026-12-01-kts5-namo-ghat-300": ["2344500", "2344563", "2344578", "2344543", "2344815", "2344624", "2344798", "2344841", "2344783", "2344561"],
    "pib-2026-12-02-kts5-thirukkural-one-lakh": ["2344802", "2344997", "2344867", "2344833", "2344870", "2344831", "2344920", "2344860", "2344985", "2344923", "2345010", "2344853"],
    "pib-2026-12-02-kts5-day5-namo-ghat": ["2344903", "2344993", "2344943", "2344980", "2345025", "2344977", "2345013", "2344958"],
    "pib-2026-12-02-kts5-day5-media-batch": ["2344906", "2344991", "2344926", "2344963", "2344950", "2344981", "2345011", "2344953"],
}
PLAYS = r'data-yt="([A-Za-z0-9_-]{11})"'
DAYS = ("2026-11-28", "2026-11-29", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03")      # 28, 29: reports the sweep of 1.2.244 missed
TOTAL, BY_DAY, SOCIAL_LAST = 1198, [157, 82, 66, 77, 84, 56], 195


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
        assert s["title"] == s["title"].strip() and "#" not in s["title"], vid
        path = ROOT / "static" / "img" / "shorts" / f"{vid}.webp"
        data = path.read_bytes()
        assert data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) < 60_000 and b"EXIF" not in data and b"XMP " not in data, vid
        with Image.open(path) as im:
            assert im.size == (270, 480), vid
    for key in ("moe", "cict", "kts"):                                     # the newest first within its channel
        when = [(s["date"], s["time"]) for s in SHORTS if s["channel"] == key]
        assert when == sorted(when, reverse=True), key
    assert [s["id"] for s in SHORTS if s["channel"] == "moe"][22:26] == [v for v, c, *_ in NEW_SHORTS if c == "moe"]
    assert [s["id"] for s in SHORTS if s["channel"] == "kts"][55:61] == [v for v, c, *_ in NEW_SHORTS if c == "kts"]
    assert sorted(p.stem for p in (ROOT / "static" / "img" / "shorts").glob("*")) == sorted(by_id)
    raw = (ROOT / "data" / "shorts.json").read_bytes().decode("utf-8")
    assert raw == json.dumps(SHORTS, ensure_ascii=False, indent=1) + "\n" and "\r" not in raw
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/gallery/shorts?lang=en").get_data(as_text=True)
    main = page[page.index("<main"):page.index("</main>")]
    assert re.findall(PLAYS, main) == [s["id"] for s in SHORTS]
    heads = re.findall(r'<h3 id="shorts-(moe|cict|kts)-h"[^>]*><span lang="en" dir="ltr">[^<]+</span>.*?<bdi>(\d+) shorts</bdi>', main)
    assert heads == [("moe", "65"), ("cict", "16"), ("kts", "135")]
    assert 'KTS 5.0 shorts on YouTube <span class="muted">216</span></a>' in main and "<iframe" not in page and "ytimg" not in page
    # the six latest on the page of all the albums
    front = client.get("/gallery?lang=en").get_data(as_text=True)
    start = front.index('<section class="gv-block sh-block sh-strip"')
    strip = front[start:front.index("</section>", start)]
    assert re.findall(PLAYS, strip) == ["mZ2YLrb6Og8", "uU9MmQ0c7l8", "BoAIyLIiCTc", "9RcTYqjDWJ0", "IoBF0E2tvg8", "AFuBDXaSfDo"]
    assert '<a href="/gallery/shorts">All 216 shorts →</a>' in strip


def test_the_videos_and_their_covers():
    from PIL import Image
    by_id = {v["id"]: v for v in VIDEOS}
    assert len(VIDEOS) == len(by_id) == 57
    assert [v["channel"] for v in VIDEOS] == ["live"] * 16 + ["moe"] * 8 + ["cict"] * 3 + ["kts"] * 29 + ["ddtamil"]
    # the broadcast of the fifth day, over: 2 December 2026 from 3:29 PM, 2 hours 37 minutes 30 seconds
    assert VIDEOS[10] == {"id": DAY5, "channel": "live", "date": "2026-12-02", "time": "15:29", "seconds": 9450,
                         "title": "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 5", "lang": "en"}
    for vid, channel, day, hour, seconds in NEW_VIDEOS:
        v = by_id[vid]
        assert (v["channel"], v["date"], v["time"], v["seconds"], v["lang"]) == (channel, day, hour, seconds, "en"), vid
        path = ROOT / "static" / "img" / "videos" / f"{vid}.webp"
        data = path.read_bytes()
        assert data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) < 60_000 and b"EXIF" not in data and b"XMP " not in data, vid
        with Image.open(path) as im:
            assert im.size == (480, 270), vid
    for key in ("live", "moe", "cict", "kts"):
        when = [(v["date"], v["time"]) for v in VIDEOS if v["channel"] == key]
        assert when == sorted(when, reverse=True), key
    assert [v["id"] for v in VIDEOS if v["channel"] == "moe"][4] == "If0A5jaWFX4"
    assert [v["id"] for v in VIDEOS if v["channel"] == "cict"] == ["YUJe4amIn0A", "hKNvZilgaNo", "3HpDc4LbnfU"]
    assert [v["id"] for v in VIDEOS if v["channel"] == "kts"][16:19] == ["fN8Fe9AXopg", "F92u65PIFWU", "d50zyPJ913k"]
    assert sorted(p.stem for p in (ROOT / "static" / "img" / "videos").glob("*")) == sorted(by_id)
    assert not set(by_id) & {s["id"] for s in SHORTS} and all(v["seconds"] > 0 for v in VIDEOS)
    raw = (ROOT / "data" / "videos.json").read_bytes().decode("utf-8")
    assert raw == json.dumps(VIDEOS, ensure_ascii=False, indent=1) + "\n" and "\r" not in raw
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/gallery/videos?lang=en").get_data(as_text=True)
    main = page[page.index("<main"):page.index("</main>")]
    assert re.findall(PLAYS, main) == [v["id"] for v in VIDEOS] and main.count('<div class="gv-card vd-card">') == 57
    assert 'KTS 5.0 videos on YouTube <span class="muted">57</span></a>' in main
    start = main.index('<section class="sh-chan" id="videos-live"')
    live = main[start:main.index("</section>", start)]
    first = live.split('<div class="gv-card vd-card">')[11]
    assert re.search(r'<span class="gv-len" dir="ltr">([^<]+)</span>', first).group(1) == "2:37:30"
    for key, n in (("moe", 8), ("cict", 3), ("kts", 29)):
        start = main.index(f'<section class="sh-chan" id="videos-{key}"')
        assert f"<bdi>{n} videos</bdi>" in main[start:main.index("</section>", start)], key
    assert "<iframe" not in page and "ytimg" not in page and "youtube.com/embed" not in page and "youtube-nocookie" not in page
    # the three latest on the page of all the albums: CICT's two clips of 3 December, the broadcast of the fifth day
    front = client.get("/gallery?lang=en").get_data(as_text=True)
    start = front.index('<section class="gv-block sh-block vd-strip"')
    strip = front[start:front.index("</section>", start)]
    assert re.findall(PLAYS, strip) == ["_UIDK6dOH24", "oRB3ICr5Lqk", "RF2dJpjVI9U"]
    assert '<a href="/gallery/videos">All 57 videos →</a>' in strip


def test_the_cards_of_the_shorts_videos_and_posts():
    by_key = {x["key"]: x for x in NEWS}
    for vid, channel, day, hour, _seconds in NEW_SHORTS + NEW_VIDEOS:
        (card,) = [x for x in NEWS if vid in json.dumps(x)]
        form = "shorts/" if any(vid == s[0] for s in NEW_SHORTS) else "watch?v="
        url = f"https://www.youtube.com/{form}{vid}"
        if channel == "cict":                       # the two clips of the agreement: on the card of CICT's Telegram post
            assert card["links"][0]["url"] == "https://t.me/Classicaltamil/2008" and card["date"] == "2026-12-02", vid
            assert {"site": "YouTube", "account": "cicttamil", "date": day, "kind": "video", "url": url} in card["links"], vid
            continue
        source = {"moe": "Ministry of Education", "kts": "Kashi Tamil Sangamam"}[channel]
        assert (card["date"], card["kind"], card["source"]) == (day, "social", source) and card["key"].startswith(f"social-{day}-"), vid
        assert (card.get("gov") is True) == (channel == "moe") == card["title"].startswith("The Ministry of Education"), vid
        assert card["links"] == [{"site": "YouTube", "account": "Eduminofindia" if channel == "moe" else "KashiTamilSangamam", "date": day,
                                  "kind": "video", "url": url}], vid
        assert card["versions"] == [{"lang": "en", "title": card["title"], "url": url, "time": clock(hour)}], vid
        assert card["quote"] and "#" not in card["quote"] and "http" not in card["quote"] and len(card["title"]) <= 120, vid
        assert card["quote_lang"] == "en" and card["title"][-1] not in ".!" and "#" not in card["title"], vid
    for post in TELEGRAM:
        url = f"https://t.me/Classicaltamil/{post}"
        (card,) = [x for x in NEWS if url in json.dumps(x)]
        assert card["kind"] == "social" and card["source"] == "CICT" and "gov" not in card and card["title"].startswith("CICT"), post
        assert card["links"][0] == {"site": "Telegram", "account": "Classicaltamil", "date": card["date"], "kind": "post", "url": url}, post
        assert card["versions"][0]["url"] == url and card["quote_lang"] == "en" and len(card["title"]) <= 120, post
    # the numbers of the new cards follow those of before (173), in the order of their days and hours
    new = sorted((x for x in NEWS if x["key"].startswith("social-") and int(x["key"].rsplit("-", 1)[1]) > 173 and int(x["key"].rsplit("-", 1)[1]) <= 195),
                 key=lambda x: int(x["key"].rsplit("-", 1)[1]))
    assert [int(x["key"].rsplit("-", 1)[1]) for x in new] == list(range(174, SOCIAL_LAST + 1))
    when = [(x["date"], dt.datetime.strptime(x["versions"][0]["time"], "%I:%M %p")) for x in new]
    assert when == sorted(when)
    assert by_key["social-2026-12-02-173"]["versions"][0]["time"] == "3:29 PM"
    # every short and every video on one card
    for row in SHORTS + VIDEOS:
        assert sum(1 for x in NEWS if row["id"] in json.dumps(x)) == 1, row["id"]


def test_the_releases_of_the_press_information_bureau():
    by_key = {x["key"]: x for x in NEWS}
    press = [x for x in NEWS if x["kind"] == "press" and "2026-11-30" <= x["date"] <= "2026-12-02"]
    assert len(press) == 11 and all(x["source"] == "Press Information Bureau" for x in press)
    for key, prids in PIB.items():
        card = by_key[key]
        assert [v["url"] for v in card["versions"]] == [f"https://www.pib.gov.in/PressReleasePage.aspx?PRID={p}" for p in prids], key
    for card in press:
        langs = [v["lang"] for v in card["versions"]]
        assert langs == sorted(langs, key=lambda code: (code != "en", code)) and len(set(langs)) == len(langs), card["key"]
        for v in card["versions"]:
            assert v["office"].startswith("PIB ") and v["ministry"] and v["title"] and re.fullmatch(r"\d{1,2}:\d\d [AP]M", v["time"]), card["key"]
    assert "PRID=2344702" not in json.dumps(NEWS) and "PRID=2344398" not in json.dumps(NEWS)     # Khasi; the second Bengali page


def test_the_days_of_the_news():
    assert len(NEWS) == len({x["key"] for x in NEWS}) == TOTAL and [x["date"] for x in NEWS] == sorted(x["date"] for x in NEWS)
    assert [sum(1 for x in NEWS if x["date"] == d) for d in DAYS] == BY_DAY
    for day in DAYS:                # each day in the order of its hours, a card without an hour after the others
        cards = [x for x in NEWS if x["date"] == day]
        timed = [x for x in cards if x["versions"][0].get("time")]
        times = [dt.datetime.strptime(x["versions"][0]["time"], "%I:%M %p") for x in timed]
        assert times == sorted(times) and cards[:len(timed)] == timed, day
    raw = (ROOT / "data" / "news.json").read_bytes().decode("utf-8")
    assert raw == json.dumps(NEWS, ensure_ascii=False, indent=2).replace("\n", "\r\n") + "\r\n"
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = unescape(client.get("/in-the-news?lang=en").get_data(as_text=True))
    assert page.index(">03 Dec 2026</h2>") < page.index(">02 Dec 2026</h2>") < page.index(">01 Dec 2026</h2>") < page.index(">30 Nov 2026</h2>")
    assert page.count('<div class="card news-') == TOTAL
    assert "CICT and Kashi Tamil Sangam sign a five-year MoU to promote Tamil language, literature and culture in Varanasi" in page
    assert "Over 1 lakh students are learning the teachings of the Thirukkural under Kashi Tamil Sangamam 5.0" in page
    # the kinds of the cards: 24 releases of the Press Information Bureau, 404 reports of the press, 195 posts of the official accounts
    kinds = {k: sum(1 for x in NEWS if x["kind"] == k) for k in ("press", "article", "social", "post", "reel")}
    assert kinds == {"press": 41, "article": 812, "social": 343, "post": 1, "reel": 1}
    # a report of an agency in several languages on one card: the third group of delegates in eight languages (Hindusthan Samachar)
    (third,) = [x for x in NEWS if any("KASHI-TAMIL-SANGMAM-3-D" in v["url"] for v in x["versions"]) and x["kind"] == "article"]
    assert [v["lang"] for v in third["versions"]] == ["as", "gu", "hi", "ne", "or", "pa", "sa", "ta"] and third["source"] == "Hindusthan Samachar"
    # the Prime Minister's site: the page on the article of the Union Minister of Education in eleven languages, on one card
    (pm,) = [x for x in NEWS if x["source"] == "PMINDIA" and x["date"] == "2026-12-01"]
    assert len(pm["versions"]) == 11 and all("pmindia.gov.in" in v["url"] for v in pm["versions"])
    # a report of each new day in the languages of the page: Tamil, Sanskrit and Manipuri among them
    for code in ("ta", "sa", "mni"):
        assert any(v["lang"] == code for x in NEWS if x["date"] >= "2026-11-30" and x["kind"] == "article" for v in x["versions"]), code
    for code in ("ta", "hi", "sa"):
        assert client.get(f"/in-the-news?lang={code}").status_code == 200, code


def test_the_reel_of_cict():
    assert len(REELS) == len({r["id"] for r in REELS}) == 111
    assert REELS[-2] == {"id": "HKJu8gicmmo", "lang": "Tamil", "native": "தமிழ்", "presenter": "CICT",
                         "topic": "எதைக் கைவிடவேண்டும் என்று திருவள்ளுவர் கூறுகிறார்?",
                         "topic_en": "What does Thiruvalluvar say should be abandoned?"}
    tamil = [r for r in REELS if r["lang"] == "Tamil"]
    assert len(tamil) == 62 and REELS[-62:] == tamil and [r["id"] for r in tamil[-3:-1]] == ["FTPWvSySCgs", "HKJu8gicmmo"]
    raw = (ROOT / "data" / "reels.json").read_bytes().decode("utf-8")
    assert raw.count("\r\n") == raw.count("\n") == 113 and raw.endswith('as described by Thiruvalluvar"}\r\n]\r\n')      # a reel to a line
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/programme?lang=en").get_data(as_text=True)
    assert "HKJu8gicmmo" in page and "What does Thiruvalluvar say should be abandoned?" in unescape(page)
    assert "எதைக் கைவிடவேண்டும் என்று திருவள்ளுவர் கூறுகிறார்?" in unescape(client.get("/programme?lang=ta").get_data(as_text=True))
