"""
The orientation guidelines of the Students' Engagement Programme, one mail for each State/UT (1.2.281). CICT, 15 December 2026: "send
emails the following content to the nominated students, their respective Institutional Coordinators, and the Nodal Officer of the
respective state with BCC to Director, CICT; Registrar, CICT and Dr. R. Akilan. Send batch wise to state wise. before sending the
emails show me first"; "yes go ahead, one mail per state"; "ensure all nominated students on the Nodal officer list should be send the
email".

    python -m pytest tests/test_sep_mail_1215.py -q
"""
import json
from pathlib import Path

import pytest

from test_listed_nomination_1128 import OFF_LIST
from test_mailq import server  # noqa: F401 - the mail server of the tests
from test_nodal_access import _nodal, _token
from test_pause_pass_1129 import TN, _application, _institution, _paused, _run
from test_public_fixes import _staff
from test_timeline import _sql

ROOT = Path(__file__).resolve().parents[1]
KL = next(one["refs"] for one in json.loads((ROOT / "data" / "selected_lists.json").read_text(encoding="utf-8"))["lists"]
          if one["states"][0] == "Kerala")
CICT = ["director@cict.in", "registrar@cict.in", "akilan.r@cict.in"]
SUBJECT = "KTS 5.0 Students' Engagement Programme: Orientation guidelines and step-by-step instructions for nominated students"


@pytest.fixture
def sent(monkeypatch, server):  # noqa: F811
    """What the mail server of the tests is handed: To, Bcc and subject of each mail."""
    got = []
    plain = server.send_message

    def send_message(self, msg):
        plain(self, msg)
        got.append({"to": msg["To"], "bcc": msg["Bcc"], "subject": msg["Subject"], "text": msg.get_content()})

    monkeypatch.setattr(server, "send_message", send_message)
    return got


def _portal(monkeypatch):
    """
    Tamil Nadu: Alpha (nominated, submitted), Beta (withdrawn), Gamma (verified; its coordinator is also Alpha's), Delta of no list
    (nominated); a Nodal Officer. Kerala: Kappa (nominated; the student's address broken), no Nodal Officer account. Sending
    paused, as on the live portal.
    """
    app = _paused(monkeypatch, "2026-12-15T12:00:00")
    alpha = _institution(app, "Alpha College", TN[0], coord="coord@alpha.example")
    beta = _institution(app, "Beta College", TN[1], coord="coord@beta.example")
    gamma = _institution(app, "Gamma College", TN[2], coord="coord@alpha.example")
    delta = _institution(app, "Delta College", OFF_LIST, coord="coord@delta.example")
    kappa = _institution(app, "Kappa College", KL[0], state="Kerala", coord="coord@kappa.example")
    _application(app, alpha, "KTS5-2026-000801", "arun@student.example", name="Arun Student")
    _application(app, beta, "KTS5-2026-000802", "bala@student.example", status="withdrawn", name="Bala Student")
    _application(app, gamma, "KTS5-2026-000803", "Chitra@Student.example", status="verified", name="Chitra Student")
    _application(app, delta, "KTS5-2026-000804", "dev@student.example", name="Dev Student")
    _application(app, kappa, "KTS5-2026-000805", "not an address", name="Kavya Student")
    officer = _nodal(app, "nodal.tn@cutn.example", ["Tamil Nadu"])
    return app, officer


def _outbox(app):
    from kts.db import query
    with app.app_context():
        return [dict(r) for r in query("SELECT * FROM outbox ORDER BY id")]


def test_one_batch_for_each_state_with_every_nominated_student(monkeypatch):
    from kts import heis, sepmail
    app, _officer = _portal(monkeypatch)
    with app.app_context():
        batches = sepmail.batches()
        tn, kl = heis.label_of("Tamil Nadu", "en"), heis.label_of("Kerala", "en")
        assert [b["label"] for b in batches] == [kl, tn]          # in the order of Annexure-I
        assert len(sepmail.nominations()) == sum(len(b["rows"]) for b in batches) == 3     # not Beta (withdrawn), not Delta
        k, t = batches
    # Tamil Nadu: To the Nodal Officer, Bcc the students and the coordinators, each once, and the three of CICT
    assert t["to"] == ["nodal.tn@cutn.example"] and [r["institution"] for r in t["rows"]] == ["Alpha College", "Gamma College"]
    assert t["people"] == ["arun@student.example", "coord@alpha.example", "chitra@student.example"]
    assert t["parts"] == [t["people"] + CICT] and t["skipped"] == [] and t["mails"] == [] and t["recipients"] == 7
    # Kerala: no Nodal Officer account - To the Registrar, who is not in Bcc again; the broken address named, not lost
    assert k["to"] == ["registrar@cict.in"] and k["parts"] == [["coord@kappa.example", "director@cict.in", "akilan.r@cict.in"]]
    assert [(s["who"], s["name"], s["address"]) for s in k["skipped"]] == [("student", "Kavya Student", "not an address")]


def test_a_state_of_no_row_of_annexure_i_has_a_batch_of_its_own(monkeypatch):
    from kts import heis, sepmail
    app, _officer = _portal(monkeypatch)
    monkeypatch.setattr(heis, "nodal_heis", lambda: [h for h in json.loads((ROOT / "data" / "nodal_heis.json").read_text(
        encoding="utf-8")) if h["state"] != "Kerala"])
    with app.app_context():
        batches = sepmail.batches()
    assert [b["label"] for b in batches][-1] == "Kerala" and sum(len(b["rows"]) for b in batches) == 3


