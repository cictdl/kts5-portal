"""
KTS 5.0 in the news, on YouTube and on CICT's Telegram, 7 to 14 December 2026, and the reports of earlier days the earlier searches had
not found (1.2.277). CICT, 14 December 2026: "add all news related to kts5"; 11 December: "Catch the highlights from Day 1-14 ... from all
youtube of Ministry of education, Kashi Tamil sangamam reels and videos, CICT reels and videos and update".

    python -m pytest tests/test_news_1214.py -q
"""
import json
import re
from html import unescape

from conftest import ROOT, make_app

NEWS = json.loads((ROOT / "data" / "news.json").read_text(encoding="utf-8"))
SHORTS = json.loads((ROOT / "data" / "shorts.json").read_text(encoding="utf-8"))
VIDEOS = json.loads((ROOT / "data" / "videos.json").read_text(encoding="utf-8"))
HIGHLIGHTS = {10: {"C2o28x5IKcQ", "5A8PJmyw60c"}, 11: {"zzWFqQc-qNE", "ly8lFirLdv0"}, 12: {"9Te6leEC3fM"}, 13: {"yCc10IIrbLc", "01qNNqSu5QM"},
              14: {"AFuBDXaSfDo"}, 15: {"uU9MmQ0c7l8"}}
PIB_KEYS = ["pib-2026-12-07-kts5-day10-artisans-batch", "pib-2026-12-07-kts5-day10-nbt-students",
            "pib-2026-12-08-kts5-pib-dg-multimedia-exhibition", "pib-2026-12-08-kts5-day11-women-batch",
            "pib-2026-12-09-kts5-nbt-students-namo-ghat", "pib-2026-12-09-kts5-day12-women-batch",
            "pib-2026-12-10-kts5-day13-prayagraj-ayodhya", "pib-2026-12-11-kts5-day14-bhu-session",
            "pib-2026-12-11-kts5-creative-activities-namo-ghat", "pib-2026-12-12-kts5-raksha-mantri-unity"]
# not taken: CICT's daily reels on other subjects and its lectures, the Ministry's Prerana videos; robots-closed or reprinted reports
LEFT_OUT = ("0NVL0UpPU6w", "BPVfEb5waQ8", "jituBrT8gLY", "_nHZOgMB5UM", "kaN12XUG__I", "t.me/Classicaltamil/2161", "t.me/Classicaltamil/2163")


def test_the_numbers():
    assert len(NEWS) == len({x["key"] for x in NEWS}) == 1198 and [x["date"] for x in NEWS] == sorted(x["date"] for x in NEWS)
    assert len(SHORTS) == 216 and [sum(1 for r in SHORTS if r["channel"] == k) for k in ("moe", "cict", "kts")] == [65, 16, 135]
    assert len(VIDEOS) == 57 and [sum(1 for r in VIDEOS if r["channel"] == k) for k in ("live", "moe", "cict", "kts", "ddtamil")] == [16, 8, 3, 29, 1]
    assert max(int(x["key"].rsplit("-", 1)[1]) for x in NEWS if x["key"].startswith("social-")) == 343
    assert sum(1 for x in NEWS if x["kind"] == "press") == 41
    there = json.dumps([NEWS, SHORTS, VIDEOS])
    assert not any(mark in there for mark in LEFT_OUT)


def test_the_highlights_and_the_broadcasts():
    by_id = {r["id"]: r for r in SHORTS + VIDEOS}
    for day, ids in HIGHLIGHTS.items():
        for vid in ids:
            assert re.search(rf"\bDay {day}\b", by_id[vid]["title"]), vid
    days = sorted(int(m.group(1)) for r in VIDEOS if r["channel"] == "live" if (m := re.search(r" l Day (\d+)$", r["title"])))
    assert days == list(range(1, 15)), days
    assert VIDEOS[0]["id"] == "6gWKsog1Puc" and VIDEOS[0]["title"].startswith("Valedictory Function of Kashi Tamil Sangamam 5.0")
    for r in SHORTS + VIDEOS:            # each on one card of the news
        assert sum(1 for x in NEWS if r["id"] in json.dumps(x)) == 1, r["id"]


def test_the_cards():
    by_key = {x["key"]: x for x in NEWS}
    for key in PIB_KEYS:
        c = by_key[key]
        assert c["kind"] == "press" and c["versions"][0]["lang"] == ("en" if "pib-dg" not in key else "hi") and len(c["versions"]) >= 1
    assert len(by_key["pib-2026-12-08-kts5-day11-women-batch"]["versions"]) == 10
    telegram = [x for x in NEWS if x["kind"] == "social" and x["links"][0]["site"] == "Telegram" and x["date"] >= "2026-12-07"]
    assert len([x for x in telegram if int(x["key"].rsplit("-", 1)[1]) > 262]) == 18 and all(x["title"].startswith("CICT: ") for x in telegram)
    articles = [x for x in NEWS if x["kind"] == "article"]
    assert len(articles) == 551 + 261
    assert sum(1 for x in articles if x["date"] == "2026-12-12") >= 58
    for x in articles:
        assert all(v["url"].startswith("https://") and v["title"] for v in x["versions"]), x["key"]


def test_the_pages():
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = unescape(client.get("/in-the-news?lang=en").get_data(as_text=True))
    assert "Shri Rajnath Singh at the valedictory ceremony: India's soul has always been one and undivided" in page
    assert "Kashi Tamil Sangamam celebrates India's spirit of unity and shared civilisational heritage: Raksha Mantri" in page
    assert "CICT: the 145th birth anniversary of Mahakavi Subramania Bharathiyar celebrated at its stall" in page
    shorts = client.get("/gallery/shorts?lang=en").get_data(as_text=True)
    assert "uU9MmQ0c7l8" in shorts and "AFuBDXaSfDo" in shorts
    videos = client.get("/gallery/videos?lang=en").get_data(as_text=True)
    assert "6gWKsog1Puc" in videos and "_UIDK6dOH24" in videos
