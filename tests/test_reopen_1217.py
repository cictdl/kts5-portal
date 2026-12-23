"""
The nomination opened again for one institution of the lists (1.2.284). CICT, 17 December 2026, of Hidayatullah National Law
University, Raipur (KTS5-HEI-08656, on the list of Chhattisgarh since 1.2.283), whose page said "The nomination is closed for your
institution: a student cannot be selected now": "yes, reopen it for HNLU". Up to 19 December 2026, 5:00 PM IST, set once; CICT
changes or clears the moment in the Console (Institutions > its page). Its coordinator selects the student and submits the
nomination as the institutions of the lists did up to 15 December 2026, with the usual mails of the selection and the nomination.

    python -m pytest tests/test_reopen_1217.py -q
"""
from conftest import make_app
from test_campus import _portal
from test_cict_nomination_1217 import AFTER
from test_coordinator_nomination_1105 import empty_limiter  # noqa: F401 - the limit of sign-in codes afresh for each test
from test_dates_hidden_1122 import _at
from test_listed_nomination_1128 import _live
from test_mailq import server  # noqa: F401 - the mail server of the tests
from test_nodal_access import _nodal, _token
from test_pause_pass_1129 import _institution, _paused
from test_public_fixes import _staff
from test_reserve_1111 import _insert
from test_timeline import _sql

REF = "KTS5-HEI-08656"
OTHER = "KTS5-HEI-06858"      # another institution of the list of Chhattisgarh
STATE = "Chhattisgarh"
NAME = "Hidayatullah National Law University"
MARK = "migrate.reopen_hnlu_1217"
UNTIL = "2026-12-19T17:00"
CLOSED = {"nominate.listed_until": "2026-12-15T17:00"}      # the day of the lists as it stood from 11 to 23 December (31 since 1.2.285)


def _closed(app):
    """A database as it stood after the close of 15 December 2026, 5:00 PM (before 1.2.285)."""
    _sql(app, "UPDATE settings SET value = '2026-12-15T17:00' WHERE key = 'nominate.listed_until'")
    return app


def test_hnlu_is_reopened_once():
    from kts.db import execute, init_db, query
    app = make_app(ADMIN_PASSWORD=None)
    with app.app_context():
        execute("DELETE FROM settings WHERE key = ?", (MARK,))
    hnlu = _insert(app, NAME, STATE, "Raipur", "accepted", ref=REF, coord_email="coord@hnlu.example")
    other = _insert(app, "Other College", STATE, "Durg", "accepted", ref=OTHER, coord_email="coord@other.example")
    init_db(app)
    with app.app_context():
        got = {r["id"]: r["reopened_until"] for r in query("SELECT id, reopened_until FROM institutions")}
        assert got[hnlu] == UNTIL and got[other] == ""
        assert query("SELECT value FROM settings WHERE key = ?", (MARK,), one=True)["value"] == "1"
        # once: what CICT sets in the Console stays - cleared here
        execute("UPDATE institutions SET reopened_until = '' WHERE id = ?", (hnlu,))
        assert query("SELECT COUNT(*) AS n FROM outbox", one=True)["n"] == 0
    init_db(app)
    with app.app_context():
        assert query("SELECT reopened_until FROM institutions WHERE id = ?", (hnlu,), one=True)["reopened_until"] == ""


def test_open_for_it_alone_up_to_its_moment(monkeypatch):
    from kts import heis as HEI
    from kts.db import all_settings
    hnlu = {"ref": REF, "state": STATE, "status": "accepted", "reopened_until": UNTIL}
    other = {"ref": OTHER, "state": STATE, "status": "accepted", "reopened_until": ""}
    app = make_app(ADMIN_PASSWORD=None)
    with app.app_context():
        settings = dict(all_settings(), **CLOSED)
        for moment, opened in (("2026-12-15T17:00:00", (True, True)), ("2026-12-17T16:00:00", (True, False)),
                               ("2026-12-19T17:00:00", (True, False)), ("2026-12-19T17:01:00", (False, False))):
            _at(monkeypatch, moment)
            assert (HEI.listed_open(hnlu, settings), HEI.listed_open(other, settings)) == opened, moment
        assert HEI.listed_until(settings) == "2026-12-15T17:00" and HEI.listed_until(settings, hnlu) == UNTIL
        assert HEI.listed_until(settings, other) == "2026-12-15T17:00"
        assert HEI.listed_until_words(settings, hnlu) == "19 December 2026, 5:00 PM"
        assert HEI.listed_until_words(settings) == "15 December 2026, 5:00 PM"
        # an earlier moment of its own does not close it before the others
        assert HEI.listed_until(settings, dict(hnlu, reopened_until="2026-12-10T17:00")) == "2026-12-15T17:00"
        # not for an institution off the lists, or not accepted
        _at(monkeypatch, "2026-12-18T12:00:00")
        assert not HEI.listed_open(dict(hnlu, ref="KTS5-HEI-99999"), settings)
        assert not HEI.listed_open(dict(hnlu, status="declined"), settings)
        assert HEI.reopened_until(dict(hnlu, reopened_until="soon")) == "" and HEI.reopened_until({"ref": REF}) == ""
        assert HEI.reopened_until(None) == ""


