"""
Release 1.2.270. CICT, 9 December 2026, of Sarswati Mahavidyalaya, Ambikapur, Surguja (KTS5-HEI-00147, Chhattisgarh, "not on the
list") and its application KTS5-2026-000045, withdrawn: "The institute wants to nominate new student as per the advice of the Nodal
offficer of the state. do".

* The institution is on the list of the Nodal Officer of Chhattisgarh (the 21st; 992 institutions on the lists).
* Console, the page of a withdrawn application: "Let the institution nominate another student" - the institution that still holds
  the application is released (its selection and its nomination link cleared); it selects and nominates another student on its
  page while the nomination is open for it; the application stays withdrawn; nothing is mailed; the history keeps a line. CICT's
  staff only, as the withdrawal.

    python -m pytest tests/test_release_institution_1209.py -q
"""
import json

from conftest import ROOT
from test_campus import _mails, _portal
from test_dates_hidden_1122 import _at
from test_listed_nomination_1128 import _live
from test_public_fixes import _staff
from test_timeline import _sql

REF = "KTS5-HEI-00147"
STATE = "Chhattisgarh"


def test_on_the_list_of_chhattisgarh():
    lists = json.loads((ROOT / "data" / "selected_lists.json").read_text(encoding="utf-8"))
    (cg,) = [one for one in lists["lists"] if one["states"] == [STATE]]
    # 22 and 994 since 1.2.283, Hidayatullah National Law University the last of the list (tests/test_hnlu_1217.py)
    assert len(cg["refs"]) == 22 and cg["refs"][-2] == REF and lists["total"] == 994      # 993 since 1.2.271
    assert sum(len(one["refs"]) for one in lists["lists"]) == 994 and sum(one["refs"].count(REF) for one in lists["lists"]) == 1
    assert "also Sarswati Mahavidyalaya, Ambikapur of Chhattisgarh (KTS5-HEI-00147)" in lists["about"] and lists["date"] == "2026-11-28"
    from kts import heis as HEI
    from conftest import make_app
    app = make_app(ADMIN_PASSWORD=None)
    with app.app_context():
        assert HEI.on_list({"ref": REF, "state": STATE}) and not HEI.on_list({"ref": REF, "state": "Madhya Pradesh"})
        assert len(HEI.selected_lists()[STATE]) == 22


def _withdrawn(app, inst, status="withdrawn"):
    """The application of the institution's first student, withdrawn by CICT; the institution still holds it, with its selection."""
    from kts.db import execute, utcnow
    from kts.utils import make_app_no
    with app.app_context():
        sid = execute("INSERT INTO campus_students(institution_id, name, email, mobile, roll_no, course, lang, source, created_at, ip) "
                      "VALUES(?, 'First Student', 'first@tests.example', '9000000101', '', '', 'hi', 'entered', ?, '')", (inst["id"], utcnow()))
        aid = execute("INSERT INTO applications(full_name, gender, dob, mobile, email, state, college_name, college_key, college_state, "
                      "pref_lang, status, institution_id, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      ("First Student", "M", "2004-05-06", "9000000101", "first@tests.example", STATE, inst["name"],
                       "name:first|chhattisgarh", STATE, "hi", status, inst["id"], utcnow(), utcnow()))
        execute("UPDATE applications SET app_no = ? WHERE id = ?", (make_app_no(aid), aid))
        execute("UPDATE institutions SET application_id = ?, winner_id = ?, winner_at = ?, reg_token = 'the-old-link' WHERE id = ?",
                (aid, sid, utcnow(), inst["id"]))
    return aid, make_app_no(aid)


def _release(client, aid, reason=""):
    with client.session_transaction() as s:
        token = s["_csrf"]
    return client.post(f"/console/applications/{aid}", data={"_csrf": token, "action": "release_institution", "reason": reason})


def _held(app, iid):
    return _sql(app, "SELECT application_id, winner_id, reg_token FROM institutions WHERE id = ?", (iid,))[0]


