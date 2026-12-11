"""
A reminder to the institutions of the lists of the Nodal Officers that have not yet nominated a student (1.2.267). CICT, 8 December
2026: "send emails to the 379 Institutions selected by the Nodal Officers that have not yet nominated a student from the portal.
before sending show me the mail"; shown the mail: "Approve a shorter version", "Coordinator + Head copy".

To the Institutional Coordinator, the Head of the Institution in copy, from the Console's page of the progress (CICT's staff only),
at most once a day to an institution, up to the day of the lists (15 December 2026, 5:00 PM); the mails go while sending is paused
too, each only while the institution has still not nominated.

    python -m pytest tests/test_listed_reminder_1208.py -q
"""
import json

from test_campus import _mails
from test_coordinator_nomination_1105 import empty_limiter  # noqa: F401 - the limiter afresh for each test
from test_dates_hidden_1122 import _at
from test_listed_nomination_1128 import OFF_LIST
from test_mailq import server  # noqa: F401 - the mail server of the tests
from test_nodal_access import _nodal, _token
from test_pause_pass_1129 import TN, _application, _institution, _paused, _run, _selected
from test_public_fixes import _staff
from test_timeline import _sql

NOW = "2026-12-08T10:30:00"
UNTIL = "15 December 2026, 5:00 PM"
SUBJECT = "KTS 5.0: nominate your student by 15 December 2026, 5:00 PM – {name} ({ref})"
REFS = sorted(TN)
BODY = """Dear Dr. Coordinator,

Alpha College ({ref}) is on the list of institutions selected by the Nodal Officer of Tamil Nadu for Kashi Tamil Sangamam 5.0 – Thirukkural Payilvom, and has not yet nominated a student.

Please assess your students, select one and submit the nomination on the institution's page on or before 15 December 2026, 5:00 PM (IST):
http://localhost:8905/institution/login
(sign in with this e-mail address and the coordinator's mobile number)

Questions: http://localhost:8905/contact

Central Institute of Classical Tamil, Chennai"""


def _colleges(app):
    """Five institutions of Tamil Nadu and one of Kerala: nothing done; a student selected; nominated; of no list; declined; and
    one of the three of the lists that are not reminded."""
    alpha = _institution(app, "Alpha College", REFS[0], coord="alpha@inst.example")
    beta = _institution(app, "Beta College", REFS[1], coord="beta@inst.example")
    gamma = _institution(app, "Gamma College", REFS[2], coord="gamma@inst.example")
    delta = _institution(app, "Delta College", OFF_LIST, coord="delta@inst.example")
    epsilon = _institution(app, "Epsilon College", REFS[3], coord="epsilon@inst.example", status="declined")
    zeta = _institution(app, "Zeta College", "KTS5-HEI-08826", state="Kerala", coord="zeta@inst.example")
    with app.app_context():      # as on the live portal since 1.2.216: no sign-in code is mailed to an institution
        from kts.db import set_setting
        set_setting("inst.code_mail", "0")
    _sql(app, "UPDATE institutions SET head_email = 'head.alpha@inst.example' WHERE id = ?", (alpha,))
    _sql(app, "UPDATE institutions SET head_email = 'beta@inst.example' WHERE id = ?", (beta,))      # the Head is the coordinator
    _selected(app, beta, name="Bala Student", email="bala@student.example")
    _selected(app, gamma)
    _application(app, gamma, "KTS5-2026-000901", "arun@student.example")
    return alpha, beta, gamma, delta, epsilon, zeta


def _listed(app):
    return [m for m in _mails(app) if m["subject"].startswith("KTS 5.0: nominate your student by ")]


def test_who_is_reminded_and_up_to_when(monkeypatch):
    from kts import progress
    app = _paused(monkeypatch, NOW)
    alpha, beta, *_rest = _colleges(app)
    with app.app_context():
        from kts import heis
        assert "KTS5-HEI-08826" in heis.selected_lists()["Kerala"]      # of a list, and not reminded all the same
        assert [r["id"] for r in progress.listed_pending()] == [alpha, beta]
        assert sorted(progress.LISTED_SKIP) == ["KTS5-HEI-08716", "KTS5-HEI-08717", "KTS5-HEI-08826"]
        card = progress.listed_card()
        assert (card["pending"], card["today"], card["due"], card["sent"], card["until"]) == (2, 0, 2, 0, UNTIL)
        _at(monkeypatch, "2026-12-15T17:00:00")
        assert len(progress.listed_pending()) == 2
        _at(monkeypatch, "2026-12-15T17:01:00")      # the day of the lists has passed: nobody, no card, no mail
        assert progress.listed_pending() == [] and progress.listed_card() is None and progress.remind_listed(None) == (0, 0)
    assert _listed(app) == []


