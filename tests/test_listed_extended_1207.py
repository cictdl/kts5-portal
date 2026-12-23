"""
The nomination of the institutions on the lists of the Nodal Officers, extended to 10 December 2026, 5:00 PM (1.2.262). CICT,
7 December 2026: "Nomination for the Applications · institutions selected by the Nodal Officers - extend the date to 10 December 2026
at 5.00 pm". The setting nominate.listed_until and the pinned notice carry the new day, once on a database of before; what CICT has
set or reworded in the Console stays. The close of the verification by the Nodal Officers (verify.end) is not moved. No mail goes
with it.

    python -m pytest tests/test_listed_extended_1207.py -q
"""
from datetime import datetime

from conftest import make_app
from test_timeline import _sql, _start

OLD = "Nomination open again until 5 December 2026, 5:00 PM for the institutions on the lists of the Nodal Officers"
NEW = "Nomination open again until 10 December 2026, 5:00 PM for the institutions on the lists of the Nodal Officers"
LINK = "/institution/login"


def _at(monkeypatch, moment):
    """The clock of the public pages at that moment (IST)."""
    from kts import public
    when = datetime.fromisoformat(moment + "+05:30")
    monkeypatch.setattr(public, "now_ist", lambda: when)


def _before(app):
    """A database of 1.2.261: the last moment and the notice as they stood since 1 December, and no mark of this release."""
    from kts.db import LISTED_NOTICE_1201
    _sql(app, "UPDATE settings SET value = '2026-12-05T17:00' WHERE key = 'nominate.listed_until'")
    _sql(app, "UPDATE notices SET title = ?, body = ? WHERE link = ?", (LISTED_NOTICE_1201[0], LISTED_NOTICE_1201[1], LINK))
    _sql(app, "DELETE FROM settings WHERE key = 'migrate.listed_until_1210'")


def test_the_new_day_and_the_notice():
    from kts.db import DEFAULT_SETTINGS, LISTED_NOTICE_1207 as LISTED_NOTICE, LISTED_NOTICE_1201
    assert DEFAULT_SETTINGS["nominate.listed_until"] == "2026-12-31T17:00"      # 11 December since 1.2.272, 15 December since 1.2.275, 31 December since 1.2.285
    assert DEFAULT_SETTINGS["verify.end"] == "2026-12-05"                       # not moved: it would start the Nodal Officers' mail again
    assert LISTED_NOTICE_1201[0] == OLD and LISTED_NOTICE[0] == NEW
    body = LISTED_NOTICE[1]
    assert "until 10 December 2026, 5:00 PM (IST). The last date has been extended from 5 December 2026." in body
    assert "with its days up to 10 December 2026" in body and body.count("10 December 2026") == 2 and "1 December 2026" not in body
    assert body.count("5 December 2026") == 1                                   # "extended from 5 December 2026"
    assert body == LISTED_NOTICE_1201[1].replace("from 1 December 2026", "from 5 December 2026").replace(
        "5 December 2026, 5:00 PM", "10 December 2026, 5:00 PM").replace("with its days up to 5 December 2026", "with its days up to 10 December 2026")
    assert body.endswith("The nomination of the other institutions remains closed.")
    # (a new database has the notice and the day of 1.2.272: tests/test_listed_extended_1210.py)


def test_the_band_of_the_home_page_to_10_december(monkeypatch):
    # (a database as it stood from 7 to 10 December: since 1.2.272 the day is 11 December, tests/test_listed_extended_1210.py)
    from kts.db import LISTED_NOTICE_1207, set_setting
    app = make_app(ADMIN_PASSWORD=None)
    with app.app_context():
        set_setting("nominate.listed_until", "2026-12-10T17:00")
    _sql(app, "UPDATE notices SET title = ?, body = ? WHERE link = ?", (LISTED_NOTICE_1207[0], LISTED_NOTICE_1207[1], LINK))
    client = app.test_client()
    for moment, shown in (("2026-12-05T17:01:00", True), ("2026-12-07T10:00:00", True), ("2026-12-09T23:59:00", True),
                          ("2026-12-10T17:00:00", True), ("2026-12-10T17:01:00", False), ("2026-12-11T09:00:00", False)):
        _at(monkeypatch, moment)
        page = client.get("/?lang=en").get_data(as_text=True)
        assert ('<div class="listed-band"' in page) is shown, moment
        if shown:
            band = page[page.index('<div class="listed-band"'):page.index('<div class="nodal-attention">')]
            assert NEW in band and OLD not in band and 'href="/institution/login"' in band, moment


def test_the_live_database_is_extended_once():
    from kts.db import LISTED_NOTICE_1207 as LISTED_NOTICE
    app = make_app(ADMIN_PASSWORD=None)
    _before(app)
    assert _sql(app, "SELECT title FROM notices WHERE link = ?", (LINK,)) == [(OLD,)]
    mails = _sql(app, "SELECT COUNT(*) FROM outbox")
    again = _start(app)
    assert _sql(again, "SELECT value FROM settings WHERE key = 'nominate.listed_until'") == [("2026-12-10T17:00",)]
    assert _sql(again, "SELECT title, body FROM notices WHERE link = ?", (LINK,)) == [(NEW, LISTED_NOTICE[1])]
    assert _sql(again, "SELECT value FROM settings WHERE key = 'migrate.listed_until_1210'") == [("1",)]
    assert _sql(again, "SELECT value FROM settings WHERE key = 'verify.end'") == [("2026-12-05",)]
    assert _sql(again, "SELECT COUNT(*) FROM outbox") == mails                      # no mail with it
    # once: a day that CICT sets in the Console afterwards stays, and so do the words it writes
    _sql(again, "UPDATE settings SET value = '2026-12-08T12:00' WHERE key = 'nominate.listed_until'")
    _sql(again, "UPDATE notices SET title = ? WHERE link = ?", (OLD, LINK))
    third = _start(again)
    assert _sql(third, "SELECT value FROM settings WHERE key = 'nominate.listed_until'") == [("2026-12-08T12:00",)]
    assert _sql(third, "SELECT title FROM notices WHERE link = ?", (LINK,)) == [(OLD,)]


def test_what_cict_has_changed_in_the_console_stays():
    from kts.db import LISTED_NOTICE_1207 as LISTED_NOTICE
    app = make_app(ADMIN_PASSWORD=None)
    _before(app)
    _sql(app, "UPDATE settings SET value = '2026-12-12T17:00' WHERE key = 'nominate.listed_until'")
    _sql(app, "UPDATE notices SET title = 'The nomination is open for the listed institutions' WHERE link = ?", (LINK,))
    again = _start(app)
    assert _sql(again, "SELECT value FROM settings WHERE key = 'nominate.listed_until'") == [("2026-12-12T17:00",)]
    assert _sql(again, "SELECT title, body FROM notices WHERE link = ?", (LINK,)) == [
        ("The nomination is open for the listed institutions", LISTED_NOTICE[1])]
    app = make_app(ADMIN_PASSWORD=None)
    _before(app)
    _sql(app, "UPDATE notices SET body = 'Words of CICT.' WHERE link = ?", (LINK,))
    again = _start(app)
    assert _sql(again, "SELECT value FROM settings WHERE key = 'nominate.listed_until'") == [("2026-12-10T17:00",)]
    assert _sql(again, "SELECT title, body FROM notices WHERE link = ?", (LINK,)) == [(LISTED_NOTICE[0], "Words of CICT.")]
