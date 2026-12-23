"""
The nomination of the institutions on the lists of the Nodal Officers, extended to 15 December 2026, 5:00 PM (1.2.275). CICT,
11 December 2026: "extend the date of Nomination from the Nodal list is 15 Dec 2026". The setting nominate.listed_until and the pinned
notice carry the new day, once on a database of before; what CICT has set or reworded in the Console stays. The close of the
verification by the Nodal Officers (verify.end) is not moved. No mail goes with it.

    python -m pytest tests/test_listed_extended_1211.py -q
"""
from datetime import datetime

from conftest import make_app
from test_timeline import _sql, _start

OLD = "Nomination open again until 11 December 2026, 5:00 PM for the institutions on the lists of the Nodal Officers"
NEW = "Nomination open again until 15 December 2026, 5:00 PM for the institutions on the lists of the Nodal Officers"
LINK = "/institution/login"


def _at(monkeypatch, moment):
    """The clock of the public pages at that moment (IST)."""
    from kts import public
    when = datetime.fromisoformat(moment + "+05:30")
    monkeypatch.setattr(public, "now_ist", lambda: when)


def _before(app):
    """A database of 1.2.274 (the live one): the last moment and the notice as they stood since 10 December, no mark of this release."""
    from kts.db import LISTED_NOTICE_1210
    _sql(app, "UPDATE settings SET value = '2026-12-11T17:00' WHERE key = 'nominate.listed_until'")
    _sql(app, "UPDATE notices SET title = ?, body = ? WHERE link = ?", (LISTED_NOTICE_1210[0], LISTED_NOTICE_1210[1], LINK))
    _sql(app, "DELETE FROM settings WHERE key = 'migrate.listed_until_1215'")


def test_the_new_day_and_the_notice():
    from kts.db import DEFAULT_SETTINGS, LISTED_NOTICE_1211 as LISTED_NOTICE, LISTED_NOTICE_1210
    assert DEFAULT_SETTINGS["nominate.listed_until"] == "2026-12-31T17:00"      # 31 December since 1.2.285 (tests/test_listed_extended_1223.py)
    assert DEFAULT_SETTINGS["verify.end"] == "2026-12-05"                       # not moved: it would start the Nodal Officers' mail again
    assert LISTED_NOTICE_1210[0] == OLD and LISTED_NOTICE[0] == NEW
    body = LISTED_NOTICE[1]
    assert "until 15 December 2026, 5:00 PM (IST). The last date has been extended from 11 December 2026." in body
    assert "with its days up to 15 December 2026" in body and body.count("15 December 2026") == 2
    assert body.count("11 December 2026") == 1 and "10 December 2026" not in body and " 5 December 2026" not in body
    assert body == LISTED_NOTICE_1210[1].replace("from 10 December 2026", "from 11 December 2026").replace(
        "11 December 2026, 5:00 PM", "15 December 2026, 5:00 PM").replace("with its days up to 11 December 2026", "with its days up to 15 December 2026")
    assert body.endswith("The nomination of the other institutions remains closed.")
    # (a new database has the notice and the day of 1.2.285: tests/test_listed_extended_1223.py)


def test_the_band_of_the_home_page_to_15_december(monkeypatch):
    # (a database as it stood from 11 to 15 December: since 1.2.285 the day is 31 December, tests/test_listed_extended_1223.py)
    from kts.db import LISTED_NOTICE_1211, set_setting
    app = make_app(ADMIN_PASSWORD=None)
    with app.app_context():
        set_setting("nominate.listed_until", "2026-12-15T17:00")
    _sql(app, "UPDATE notices SET title = ?, body = ? WHERE link = ?", (LISTED_NOTICE_1211[0], LISTED_NOTICE_1211[1], LINK))
    client = app.test_client()
    for moment, shown in (("2026-12-11T17:01:00", True), ("2026-12-13T10:00:00", True), ("2026-12-15T09:00:00", True),
                          ("2026-12-15T17:00:00", True), ("2026-12-15T17:01:00", False), ("2026-12-16T09:00:00", False)):
        _at(monkeypatch, moment)
        page = client.get("/?lang=en").get_data(as_text=True)
        assert ('<div class="listed-band"' in page) is shown, moment
        if shown:
            band = page[page.index('<div class="listed-band"'):page.index('<div class="nodal-attention">')]
            assert NEW in band and OLD not in band and 'href="/institution/login"' in band, moment