def test_the_mail_to_the_coordinator_and_the_copy_to_the_head(monkeypatch):
    from kts import progress
    app = _paused(monkeypatch, NOW)
    alpha, beta, *_rest = _colleges(app)
    with app.app_context():
        rows = {r["id"]: r for r in progress.listed_pending()}
        first, copy = progress.listed_mails(rows[alpha])
        assert first == ("alpha@inst.example", SUBJECT.format(name="Alpha College", ref=REFS[0]), BODY.format(ref=REFS[0]))
        assert copy[:2] == ("head.alpha@inst.example", first[1])
        assert copy[2] == ("Dear Dr. Head,\n\nFor your information: the reminder below has gone to the Institutional Coordinator of Alpha "
                           "College, Dr. Coordinator.\n\n" + "-" * 60 + "\n\n" + first[2])
        # a student is selected: the mail names the student and asks for the nomination; one mail where the Head is the coordinator
        (only,) = progress.listed_mails(rows[beta])
        assert only[0] == "beta@inst.example" and only[1] == SUBJECT.format(name="Beta College", ref=REFS[1])
        assert ("Thirukkural Payilvom, and has selected Bala Student but has not yet submitted the nomination.\n\n"
                "Please submit the nomination of Bala Student on the institution's page on or before 15 December 2026, 5:00 PM (IST):\n"
                "http://localhost:8905/institution/login\n") in only[2] and "assess your students" not in only[2]
        # the mail as the Console shows it, with the places of the names
        card = progress.listed_card()
        assert card["subject"] == SUBJECT.format(name="[Name of the institution]", ref="[KTS5-HEI-number]")
        assert card["body"].startswith("Dear [Institutional Coordinator],\n\n[Name of the institution] ([KTS5-HEI-number]) is on the list of "
                                       "institutions selected by the Nodal Officer of [State/UT] for Kashi Tamil Sangamam 5.0")
        assert "\n\nPlease assess your students, select one and submit the nomination on the institution's page on or before" in card["body"]
        # while the sign-in codes of the institutions are mailed (inst.code_mail), the mail says so
        from kts.db import set_setting
        set_setting("inst.code_mail", "1")
        assert "\n(sign in with this e-mail address: a code is mailed to it)\n" in progress.listed_mails(rows[alpha])[0][2]


def test_once_a_day_and_while_sending_is_paused(server, monkeypatch):  # noqa: F811
    from kts import mailq, progress
    app = _paused(monkeypatch, NOW)
    alpha, beta, gamma, *_rest = _colleges(app)
    with app.app_context():
        assert progress.remind_listed(None) == (2, 3)      # two institutions; three mails: Alpha's Head has an address of his own
        assert progress.remind_listed(None) == (0, 0)      # once a day
        card = progress.listed_card()
        assert (card["pending"], card["today"], card["due"], card["sent"]) == (2, 2, 0, 2)
        assert mailq.LISTED == progress.LISTED_SUBJECT
    queued = _listed(app)
    assert [(m["to_addr"], m["priority"], m["status"]) for m in queued] == [
        ("alpha@inst.example", 0, "queued"), ("head.alpha@inst.example", 0, "queued"), ("beta@inst.example", 0, "queued")]
    # a mail of a list of the old days waits for "Resume sending"; these three go although sending is paused
    old = _sql(app, "INSERT INTO outbox(to_addr, subject, body, status, created_at, priority) VALUES('x@inst.example', "
                    "'Reminder – KTS 5.0: select your student', 'Body', 'queued', '2026-11-27T05:00:00+00:00', 1) RETURNING id")[0][0]
    # Beta nominates before its mail leaves: that mail does not go
    _application(app, beta, "KTS5-2026-000902", "bala@student.example")
    assert _run(app)["sent"] == 2 and sorted(server.sent) == ["alpha@inst.example", "head.alpha@inst.example"]
    status = {m["to_addr"]: m["status"] for m in _listed(app)}
    assert status == {"alpha@inst.example": "sent", "head.alpha@inst.example": "sent", "beta@inst.example": "queued"}
    assert _sql(app, "SELECT status FROM outbox WHERE id = ?", (old,))[0][0] == "queued"
    # the next day: again to the institution that has still not nominated - Alpha - and to no other
    _at(monkeypatch, "2026-12-09T09:00:00")
    with app.app_context():
        assert progress.remind_listed(None) == (1, 2)
    assert _run(app)["sent"] == 2 and sorted(server.sent) == ["alpha@inst.example", "alpha@inst.example", "head.alpha@inst.example",
                                                                 "head.alpha@inst.example"]
    # after the day of the lists a mail that still waits does not go; nor to an address that is no longer the institution's
    _at(monkeypatch, "2026-12-10T10:00:00")
    with app.app_context():
        assert progress.remind_listed(None) == (1, 2)
    _sql(app, "UPDATE institutions SET head_email = 'new.head@inst.example' WHERE id = ?", (alpha,))
    assert _run(app)["sent"] == 1 and server.sent.count("alpha@inst.example") == 3 and server.sent.count("head.alpha@inst.example") == 2
    _at(monkeypatch, "2026-12-15T17:01:00")
    assert _run(app)["waiting"] == "paused"


