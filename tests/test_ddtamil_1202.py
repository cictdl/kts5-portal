"""
A report of DD Tamil News in the Gallery and in the news (1.2.254). CICT, 2 December 2026:
"https://www.youtube.com/watch?v=IDaGx4Tt-7E add this on the gallery and news". The video (DD Tamil News, 1 December 2026, 9:00 PM,
43 seconds: an agreement with the Central Institute of Classical Tamil to teach Tamil through Hindi in Varanasi) stands in a group
of its own among the "KTS 5.0 videos on YouTube", with its cover kept on the portal, and has its card in "KTS 5.0 in the news"; the
line under the title of the page names the third channel in the 23 languages.

    python -m pytest tests/test_ddtamil_1202.py -q
"""
import datetime as dt
import json
import re
from html import unescape

from conftest import ROOT, make_app

VIDEOS = json.loads((ROOT / "data" / "videos.json").read_text(encoding="utf-8"))
SHORTS = json.loads((ROOT / "data" / "shorts.json").read_text(encoding="utf-8"))
NEWS = json.loads((ROOT / "data" / "news.json").read_text(encoding="utf-8"))
VID = "IDaGx4Tt-7E"
URL = f"https://www.youtube.com/watch?v={VID}"
TITLE = "வாரணாசியில் இந்தி வழியாகத் தமிழ் கற்பிக்க செம்மொழி நிறுவனத்துடன் ஒப்பந்தம்.."
HEAD = "DD Tamil News: an agreement with the Central Institute of Classical Tamil to teach Tamil through Hindi in Varanasi"
QUOTE = "காசி - தமிழ்நாடு கலாச்சாரப் பிணைப்பு - வாரணாசியில் இந்தி வழியாகத் தமிழ் கற்பிக்க செம்மொழி நிறுவனத்துடன் ஒப்பந்தம்"
PLAYS = r'data-yt="([A-Za-z0-9_-]{11})"'
LANGS = sorted(p.stem for p in (ROOT / "data" / "i18n").glob("*.json"))


def test_the_video_and_its_cover():
    from PIL import Image
    from kts.gallery import VIDEO_CHANNELS
    assert [c["key"] for c in VIDEO_CHANNELS] == ["live", "moe", "cict", "kts", "ddtamil"]      # (the Kashi Tamil Sangamam channel before it, 1.2.255)
    assert VIDEO_CHANNELS[4] == {"key": "ddtamil", "name": "DD Tamil News", "account": "DDTamilNews",
                                 "url": "https://www.youtube.com/@DDTamilNews/videos"}
    assert len(VIDEOS) == len({v["id"] for v in VIDEOS}) == 39      # 39 since 1.2.263; 32 since 1.2.260; 27 since 1.2.259; 21 since 1.2.257; 20 since 1.2.255
    assert [v["channel"] for v in VIDEOS] == ["live"] * 10 + ["moe"] * 6 + ["cict"] * 3 + ["kts"] * 19 + ["ddtamil"]      # since 1.2.259
    assert VIDEOS[38] == {"id": VID, "channel": "ddtamil", "date": "2026-12-01", "time": "21:00", "seconds": 43, "title": TITLE, "lang": "ta"}
    assert VID not in {s["id"] for s in SHORTS}                                  # a video, not a short
    path = ROOT / "static" / "img" / "videos" / f"{VID}.webp"
    data = path.read_bytes()
    assert data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) < 60_000 and b"EXIF" not in data and b"XMP " not in data
    with Image.open(path) as im:
        assert im.size == (480, 270)
    # the file as the releases before left it: one space, the letters as they are, a line feed at the end
    raw = (ROOT / "data" / "videos.json").read_bytes().decode("utf-8")
    assert raw == json.dumps(VIDEOS, ensure_ascii=False, indent=1) + "\n" and "\r" not in raw