def test_a_big_state_goes_in_parts_each_with_cict(monkeypatch):
    from kts import sepmail
    app, _officer = _portal(monkeypatch)
    monkeypatch.setattr(sepmail, "MAX_ADDRESSES", 6)      # 1 in To, 3 of CICT: two students or coordinators in a mail
    with app.app_context():
        t = sepmail.batches()[1]
    assert t["parts"] == [["arun@student.example", "coord@alpha.example"] + CICT, ["chitra@student.example"] + CICT]


def test_the_page_shows_everything_first_and_sends_only_by_the_button(monkeypatch, sent):
    from kts import heis
    app, officer = _portal(monkeypatch)
    with app.app_context():
        tn = heis.label_of("Tamil Nadu", "en")
    admin = _staff(app, "admin@tests.example", role="admin")
    page = admin.get("/console/sep-mail").get_data(as_text=True)
    for seen in ("Alpha College", "arun@student.example", "coord@alpha.example", "Chitra Student", "Test nodal",
                 "nodal.tn@cutn.example", "Kavya Student", "not an address", "director@cict.in", "akilan.r@cict.in",
                 "Step 7: Stipend Disbursement", f"Send to {tn} now", "every one"):
        assert seen in page, seen
    assert "Bala Student" not in page and "Dev Student" not in page and _outbox(app) == []
    assert officer.get("/console/sep-mail").status_code == 403     # a Nodal Officer does not send it
    r = admin.post("/console/sep-mail", data={"_csrf": _token(admin), "state": "Tamil Nadu", "action": "all"})
    assert r.status_code == 302
    rows = _outbox(app)
    assert [(m["to_addr"], m["subject"], m["priority"], m["status"]) for m in rows] == [
        ("nodal.tn@cutn.example", f"{SUBJECT} - {tn}", 0, "queued")]
    assert rows[0]["bcc"] == "arun@student.example, coord@alpha.example, chitra@student.example, " + ", ".join(CICT)
    assert rows[0]["body"].startswith("KASHI TAMIL SANGAMAM 5.0 STUDENTS' ENGAGEMENT PROGRAMME\n") and "With regards" not in rows[0]["body"]
    # sending is paused: it goes all the same, with its Bcc
    assert _run(app)["sent"] == 1
    assert sent == [{"to": "nodal.tn@cutn.example", "bcc": rows[0]["bcc"], "subject": f"{SUBJECT} - {tn}", "text": rows[0]["body"]}]
    # not twice by mistake; again only when asked
    admin.post("/console/sep-mail", data={"_csrf": _token(admin), "state": "Tamil Nadu", "action": "all"})
    assert len(_outbox(app)) == 1
    admin.post("/console/sep-mail", data={"_csrf": _token(admin), "state": "Tamil Nadu", "action": "all", "again": "1"})
    assert len(_outbox(app)) == 2
    outbox = admin.get("/console/outbox").get_data(as_text=True)
    assert "+ 6 Bcc" in outbox


def test_a_student_nominated_later_has_it_through_the_new_ones(monkeypatch, sent):
    from kts import heis
    app, _officer = _portal(monkeypatch)
    with app.app_context():
        tn = heis.label_of("Tamil Nadu", "en")
    admin = _staff(app, "admin@tests.example", role="admin")
    admin.post("/console/sep-mail", data={"_csrf": _token(admin), "state": "Tamil Nadu", "action": "all"})
    assert _run(app)["sent"] == 1
    late = _institution(app, "Eta College", TN[3], coord="coord@eta.example")
    _application(app, late, "KTS5-2026-000806", "esha@student.example", name="Esha Student")
    page = admin.get("/console/sep-mail").get_data(as_text=True)
    assert "esha@student.example, coord@eta.example" in page and "Send to the 2 new one(s) of " + tn in page
    admin.post("/console/sep-mail", data={"_csrf": _token(admin), "state": "Tamil Nadu", "action": "new"})
    rows = _outbox(app)
    assert len(rows) == 2 and rows[1]["bcc"] == "esha@student.example, coord@eta.example, " + ", ".join(CICT)
    assert _run(app)["sent"] == 1 and sent[-1]["bcc"] == rows[1]["bcc"]
    # nobody new now
    assert "new one(s) of" not in admin.get("/console/sep-mail").get_data(as_text=True)
    admin.post("/console/sep-mail", data={"_csrf": _token(admin), "state": "Tamil Nadu", "action": "new"})
    assert len(_outbox(app)) == 2


def test_an_address_the_server_refuses_is_named(monkeypatch, server):  # noqa: F811
    from kts import heis
    app, _officer = _portal(monkeypatch)
    monkeypatch.setattr(server, "send_message", lambda self, msg: {"arun@student.example": (550, b"no such user")})
    admin = _staff(app, "admin@tests.example", role="admin")
    admin.post("/console/sep-mail", data={"_csrf": _token(admin), "state": "Tamil Nadu", "action": "all"})
    assert _run(app)["sent"] == 1
    assert _outbox(app)[0]["error"] == "refused: arun@student.example"
    page = admin.get("/console/sep-mail").get_data(as_text=True)
    with app.app_context():
        assert "Refused by the mail server" in page and heis.label_of("Tamil Nadu", "en") in page
