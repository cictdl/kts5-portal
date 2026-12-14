"""
LIVE: the stream of the day on the home page, and the live broadcasts kept together in the Gallery (1.2.246). CICT, 30 November
2026: "https://www.youtube.com/watch?v=5_KRQWoIvJk Live on a suitable place", then the three earlier streams of the Ministry of
Education (the inauguration, the first day, the second day) "for archival purpose".

The band at the very top of the home page (1.2.233; CICT, 28 November 2026: "give a link on the home page LIVE: Inauguration of
Kashi Tamil Sangamam 5.0") is that of the day's stream - deep red, large bold white letters, a blinking LIVE - and opens it on
YouTube in a new tab, up to 30 November 2026, 7:30 PM IST, while the Console's switch home.live shows it. The broadcasts stand in
a group of their own on the page of the videos of the Gallery, the newest first.

    python -m pytest tests/test_live_1130.py -q
"""
import json
import re
from datetime import datetime
from html import unescape

from conftest import ROOT, make_app
from test_quiz_band_1125 import _contrast
from test_reserve_1111 import LANGS

NEW = "5_KRQWoIvJk"
URL = f"https://www.youtube.com/watch?v={NEW}"
TITLE = "Kashi Tamil Sangamam 5.0 · Cultural performances at Namo Ghat, Varanasi · Day 3"
LIVE = ["6gWKsog1Puc", "FmrJ5GgwBqk", "8VKt79gapO8", "PSjZiFuDVWA", "U4qK1DZUrkc", "v5o_t9kTIwI", "zF3YFfKoHLA", "Nu9mvc_LoLc", "TiuVSj2rE1o", "e6gw24PUoBU", "xW5MQFW7GVQ", "j9-nTkg7PGQ", NEW, "GigwEukhUVs", "0jtJlP6POBk", "AiCjCUD29Ng"]      # the fourth day (1.2.255), the third, the second, the first, the inauguration
VIDEOS = json.loads((ROOT / "data" / "videos.json").read_text(encoding="utf-8"))
NEWS = json.loads((ROOT / "data" / "news.json").read_text(encoding="utf-8"))
PLAYS = r'data-yt="([A-Za-z0-9_-]{11})"'


def _at(monkeypatch, moment):
    """The clock of the public pages at that moment (IST)."""
    from kts import public
    when = datetime.fromisoformat(moment + "+05:30")
    monkeypatch.setattr(public, "now_ist", lambda: when)


def _band(page):
    """The band with its inner block (two blocks, one in the other), or None."""
    if '<div class="live-band"' not in page:
        return None
    start = page.index('<div class="live-band"')
    end = page.index("</div>", page.index("</div>", start) + 6) + 6
    return page[start:end]


# The band of the stream of the third day, up to 30 November 2026, 7:30 PM, and the switch of the Console (1.2.246): since 1.2.257
# the band is that of the fifth day, tests/test_live_1202.py.