def test_the_card_and_the_button_of_the_console(monkeypatch):
    from kts.db import query
    app = _paused(monkeypatch, NOW)
    _colleges(app)
    admin = _staff(app, "admin@tests.example", role="admin")
    page = admin.get("/console/progress").get_data(as_text=True)
    assert '<div class="card" id="listed-reminder"' in page
    card = page[page.index('<div class="card" id="listed-reminder"'):]
    card = card[:card.index("</div>\n", card.index("</form>"))]
    assert "<b>2</b> institution(s) of the lists have not yet nominated a student; the nomination is open for them until <b>15 December 2026, 5:00 PM</b> (IST)." in card
    assert "0 of them have had this reminder today." in card and "<b>Subject:</b> KTS 5.0: nominate your student by 15 December 2026, 5:00 PM – [Name of the institution] ([KTS5-HEI-number])" in card
    assert "Dear [Institutional Coordinator]," in card and "(sign in with this e-mail address and the coordinator&#39;s mobile number)" in card
    assert '<input type="hidden" name="action" value="remind_listed">' in card and "✉ Mail the reminder to the 2 institution(s) now</button>" in card
    assert " disabled" not in card and "Remind the" in page      # the reminder to the institutions that are behind, as before
    assert _listed(app) == []      # nothing goes with the page: only when the button is pressed
    r = admin.post("/console/progress", data={"_csrf": _token(admin), "action": "remind_listed"})
    assert r.status_code == 302 and r.headers["Location"].endswith("/console/progress")
    after = admin.get("/console/progress").get_data(as_text=True)
    assert "The reminder is queued to 2 institution(s) of the Nodal Officers’ lists that have not yet nominated (3 mail(s): the coordinator, and the Head of the Institution in copy)." in after
    assert "2 of them have had this reminder today; 2 institution(s) in all so far." in after and "to the 0 institution(s) now</button>" in after
    assert '<button class="btn sm" disabled data-confirm="Mail the reminder now to the 0 institution(s)' in after
    assert len(_listed(app)) == 3
    with app.app_context():
        detail = json.loads(query("SELECT detail FROM audit_log WHERE action = 'listed_institutions_reminded'", one=True)["detail"])
    assert detail == {"count": 2, "mails": 3}
    # pressed again the same day: nothing more
    admin.post("/console/progress", data={"_csrf": _token(admin), "action": "remind_listed"})
    assert "No reminder queued: no institution of the lists is without a nomination, each has had the reminder today" in admin.get("/console/progress").get_data(as_text=True)
    assert len(_listed(app)) == 3
    # a Nodal Officer: no card, and the button is not theirs
    officer = _nodal(app, "nodal.tn@tests.example", ["Tamil Nadu"])
    mine = officer.get("/console/progress").get_data(as_text=True)
    assert 'id="listed-reminder"' not in mine
    assert officer.post("/console/progress", data={"_csrf": _token(officer), "action": "remind_listed"}).status_code == 403
    # after the day of the lists: no card
    _at(monkeypatch, "2026-12-15T17:01:00")
    assert 'id="listed-reminder"' not in admin.get("/console/progress").get_data(as_text=True)


def test_the_setting_of_the_pause_names_the_reminder():
    from kts.admin import SETTING_GROUPS
    labels = {k: label for _group, items in SETTING_GROUPS for k, label, _kind in items}
    assert "also the reminder to the institutions of the Nodal Officers’ lists that have not yet nominated (Progress)" in labels["mail.pause_pass"]
