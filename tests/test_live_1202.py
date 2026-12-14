"""
LIVE: the stream of the fifth day (1.2.257). CICT, 2 December 2026: "https://www.youtube.com/watch?v=xW5MQFW7GVQ add this at a suitable
place". The stream of the Ministry of Education, "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 5", on air from
2 December 2026, 3:29 PM IST; its cover: "LIVE 2nd December Cultural Performance".

The band at the very top of the home page (1.2.233, 1.2.246) is that of this stream - deep red, large bold white letters, a blinking
LIVE - and opens it on YouTube in a new tab, up to 2 December 2026, 7:30 PM IST, while the Console's switch home.live shows it. The
broadcast stands first among the live broadcasts of the Gallery, and has its card in the news.

    python -m pytest tests/test_live_1202.py -q
"""
import json
import re
from datetime import datetime
from html import unescape

from conftest import ROOT, make_app
from test_quiz_band_1125 import _contrast
from test_reserve_1111 import LANGS

VID = "xW5MQFW7GVQ"
URL = f"https://www.youtube.com/watch?v={VID}"
TITLE = "Kashi Tamil Sangamam 5.0 · Cultural performances at Namo Ghat, Varanasi · Day 5"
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


def test_the_band_of_the_stream_of_the_fifth_day(monkeypatch):
    from kts.public import LIVE_STREAMS, LIVE_TITLE, LIVE_UNTIL, LIVE_URL
    assert (LIVE_URL, LIVE_TITLE, LIVE_UNTIL) == (URL, TITLE, "2026-12-02T19:30") and LIVE_STREAMS == (("Ministry of Education", URL),)
    _at(monkeypatch, "2026-12-02T16:30:00")
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/?lang=en").get_data(as_text=True)
    band = _band(page)
    assert band is not None and band.count("<div") == 2
    # "LIVE: ..." in the words of the stream, large and bold, opening the stream on YouTube in a new tab
    link = re.search(r'<a class="live-link" href="([^"]+)" target="_blank" rel="noopener" style="([^"]+)">(.*?)</a>', band, flags=re.S)
    assert link and link.group(1) == URL and "color:#fff;font-weight:800;font-size:1.4rem" in link.group(2)
    assert re.sub(r"<[^>]+>", "", link.group(3)) == f"LIVE: {TITLE} ↗"
    # beside it the link to the stream of the Ministry's channel, and to the broadcasts kept in the Gallery
    streams = re.findall(r'<a class="live-on" href="([^"]+)" target="_blank" rel="noopener" lang="en" dir="ltr" style="[^"]+">'
                         r'<span aria-hidden="true">▶ </span>YouTube · ([^<]+) <span aria-hidden="true">↗</span></a>', band)
    assert streams == [(URL, "Ministry of Education")]
    kept = re.search(r'<a class="live-on live-kept" href="([^"]+)" style="[^"]+"><span aria-hidden="true">▶ </span>([^<]+)</a>', band)
    assert kept and kept.group(1) == "/gallery/videos#videos-live" and kept.group(2) == "KTS 5.0 videos on YouTube" and band.count("<a ") == 3
    # nothing of YouTube on the home page; the stream of the third day no more
    assert "<iframe" not in page and "youtube-nocookie" not in page and page.count(f'href="{URL}"') == 2 and "5_KRQWoIvJk" not in page
    assert "background:linear-gradient(90deg,#7a0000,#a30000)" in band and _contrast("#ffffff", "#a30000") > 7
    # the very first of the page, above the hero and the other bands
    assert page.index("<main") < page.index('class="live-band"') < page.index('class="quiz-band"') < page.index('class="hero"')
    # in the other languages the words of the stream as they are (English), the link to the Gallery in the language of the page
    from kts.i18n import CATALOG
    for code in LANGS:
        other = _band(client.get(f"/?lang={code}").get_data(as_text=True))
        assert other is not None and f'href="{URL}"' in other and f'<bdi lang="en">{TITLE}</bdi>' in other, code
        assert unescape(str(CATALOG[code]["vd.title"])) in unescape(other), code
    # on the home page only
    assert _band(client.get("/programme?lang=en").get_data(as_text=True)) is None


def test_up_to_half_past_seven_on_2_december(monkeypatch):
    client = make_app(ADMIN_PASSWORD=None).test_client()
    for moment, shown in (("2026-12-02T15:30:00", True), ("2026-12-02T18:00:00", True), ("2026-12-02T19:30:00", True),
                          ("2026-12-02T19:31:00", False), ("2026-12-03T10:00:00", False)):
        _at(monkeypatch, moment)
        assert (_band(client.get("/?lang=en").get_data(as_text=True)) is not None) is shown, moment


def test_the_console_takes_it_off(monkeypatch):
    from kts.admin import SETTING_GROUPS
    from kts.db import DEFAULT_SETTINGS, set_setting
    assert DEFAULT_SETTINGS["home.live"] == "1"
    site = {k: (label, kind) for k, label, kind in dict(SETTING_GROUPS)["Site"]}
    assert site["home.live"][1] == "bool" and "day's live stream of KTS 5.0 on YouTube" in site["home.live"][0]
    _at(monkeypatch, "2026-12-02T16:30:00")
    app = make_app(ADMIN_PASSWORD=None)
    client = app.test_client()
    with app.app_context():
        set_setting("home.live", "0")
    page = client.get("/?lang=en").get_data(as_text=True)
    assert _band(page) is None and URL not in page
    with app.app_context():
        set_setting("home.live", "1")
    assert _band(client.get("/?lang=en").get_data(as_text=True)) is not None


