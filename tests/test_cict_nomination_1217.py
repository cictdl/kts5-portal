"""
The nomination of an institution of the lists submitted by CICT from the Console, after the last day too (1.2.282). CICT,
17 December 2026: "KTS5-HEI-00147 Saraswati Mahavidyalaya Subhashnagar Ambikapur student name: ... add to the Applications ·
institutions selected by the Nodal Officers".

    python -m pytest tests/test_cict_nomination_1217.py -q
"""
import io

from test_campus import PNG
from test_coordinator_nomination_1105 import empty_limiter  # noqa: F401 - the limiter afresh for each test
from test_listed_nomination_1128 import OFF_LIST
from test_mailq import server  # noqa: F401 - the mail server of the tests
from test_nodal_access import _nodal, _token
from test_pause_pass_1129 import TN, _application, _institution, _paused
from test_public_fixes import _staff
from test_timeline import _sql

AFTER = "2026-12-17T11:00:00"      # the nomination of the lists closed on 15 December 2026, 5:00 PM


def _form(client, token_value, **changes):
    client.get(f"/register?token={token_value}&lang=en")
    with client.session_transaction() as s:
        csrf = s["_csrf"]
        s["_captcha"] = "7"
    form = {
        "_csrf": csrf, "token": token_value, "full_name": "Hari Student", "gender": "M", "dob": "2003-11-12", "category": "General",
        "mobile": "9123400001", "email": "hari@student.example", "state": "Chhattisgarh", "course_level": "Postgraduate",
        "year_of_study": "2nd year", "pref_lang": "hi", "declare_true": "1", "declare_participate": "1", "declare_consent": "1",
        "captcha": "7", "mentor_name": "Dr. K. Mentor", "mentor_designation": "Assistant Professor",
        "mentor_email": "mentor@tests.example", "mentor_phone": "9876012345",
        "photo": (io.BytesIO(PNG), "photo.png"), "idproof": (io.BytesIO(PNG), "id.png"), "nomination": (io.BytesIO(PNG), "nomination.png"),
    }
    form.update(changes)
    return client.post("/register", data=form, content_type="multipart/form-data")


def _one(app, sql, args=()):
    rows = _sql(app, sql, args)
    return rows[0] if rows else None


def test_cict_submits_the_nomination_of_a_listed_institution_after_the_last_day(monkeypatch):
    app = _paused(monkeypatch, AFTER)
    alpha = _institution(app, "Alpha College", TN[0], coord="coord@alpha.example")
    admin = _staff(app, "admin@tests.example", role="admin")
    page = admin.get(f"/console/institutions/{alpha}/edit").get_data(as_text=True)
    assert 'id="cict-nomination"' in page and "Open the registration form for Alpha College" in page
    # the form opens for CICT's staff alone
    r = admin.post(f"/console/institutions/{alpha}/nominate", data={"_csrf": _token(admin)})
    assert r.status_code == 302 and "/register?token=" in r.headers["Location"]
    token_value = r.headers["Location"].split("token=")[1].split("&")[0]
    anybody = app.test_client()
    closed = anybody.get(f"/register?token={token_value}&lang=en").get_data(as_text=True)
    assert 'name="full_name"' not in closed
    assert 'name="full_name"' in admin.get(f"/register?token={token_value}&lang=en").get_data(as_text=True)
    # submitted: bound to the institution as its nomination, no mail
    r = _form(admin, token_value)
    assert r.status_code == 302, r.get_data(as_text=True)[:2000]
    app_id, app_no, status, inst_id = _one(app, "SELECT id, app_no, status, institution_id FROM applications WHERE email = ?",
                                           ("hari@student.example",))
    assert status == "submitted" and inst_id == alpha and app_no.startswith("KTS5-2026-")
    assert _one(app, "SELECT application_id FROM institutions WHERE id = ?", (alpha,))[0] == app_id
    assert _sql(app, "SELECT COUNT(*) FROM outbox")[0][0] == 0
    assert _one(app, "SELECT action FROM audit_log WHERE action = 'nomination_submitted_by_cict' AND entity_id = ?", (alpha,))
    # among the Applications · institutions selected by the Nodal Officers, and in the batch of the SEP orientation mail
    listed = admin.get("/console/applications/selected-institutions").get_data(as_text=True)
    assert app_no in listed and "Hari Student" in listed
    with app.app_context():
        from kts import sepmail
        assert "hari@student.example" in [p for b in sepmail.batches() for p in b["people"]]
    # the institution has its nomination now: the card says so, and the form does not open again
    page = admin.get(f"/console/institutions/{alpha}/edit").get_data(as_text=True)
    assert f"It has a nomination already: {app_no} (submitted)." in page
    r = admin.post(f"/console/institutions/{alpha}/nominate", data={"_csrf": _token(admin)})
    assert r.status_code == 302 and r.headers["Location"].endswith(f"/console/institutions/{alpha}/edit")


def test_what_stands_in_the_way(monkeypatch):
    app = _paused(monkeypatch, AFTER)
    off = _institution(app, "Off College", OFF_LIST)
    declined = _institution(app, "Declined College", TN[1], status="declined")
    gone = _institution(app, "Gone College", TN[2])
    _application(app, gone, "KTS5-2026-000901", "gone@student.example", status="withdrawn")
    admin = _staff(app, "admin@tests.example", role="admin")
    assert 'id="cict-nomination"' not in admin.get(f"/console/institutions/{off}/edit").get_data(as_text=True)
    assert "It is declined, not accepted: accept it first." in admin.get(f"/console/institutions/{declined}/edit").get_data(as_text=True)
    page = admin.get(f"/console/institutions/{gone}/edit").get_data(as_text=True)
    assert "It has a nomination already: KTS5-2026-000901 (withdrawn). Release the withdrawn application on its page first." in page
    for iid in (off, declined, gone):
        r = admin.post(f"/console/institutions/{iid}/nominate", data={"_csrf": _token(admin)})
        assert r.status_code == 302 and "/register" not in r.headers["Location"]
    assert _sql(app, "SELECT COUNT(*) FROM institutions WHERE reg_token IS NOT NULL")[0][0] == 0


def test_a_nodal_officer_does_not(monkeypatch):
    app = _paused(monkeypatch, AFTER)
    alpha = _institution(app, "Alpha College", TN[0])
    officer = _nodal(app, "nodal.tn@tests.example", ["Tamil Nadu"])
    assert 'id="cict-nomination"' not in officer.get(f"/console/institutions/{alpha}/edit").get_data(as_text=True)
    assert officer.post(f"/console/institutions/{alpha}/nominate", data={"_csrf": _token(officer)}).status_code == 403
    _sql(app, "UPDATE institutions SET reg_token = 'tok-alpha' WHERE id = ?", (alpha,))
    assert 'name="full_name"' not in officer.get("/register?token=tok-alpha&lang=en").get_data(as_text=True)
