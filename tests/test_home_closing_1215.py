"""
The photographs of the valedictory function of KTS 5.0 on the home page (1.2.279). CICT, 15 December 2026: "The valedictory function
of Kashi Tamil Sangamam 5.0 (KTS 5.0) · 12 Dec 2026 Chief Guests: Defence Minister Rajnath Singh and Union Education Minister Pralhad
Joshi attended the closing ceremony. put two important photos on the home page". Two photographs of 12 December 2026 (the stage of the
closing ceremony; the delegates with the dignitaries at Namo Ghat), side by side above those of the inauguration, CICT's words under
them, while the Console's switch home.closing shows them; the photographs of the inauguration stay as they were.

    python -m pytest tests/test_home_closing_1215.py -q
"""
import json
import re

from conftest import ROOT, make_app
from test_reserve_1111 import LANGS

CAPTION = "The valedictory function of Kashi Tamil Sangamam 5.0 (KTS 5.0) · 12 Dec 2026"
NOTE = "Chief Guests: Defence Minister Rajnath Singh and Union Education Minister Pralhad Joshi attended the closing ceremony."
FILES = ["img/closing/kts5-valedictory-stage-2026-12-12.jpg", "img/closing/kts5-valedictory-group-2026-12-12.jpg"]


def _block(page):
    if '<section class="home-closing"' not in page:
        return None
    start = page.index('<section class="home-closing"')
    return page[start:page.index("</section>", start)]


def test_the_photographs_and_their_data():
    from PIL import Image
    data = json.loads((ROOT / "data" / "home_closing.json").read_text(encoding="utf-8"))
    assert data["caption"] == CAPTION and data["note"] == NOTE and data["date"] == "2026-12-12"
    assert [p["file"] for p in data["photos"]] == FILES
    assert "Samapan Samaroh" in data["photos"][0]["alt"] and "Namo Ghat" in data["photos"][1]["alt"]
    for p in data["photos"]:
        assert "Varanasi" in p["alt"] and "Kashi Tamil Sangamam 5.0" in p["alt"]
        raw = (ROOT / "static" / p["file"]).read_bytes()
        assert raw[:3] == b"\xff\xd8\xff" and len(raw) < 100_000
        assert b"Exif" not in raw and b"Photoshop" not in raw and b"FBMD" not in raw and b"XMP" not in raw   # no tags of the source
        with Image.open(ROOT / "static" / p["file"]) as im:
            assert im.format == "JPEG" and im.size == (p["width"], p["height"]) == (598, 352)
    assert sorted(p.name for p in (ROOT / "static" / "img" / "closing").iterdir()) == sorted(f.rsplit("/", 1)[1] for f in FILES)


def test_on_the_home_page_above_the_inauguration():
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/?lang=en").get_data(as_text=True)
    block = _block(page)
    assert block is not None
    imgs = re.findall(r'<img src="([^"]+)" alt="([^"]+)" width="598" height="352" lang="en" style="([^"]+)">', block)
    assert [i[0] for i in imgs] == [f"/static/{f}" for f in FILES]                     # the stage first
    assert "Samapan Samaroh" in imgs[0][1] and "Namo Ghat" in imgs[1][1]
    assert all("width:100%;height:auto" in i[2] for i in imgs)
    assert 'style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:12px"' in block
    cap = re.search(r'<figcaption id="home-closing-cap" lang="en" dir="ltr"[^>]*>(.*?)</figcaption>', block, re.S)
    assert cap and CAPTION in cap.group(1) and NOTE in cap.group(1) and cap.group(1).index(CAPTION) < cap.group(1).index(NOTE)
    assert block.count("<figcaption") == 1 and 'aria-labelledby="home-closing-cap"' in block and "max-width:1100px" in block
    # above the photographs of the inauguration, under the bands at the top, above the quick links and the hero
    at = [page.index(mark) for mark in ('class="nodal-attention"', 'class="home-closing"', 'class="home-photo"', 'class="quick-links"',
                                        'class="hero"')]
    assert at == sorted(at)
    assert "kts5-thirukkural-50-languages-2026-11-28.jpg" in page                       # the inauguration stays
    for f in FILES:
        r = client.get(f"/static/{f}")
        assert r.status_code == 200 and r.mimetype == "image/jpeg"
    # CICT's words on the page of every language
    for code in LANGS:
        other = _block(client.get(f"/?lang={code}").get_data(as_text=True))
        assert other is not None and CAPTION in other and NOTE in other and all(f'src="/static/{f}"' in other for f in FILES), code
    # on the home page only
    assert _block(client.get("/programme?lang=en").get_data(as_text=True)) is None
    assert _block(client.get("/gallery?lang=en").get_data(as_text=True)) is None


def test_the_switch_of_the_console():
    from kts.admin import SETTING_GROUPS
    from kts.db import DEFAULT_SETTINGS, set_setting
    assert DEFAULT_SETTINGS["home.closing"] == "1"
    site = {k: (label, kind) for k, label, kind in dict(SETTING_GROUPS)["Site"]}
    assert site["home.closing"][1] == "bool" and site["home.closing"][0].startswith("Show the photographs of the valedictory function")
    keys = [k for k, _label, _kind in dict(SETTING_GROUPS)["Site"]]
    assert keys.index("home.closing") == keys.index("home.photo") - 1
    app = make_app(ADMIN_PASSWORD=None)
    client = app.test_client()
    assert _block(client.get("/?lang=en").get_data(as_text=True)) is not None
    with app.app_context():
        set_setting("home.closing", "0")
    page = client.get("/?lang=en").get_data(as_text=True)
    assert _block(page) is None and not any(f in page for f in FILES) and '<section class="home-photo"' in page
    with app.app_context():
        set_setting("home.closing", "1")
    assert _block(client.get("/?lang=en").get_data(as_text=True)) is not None