def test_its_coordinator_selects_the_student(monkeypatch):
    app = _portal()
    inst, coord, token = _live(app, state=STATE, ref=REF, **CLOSED)
    _at(monkeypatch, "2026-12-18T11:00:00")
    page = coord.get("/institution").get_data(as_text=True)
    assert "The nomination is closed for your institution" in page      # not reopened yet
    _sql(app, "UPDATE institutions SET reopened_until = ? WHERE id = ?", (UNTIL, inst["id"]))
    page = coord.get("/institution").get_data(as_text=True)
    assert "The nomination is closed for your institution" not in page and "19 December 2026, 5:00 PM" in page
    page = coord.post("/institution/winner", data={"_csrf": token, "action": "enter", "name": "Raipur Scholar",
                                                   "email": "scholar@hnlu.example", "mobile": "9000000404", "lang": "hi"},
                      follow_redirects=True).get_data(as_text=True)
    assert "Raipur Scholar is selected and informed by e-mail" in page
    _at(monkeypatch, "2026-12-19T17:01:00")
    page = coord.get("/institution").get_data(as_text=True)
    assert "The nomination is closed for your institution" in page


def test_the_console_sets_and_clears_it(monkeypatch):
    app = _closed(_paused(monkeypatch, AFTER))
    hnlu = _institution(app, NAME, REF, state=STATE, coord="coord@hnlu.example")
    admin = _staff(app, "admin@tests.example", role="admin")
    page = admin.get(f"/console/institutions/{hnlu}/edit").get_data(as_text=True)
    assert 'id="reopen-nomination"' in page
    assert "The nomination closed for the institutions of the lists on 15 December 2026, 5:00 PM" in page
    page = admin.post(f"/console/institutions/{hnlu}/reopen", data={"_csrf": _token(admin), "until": UNTIL},
                      follow_redirects=True).get_data(as_text=True)
    assert "the nomination is open again for it up to 19 December 2026, 5:00 PM IST." in page
    assert "Reopened up to 19 December 2026, 5:00 PM IST: its Institutional Coordinator selects the student" in page
    assert f'value="{UNTIL}"' in page
    assert _sql(app, "SELECT reopened_until FROM institutions WHERE id = ?", (hnlu,))[0][0] == UNTIL
    assert _sql(app, "SELECT COUNT(*) FROM audit_log WHERE action = 'nomination_reopened' AND entity_id = ?", (hnlu,))[0][0] == 1
    # not a moment: nothing changes
    page = admin.post(f"/console/institutions/{hnlu}/reopen", data={"_csrf": _token(admin), "until": "tomorrow"},
                      follow_redirects=True).get_data(as_text=True)
    assert "Give the moment as a date and a time" in page
    assert _sql(app, "SELECT reopened_until FROM institutions WHERE id = ?", (hnlu,))[0][0] == UNTIL
    # cleared: closed with the others
    page = admin.post(f"/console/institutions/{hnlu}/reopen", data={"_csrf": _token(admin), "until": ""},
                      follow_redirects=True).get_data(as_text=True)
    assert "the nomination closes for it with the other institutions of the lists" in page
    assert _sql(app, "SELECT reopened_until FROM institutions WHERE id = ?", (hnlu,))[0][0] == ""
    assert _sql(app, "SELECT COUNT(*) FROM outbox")[0][0] == 0


def test_not_for_an_institution_off_the_lists_nor_by_a_nodal_officer(monkeypatch):
    app = _closed(_paused(monkeypatch, AFTER))
    off = _institution(app, "Off College", "KTS5-HEI-99999", state=STATE)
    hnlu = _institution(app, NAME, REF, state=STATE, coord="coord@hnlu.example")
    admin = _staff(app, "admin@tests.example", role="admin")
    assert 'id="reopen-nomination"' not in admin.get(f"/console/institutions/{off}/edit").get_data(as_text=True)
    page = admin.post(f"/console/institutions/{off}/reopen", data={"_csrf": _token(admin), "until": UNTIL},
                      follow_redirects=True).get_data(as_text=True)
    assert "it is not on the list of the Nodal Officer of its State/UT" in page
    assert _sql(app, "SELECT reopened_until FROM institutions WHERE id = ?", (off,))[0][0] == ""
    officer = _nodal(app, "nodal.cg@tests.example", [STATE])
    assert 'id="reopen-nomination"' not in officer.get(f"/console/institutions/{hnlu}/edit").get_data(as_text=True)
    assert officer.post(f"/console/institutions/{hnlu}/reopen", data={"_csrf": _token(officer), "until": UNTIL}).status_code == 403
    assert _sql(app, "SELECT reopened_until FROM institutions WHERE id = ?", (hnlu,))[0][0] == ""
