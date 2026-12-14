"""
KTS 5.0 in the news and on YouTube, the afternoon of 7 December 2026 (1.2.266). CICT: "update kts 5.0 news and youtube latest".

    python -m pytest tests/test_news_1207pm.py -q
"""
import datetime as dt
import json
from html import unescape

from conftest import ROOT, make_app

NEWS = json.loads((ROOT / "data" / "news.json").read_text(encoding="utf-8"))
SHORTS = json.loads((ROOT / "data" / "shorts.json").read_text(encoding="utf-8"))
VIDEOS = json.loads((ROOT / "data" / "videos.json").read_text(encoding="utf-8"))
NEW_SHORTS = {"FMy0M8VWpR0": "cict", "0O46bZGNPX8": "cict", "TpPZBduACMM": "kts", "0PngIkyT5Rk": "kts"}
TELEGRAM = {"2090": "FMy0M8VWpR0", "2091": None, "2094": "0O46bZGNPX8"}
# filled in by the build of the release: the cards it adds, the social ones among them, the reports of the press
TOTAL, SOCIAL_FIRST, SOCIAL_LAST, ARTICLES_1207 = 1198, 258, 262, 25
LIVE_DAY10 = None      # (id, seconds) of the broadcast of the tenth day, when it is in


def clock(text):
    return dt.datetime.strptime(text, "%I:%M %p")


def test_the_shorts_and_the_videos():
    by_id = {r["id"]: r for r in SHORTS}
    for vid, channel in NEW_SHORTS.items():
        r = by_id[vid]
        assert r["channel"] == channel and r["date"] == "2026-12-07" and 0 < r["seconds"] <= 180, vid
        assert (ROOT / "static" / "img" / "shorts" / f"{vid}.webp").is_file(), vid
        assert sum(1 for x in NEWS if vid in json.dumps(x)) == 1, vid
    assert [sum(1 for r in SHORTS if r["channel"] == key) for key in ("moe", "cict", "kts")] == [65, 16, 135] and len(SHORTS) == 216
    if LIVE_DAY10:
        vid, seconds = LIVE_DAY10
        assert VIDEOS[0]["id"] == vid and VIDEOS[0]["channel"] == "live" and VIDEOS[0]["seconds"] == seconds
        assert (ROOT / "static" / "img" / "videos" / f"{vid}.webp").is_file() and sum(1 for x in NEWS if vid in json.dumps(x)) == 1
    assert all(r["seconds"] > 0 for r in VIDEOS) and len(VIDEOS) == 57 + (1 if LIVE_DAY10 else 0)


def test_the_cards_of_the_posts():
    for post, clip in TELEGRAM.items():
        url = f"https://t.me/Classicaltamil/{post}"
        (card,) = [x for x in NEWS if url in json.dumps(x)]
        assert card["kind"] == "social" and card["source"] == "CICT" and card["date"] == "2026-12-07" and card["title"].startswith("CICT: ")
        assert card["links"][0] == {"site": "Telegram", "account": "Classicaltamil", "date": "2026-12-07", "kind": "post", "url": url}
        if clip:      # CICT's clip of the class on the card of its Telegram post
            assert card["links"][1] == {"site": "YouTube", "account": "cicttamil", "date": "2026-12-07", "kind": "video",
                                        "url": f"https://www.youtube.com/shorts/{clip}"}, post
        else:
            assert len(card["links"]) == 1
    new = sorted((x for x in NEWS if x["key"].startswith("social-") and SOCIAL_FIRST <= int(x["key"].rsplit("-", 1)[1]) <= SOCIAL_LAST),
                 key=lambda x: int(x["key"].rsplit("-", 1)[1]))
    assert [int(x["key"].rsplit("-", 1)[1]) for x in new] == list(range(SOCIAL_FIRST, SOCIAL_LAST + 1))
    assert [clock(x["versions"][0]["time"]) for x in new] == sorted(clock(x["versions"][0]["time"]) for x in new)
    assert max(int(x["key"].rsplit("-", 1)[1]) for x in NEWS if x["key"].startswith("social-")) == 343      # (the last of 1.2.266 was SOCIAL_LAST; 1.2.275 numbers on)


def test_the_day():
    assert len(NEWS) == len({x["key"] for x in NEWS}) == TOTAL and [x["date"] for x in NEWS] == sorted(x["date"] for x in NEWS)
    day = [x for x in NEWS if x["date"] == "2026-12-07"]
    timed = [x for x in day if x["versions"][0].get("time")]
    assert [clock(x["versions"][0]["time"]) for x in timed] == sorted(clock(x["versions"][0]["time"]) for x in timed) and day[:len(timed)] == timed
    assert sum(1 for x in day if x["kind"] == "article") == ARTICLES_1207
    raw = (ROOT / "data" / "news.json").read_bytes().decode("utf-8")
    assert raw == json.dumps(NEWS, ensure_ascii=False, indent=2).replace("\n", "\r\n") + "\r\n"
    page = unescape(make_app(ADMIN_PASSWORD=None).test_client().get("/in-the-news?lang=en").get_data(as_text=True))
    assert page.count('<div class="card news-') == TOTAL and page.index(">07 Dec 2026</h2>") < page.index(">06 Dec 2026</h2>")
    assert "CICT: Dr. Dayashankar Mishra, Minister of State for AYUSH, Uttar Pradesh, at its stall at Namo Ghat" in page


def test_the_stories_of_hindusthan_samachar_in_several_languages():
    by_key = {x["key"]: x for x in NEWS}
    # the Siberian birds at Namo Ghat: its Hindi of the morning, its Sanskrit and Tamil of the afternoon on the one card
    birds = by_key["hindusthansamachar-2026-12-07-kts5"]
    assert [v["lang"] for v in birds["versions"]] == ["hi", "sa", "ta"] and "time" not in birds["versions"][0]
    assert [v.get("time") for v in birds["versions"][1:]] == ["3:21 PM", "3:10 PM"]
    # the soft-stone jali craft (English, Hindi, Sanskrit, Tamil) and the fifth group at Hanuman Ghat (Hindi, Nepali): a card each
    (jali,) = [x for x in NEWS if "Craftsman-soft-stone-jaali" in json.dumps(x)]
    assert [v["lang"] for v in jali["versions"]] == ["en", "hi", "sa", "ta"] and jali["versions"][0]["time"] == "3:33 PM"
    (ghat,) = [x for x in NEWS if "nepali.hindusthansamachar.in/Encyc/2026/12/7/UP-VNS-KASHI-TAMIL-SANGMAM.php" in json.dumps(x)]
    assert [v["lang"] for v in ghat["versions"]] == ["hi", "ne"] and ghat["source"] == "Hindusthan Samachar"
