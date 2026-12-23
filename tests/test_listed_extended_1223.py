"""
The nomination of the institutions on the lists of the Nodal Officers, extended to 31 December 2026, 5:00 PM (1.2.285). CICT,
23 December 2026: "extend the date of Nomination from the Nodal list is 31 Dec 2026". The setting nominate.listed_until and the
pinned notice carry the new day, once on a database of before; what CICT has set or reworded in the Console stays. The close of the
verification by the Nodal Officers (verify.end) is not moved. No mail goes with it.

    python -m pytest tests/test_listed_extended_1223.py -q
"""
from datetime import datetime

from conftest import make_app
from test_timeline import _sql, _start

OLD = "Nomination open again until 15 December 2026, 5:00 PM for the institutions on the lists of the Nodal Officers"
NEW = "Nomination open again until 31 December 2026, 5:00 PM for the institutions on the lists of the Nodal Officers"
LINK = "/institution/login"


def _at(monkeypatch, moment):
    """The clock of the public pages at that moment (IST)."""
    from kts import public
    when = datetime.fromisoformat(moment + "+05:30")
    monkeypatch.setattr(public, "now_ist", lambda: when)


def _before(app):
    """A database of 1.2.284 (the live one): the last moment and the notice as they stood since 11 December, no mark of this release."""
    from kts.db import LISTED_NOTICE_1211
    _sql(app, "UPDATE settings SET value = '2026-12-15T17:00' WHERE key = 'nominate.listed_until'")
    _sql(app, "UPDATE notices SET title = ?, body = ? WHERE link = ?", (LISTED_NOTICE_1211[0], LISTED_NOTICE_1211[1], LINK))
    _sql(app, "DELETE FROM settings WHERE key = 'migrate.listed_until_1231'")


def test_the_new_day_and_the_notice():
    from kts.db import DEFAULT_SETTINGS, LISTED_NOTICE, LISTED_NOTICE_1211
    assert DEFAULT_SETTINGS["nominate.listed_until"] == "2026-12-31T17:00"
    assert DEFAULT_SETTINGS["verify.end"] == "2026-12-05"                       # not moved: it would start the Nodal Officers' mail again
    assert LISTED_NOTICE_1211[0] == OLD and LISTED_NOTICE[0] == NEW
    body = LISTED_NOTICE[1]
    assert "until 31 December 2026, 5:00 PM (IST). The last date has been extended from 15 December 2026." in body
    assert "with its days up to 31 December 2026" in body and body.count("31 December 2026") == 2
    assert body.count("15 December 2026") == 1 and "11 December 2026" not in body and "10 December 2026" not in body
    assert body == LISTED_NOTICE_1211[1].replace("from 11 December 2026", "from 15 December 2026").replace(
        "15 December 2026, 5:00 PM", "31 December 2026, 5:00 PM").replace("with its days up to 15 December 2026", "with its days up to 31 December 2026")
    assert body.endswith("The nomination of the other institutions remains closed.")
    # a new database has the notice of today, once
    app = make_app(ADMIN_PASSWORD=None)
    assert _sql(app, "SELECT title, body, pinned, published FROM notices WHERE link = ?", (LINK,)) == [(NEW, body, 1, 1)]
    assert _sql(app, "SELECT value FROM settings WHERE key = 'nominate.listed_until'") == [("2026-12-31T17:00",)]


def test_the_band_of_the_home_page_to_31_december(monkeypatch):
    client = make_app(ADMIN_PASSWORD=None).test_client()
    for moment, shown in (("2026-12-23T12:00:00", True), ("2026-12-28T10:00:00", True), ("2026-12-31T09:00:00", True),
                          ("2026-12-31T17:00:00", True), ("2026-12-31T17:01:00", False), ("2027-01-01T09:00:00", False)):
        _at(monkeypatch, moment)
        page = client.get("/?lang=en").get_data(as_text=True)
        assert ('<div class="listed-band"' in page) is shown, moment
        if shown:
            band = page[page.index('<div class="listed-band"'):page.index('<div class="nodal-attention">')]
            assert NEW in band and OLD not in band and 'href="/institution/login"' in band, moment