def test_the_live_broadcasts_stand_together_in_the_gallery():
    from PIL import Image
    from kts.gallery import VIDEO_CHANNELS
    assert [c["key"] for c in VIDEO_CHANNELS] == ["live", "moe", "cict", "kts", "ddtamil"]      # DD Tamil News since 1.2.254, the Kashi Tamil Sangamam channel since 1.2.255
    assert VIDEO_CHANNELS[0] == {"key": "live", "name": "Live broadcasts · Ministry of Education, Government of India",
                                 "account": "Eduminofindia", "url": "https://www.youtube.com/@Eduminofindia/streams"}
    live = [v for v in VIDEOS if v["channel"] == "live"]
    assert [v["id"] for v in live] == LIVE and VIDEOS[:16] == live and len(VIDEOS) == 57      # the fifth day since 1.2.257; 27 since 1.2.259
    # the third day from 3:45 PM (no length while it is on), the second from 3:36 PM, the first from 4:56 PM, the inauguration from 12:30 PM
    assert [(v["date"], v["time"], v["seconds"]) for v in live] == [("2026-12-12", "15:09", 3196), ("2026-12-11", "15:26", 10245), ("2026-12-10", "15:16", 10005), ("2026-12-09", "15:23", 9492), ("2026-12-08", "15:24", 8400), ("2026-12-07", "15:12", 9444), ("2026-12-06", "15:05", 10720), ("2026-12-05", "14:57", 10665), ("2026-12-04", "15:08", 7490), ("2026-12-03", "15:34", 9105), ("2026-12-02", "15:29", 9450), ("2026-12-01", "15:31", 9760), ("2026-11-30", "15:45", 4985), ("2026-11-29", "15:36", 8847),      # the third day is over: 1:23:05 (1.2.253)
                                                                    ("2026-11-28", "16:56", 5105), ("2026-11-28", "12:30", 6188)]
    assert [v["title"] for v in live] == ["Valedictory Function of Kashi Tamil Sangamam 5.0 | Live from Namo Ghat, Varanasi", "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 14", "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 13", "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 12", "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 11", "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 10", "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 9", "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 8", "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 7", "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 6", "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 5",
                                          "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 4",
                                          "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 3",
                                          "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 2",
                                          "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 1",
                                          "LIVE: Inauguration of Kashi Tamil Sangamam 5.0"]
    # every broadcast in the group, nothing else in it
    assert not any(v["title"].startswith("LIVE") for v in VIDEOS if v["channel"] != "live")
    assert all(v["seconds"] > 0 for v in VIDEOS if v["id"] not in (NEW, "xW5MQFW7GVQ"))
    # the cover of the new one, kept on the portal as the others
    data = (ROOT / "static" / "img" / "videos" / f"{NEW}.webp").read_bytes()
    assert data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) < 60_000 and b"EXIF" not in data and b"XMP " not in data
    with Image.open(ROOT / "static" / "img" / "videos" / f"{NEW}.webp") as im:
        assert im.size == (480, 270)
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/gallery/videos?lang=en").get_data(as_text=True)
    main = page[page.index("<main"):page.index("</main>")]
    assert main.index('id="videos-live"') < main.index('id="videos-moe"') < main.index('id="videos-cict"')
    start = main.index('<section class="sh-chan" id="videos-live"')        # where the link of the home page lands
    group = main[start:main.index("</section>", start)]
    assert ('<h3 id="videos-live-h" style="margin:0 0 10px"><span lang="en" dir="ltr">Live broadcasts · Ministry of Education, Government of '
            'India</span>') in group
    assert 'href="https://www.youtube.com/@Eduminofindia/streams"' in group and "<bdi>16 videos</bdi>" in group
    assert re.findall(PLAYS, group) == LIVE
    cards = group.split('<div class="gv-card vd-card">')[1:]
    # (since 1.2.263 the broadcasts of the ninth, eighth and seventh day first)
    assert len(cards) == 16 and "Varanasi l Day 9" in cards[6] and "2:58:40" in cards[6] and "Varanasi l Day 7" in cards[8]
    cards = cards[9:]      # (and four newer since 1.2.275)
    # (since 1.2.260 the broadcast of the sixth day first, 2:31:45)
    assert "Varanasi l Day 6" in cards[0] and '<span class="gv-len" dir="ltr">2:31:45</span>' in cards[0]
    cards = cards[1:]
    assert len(cards) == 6 and "Varanasi l Day 5" in cards[0] and '<span class="gv-len" dir="ltr">2:37:30</span>' in cards[0]      # (the fifth day since 1.2.257, over since 1.2.259)
    cards = cards[1:]
    assert "Varanasi l Day 4" in cards[0] and '<span class="gv-len" dir="ltr">2:42:40</span>' in cards[0]
    cards = cards[1:]      # (the broadcast of the fourth day stands before it since 1.2.255)
    # the broadcast that is still on: its cover, its title, its day, no length; those that are over with their lengths
    assert f'<img src="/static/img/videos/{NEW}.webp" alt="" width="480" height="270" loading="lazy">' in cards[0]
    assert "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 3" in unescape(cards[0]) and "<bdi>30 Nov 2026</bdi>" in cards[0]
    assert '<span class="gv-len" dir="ltr">1:23:05</span>' in cards[0] and cards[0].count(f'href="{URL}"') == 2          # the cover and "Watch on YouTube"
    assert [re.search(r'<span class="gv-len" dir="ltr">([^<]+)</span>', c).group(1) for c in cards[1:]] == ["2:27:27", "1:25:05", "1:43:08"]
    # the Ministry's other videos follow in their own group, and CICT's
    start = main.index('<section class="sh-chan" id="videos-moe"')
    moe = main[start:main.index("</section>", start)]
    assert re.findall(PLAYS, moe) == ["oRB3ICr5Lqk", "H3G5wtp8WKk", "G605BUZRtUk", "zNsx9Zf-MnA", "If0A5jaWFX4", "ASJUTtCPJOM", "FEZvrEEosEc", "wUcojpF_Io0"] and "<bdi>8 videos</bdi>" in moe      # (1.2.259)
    assert re.findall(PLAYS, main) == [v["id"] for v in VIDEOS]
    # nothing of YouTube loads with the page: a cover pressed plays its video in the page
    assert "<iframe" not in page and "ytimg" not in page and "youtube.com/embed" not in page
    # the newest of the three on the page of all the albums
    front = client.get("/gallery?lang=en").get_data(as_text=True)
    start = front.index('<section class="gv-block sh-block vd-strip"')
    strip = front[start:front.index("</section>", start)]
    # (since 1.2.254 the report of DD Tamil News of 1 December is the newest: the broadcast of the third day is the second)
    # (since 1.2.255 the three are of 1 December: the report, a video of the Kashi Tamil Sangamam channel, the broadcast of the fourth day)
    # (since 1.2.257 the broadcast of the fifth day the newest)
    # (since 1.2.259 CICT's two clips of 3 December and a video of 2 December)
    assert re.findall(PLAYS, strip) == ["_UIDK6dOH24", "oRB3ICr5Lqk", "RF2dJpjVI9U"]
    assert '<a href="/gallery/videos">All 57 videos →</a>' in strip


