"""
The band of the press release leaves the home page (1.2.248). CICT, 30 November 2026, of the band "NEW · Press release · Ministry
of Education, Government of India · 27 Nov 2026 · PIB Delhi · Vice-President Shri C. P. Radhakrishnan to inaugurate the fifth
edition of Kashi Tamil Sangamam 5.0": "from home to take it news". The release keeps its card on "KTS 5.0 in the news"; the
Console's switch home.pib, off now, shows the band again.

    python -m pytest tests/test_pib_off_1130.py -q
"""
import json
import sqlite3

from conftest import ROOT, make_app

TITLE = "Vice-President Shri C. P. Radhakrishnan to inaugurate the fifth edition of Kashi Tamil Sangamam 5.0"
SUBTITLE = "KTS 5.0 to be held from November 28 to December 12, 2026 in Varanasi"
NEWS_URL = "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2342468"


def _restart(app):
    """The portal started again on the same database and the same folders."""
    return make_app(**{name: app.config[name] for name in ("INSTANCE_DIR", "DATABASE", "UPLOAD_DIR")})


def _value(app, key):
    conn = sqlite3.connect(str(app.config["DATABASE"]))
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    conn.close()
    return row[0] if row else None


def test_the_home_page_without_the_band():
    from kts.db import DEFAULT_SETTINGS
    assert DEFAULT_SETTINGS["home.pib"] == "0"
    client = make_app(ADMIN_PASSWORD=None).test_client()
    for code in ("en", "ta", "hi", "ur"):
        page = client.get(f"/?lang={code}").get_data(as_text=True)
        assert 'class="pib-band"' not in page and "PRID=2342468" not in page and TITLE not in page and SUBTITLE not in page, code
        # the rest of the top of the page stands as before
        assert '<div class="nodal-attention">' in page and 'class="quick-links"' in page and 'class="hero"' in page, code
    # the file of the band is kept: the Console's switch shows it again
    assert json.loads((ROOT / "data" / "home_press.json").read_text(encoding="utf-8"))["release_id"] == "2342468"


def test_the_release_is_on_the_page_of_the_news():
    news = json.loads((ROOT / "data" / "news.json").read_text(encoding="utf-8"))
    (card,) = [n for n in news if "2342468" in json.dumps(n)]
    assert card["kind"] == "press" and card["date"] == "2026-11-27" and card["versions"][0]["title"] == TITLE
    assert card["versions"][0]["subtitle"] == SUBTITLE and card["versions"][0]["url"] == NEWS_URL
    client = make_app(ADMIN_PASSWORD=None).test_client()
    for code in ("en", "ta", "hi"):
        page = client.get(f"/in-the-news?lang={code}").get_data(as_text=True)
        assert f'<a href="{NEWS_URL}" target="_blank" rel="noopener">{TITLE}</a>' in page and SUBTITLE in page, code
    # and the menu of the home page leads to that page
    assert 'href="/in-the-news"' in client.get("/?lang=en").get_data(as_text=True)


def test_the_live_database_is_switched_off_once():
    from kts.db import set_setting
    # a database of 1.2.247: the switch on, as it came, and no mark of this release
    app = make_app(ADMIN_PASSWORD=None)
    conn = sqlite3.connect(str(app.config["DATABASE"]))
    conn.execute("UPDATE settings SET value = '1' WHERE key = 'home.pib'")
    conn.execute("DELETE FROM settings WHERE key = 'migrate.pib_off_1130'")
    conn.commit()
    conn.close()
    assert 'class="pib-band"' in app.test_client().get("/?lang=en").get_data(as_text=True)
    app = _restart(app)
    assert _value(app, "home.pib") == "0" and _value(app, "migrate.pib_off_1130") == "1"
    assert 'class="pib-band"' not in app.test_client().get("/?lang=en").get_data(as_text=True)
    # switched on again in the Console, the band is back and stays after the next start
    with app.app_context():
        set_setting("home.pib", "1")
    again = _restart(app)
    assert _value(again, "home.pib") == "1"
    page = again.test_client().get("/?lang=en").get_data(as_text=True)
    assert 'class="pib-band"' in page and TITLE in page


def test_the_other_switches_of_the_home_page_are_as_they_were():
    from kts.db import DEFAULT_SETTINGS
    assert [DEFAULT_SETTINGS[k] for k in ("home.live", "home.photo", "home.pm_post")] == ["1", "1", "1"]
    app = make_app(ADMIN_PASSWORD=None)
    conn = sqlite3.connect(str(app.config["DATABASE"]))
    conn.execute("DELETE FROM settings WHERE key = 'migrate.pib_off_1130'")
    conn.commit()
    conn.close()
    app = _restart(app)
    assert [_value(app, k) for k in ("home.live", "home.photo", "home.pm_post")] == ["1", "1", "1"]
