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
LIVE = ["j9-nTkg7PGQ", NEW, "GigwEukhUVs", "0jtJlP6POBk", "AiCjCUD29Ng"]      # the fourth day (1.2.255), the third, the second, the first, the inauguration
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


def test_the_band_of_the_stream_of_the_day(monkeypatch):
    from kts.public import LIVE_STREAMS, LIVE_TITLE, LIVE_UNTIL, LIVE_URL
    assert LIVE_URL == URL and LIVE_TITLE == TITLE and LIVE_UNTIL == "2026-11-30T19:30"
    assert LIVE_STREAMS == (("Ministry of Education", URL),)
    _at(monkeypatch, "2026-11-30T17:00:00")
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/?lang=en").get_data(as_text=True)
    band = _band(page)
    assert band is not None and band.count("<div") == 2
    # "LIVE: ..." in the words of the stream, large and bold, opening the stream on YouTube in a new tab
    link = re.search(r'<a class="live-link" href="([^"]+)" target="_blank" rel="noopener" style="([^"]+)">(.*?)</a>', band, flags=re.S)
    assert link and link.group(1) == URL and "color:#fff;font-weight:800;font-size:1.4rem" in link.group(2)
    assert link.group(3) == ('<span class="new-badge" lang="en">LIVE</span><span class="visually-hidden" lang="en">:</span> '
                             f'<bdi lang="en">{TITLE}</bdi> <span aria-hidden="true">↗</span>')
    assert re.sub(r"<[^>]+>", "", link.group(3)) == f"LIVE: {TITLE} ↗"
    # beside it the link to the stream of the Ministry's channel
    streams = re.findall(r'<a class="live-on" href="([^"]+)" target="_blank" rel="noopener" lang="en" dir="ltr" style="[^"]+">'
                         r'<span aria-hidden="true">▶ </span>YouTube · ([^<]+) <span aria-hidden="true">↗</span></a>', band)
    assert streams == [(URL, "Ministry of Education")]
    # ... and to the broadcasts kept in the Gallery, on the portal itself (no new tab)
    kept = re.search(r'<a class="live-on live-kept" href="([^"]+)" style="([^"]+)"><span aria-hidden="true">▶ </span>([^<]+)</a>', band)
    assert kept and kept.group(1) == "/gallery/videos#videos-live" and kept.group(3) == "KTS 5.0 videos on YouTube"
    assert "color:#ffd166;font-weight:700" in kept.group(2) and band.count("<a ") == 3
    # nothing of YouTube on the home page: links, no frame; the band of the inauguration with its two streams is no more
    assert "<iframe" not in page and "youtube-nocookie" not in page and page.count(f'href="{URL}"') == 2
    assert "AiCjCUD29Ng" not in page and "0bV8uPVhtbg" not in page
    # deep red, on which the white of the link and the gold of "YouTube" are read with ease
    assert "background:linear-gradient(90deg,#7a0000,#a30000)" in band
    assert _contrast("#ffffff", "#a30000") > 7 and _contrast("#ffd166", "#a30000") > 4.5
    css = (ROOT / "static" / "css" / "portal.css").read_text(encoding="utf-8")
    assert ".live-band a:focus-visible { outline: 3px solid #fff; outline-offset: 3px; border-radius: 2px; }" in css
    assert "<style" not in page
    # the very first of the page, above the hero
    assert page.index("<main") < page.index('class="live-band"') < page.index('class="hero"')
    assert all(page.index('class="live-band"') < page.index(mark) for mark in ('class="pib-band"', 'class="quick-links"') if mark in page)
    # in the other languages the words of the stream as they are (English), the link to the Gallery in the language of the page
    from kts.i18n import CATALOG
    for code in LANGS:
        other = _band(client.get(f"/?lang={code}").get_data(as_text=True))
        assert other is not None and f'href="{URL}"' in other and f'<bdi lang="en">{TITLE}</bdi>' in other, code
        assert unescape(str(CATALOG[code]["vd.title"])) in unescape(other), code
    # on the home page only
    assert _band(client.get("/programme?lang=en").get_data(as_text=True)) is None


def test_up_to_half_past_seven_on_30_november(monkeypatch):
    client = make_app(ADMIN_PASSWORD=None).test_client()
    for moment, shown in (("2026-11-30T15:45:00", True), ("2026-11-30T17:00:00", True), ("2026-11-30T19:30:00", True),
                          ("2026-11-30T19:31:00", False), ("2026-12-01T10:00:00", False)):
        _at(monkeypatch, moment)
        assert (_band(client.get("/?lang=en").get_data(as_text=True)) is not None) is shown, moment


def test_the_console_takes_it_off(monkeypatch):
    from kts.admin import SETTING_GROUPS
    from kts.db import DEFAULT_SETTINGS, set_setting
    assert DEFAULT_SETTINGS["home.live"] == "1"
    site = {k: (label, kind) for k, label, kind in dict(SETTING_GROUPS)["Site"]}
    assert site["home.live"][1] == "bool"
    # the switch says what it shows now: the day's stream, not the inauguration
    assert "day's live stream of KTS 5.0 on YouTube" in site["home.live"][0] and "nauguration" not in site["home.live"][0]
    _at(monkeypatch, "2026-11-30T17:00:00")
    app = make_app(ADMIN_PASSWORD=None)
    client = app.test_client()
    with app.app_context():
        set_setting("home.live", "0")
    page = client.get("/?lang=en").get_data(as_text=True)
    assert _band(page) is None and URL not in page
    with app.app_context():
        set_setting("home.live", "1")
    assert _band(client.get("/?lang=en").get_data(as_text=True)) is not None