def test_the_live_database_is_extended_once():
    from kts.db import LISTED_NOTICE
    app = make_app(ADMIN_PASSWORD=None)
    _before(app)
    assert _sql(app, "SELECT title FROM notices WHERE link = ?", (LINK,)) == [(OLD,)]
    mails = _sql(app, "SELECT COUNT(*) FROM outbox")
    again = _start(app)
    assert _sql(again, "SELECT value FROM settings WHERE key = 'nominate.listed_until'") == [("2026-12-31T17:00",)]
    assert _sql(again, "SELECT title, body FROM notices WHERE link = ?", (LINK,)) == [(NEW, LISTED_NOTICE[1])]
    assert _sql(again, "SELECT value FROM settings WHERE key = 'migrate.listed_until_1231'") == [("1",)]
    assert _sql(again, "SELECT value FROM settings WHERE key = 'verify.end'") == [("2026-12-05",)]
    assert _sql(again, "SELECT COUNT(*) FROM outbox") == mails                      # no mail with it
    # once: a day that CICT sets in the Console afterwards stays, and so do the words it writes
    _sql(again, "UPDATE settings SET value = '2026-12-30T12:00' WHERE key = 'nominate.listed_until'")
    _sql(again, "UPDATE notices SET title = ? WHERE link = ?", (OLD, LINK))
    third = _start(again)
    assert _sql(third, "SELECT value FROM settings WHERE key = 'nominate.listed_until'") == [("2026-12-30T12:00",)]
    assert _sql(third, "SELECT title FROM notices WHERE link = ?", (LINK,)) == [(OLD,)]


def test_what_cict_has_changed_in_the_console_stays():
    from kts.db import LISTED_NOTICE
    # another moment and a title of its own: neither is touched
    app = make_app(ADMIN_PASSWORD=None)
    _before(app)
    _sql(app, "UPDATE settings SET value = '2026-12-20T12:00' WHERE key = 'nominate.listed_until'")
    _sql(app, "UPDATE notices SET title = 'The nomination is open for the listed institutions' WHERE link = ?", (LINK,))
    again = _start(app)
    assert _sql(again, "SELECT value FROM settings WHERE key = 'nominate.listed_until'") == [("2026-12-20T12:00",)]
    assert _sql(again, "SELECT title, body FROM notices WHERE link = ?", (LINK,)) == [
        ("The nomination is open for the listed institutions", LISTED_NOTICE[1])]
    # words of its own stay
    app = make_app(ADMIN_PASSWORD=None)
    _before(app)
    _sql(app, "UPDATE notices SET body = 'Words of CICT.' WHERE link = ?", (LINK,))
    again = _start(app)
    assert _sql(again, "SELECT value FROM settings WHERE key = 'nominate.listed_until'") == [("2026-12-31T17:00",)]
    assert _sql(again, "SELECT title, body FROM notices WHERE link = ?", (LINK,)) == [(NEW, "Words of CICT.")]


def test_an_institution_of_a_list_selects_up_to_31_december(monkeypatch):
    """An institution of a list on 23 December: open up to 31 December, 5:00 PM, closed a minute later."""
    from kts import heis as HEI
    from kts.db import all_settings, query
    from test_campus import _portal
    from test_dates_hidden_1122 import _at as _at_campus
    from test_listed_nomination_1128 import _live
    app = _portal()
    inst, coord, token = _live(app, state="Kerala", ref="KTS5-HEI-08849")
    _at_campus(monkeypatch, "2026-12-23T16:00:00")
    with app.app_context():
        row = query("SELECT * FROM institutions WHERE id = ?", (inst["id"],), one=True)
        assert HEI.listed_open(row, all_settings()) and HEI.listed_until_words(all_settings()) == "31 December 2026, 5:00 PM"
        assert HEI.lists_open(all_settings())
    home = coord.get("/institution").get_data(as_text=True)
    assert "31 December 2026, 5:00 PM" in home and 'max="2026-12-31"' in home
    assert "The nomination is closed for your institution" not in home
    page = coord.post("/institution/winner", data={"_csrf": token, "action": "enter", "name": "Kerala Scholar", "email": "scholar@tests.example",
                                                   "mobile": "9000000303", "lang": "ml"}, follow_redirects=True).get_data(as_text=True)
    assert "Kerala Scholar is selected" in page
    _at_campus(monkeypatch, "2026-12-31T17:00:00")
    with app.app_context():
        assert HEI.listed_open(row, all_settings())
    _at_campus(monkeypatch, "2026-12-31T17:01:00")
    with app.app_context():
        assert not HEI.listed_open(row, all_settings()) and not HEI.lists_open(all_settings())


def test_the_console_card_while_the_lists_are_open(monkeypatch):
    """The card that reopens the nomination for one institution says that the lists are open up to 31 December (1.2.284 wrote that
    they had closed)."""
    from test_cict_nomination_1217 import _form  # noqa: F401 - the fixtures of that file
    from test_coordinator_nomination_1105 import empty_limiter  # noqa: F401
    from test_pause_pass_1129 import _institution, _paused
    from test_public_fixes import _staff
    app = _paused(monkeypatch, "2026-12-23T16:00:00")
    hnlu = _institution(app, "Hidayatullah National Law University", "KTS5-HEI-08656", state="Chhattisgarh")
    admin = _staff(app, "admin@tests.example", role="admin")
    page = admin.get(f"/console/institutions/{hnlu}/edit").get_data(as_text=True)
    assert "The nomination is open for the institutions of the lists until 31 December 2026, 5:00 PM" in page
    assert "The nomination closed for the institutions of the lists" not in page