def test_the_live_database_is_extended_once():
    from kts.db import LISTED_NOTICE_1211 as LISTED_NOTICE
    app = make_app(ADMIN_PASSWORD=None)
    _before(app)
    assert _sql(app, "SELECT title FROM notices WHERE link = ?", (LINK,)) == [(OLD,)]
    mails = _sql(app, "SELECT COUNT(*) FROM outbox")
    again = _start(app)
    assert _sql(again, "SELECT value FROM settings WHERE key = 'nominate.listed_until'") == [("2026-12-15T17:00",)]
    assert _sql(again, "SELECT title, body FROM notices WHERE link = ?", (LINK,)) == [(NEW, LISTED_NOTICE[1])]
    assert _sql(again, "SELECT value FROM settings WHERE key = 'migrate.listed_until_1215'") == [("1",)]
    assert _sql(again, "SELECT value FROM settings WHERE key = 'verify.end'") == [("2026-12-05",)]
    assert _sql(again, "SELECT COUNT(*) FROM outbox") == mails                      # no mail with it
    # once: a day that CICT sets in the Console afterwards stays, and so do the words it writes
    _sql(again, "UPDATE settings SET value = '2026-12-14T12:00' WHERE key = 'nominate.listed_until'")
    _sql(again, "UPDATE notices SET title = ? WHERE link = ?", (OLD, LINK))
    third = _start(again)
    assert _sql(third, "SELECT value FROM settings WHERE key = 'nominate.listed_until'") == [("2026-12-14T12:00",)]
    assert _sql(third, "SELECT title FROM notices WHERE link = ?", (LINK,)) == [(OLD,)]


def test_what_cict_has_changed_in_the_console_stays():
    from kts.db import LISTED_NOTICE_1211 as LISTED_NOTICE
    # the new day set by CICT in the Console before the release: it stays, and the notice still gets the new day
    app = make_app(ADMIN_PASSWORD=None)
    _before(app)
    _sql(app, "UPDATE settings SET value = '2026-12-15T17:00' WHERE key = 'nominate.listed_until'")
    again = _start(app)
    assert _sql(again, "SELECT value FROM settings WHERE key = 'nominate.listed_until'") == [("2026-12-15T17:00",)]
    assert _sql(again, "SELECT title, body FROM notices WHERE link = ?", (LINK,)) == [(NEW, LISTED_NOTICE[1])]
    # another moment and a title of its own: neither is touched
    app = make_app(ADMIN_PASSWORD=None)
    _before(app)
    _sql(app, "UPDATE settings SET value = '2026-12-16T12:00' WHERE key = 'nominate.listed_until'")
    _sql(app, "UPDATE notices SET title = 'The nomination is open for the listed institutions' WHERE link = ?", (LINK,))
    again = _start(app)
    assert _sql(again, "SELECT value FROM settings WHERE key = 'nominate.listed_until'") == [("2026-12-16T12:00",)]
    assert _sql(again, "SELECT title, body FROM notices WHERE link = ?", (LINK,)) == [
        ("The nomination is open for the listed institutions", LISTED_NOTICE[1])]
    # words of its own stay
    app = make_app(ADMIN_PASSWORD=None)
    _before(app)
    _sql(app, "UPDATE notices SET body = 'Words of CICT.' WHERE link = ?", (LINK,))
    again = _start(app)
    assert _sql(again, "SELECT value FROM settings WHERE key = 'nominate.listed_until'") == [("2026-12-15T17:00",)]
    assert _sql(again, "SELECT title, body FROM notices WHERE link = ?", (LINK,)) == [(NEW, "Words of CICT.")]


def test_an_institution_of_a_list_selects_up_to_15_december(monkeypatch):
    """An institution of a list on 13 December: open up to 15 December, 5:00 PM, closed a minute later."""
    from kts import heis as HEI
    from kts.db import all_settings, query
    from test_campus import _portal
    from test_dates_hidden_1122 import _at as _at_campus
    from test_listed_nomination_1128 import _live
    app = _portal()
    # (the day as it stood from 11 to 15 December; 31 December since 1.2.285)
    inst, coord, token = _live(app, state="Kerala", ref="KTS5-HEI-08849", **{"nominate.listed_until": "2026-12-15T17:00"})
    _at_campus(monkeypatch, "2026-12-13T10:00:00")
    with app.app_context():
        row = query("SELECT * FROM institutions WHERE id = ?", (inst["id"],), one=True)
        assert HEI.listed_open(row, all_settings()) and HEI.listed_until_words(all_settings()) == "15 December 2026, 5:00 PM"
    home = coord.get("/institution").get_data(as_text=True)
    assert "15 December 2026, 5:00 PM" in home and 'max="2026-12-15"' in home
    page = coord.post("/institution/winner", data={"_csrf": token, "action": "enter", "name": "Kerala Scholar", "email": "scholar@tests.example",
                                                   "mobile": "9000000303", "lang": "ml"}, follow_redirects=True).get_data(as_text=True)
    assert "Kerala Scholar is selected" in page
    _at_campus(monkeypatch, "2026-12-15T17:00:00")
    with app.app_context():
        assert HEI.listed_open(row, all_settings())
    _at_campus(monkeypatch, "2026-12-15T17:01:00")
    with app.app_context():
        assert not HEI.listed_open(row, all_settings())