def test_first_among_the_live_broadcasts_of_the_gallery():
    from PIL import Image
    assert VIDEOS[10] == {"id": VID, "channel": "live", "date": "2026-12-02", "time": "15:29", "seconds": 9450,      # over: 2:37:30 (1.2.259)
                         "title": "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 5", "lang": "en"}
    assert len(VIDEOS) == len({v["id"] for v in VIDEOS}) == 57 and [v["channel"] for v in VIDEOS][:17] == ["live"] * 16 + ["moe"]
    raw = (ROOT / "data" / "videos.json").read_bytes().decode("utf-8")
    assert raw == json.dumps(VIDEOS, ensure_ascii=False, indent=1) + "\n" and "\r" not in raw
    # its cover, kept on the portal as the others
    data = (ROOT / "static" / "img" / "videos" / f"{VID}.webp").read_bytes()
    assert data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) < 60_000 and b"EXIF" not in data and b"XMP " not in data
    with Image.open(ROOT / "static" / "img" / "videos" / f"{VID}.webp") as im:
        assert im.size == (480, 270)
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/gallery/videos?lang=en").get_data(as_text=True)
    main = page[page.index("<main"):page.index("</main>")]
    start = main.index('<section class="sh-chan" id="videos-live"')
    group = main[start:main.index("</section>", start)]
    cards = group.split('<div class="gv-card vd-card">')[1:]
    assert len(cards) == 16 and "<bdi>16 videos</bdi>" in group      # three broadcasts more (1.2.263)
    cards = cards[9:]      # (and four newer since 1.2.275)
    assert re.findall(PLAYS, cards[0]) == ["e6gw24PUoBU"]      # the sixth day first (1.2.260)
    cards = cards[1:]
    assert re.findall(PLAYS, cards[0]) == [VID]
    # its cover, its title, its day, no length while it is on; the cover and "Watch on YouTube" open it
    assert f'<img src="/static/img/videos/{VID}.webp" alt="" width="480" height="270" loading="lazy">' in cards[0]
    assert "LIVE: #KashiTamilSangamam5 | | Namo Ghat, Varanasi l Day 5" in unescape(cards[0]) and "<bdi>02 Dec 2026</bdi>" in cards[0]
    assert '<span class="gv-len" dir="ltr">2:37:30</span>' in cards[0] and cards[0].count(f'href="{URL}"') == 2      # over (1.2.259)
    assert 'KTS 5.0 videos on YouTube <span class="muted">57</span>' in main and re.findall(PLAYS, main) == [v["id"] for v in VIDEOS]
    assert "<iframe" not in page and "ytimg" not in page and "youtube.com/embed" not in page
    # the newest of the three on the page of all the albums
    front = client.get("/gallery?lang=en").get_data(as_text=True)
    start = front.index('<section class="gv-block sh-block vd-strip"')
    strip = front[start:front.index("</section>", start)]
    # (three newer since 1.2.259)
    assert re.findall(PLAYS, strip) == ["_UIDK6dOH24", "oRB3ICr5Lqk", "RF2dJpjVI9U"] and '<a href="/gallery/videos">All 57 videos →</a>' in strip


def test_its_card_in_the_news():
    title = "The Ministry of Education live: the cultural performances of the fifth day at Namo Ghat, Varanasi"
    card = next(x for x in NEWS if VID in json.dumps(x))
    assert card == {"key": "social-2026-12-02-173", "date": "2026-12-02", "kind": "social", "source": "Ministry of Education", "gov": True,
                    "title": title, "links": [{"site": "YouTube", "account": "Eduminofindia", "date": "2026-12-02", "kind": "video", "url": URL}],
                    "versions": [{"lang": "en", "title": title, "url": URL, "time": "3:29 PM"}]}
    assert len(NEWS) == len({x["key"] for x in NEWS}) == 1198 and sum(1 for x in NEWS if VID in json.dumps(x)) == 1      # 832 since 1.2.259
    assert max(int(x["key"].rsplit("-", 1)[1]) for x in NEWS if x["key"].startswith("social-")) == 343
    day = [x for x in NEWS if x["date"] == "2026-12-02"]
    # (since 1.2.259 more cards of 2 December, before and after it, each at the place of its hour)
    assert [x["versions"][0]["time"] for x in day if x["key"] in ("social-2026-12-02-171", "social-2026-12-02-172", card["key"])] == ["9:44 AM", "10:22 AM", "3:29 PM"]
    times = [datetime.strptime(x["versions"][0]["time"], "%I:%M %p") for x in day if x["versions"][0].get("time")]
    assert card in day and times == sorted(times)
    raw = (ROOT / "data" / "news.json").read_bytes()
    assert raw.count(b"\n") == raw.count(b"\r\n") and raw.decode("utf-8") == json.dumps(NEWS, ensure_ascii=False, indent=2).replace("\n", "\r\n") + "\r\n"
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/in-the-news?lang=en").get_data(as_text=True)
    shown = unescape(page[page.index(">02 Dec 2026</h2>"):page.index(">01 Dec 2026</h2>")])
    # the newest day first, the day in the order of its hours: the broadcast is the last card of 2 December
    assert title in shown and shown.index("3:29 PM") > shown.index("10:22 AM") and f'href="{URL}"' in shown
    assert '<span class="pill saffron">Ministry of Education</span>' in shown