def test_cict_releases_the_institution_and_it_nominates_another_student(monkeypatch):
    app = _portal()
    inst, coord, token = _live(app, state=STATE, ref=REF)
    _at(monkeypatch, "2026-12-09T16:00:00")
    aid, number = _withdrawn(app, inst)
    # held by the withdrawn application, the institution can select nobody
    page = coord.post("/institution/winner", data={"_csrf": token, "action": "enter", "name": "New Student", "email": "new@tests.example",
                                                   "mobile": "9000000202", "lang": "hi"}, follow_redirects=True).get_data(as_text=True)
    assert "The nomination of the selected student is submitted already" in page and _held(app, inst["id"])[0] == aid
    admin = _staff(app, "admin@tests.example", "admin")
    page = admin.get(f"/console/applications/{aid}").get_data(as_text=True)
    assert 'id="release-institution"' in page and "Let the institution nominate another student" in page and REF in page
    assert "open for the institutions on the lists until 15 December 2026, 5:00 PM" in page
    assert f'href="/console/institutions/{inst["id"]}/edit"' in page and "cannot nominate" not in page
    mails = len(_mails(app))
    r = _release(admin, aid, "on the advice of the Nodal Officer")
    assert r.status_code == 302 and _held(app, inst["id"]) == (None, None, None)
    assert _sql(app, "SELECT status FROM applications WHERE id = ?", (aid,)) == [("withdrawn",)] and len(_mails(app)) == mails
    page = admin.get(f"/console/applications/{aid}").get_data(as_text=True)
    assert f"may now select and nominate another student on its page. {number} stays withdrawn." in page
    assert 'id="release-institution"' not in page and "application_institution_released" in page
    assert _sql(app, "SELECT detail FROM audit_log WHERE action = 'institution_released' AND entity_id = ?", (inst["id"],)) == [
        (f"released from the withdrawn application {number}: on the advice of the Nodal Officer",)]
    # the old nomination link is dead; the institution selects another student, who is told as usual
    from kts.campus import registration_token
    with app.app_context():
        assert registration_token("the-old-link") is None
    page = coord.post("/institution/winner", data={"_csrf": token, "action": "enter", "name": "New Student", "email": "new@tests.example",
                                                   "mobile": "9000000202", "lang": "hi"}, follow_redirects=True).get_data(as_text=True)
    assert "New Student is selected" in page
    application_id, winner_id, link = _held(app, inst["id"])
    assert application_id is None and winner_id and link
    assert _sql(app, "SELECT name FROM campus_students WHERE id = ?", (winner_id,)) == [("New Student",)]


def test_only_a_withdrawn_application_held_by_an_institution(monkeypatch):
    app = _portal()
    inst, _coord, _token = _live(app, state=STATE, ref=REF)
    _at(monkeypatch, "2026-12-09T16:00:00")
    aid, _number = _withdrawn(app, inst, status="submitted")
    admin = _staff(app, "admin@tests.example", "admin")
    assert 'id="release-institution"' not in admin.get(f"/console/applications/{aid}").get_data(as_text=True)
    _release(admin, aid)
    assert _held(app, inst["id"])[0] == aid
    assert "an institution is released only from a withdrawn application" in admin.get(f"/console/applications/{aid}").get_data(as_text=True)


def test_the_card_says_why_the_institution_cannot_nominate(monkeypatch):
    app = _portal()
    inst, _coord, _token = _live(app, state=STATE, ref="KTS5-HEI-90001")       # of no list
    _at(monkeypatch, "2026-12-09T16:00:00")
    aid, _number = _withdrawn(app, inst)
    admin = _staff(app, "admin@tests.example", "admin")
    page = admin.get(f"/console/applications/{aid}").get_data(as_text=True)
    assert "It is not on the list of the Nodal Officer of Chhattisgarh: it cannot nominate while it is not." in page
    _sql(app, "UPDATE institutions SET ref = ?, status = 'declined' WHERE id = ?", (REF, inst["id"]))
    page = admin.get(f"/console/applications/{aid}").get_data(as_text=True)
    assert "It is declined on the page Institutions: register it there first, or it cannot nominate." in page
    _sql(app, "UPDATE institutions SET status = 'accepted' WHERE id = ?", (inst["id"],))
    _at(monkeypatch, "2026-12-15T17:01:00")
    page = admin.get(f"/console/applications/{aid}").get_data(as_text=True)
    assert "The nomination is closed for the institutions on the lists: it cannot nominate now." in page


def test_a_nodal_officer_neither_sees_the_card_nor_releases(monkeypatch):
    app = _portal()
    inst, _coord, _token = _live(app, state=STATE, ref=REF)
    _at(monkeypatch, "2026-12-09T16:00:00")
    aid, _number = _withdrawn(app, inst)
    officer = _staff(app, "nodal.cg@tests.example", "nodal")
    _sql(app, "UPDATE users SET states = ? WHERE email = ?", (STATE, "nodal.cg@tests.example"))
    page = officer.get(f"/console/applications/{aid}")
    assert page.status_code == 200 and "Let the institution nominate another student" not in page.get_data(as_text=True)
    assert _release(officer, aid).status_code == 403 and _held(app, inst["id"])[0] == aid
