"""
Console (1.2.273): CICT corrects the e-mail address of an application (CICT, 11 December 2026: "KTS5-2026-000816 how to change the
wrong email"). The mails of the application go to the corrected address from then on; the candidate's sign-in (number, date of
birth, mobile) does not change; nothing is mailed; the history keeps the old and the new address. As on the application form, no
other application that is not withdrawn may have the address. A Nodal Officer does not see the card and cannot post it.

    python -m pytest tests/test_correct_email_1211.py -q
"""
from conftest import make_app
from test_correct_dob_1209 import _application, _candidate_signs_in
from test_public_fixes import _staff


def _correct(client, aid, email, reason=""):
    with client.session_transaction() as s:
        token = s["_csrf"]
    return client.post(f"/console/applications/{aid}", data={"_csrf": token, "action": "correct_email", "email": email, "reason": reason})


def _email(app, aid):
    from kts.db import query
    with app.app_context():
        return query("SELECT email FROM applications WHERE id = ?", (aid,), one=True)["email"]


def _mails(app):
    from kts.db import query
    with app.app_context():
        return query("SELECT COUNT(*) AS n FROM outbox", one=True)["n"]


def test_cict_corrects_the_e_mail_address():
    app = make_app(ADMIN_PASSWORD=None)
    aid, number = _application(app)
    admin = _staff(app, "admin@tests.example", "admin")
    page = admin.get(f"/console/applications/{aid}").get_data(as_text=True)
    assert 'id="correct-email"' in page and "Correct the e-mail address" in page and 'value="trial1@tests.example"' in page
    mails = _mails(app)
    r = _correct(admin, aid, "  Right.Address@Tests.Example ", "a letter missing in the form")
    assert r.status_code == 302 and _email(app, aid) == "right.address@tests.example"
    page = admin.get(f"/console/applications/{aid}").get_data(as_text=True)
    assert f"The e-mail address of {number} is now right.address@tests.example." in page
    assert _candidate_signs_in(app, number, "2005-03-04")                   # the sign-in does not use the e-mail address
    from kts.db import query
    with app.app_context():
        entry = query("SELECT * FROM audit_log WHERE action = 'application_email_corrected'", one=True)
        status = query("SELECT status FROM applications WHERE id = ?", (aid,), one=True)["status"]
    assert _mails(app) == mails                                             # nothing is mailed
    assert entry["entity_id"] == aid and entry["actor"] == "admin@tests.example"
    assert entry["detail"] == "e-mail address corrected from trial1@tests.example to right.address@tests.example: a letter missing in the form"
    assert status == "selected"


def test_a_wrong_or_the_same_or_a_taken_address_changes_nothing():
    app = make_app(ADMIN_PASSWORD=None)
    aid, _number = _application(app)
    admin = _staff(app, "admin@tests.example", "admin")
    for wrong in ("", "no-at-sign.example", "two@@tests.example", "name@host", "a b@tests.example"):
        assert _correct(admin, aid, wrong).status_code == 302
        page = admin.get(f"/console/applications/{aid}").get_data(as_text=True)
        assert "Nothing was changed: give a valid e-mail address." in page, wrong
    _correct(admin, aid, "TRIAL1@tests.example")
    assert "that is the e-mail address on the application already" in admin.get(f"/console/applications/{aid}").get_data(as_text=True)
    # another application that is not withdrawn has it; a withdrawn one does not stop it
    from kts.db import execute
    with app.app_context():
        execute("INSERT INTO applications(full_name, gender, dob, mobile, email, state, college_name, college_state, college_key, pref_lang, "
                "status, created_at, updated_at) VALUES('Other', 'F', '2004-01-01', '9876500000', 'taken@tests.example', 'Kerala', 'X', "
                "'Kerala', 'name:x|kerala', 'ml', 'submitted', '2026-12-01', '2026-12-01')")
        execute("INSERT INTO applications(full_name, gender, dob, mobile, email, state, college_name, college_state, college_key, pref_lang, "
                "status, created_at, updated_at) VALUES('Gone', 'F', '2004-01-01', '9876500001', 'gone@tests.example', 'Kerala', 'X', "
                "'Kerala', 'name:x|kerala', 'ml', 'withdrawn', '2026-12-01', '2026-12-01')")
    _correct(admin, aid, "taken@tests.example")
    page = admin.get(f"/console/applications/{aid}").get_data(as_text=True)
    assert "Nothing was changed: another application that is not withdrawn has that e-mail address." in page
    assert _email(app, aid) == "trial1@tests.example"
    from kts.db import query
    with app.app_context():
        assert query("SELECT COUNT(*) AS n FROM audit_log WHERE action = 'application_email_corrected'", one=True)["n"] == 0
    _correct(admin, aid, "gone@tests.example")
    assert _email(app, aid) == "gone@tests.example"


def test_a_nodal_officer_neither_sees_the_card_nor_corrects_the_address():
    app = make_app(ADMIN_PASSWORD=None)
    aid, _number = _application(app)
    officer = _staff(app, "nodal.karnataka@tests.example", "nodal")
    from kts.db import execute
    with app.app_context():
        execute("UPDATE users SET states = ? WHERE email = ?", ("Karnataka", "nodal.karnataka@tests.example"))
    page = officer.get(f"/console/applications/{aid}")
    assert page.status_code == 200 and "Correct the e-mail address" not in page.get_data(as_text=True)
    assert _correct(officer, aid, "right.address@tests.example").status_code == 403
    assert _email(app, aid) == "trial1@tests.example"