def test_the_card_of_the_stream_in_the_news():
    title = "The Ministry of Education live: the cultural performances of the third day at Namo Ghat, Varanasi"
    card = next(x for x in NEWS if x["key"] == "social-2026-11-30-142")
    assert card == {"key": "social-2026-11-30-142", "date": "2026-11-30", "kind": "social", "source": "Ministry of Education", "gov": True,
                    "title": title, "links": [{"site": "YouTube", "account": "Eduminofindia", "date": "2026-11-30", "kind": "video", "url": URL}],
                    "versions": [{"lang": "en", "title": title, "url": URL, "time": "3:45 PM"}]}
    assert len(NEWS) == len({x["key"] for x in NEWS}) == 1198 and sum(1 for x in NEWS if NEW in json.dumps(x)) == 1
    # each broadcast on one card of the news
    for vid in LIVE:
        assert sum(1 for x in NEWS if vid in json.dumps(x)) == 1, vid
    # the file as the releases before left it: CRLF, two spaces
    raw = (ROOT / "data" / "news.json").read_bytes()
    assert raw.count(b"\n") == raw.count(b"\r\n") and raw.decode("utf-8") == json.dumps(NEWS, ensure_ascii=False, indent=2).replace("\n", "\r\n") + "\r\n"
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/in-the-news?lang=en").get_data(as_text=True)
    assert title in unescape(page) and f'href="{URL}"' in page and "3:45 PM" in page
    # with the cards of 30 November
    day = [x for x in NEWS if x["date"] == "2026-11-30"]
    assert len(day) == 66 and card in day      # 23 since 1.2.253; 65 since 1.2.259