def test_its_group_on_the_page_of_the_videos():
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/gallery/videos?lang=en").get_data(as_text=True)
    main = page[page.index("<main"):page.index("</main>")]
    assert main.index('id="videos-live"') < main.index('id="videos-moe"') < main.index('id="videos-cict"') < main.index('id="videos-ddtamil"')
    start = main.index('<section class="sh-chan" id="videos-ddtamil"')
    group = main[start:main.index("</section>", start)]
    # the name of the channel and its address; one video: no number ("1 videos")
    assert ('<h3 id="videos-ddtamil-h" style="margin:0 0 10px"><span lang="en" dir="ltr">DD Tamil News</span> <span class="small muted">'
            '<span lang="en" dir="ltr">· <a href="https://www.youtube.com/@DDTamilNews/videos" target="_blank" rel="noopener">@DDTamilNews</a>'
            '</span></span></h3>') in group
    assert re.findall(PLAYS, group) == [VID] and group.count('<div class="gv-card vd-card">') == 1 and "videos</bdi>" not in group
    assert f'<img src="/static/img/videos/{VID}.webp" alt="" width="480" height="270" loading="lazy">' in group
    assert f'<span class="gv-name" lang="ta" dir="auto">{TITLE}</span>' in unescape(group)          # its title is Tamil
    assert '<span class="gv-len" dir="ltr">0:43</span>' in group and "<bdi>01 Dec 2026</bdi>" in group
    assert group.count(f'href="{URL}"') == 2                                                         # the cover and "Watch on YouTube"
    assert re.findall(PLAYS, main) == [v["id"] for v in VIDEOS] and main.count('<div class="gv-card vd-card">') == 39
    assert ('<a href="/gallery/videos" class="on"><span aria-hidden="true">▶ </span>KTS 5.0 videos on YouTube <span class="muted">39</span></a>'
            in main)
    assert "of the Ministry of Education, of CICT, of Kashi Tamil Sangamam and of DD Tamil News. Press ▶ to play one here; nothing of YouTube loads before that." in main
    # nothing of YouTube loads with the page: a cover pressed plays its video in the page
    assert "<iframe" not in page and "ytimg" not in page and "youtube.com/embed" not in page and "youtube-nocookie" not in page
    # the page of the shorts counts the videos on its tab, and its own line is as it was
    shorts = client.get("/gallery/shorts?lang=en").get_data(as_text=True)
    assert 'KTS 5.0 videos on YouTube <span class="muted">39</span></a>' in shorts and "DD Tamil News" not in shorts


def test_the_first_of_the_three_on_the_page_of_all_the_albums():
    latest = sorted(VIDEOS, key=lambda v: (v["date"], v["time"]), reverse=True)[:3]
    assert [v["id"] for v in latest] == ["zF3YFfKoHLA", "UtRsDOsa6oY", "RpVrcwxAXtg"]      # (three newer since 1.2.259)      # (the two others of 1 December since 1.2.255; the broadcast of the fifth day first since 1.2.257)
    client = make_app(ADMIN_PASSWORD=None).test_client()
    front = client.get("/gallery?lang=en").get_data(as_text=True)
    start = front.index('<section class="gv-block sh-block vd-strip"')
    strip = front[start:front.index("</section>", start)]
    assert re.findall(PLAYS, strip) == ["zF3YFfKoHLA", "UtRsDOsa6oY", "RpVrcwxAXtg"] and VID not in strip      # (since 1.2.259 the report is no longer among the three)
    cards = strip.split('<div class="gv-card vd-card">')[1:]
    assert len(cards) == 3 and "2:58:40" in cards[0] and "0:57" in cards[1] and "0:22" in cards[2]
    assert '<a href="/gallery/videos">All 39 videos →</a>' in strip


def test_the_card_of_the_news():
    (card,) = [x for x in NEWS if VID in json.dumps(x)]
    assert card == {"key": "social-2026-12-01-154", "date": "2026-12-01", "kind": "social", "source": "DD Tamil News", "gov": True,
                    "title": HEAD, "quote": QUOTE, "quote_lang": "ta",
                    "links": [{"site": "YouTube", "account": "DDTamilNews", "date": "2026-12-01", "kind": "video", "url": URL}],
                    "versions": [{"lang": "en", "title": HEAD, "url": URL, "time": "9:00 PM"}]}
    assert len(HEAD) <= 120 and HEAD[-1] not in ".!" and "#" not in HEAD + QUOTE and "http" not in QUOTE
    # the words of the post: its first line, then the title of the video (without the two dots at its end)
    assert QUOTE == "காசி - தமிழ்நாடு கலாச்சாரப் பிணைப்பு - " + TITLE.rstrip(".") and TITLE.endswith("ஒப்பந்தம்..")
    # 1 December, 9:00 PM: after the two shorts of that morning; since 1.2.255 between a video of 8:26 PM and a short of 10:08 PM
    assert len(NEWS) == len({x["key"] for x in NEWS}) == 845
    day = [x for x in NEWS if x["date"] == "2026-12-01"]
    # (77 since 1.2.259, with the reports of the press of the day: the posts as before)
    assert len(day) == 77 and [x["key"] for x in day if x["kind"] == "social"][:2] == ["social-2026-12-01-152", "social-2026-12-01-153"]
    # (since 1.2.256 the card of the quiz of MyGov in 12 languages last, with no hour)
    # (since 1.2.259 the cards of the day without an hour: the quiz, then reports of the press)
    assert [x["key"] for x in day if "time" not in x["versions"][0]] == ["mygov-2026-12-01-kts5-quiz", "constructionworld-2026-12-01-kts5", "pmindia-2026-12-01-kts5", "tamilguardian-2026-12-01-kts5"]
    day = [x for x in day if "time" in x["versions"][0]]
    # (since 1.2.259 reports of the press of the same hours stand among them, each at the place of its hour)
    assert [x["key"] for x in day if x["key"] in ["social-2026-12-01-168", "social-2026-12-01-154", "social-2026-12-01-169"]] == ["social-2026-12-01-168", "social-2026-12-01-154", "social-2026-12-01-169"]
    times = [dt.datetime.strptime(x["versions"][0]["time"], "%I:%M %p") for x in day]
    assert times == sorted(times) and [x["date"] for x in NEWS] == sorted(x["date"] for x in NEWS)
    # the number follows those of before; every video of the Gallery on one card
    assert max(int(x["key"].rsplit("-", 1)[1]) for x in NEWS if x["key"].startswith("social-")) == 262      # 154 at its release; 256 since 1.2.263; 173 since 1.2.257; 195 since 1.2.259
    for v in VIDEOS:
        assert sum(1 for x in NEWS if v["id"] in json.dumps(x)) == 1, v["id"]
    # the file as the releases before left it: CRLF, two spaces, the letters as they are
    raw = (ROOT / "data" / "news.json").read_bytes().decode("utf-8")
    assert raw == json.dumps(NEWS, ensure_ascii=False, indent=2).replace("\n", "\r\n") + "\r\n"