def test_the_live_broadcasts_stand_together_in_the_gallery():
    from PIL import Image
    from kts.gallery import VIDEO_CHANNELS
    assert [c["key"] for c in VIDEO_CHANNELS] == ["live", "moe", "cict", "kts", "ddtamil"]      # DD Tamil News since 1.2.254, the Kashi Tamil Sangamam channel since 1.2.255
    assert VIDEO_CHANNELS[0] == {"key": "live", "name": "Live broadcasts · Ministry of Education, Government of India",
                                 "account": "Eduminofindia", "url": "https://www.youtube.com/@Eduminofindia/streams"}
    live = [v for v in VIDEOS if v["channel"] == "live"]
    assert [v["id"] for v in live] == LIVE and VIDEOS[:5] == live and len(VIDEOS) == 20
    # the third day from 3:45 PM (no length while it is on), the second from 3:36 PM, the first from 4:56 PM, the inauguration from 12:30 PM
    assert [(v["date"], v["time"], v["seconds"]) for v in live] == [("2026-12-01", "15:31", 9760), ("2026-11-30", "15:45", 4985), ("2026-11-29", "15:36", 8847),      # the third day is over: 1:23:05 (1.2.253)
                                                                    ("2026-11-28", "16:56", 5105), ("2026-11-28", "12:30", 6188)]
    assert [v["title"] for v in live] == ["LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 4",
                                          "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 3",
                                          "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 2",
                                          "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 1",
                                          "LIVE: Inauguration of Kashi Tamil Sangamam 5.0"]
    # every broadcast in the group, nothing else in it
    assert not any(v["title"].startswith("LIVE") for v in VIDEOS if v["channel"] != "live")
    assert all(v["seconds"] > 0 for v in VIDEOS if v["id"] != NEW)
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
    assert 'href="https://www.youtube.com/@Eduminofindia/streams"' in group and "<bdi>5 videos</bdi>" in group
    assert re.findall(PLAYS, group) == LIVE
    cards = group.split('<div class="gv-card vd-card">')[1:]
    assert len(cards) == 5 and "Varanasi l Day 4" in cards[0] and '<span class="gv-len" dir="ltr">2:42:40</span>' in cards[0]
    cards = cards[1:]      # (the broadcast of the fourth day stands before it since 1.2.255)
    # the broadcast that is still on: its cover, its title, its day, no length; those that are over with their lengths
    assert f'<img src="/static/img/videos/{NEW}.webp" alt="" width="480" height="270" loading="lazy">' in cards[0]
    assert "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 3" in unescape(cards[0]) and "<bdi>30 Nov 2026</bdi>" in cards[0]
    assert '<span class="gv-len" dir="ltr">1:23:05</span>' in cards[0] and cards[0].count(f'href="{URL}"') == 2          # the cover and "Watch on YouTube"
    assert [re.search(r'<span class="gv-len" dir="ltr">([^<]+)</span>', c).group(1) for c in cards[1:]] == ["2:27:27", "1:25:05", "1:43:08"]
    # the Ministry's other videos follow in their own group, and CICT's
    start = main.index('<section class="sh-chan" id="videos-moe"')
    moe = main[start:main.index("</section>", start)]
    assert re.findall(PLAYS, moe) == ["ASJUTtCPJOM", "FEZvrEEosEc", "wUcojpF_Io0"] and "<bdi>3 videos</bdi>" in moe
    assert re.findall(PLAYS, main) == [v["id"] for v in VIDEOS]
    # nothing of YouTube loads with the page: a cover pressed plays its video in the page
    assert "<iframe" not in page and "ytimg" not in page and "youtube.com/embed" not in page
    # the newest of the three on the page of all the albums
    front = client.get("/gallery?lang=en").get_data(as_text=True)
    start = front.index('<section class="gv-block sh-block vd-strip"')
    strip = front[start:front.index("</section>", start)]
    # (since 1.2.254 the report of DD Tamil News of 1 December is the newest: the broadcast of the third day is the second)
    # (since 1.2.255 the three are of 1 December: the report, a video of the Kashi Tamil Sangamam channel, the broadcast of the fourth day)
    assert re.findall(PLAYS, strip) == ["IDaGx4Tt-7E", "QGOqI8RE5a4", "j9-nTkg7PGQ"] and "2:42:40" in strip.split('<div class="gv-card vd-card">')[3]
    assert '<a href="/gallery/videos">All 20 videos →</a>' in strip


def test_the_card_of_the_stream_in_the_news():
    title = "The Ministry of Education live: the cultural performances of the third day at Namo Ghat, Varanasi"
    card = next(x for x in NEWS if x["key"] == "social-2026-11-30-142")
    assert card == {"key": "social-2026-11-30-142", "date": "2026-11-30", "kind": "social", "source": "Ministry of Education", "gov": True,
                    "title": title, "links": [{"site": "YouTube", "account": "Eduminofindia", "date": "2026-11-30", "kind": "video", "url": URL}],
                    "versions": [{"lang": "en", "title": title, "url": URL, "time": "3:45 PM"}]}
    assert len(NEWS) == len({x["key"] for x in NEWS}) == 409 and sum(1 for x in NEWS if NEW in json.dumps(x)) == 1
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
    assert len(day) == 23 and card in day      # 23 since 1.2.253
