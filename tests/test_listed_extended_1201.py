"""
The nomination of the institutions on the lists of the Nodal Officers, extended to 5 December 2026, 5:00 PM (1.2.251). CICT, 1
December 2026, of the band of the home page: "Nomination open again until 5 December 2026, 5:00 PM for the institutions on the lists
of the Nodal Officers - Extend." The setting nominate.listed_until and the pinned notice carry the new day, once on a database of
before; what CICT has set or reworded in the Console stays. No mail goes with it.

    python -m pytest tests/test_listed_extended_1201.py -q
"""
from datetime import datetime

from conftest import make_app
from test_timeline import _sql, _start

OLD = "Nomination open again until 1 December 2026, 5:00 PM for the institutions on the lists of the Nodal Officers"
NEW = "Nomination open again until 5 December 2026, 5:00 PM for the institutions on the lists of the Nodal Officers"
LINK = "/institution/login"


def _at(monkeypatch, moment):
    """The clock of the public pages at that moment (IST)."""
    from kts import public
    when = datetime.fromisoformat(moment + "+05:30")
    monkeypatch.setattr(public, "now_ist", lambda: when)


def _before(app):
    """A database of 1.2.250: the last moment and the notice as they came on 28 November, and no mark of this release."""
    from kts.db import LISTED_NOTICE_1128
    _sql(app, "UPDATE settings SET value = '2026-12-01T17:00' WHERE key = 'nominate.listed_until'")
    _sql(app, "UPDATE notices SET title = ?, body = ? WHERE link = ?", (LISTED_NOTICE_1128[0], LISTED_NOTICE_1128[1], LINK))
    _sql(app, "DELETE FROM settings WHERE key = 'migrate.listed_until_1205'")


def test_the_new_day_and_the_notice():
    from kts.db import DEFAULT_SETTINGS, LISTED_NOTICE_1201, LISTED_NOTICE_1128
    assert DEFAULT_SETTINGS["nominate.listed_until"] == "2026-12-31T17:00"      # 10 December since 1.2.262, 11 since 1.2.272, 15 since 1.2.275, 31 since 1.2.285
    assert LISTED_NOTICE_1128[0] == OLD and LISTED_NOTICE_1201[0] == NEW
    body = LISTED_NOTICE_1201[1]
    assert "until 5 December 2026, 5:00 PM (IST). The last date has been extended from 1 December 2026." in body
    assert "with its days up to 5 December 2026" in body and body.count("1 December 2026") == 1
    # the sign-in as it is since this release: the e-mail address and the mobile number of the coordinator, no mailed code
    assert ("https://kts.cict.in/institution/login, with the e-mail address and the mobile number of the Institutional Coordinator "
            "given at registration.") in body and "code" not in body.replace("access code", "")
    assert body.endswith("The nomination of the other institutions remains closed.")
    # (a new database has the notice and the day of 1.2.262: tests/test_listed_extended_1207.py)


def test_the_band_of_the_home_page_to_5_december(monkeypatch):
    # (a database as it stood from 1 to 7 December: since 1.2.262 the day is 10 December, tests/test_listed_extended_1207.py)
    from kts.db import LISTED_NOTICE_1201, set_setting
    app = make_app(ADMIN_PASSWORD=None)
    with app.app_context():
        set_setting("nominate.listed_until", "2026-12-05T17:00")
    _sql(app, "UPDATE notices SET title = ?, body = ? WHERE link = ?", (LISTED_NOTICE_1201[0], LISTED_NOTICE_1201[1], LINK))
    client = app.test_client()
    for moment, shown in (("2026-12-01T10:00:00", True), ("2026-12-01T17:01:00", True), ("2026-12-03T09:00:00", True),
                          ("2026-12-05T17:00:00", True), ("2026-12-05T17:01:00", False), ("2026-12-06T09:00:00", False)):
        _at(monkeypatch, moment)
        page = client.get("/?lang=en").get_data(as_text=True)
        assert ('<div class="listed-band"' in page) is shown, moment
        if shown:
            band = page[page.index('<div class="listed-band"'):page.index('<div class="nodal-attention">')]
            assert NEW in band and OLD not in band and 'href="/institution/login"' in band, moment


def test_the_live_database_is_extended_once():
    from kts.db import LISTED_NOTICE_1201
    app = make_app(ADMIN_PASSWORD=None)
    _before(app)
    assert _sql(app, "SELECT title FROM notices WHERE link = ?", (LINK,)) == [(OLD,)]
    mails = _sql(app, "SELECT COUNT(*) FROM outbox")
    again = _start(app)
    assert _sql(again, "SELECT value FROM settings WHERE key = 'nominate.listed_until'") == [("2026-12-05T17:00",)]
    assert _sql(again, "SELECT title, body FROM notices WHERE link = ?", (LINK,)) == [(NEW, LISTED_NOTICE_1201[1])]
    assert _sql(again, "SELECT value FROM settings WHERE key = 'migrate.listed_until_1205'") == [("1",)]
    assert _sql(again, "SELECT COUNT(*) FROM outbox") == mails                      # no mail with it
    # once: a day that CICT sets in the Console afterwards stays, and so do the words it writes
    _sql(again, "UPDATE settings SET value = '2026-12-03T12:00' WHERE key = 'nominate.listed_until'")
    _sql(again, "UPDATE notices SET title = ? WHERE link = ?", (OLD, LINK))
    third = _start(again)
    assert _sql(third, "SELECT value FROM settings WHERE key = 'nominate.listed_until'") == [("2026-12-03T12:00",)]
    assert _sql(third, "SELECT title FROM notices WHERE link = ?", (LINK,)) == [(OLD,)]


def test_what_cict_has_changed_in_the_console_stays():
    from kts.db import LISTED_NOTICE_1201, LISTED_NOTICE_1128
    # the moment set by CICT itself, and a title of its own: neither is touched; the words that still stand as they came are renewed
    app = make_app(ADMIN_PASSWORD=None)
    _before(app)
    _sql(app, "UPDATE settings SET value = '2026-12-10T17:00' WHERE key = 'nominate.listed_until'")
    _sql(app, "UPDATE notices SET title = 'The nomination is open for the listed institutions' WHERE link = ?", (LINK,))
    again = _start(app)
    assert _sql(again, "SELECT value FROM settings WHERE key = 'nominate.listed_until'") == [("2026-12-10T17:00",)]
    assert _sql(again, "SELECT title, body FROM notices WHERE link = ?", (LINK,)) == [
        ("The nomination is open for the listed institutions", LISTED_NOTICE_1201[1])]
    # the time switched off in the Console stays off
    app = make_app(ADMIN_PASSWORD=None)
    _before(app)
    _sql(app, "UPDATE settings SET value = '' WHERE key = 'nominate.listed_until'")
    _sql(app, "UPDATE notices SET body = 'Words of CICT.' WHERE link = ?", (LINK,))
    again = _start(app)
    assert _sql(again, "SELECT value FROM settings WHERE key = 'nominate.listed_until'") == [("",)]
    assert _sql(again, "SELECT title, body FROM notices WHERE link = ?", (LINK,)) == [(LISTED_NOTICE_1201[0], "Words of CICT.")]
    assert LISTED_NOTICE_1128[1] != LISTED_NOTICE_1201[1]
