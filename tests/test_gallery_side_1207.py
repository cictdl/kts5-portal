"""
The Gallery with the list of its albums on the right and the photographs on the left (1.2.265). CICT, 7 December 2026, of the
list of albums of the page: "arrange at the right side ... left hand side photos".

    python -m pytest tests/test_gallery_side_1207.py -q
"""
import re
from html import unescape

from conftest import ROOT, make_app


def _parts(page):
    """The column of the albums and the column of the photographs, as the page has them."""
    start = page.index('<div class="gal-layout">')
    side = page[page.index('<aside class="gal-side"', start):page.index("</aside>", start)]
    main = page[page.index('<div class="gal-main">', start):]
    return start, side, main


def test_the_albums_on_the_right_the_photographs_on_the_left():
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/gallery?lang=en").get_data(as_text=True)
    start, side, main = _parts(page)
    # the list first in the page (above, on a narrow screen), the photographs after it; one list, in the column of the albums
    assert page.index('<aside class="gal-side"') < page.index('<div class="res-tabs">') < page.index('<div class="gal-main">')
    assert page.count('<div class="res-tabs">') == 1 and '<div class="res-tabs">' in side and 'aria-label="All albums"' in side
    albums = re.findall(r'<a href="(/gallery\?album=[^"]+)"', side)
    assert len(albums) >= 5 and len(albums) == len(set(albums))      # the albums of the seeds (the live portal has more, put in through the Console)
    assert '<a href="/gallery" class="on">All albums</a>' in side and 'href="/gallery/videos"' in side and 'href="/gallery/shorts"' in side
    # the photographs, the videos and the shorts in the other column, none of them in the list
    assert '<div class="photo-grid">' in main and "<img" not in side and 'class="gv-grid' not in side
    assert main.index('class="gv-grid vd-grid"') < main.index('class="gv-grid sh-grid"') < main.index('<div class="photo-grid">')
    # an album, the videos and the shorts: the same two columns, the page's own tab marked
    album = unescape(albums[0])
    for path, mark in ((album, f'<a href="{albums[0]}" class="on">'), ("/gallery/videos", '<a href="/gallery/videos" class="on">'),
                       ("/gallery/shorts", '<a href="/gallery/shorts" class="on">')):
        other = client.get(path + ("&" if "?" in path else "?") + "lang=en").get_data(as_text=True)
        _start, other_side, other_main = _parts(other)
        assert mark in other_side and "<img" not in other_side, path
        assert ('<div class="photo-grid">' if "album=" in path else 'class="gv-grid') in other_main, path
    # in every language the same page (on a right-to-left page the grid sets the two columns the other way)
    for code in ("ta", "hi", "ur"):
        assert '<div class="gal-layout">' in client.get(f"/gallery?lang={code}").get_data(as_text=True), code


def test_the_style_sheet():
    css = (ROOT / "static" / "css" / "portal.css").read_text(encoding="utf-8")
    assert ".gal-layout { display: grid; grid-template-columns: minmax(0, 1fr) minmax(240px, 300px);" in css
    assert ".gal-layout > .gal-side { grid-column: 2; grid-row: 1; position: sticky; top: 76px; max-height: calc(100vh - 92px); overflow-y: auto;" in css
    assert ".gal-layout > .gal-main { grid-column: 1; grid-row: 1; min-width: 0; }" in css
    assert ".gal-side .res-tabs { flex-direction: column; flex-wrap: nowrap;" in css
    narrow = css[css.index("@media (max-width: 899px) {\n  .gal-layout"):]
    assert ".gal-layout > .gal-side { position: static; max-height: 45vh; }" in narrow[:400]
    client = make_app(ADMIN_PASSWORD=None).test_client()
    assert '<link rel="stylesheet" href="/static/css/portal.css?v=60">' in client.get("/gallery?lang=en").get_data(as_text=True)
