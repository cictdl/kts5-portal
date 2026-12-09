"""
Console (1.2.269): CICT corrects the date of birth of an application, within the range of the application form; the candidate
signs in with the corrected date from then on; nothing is mailed; the history keeps the old and the new date. A Nodal Officer
does not see the card and cannot post it.

    python -m pytest tests -q
"""
from conftest import make_app
from test_public_fixes import _staff


def _application(app, dob="2005-03-04", status="selected"):
    from kts.db import execute, utcnow
    from kts.utils import make_app_no
    with app.app_context():
        aid = execute(
            "INSERT INTO applications(full_name, gender, dob, mobile, email, state, college_name, college_state, college_key, pref_lang, "
            "status, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("Trial Student", "M", dob, "9876501234", "trial1@tests.example", "Karnataka", "Trial Law College", "Karnataka",
             "name:trial law|karnataka", "kn", status, utcnow(), utcnow()))
        execute("UPDATE applications SET app_no = ? WHERE id = ?", (make_app_no(aid), aid))
    return aid, make_app_no(aid)


def _correct(client, aid, dob, reason=""):
    with client.session_transaction() as s:
        token = s["_csrf"]
    return client.post(f"/console/applications/{aid}", data={"_csrf": token, "action": "correct_dob", "dob": dob, "reason": reason})


def _dob(app, aid):
    from kts.db import query
    with app.app_context():
        return query("SELECT dob FROM applications WHERE id = ?", (aid,), one=True)["dob"]


def _candidate_signs_in(app, number, dob):
    client = app.test_client()
    client.get("/candidate/login")
    with client.session_transaction() as s:
        token = s["_csrf"]
    r = client.post("/candidate/login", data={"_csrf": token, "app_no": number, "dob": dob, "last4": "1234"})
    return r.status_code == 302 and r.headers["Location"].endswith("/candidate/")


def test_cict_corrects_the_date_of_birth_and_the_candidate_signs_in_with_it():
    app = make_app(ADMIN_PASSWORD=None)
    aid, number = _application(app)
    admin = _staff(app, "admin@tests.example", "admin")
    page = admin.get(f"/console/applications/{aid}").get_data(as_text=True)
    assert "Correct the date of birth" in page and 'min="1985-01-01" max="2012-12-31" value="2005-03-04"' in page
    assert _candidate_signs_in(app, number, "2005-03-04")
    from kts.db import query
    with app.app_context():
        mails = query("SELECT COUNT(*) AS n FROM outbox", one=True)["n"]
    r = _correct(admin, aid, "2004-12-30", "the college wrote the date of the form wrongly")
    assert r.status_code == 302 and _dob(app, aid) == "2004-12-30"
    page = admin.get(f"/console/applications/{aid}").get_data(as_text=True)
    assert f"The date of birth of {number} is now 30 Dec 2004." in page
    assert _candidate_signs_in(app, number, "2004-12-30") and not _candidate_signs_in(app, number, "2005-03-04")
    with app.app_context():
        entry = query("SELECT * FROM audit_log WHERE action = 'application_dob_corrected'", one=True)
        status = query("SELECT status FROM applications WHERE id = ?", (aid,), one=True)["status"]
        assert query("SELECT COUNT(*) AS n FROM outbox", one=True)["n"] == mails
    assert entry["entity_id"] == aid and entry["actor"] == "admin@tests.example"
    assert entry["detail"] == "date of birth corrected from 2005-03-04 to 2004-12-30: the college wrote the date of the form wrongly"
    assert status == "selected"


def test_a_date_outside_the_form_or_not_a_date_changes_nothing():
    app = make_app(ADMIN_PASSWORD=None)
    aid, _number = _application(app)
    admin = _staff(app, "admin@tests.example", "admin")
    for wrong in ("1984-12-31", "2013-01-01", "30-12-2004", "", "2004-02-30"):
        assert _correct(admin, aid, wrong).status_code == 302
        page = admin.get(f"/console/applications/{aid}").get_data(as_text=True)
        assert "Nothing was changed: give a date of birth from 01 Jan 1985 to 31 Dec 2012." in page, wrong
    _correct(admin, aid, "2005-03-04")
    assert "that is the date of birth on the application already" in admin.get(f"/console/applications/{aid}").get_data(as_text=True)
    assert _dob(app, aid) == "2005-03-04"
    from kts.db import query
    with app.app_context():
        assert query("SELECT COUNT(*) AS n FROM audit_log WHERE action = 'application_dob_corrected'", one=True)["n"] == 0


def test_a_nodal_officer_neither_sees_the_card_nor_corrects_the_date():
    app = make_app(ADMIN_PASSWORD=None)
    aid, _number = _application(app)
    officer = _staff(app, "nodal.karnataka@tests.example", "nodal")
    from kts.db import execute
    with app.app_context():
        execute("UPDATE users SET states = ? WHERE email = ?", ("Karnataka", "nodal.karnataka@tests.example"))
    page = officer.get(f"/console/applications/{aid}")
    assert page.status_code == 200 and "Correct the date of birth" not in page.get_data(as_text=True)
    assert _correct(officer, aid, "2004-12-30").status_code == 403
    assert _dob(app, aid) == "2005-03-04"