def test_the_card_on_the_page():
    client = make_app(ADMIN_PASSWORD=None).test_client()
    for code in ("en", "ta", "hi"):
        page = client.get(f"/in-the-news?lang={code}").get_data(as_text=True)
        assert page.count('<div class="card news-') == 845, code
        at = page.index(f'href="{URL}"')
        block = page[page.rindex('<div class="card news-social"', 0, at):page.index("</div>", at)]
        # a channel of Doordarshan (saffron), its handle and hour; the headline; the words of the post, in Tamil; the button "YouTube ▶"
        assert '<span class="pill saffron">DD Tamil News</span> <span lang="en" dir="ltr">@DDTamilNews</span> · 9:00 PM' in block, code
        assert f'<h3 style="margin:0;line-height:1.4" lang="en" dir="ltr"><a href="{URL}" target="_blank" rel="noopener">{HEAD}</a></h3>' in block, code
        assert f'<p class="reel-quote" style="margin:6px 0 0" lang="ta" dir="auto">“{QUOTE}”</p>' in unescape(block), code
        assert f'title="@DDTamilNews" href="{URL}" target="_blank" rel="noopener">YouTube ▶ <span aria-hidden="true">↗</span></a>' in block, code
        assert block.count(f'href="{URL}"') == 2, code
        # a day in the order of its hours: the report of the evening after the two shorts of the morning (10:01 AM, 11:03 AM)
        assert page.index("https://www.youtube.com/shorts/7vCi21Wr_U4") < page.index("https://www.youtube.com/shorts/qpXPCNtBSig") < at, code
        assert "ytimg" not in page and "<iframe" not in page, code                            # links only, nothing of YouTube on the page
    # 1 December is the first day of the page: the card stands under its heading, above the day before
    page = client.get("/in-the-news?lang=en").get_data(as_text=True)
    assert page.index(">01 Dec 2026</h2>") < page.index(f'href="{URL}"') < page.index(">30 Nov 2026</h2>")


def test_the_line_under_the_title_in_23_languages():
    from kts.i18n import CATALOG
    en = CATALOG["en"]
    assert en["vd.lead"] == ("Videos of Kashi Tamil Sangamam 5.0 from the YouTube channels of the Ministry of Education, of CICT, of Kashi "
                             "Tamil Sangamam and of DD Tamil News. Press ▶ to play one here; nothing of YouTube loads before that.")
    assert len(LANGS) == 23 and sorted(CATALOG) == LANGS
    client = make_app(ADMIN_PASSWORD=None).test_client()
    for code in LANGS:
        c = CATALOG[code]
        lead = c["vd.lead"]
        # the three: the Ministry, CICT, DD Tamil News - the name of the channel as it is, once, after CICT; one ▶ as before
        assert lead.count("DD Tamil News") == 1 and lead.count("CICT") == 1 and lead.index("CICT") < lead.index("DD Tamil News"), code
        assert lead.count("▶") == 1 and lead.index("DD Tamil News") < lead.index("▶") and "{" not in lead and "  " not in lead, code
        assert lead == lead.strip() and (code == "en" or lead != en["vd.lead"]), code
        assert "DD Tamil" not in c["sh.lead"] and c["sh.lead"].count("CICT") == 1, code       # the line of the shorts is as it was
        page = unescape(client.get(f"/gallery/videos?lang={code}").get_data(as_text=True))
        assert f'<p class="dim gv-lead">{unescape(lead)}</p>' in page, code
        assert '<span lang="en" dir="ltr">DD Tamil News</span>' in page and TITLE in page, code
