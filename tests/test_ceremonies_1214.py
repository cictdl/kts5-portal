"""
The Gallery: the live broadcasts of the opening and of the closing ceremony of Kashi Tamil Sangamam 5.0 on a band of their own (1.2.278).
CICT, 14 December 2026: "opening and closing ceremony youtube live videos on gallery". On the page of all the albums, above the three
latest videos: the inauguration of 28 November 2026 (AiCjCUD29Ng) and the valedictory function of 12 December 2026 (6gWKsog1Puc), both
of the Ministry of Education's channel, played on the page; they stay among the live broadcasts of the tab of the videos too.

    python -m pytest tests/test_ceremonies_1214.py -q
"""
import json
import re

from conftest import ROOT, make_app

PLAYS = r'data-yt="([A-Za-z0-9_-]{11})"'
OPENING, CLOSING = "AiCjCUD29Ng", "6gWKsog1Puc"


def _band(page):
    start = page.index('<section class="gv-block sh-block vd-ceremonies"')
    return page[start:page.index("</section>", start)]


def test_the_band_on_the_page_of_all_the_albums():
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/gallery?lang=en").get_data(as_text=True)
    band = _band(page)
    assert re.findall(PLAYS, band) == [OPENING, CLOSING] and band.count('<div class="gv-card vd-card">') == 2
    assert '<h2 class="gv-h" id="ceremonies-h"><span aria-hidden="true">▶</span> Opening and closing ceremonies</h2>' in band
    assert "LIVE: Inauguration of Kashi Tamil Sangamam 5.0" in band and "Valedictory Function of Kashi Tamil Sangamam 5.0" in band
    assert '<span class="gv-len" dir="ltr">1:43:08</span>' in band and '<span class="gv-len" dir="ltr">53:16</span>' in band
    assert "28 Nov 2026" in band and "12 Dec 2026" in band
    assert page.index('class="gv-block sh-block vd-ceremonies"') < page.index('class="gv-block sh-block vd-strip"')
    for vid in (OPENING, CLOSING):
        assert f'href="https://www.youtube.com/watch?v={vid}"' in band
        assert f'src="/static/img/videos/{vid}.webp"' in band and (ROOT / "static" / "img" / "videos" / f"{vid}.webp").is_file()


def test_not_on_an_album_nor_on_the_tabs():
    client = make_app(ADMIN_PASSWORD=None).test_client()
    for path in ("/gallery?lang=en&album=KTS+5.0+in+the+news", "/gallery/videos?lang=en", "/gallery/shorts?lang=en"):
        assert "vd-ceremonies" not in client.get(path).get_data(as_text=True), path
    videos = json.loads((ROOT / "data" / "videos.json").read_text(encoding="utf-8"))
    live = [v["id"] for v in videos if v["channel"] == "live"]
    assert live[0] == CLOSING and live[-1] == OPENING      # both stay among the live broadcasts of the tab of the videos


def test_in_every_interface_language():
    client = make_app(ADMIN_PASSWORD=None).test_client()
    for f in sorted((ROOT / "data" / "i18n").glob("*.json")):
        words = json.loads(f.read_text(encoding="utf-8"))
        assert words["vd.ceremonies"].strip() and (f.stem == "en" or words["vd.ceremonies"] != "Opening and closing ceremonies"), f.stem
        page = client.get(f"/gallery?lang={f.stem}").get_data(as_text=True)
        heading = words["vd.ceremonies"].replace("&", "&amp;").replace("'", "&#39;").replace('"', "&#34;")
        assert f'id="ceremonies-h"><span aria-hidden="true">▶</span> {heading}</h2>' in page, f.stem
