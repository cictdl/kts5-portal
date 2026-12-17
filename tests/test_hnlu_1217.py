"""
Hidayatullah National Law University, Raipur on the list of the Nodal Officer of Chhattisgarh (1.2.283). CICT, 17 December 2026:
"Hidayatullah National Law University Raipur, Chhattisgarh i want add new student". KTS5-HEI-08656, one of the five of Chhattisgarh
that were not among the 20 of the list of 26 November 2026 (tests/test_cg_list_1126.py), is now the 22nd institution of the list
(994 on the lists); CICT's staff submit its nomination from the Console (1.2.282, tests/test_cict_nomination_1217.py).

    python -m pytest tests/test_hnlu_1217.py -q
"""
import json

from conftest import ROOT, make_app
from test_cict_nomination_1217 import AFTER, _form, _one
from test_coordinator_nomination_1105 import empty_limiter  # noqa: F401 - the limiter afresh for each test
from test_mailq import server  # noqa: F401 - the mail server of the tests
from test_nodal_access import _token
from test_pause_pass_1129 import _institution, _paused
from test_public_fixes import _staff
from test_timeline import _sql

REF = "KTS5-HEI-08656"
STATE = "Chhattisgarh"
NAME = "Hidayatullah National Law University"


def test_on_the_list_of_chhattisgarh():
    lists = json.loads((ROOT / "data" / "selected_lists.json").read_text(encoding="utf-8"))
    (cg,) = [one for one in lists["lists"] if one["states"] == [STATE]]
    assert len(cg["refs"]) == 22 and cg["refs"][-1] == REF and cg["refs"][-2] == "KTS5-HEI-00147" and lists["total"] == 994
    assert sum(len(one["refs"]) for one in lists["lists"]) == 994 and sum(one["refs"].count(REF) for one in lists["lists"]) == 1
    assert "also Hidayatullah National Law University, Raipur of Chhattisgarh (KTS5-HEI-08656)" in lists["about"]
    assert lists["date"] == "2026-11-28"
    from kts import heis as HEI
    app = make_app(ADMIN_PASSWORD=None)
    with app.app_context():
        assert HEI.on_list({"ref": REF, "state": STATE}) and not HEI.on_list({"ref": REF, "state": "Madhya Pradesh"})
        assert len(HEI.selected_lists()[STATE]) == 22


def test_cict_submits_its_nomination_from_the_console(monkeypatch):
    app = _paused(monkeypatch, AFTER)
    hnlu = _institution(app, NAME, REF, state=STATE, coord="coord@hnlu.example")
    admin = _staff(app, "admin@tests.example", role="admin")
    page = admin.get(f"/console/institutions/{hnlu}/edit").get_data(as_text=True)
    assert 'id="cict-nomination"' in page and f"Open the registration form for {NAME}" in page
    r = admin.post(f"/console/institutions/{hnlu}/nominate", data={"_csrf": _token(admin)})
    assert r.status_code == 302 and "/register?token=" in r.headers["Location"]
    token_value = r.headers["Location"].split("token=")[1].split("&")[0]
    r = _form(admin, token_value)
    assert r.status_code == 302, r.get_data(as_text=True)[:2000]
    app_id, status, inst_id = _one(app, "SELECT id, status, institution_id FROM applications WHERE email = ?", ("hari@student.example",))
    assert status == "submitted" and inst_id == hnlu
    assert _one(app, "SELECT application_id FROM institutions WHERE id = ?", (hnlu,))[0] == app_id
    assert _sql(app, "SELECT COUNT(*) FROM outbox")[0][0] == 0


def test_not_before_it_is_accepted(monkeypatch):
    app = _paused(monkeypatch, AFTER)
    hnlu = _institution(app, NAME, REF, state=STATE, coord="coord@hnlu.example", status="declined")
    admin = _staff(app, "admin@tests.example", role="admin")
    page = admin.get(f"/console/institutions/{hnlu}/edit").get_data(as_text=True)
    assert "It is declined, not accepted: accept it first." in page
