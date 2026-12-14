"""
The photographs of the Kashi Tamil Sangamam page on Facebook in the Gallery (1.2.261). CICT, 4 December 2026: "update all
https://www.facebook.com/KashiTamilSangamam photos and videos KTS5.0"; the page shows a visitor who is not signed in its eight newest
photographs only, and CICT chose "Add the 8 visible photos". Two albums, named by the first line of each post as the Console's albums
of Facebook posts are; a card of the news for each post.

    python -m pytest tests/test_gallery_fb_1204.py -q
"""
import json
from html import unescape

from conftest import ROOT, make_app

SEEDS = json.loads((ROOT / "data" / "gallery.json").read_text(encoding="utf-8"))
NEWS = json.loads((ROOT / "data" / "news.json").read_text(encoding="utf-8"))
PRASAD = "A moment of devotion at Shri Kashi Vishwanath Temple!"
TEMPLES = ("A visit to three of Kashi’s most revered temples brought the fourth batch of Agri and Allied sector delegates closer to the "
           "spiritual traditions of the city.")
POST1 = "https://www.facebook.com/KashiTamilSangamam/posts/pfbid0CfM599Tv8cup8qD3i4zvLQjpda4DYbN9x2HY28A8pc2eA3gC3Hif2it3zMGibZerl"
POST2 = "https://www.facebook.com/KashiTamilSangamam/posts/pfbid02RLYjH3oSeYkK3BA2T7kLxNWxLYfWks3vJytSR8fWQ5RxWciUr6DDLwj56535FXEZl"


def test_the_seeds_and_their_pictures():
    from PIL import Image
    new = SEEDS[-8:]
    assert len(SEEDS) == 47 and SEEDS[-9]["key"] == "mygov-quiz-12-languages"
    assert [s["key"] for s in new] == [f"fb-2026-12-04-vishwanath-prasad-{i}" for i in range(1, 7)] + [
        "fb-2026-12-04-three-temples-1", "fb-2026-12-04-three-temples-2"]
    assert [s["album"] for s in new] == [PRASAD] * 6 + [TEMPLES] * 2
    assert all(s["taken_on"] == "2026-12-04" and s["file"] == f"kts5-{s['key']}.webp" and len(s["caption"]) <= 300 for s in new)
    assert all(s["caption"].endswith(" (Kashi Tamil Sangamam on Facebook, 4 December 2026)") for s in new)
    assert [s["sort_order"] for s in new] == [10, 20, 30, 40, 50, 60, 10, 20]
    for s in new:
        data = (ROOT / "data" / "gallery" / s["file"]).read_bytes()
        assert data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) < 150_000 and b"EXIF" not in data and b"XMP " not in data, s["file"]
        with Image.open(ROOT / "data" / "gallery" / s["file"]) as im:
            assert im.width <= 1200 and im.height <= 800, s["file"]
    raw = (ROOT / "data" / "gallery.json").read_bytes().decode("utf-8")
    assert raw.endswith(json.dumps(new[-1], ensure_ascii=False) + "\r\n]\r\n") and raw.count("\n") == raw.count("\r\n")
    assert not (ROOT / "build_en.py").exists()                               # the empty file that came into 1.2.260 by mistake


def test_the_two_albums_on_the_gallery():
    client = make_app(ADMIN_PASSWORD=None).test_client()
    for name, n in ((PRASAD, 6), (TEMPLES, 2)):
        album = client.get("/gallery?lang=en&album=" + name).get_data(as_text=True)
        assert album.count('<figure class="photo">') == n and f"{n} photographs" in album, name
        for s in [s for s in SEEDS if s["album"] == name]:
            assert f"/files/gallery/{s['file']}" in album, s["file"]
            r = client.get(f"/files/gallery/{s['file']}")
            assert r.status_code == 200 and r.mimetype == "image/webp" and r.data == (ROOT / "data" / "gallery" / s["file"]).read_bytes()
            r.close()
    whole = unescape(client.get("/gallery?lang=en").get_data(as_text=True))
    # the albums of 4 December the newest of the Gallery
    assert whole.index(f"<bdi>{PRASAD}</bdi>") < whole.index("<bdi>Ministry of Education – KTS 5.0 Posters</bdi>")
    assert whole.index(f"<bdi>{TEMPLES}</bdi>") < whole.index("<bdi>Ministry of Education – KTS 5.0 Posters</bdi>")


def test_the_cards_of_the_two_posts():
    by_url = {}
    for x in NEWS:
        for l in x.get("links", []):
            by_url[l["url"]] = x
    one, two = by_url[POST1], by_url[POST2]
    assert (one["key"], one["date"], one["source"], one["versions"][0]["time"]) == ("social-2026-12-04-212", "2026-12-04", "Kashi Tamil Sangamam", "3:34 PM")
    assert (two["key"], two["date"], two["source"], two["versions"][0]["time"]) == ("social-2026-12-04-211", "2026-12-04", "Kashi Tamil Sangamam", "2:47 PM")
    for card, url in ((one, POST1), (two, POST2)):
        assert card["links"] == [{"site": "Facebook", "account": "KashiTamilSangamam", "date": "2026-12-04", "kind": "post", "url": url}]
        assert card["versions"][0]["url"] == url and card["quote_lang"] == "en" and "gov" not in card and len(card["title"]) <= 120
    assert one["quote"].startswith(PRASAD) and "Maa Vishalakshi Temple and Maa Annapurna Temple" in two["quote"]
    assert len(NEWS) == len({x["key"] for x in NEWS}) == 1198
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/in-the-news?lang=en").get_data(as_text=True)
    assert f'href="{POST1}"' in page and f'href="{POST2}"' in page and page.count('<div class="card news-') == 1198
