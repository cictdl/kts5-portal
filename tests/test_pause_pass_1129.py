"""
While sending is paused, the mails of the nomination and of the verification go all the same (1.2.242). CICT, 29 November 2026: "is
email settings is working for the nomination?" - they are made, but with "Sending paused" on in the Console (as since 26 November:
"Only sign in code for all should be sent") they wait in the queue with every other mail. Then: "if it is paused. yes make the
release for nomination mails and other required mails"; asked which others: "Verified mail to student"; of the mails of the
nomination that wait since 26 November: "Send those still valid".

So, with mail.pause_pass on and sending paused, the sender sends - within the limits of the day and of the minute - the mails of the
queue that tell a student "you are selected" and the application number, a coordinator to submit the nomination and that it is
submitted, and a student that the application is verified; each only while what it says still holds. Every other mail waits.

    python -m pytest tests/test_pause_pass_1129.py -q
"""
import json
import re
import smtplib
from datetime import datetime, timedelta, timezone

import pytest

from conftest import ROOT
from test_campus import _mails
from test_coordinator_nomination_1105 import _form, empty_limiter  # noqa: F401 - the limiter afresh for each test
from test_dates_hidden_1122 import _at
from test_listed_nomination_1128 import OFF_LIST, ON_LIST, _live
from test_mailq import _app, server  # noqa: F401 - the mail server of the tests
from test_public_fixes import _staff
from test_reserve_1111 import _insert
from test_timeline import _sql

SMTP = dict(SMTP_HOST="smtp.gmail.com", SMTP_PORT=587, SMTP_USER="kts@cict.in", SMTP_PASSWORD="x", SMTP_FROM="kts@cict.in")
TN = next(one["refs"] for one in json.loads((ROOT / "data" / "selected_lists.json").read_text(encoding="utf-8"))["lists"]
          if one["states"][0] == "Tamil Nadu")
OLD_DAY = "on or before 27 November 2026, 5:00 PM"
NEW_DAY = "on or before 11 December 2026, 5:00 PM"


@pytest.fixture
def texts(monkeypatch, server):  # noqa: F811
    """What the mail server of the tests is handed: (address, text) of each mail it takes."""
    got = []
    plain = server.send_message

    def send_message(self, msg):
        plain(self, msg)
        got.append((msg["To"], msg.get_content()))

    monkeypatch.setattr(server, "send_message", send_message)
    return got


def _later(**more):
    """The clock of the sender: this moment, or some time after it. The sender stamps a mail that it sends with the real time and
    counts its limits from the moment it is given, so that moment is taken when a test asks, not when the tests are collected."""
    return datetime.now(timezone.utc) + timedelta(**more)


def _paused(monkeypatch, moment="2026-11-29T18:00:00", **mail):
    """A portal that sends mail, sending paused in the Console, the nomination over since 27 November 2026, 5:00 PM."""
    from kts.db import set_setting
    app = _app(paused=1, **mail)
    with app.app_context():
        for key, value in {"reg.end": "2026-11-27", "reg.end_time": "17:00"}.items():
            set_setting(key, value)
    _at(monkeypatch, moment)
    return app


def _queue(app, to, subject, body="Body", priority=0, now=False):
    """A mail in the queue, written on 27 November 2026 - or at this moment (`now`), as one written after a mail alike has gone."""
    created = datetime.now(timezone.utc).replace(microsecond=0).isoformat() if now else "2026-11-27T05:00:00+00:00"
    return _sql(app, "INSERT INTO outbox(to_addr, subject, body, status, created_at, priority) VALUES(?, ?, ?, 'queued', ?, ?) "
                     "RETURNING id", (to, subject, body, created, priority))[0][0]


def _status(app, *ids):
    return [_sql(app, "SELECT status FROM outbox WHERE id = ?", (i,))[0][0] for i in ids]


def _institution(app, name, ref, state="Tamil Nadu", coord="coord@inst.example", status="accepted"):
    return _insert(app, name, state, "District", status, ref=ref, coord_email=coord, coord_name="Dr. Coordinator")


def _selected(app, iid, name="Arun Student", email="arun@student.example"):
    sid = _sql(app, "INSERT INTO campus_students(institution_id, name, email, mobile, roll_no, course, lang, source, created_at, ip) "
                    "VALUES(?, ?, ?, '9123456781', '21ENG003', 'B.Sc Physics', 'en', 'entered', '2026-11-27T04:00:00+00:00', '') "
                    "RETURNING id", (iid, name, email))[0][0]
    _sql(app, "UPDATE institutions SET winner_id = ?, winner_at = '2026-11-27T04:00:00+00:00', reg_token = ? WHERE id = ?",
         (sid, f"tok-{iid}", iid))
    return sid


def _application(app, iid, app_no, email, status="submitted", name="Arun Student"):
    aid = _sql(app, "INSERT INTO applications(full_name, gender, dob, mobile, email, state, college_name, college_key, pref_lang, "
                    "created_at, updated_at, institution_id, app_no, status) VALUES(?, 'M', '2004-05-06', ?, ?, 'Tamil Nadu', 'College', ?, "
                    "'en', '2026-11-27T05:00:00+00:00', '2026-11-27T05:00:00+00:00', ?, ?, ?) RETURNING id",
               (name, "98" + app_no[-8:].replace("-", "0"), email, f"name:{app_no}|tn", iid, app_no, status))[0][0]
    _sql(app, "UPDATE institutions SET application_id = ? WHERE id = ?", (aid, iid))
    return aid


def _run(app, moment=None):
    from kts import mailq
    return mailq.run_once(app, moment or _later())


def test_the_mails_of_a_nomination_that_stands_go_and_the_others_wait(server, monkeypatch):  # noqa: F811
    app = _paused(monkeypatch)
    one = _institution(app, "Alpha College", ON_LIST, coord="coord@alpha.example")
    _application(app, one, "KTS5-2026-000701", "arun@student.example")
    two = _institution(app, "Beta College", TN[1], coord="coord@beta.example")
    _application(app, two, "KTS5-2026-000702", "bala@student.example", status="withdrawn", name="Bala Student")
    received = _queue(app, "arun@student.example", "KTS 5.0 application received: KTS5-2026-000701")
    submitted = _queue(app, "coord@alpha.example", "KTS 5.0: the nomination of Arun Student is submitted (KTS5-2026-000701)")
    held = [
        _queue(app, "bala@student.example", "KTS 5.0 application received: KTS5-2026-000702"),                     # withdrawn since
        _queue(app, "coord@beta.example", "KTS 5.0: the nomination of Bala Student is submitted (KTS5-2026-000702)"),
        _queue(app, "other@student.example", "KTS 5.0 application received: KTS5-2026-000701"),                    # not its student
        _queue(app, "nobody@student.example", "KTS 5.0 application received: KTS5-2026-000999"),                   # no such application
        _queue(app, "coord@alpha.example", "Reminder – KTS 5.0: select your student – Alpha College"),               # a reminder
        _queue(app, "officer@nodal.example", "KTS 5.0: applications awaiting your verification", priority=1),      # of a list
        _queue(app, "coord@alpha.example", "KTS 5.0: application of Alpha College received (KTS5-HEI-00045)"),      # of the registration
        # a mail of a list never passes, whatever its subject
        _queue(app, "coord@alpha.example", "KTS 5.0: the nomination of Arun Student is submitted (KTS5-2026-000701)", priority=1),
    ]
    result = _run(app)
    assert result["sent"] == 2 and server.sent == ["arun@student.example", "coord@alpha.example"]
    assert _status(app, received, submitted) == ["sent", "sent"] and set(_status(app, *held)) == {"queued"}
    # nothing more: the sender is paused for the rest
    assert _run(app, _later(minutes=5)) == {"sent": 0, "failed": 0, "retry": 0, "waiting": "paused"}
    assert set(_status(app, *held)) == {"queued"} and len(server.sent) == 2
    # "Resume sending" lets the others go, as before
    from kts.db import set_setting
    with app.app_context():
        set_setting("mail.paused", "0")
    assert _run(app, _later(minutes=10))["sent"] == len(held)


def test_a_mail_of_the_selection_goes_while_the_institution_may_still_nominate(server, texts, monkeypatch):  # noqa: F811
    app = _paused(monkeypatch)
    body = f"Dear student,\n\nYour coordinator submits your nomination on the KTS 5.0 portal {OLD_DAY}. Give the coordinator a photograph."
    # on the list of the Nodal Officer, its student selected, the nomination not submitted: both mails, with the day of the lists
    on = _institution(app, "Alpha College", ON_LIST, coord="coord@alpha.example")
    _selected(app, on)
    a1 = _queue(app, "arun@student.example", "KTS 5.0: you are selected by Alpha College", body)
    a2 = _queue(app, "coord@alpha.example", f"KTS 5.0: submit the nomination of Arun Student ({ON_LIST})", body)
    # on no list: closed since 27 November - its mails wait
    off = _institution(app, "Beta College", OFF_LIST, coord="coord@beta.example")
    _selected(app, off, "Bala Student", "bala@student.example")
    b1 = _queue(app, "bala@student.example", "KTS 5.0: you are selected by Beta College", body)
    b2 = _queue(app, "coord@beta.example", f"KTS 5.0: submit the nomination of Bala Student ({OFF_LIST})", body)
    # on the list, the nomination submitted since: nothing more to ask of the coordinator, and the student has the number
    done = _institution(app, "Gamma College", TN[1], coord="coord@gamma.example")
    _selected(app, done, "Chitra Student", "chitra@student.example")
    _application(app, done, "KTS5-2026-000703", "chitra@student.example", name="Chitra Student")
    c1 = _queue(app, "chitra@student.example", "KTS 5.0: you are selected by Gamma College", body)
    c2 = _queue(app, "coord@gamma.example", f"KTS 5.0: submit the nomination of Chitra Student ({TN[1]})", body)
    # on the list, another student selected since: the mails of the first selection do not hold
    again = _institution(app, "Delta College", TN[2], coord="coord@delta.example")
    _selected(app, again, "Devi Student", "devi@student.example")
    d1 = _queue(app, "earlier@student.example", "KTS 5.0: you are selected by Delta College", body)
    d2 = _queue(app, "coord@delta.example", f"KTS 5.0: submit the nomination of Earlier Student ({TN[2]})", body)
    assert _run(app)["sent"] == 2 and server.sent == ["arun@student.example", "coord@alpha.example"]
    assert _status(app, a1, a2) == ["sent", "sent"] and set(_status(app, b1, b2, c1, c2, d1, d2)) == {"queued"}
    # the two that went give the day of the lists, not the day that has passed; the others are as they were written
    rows = dict(_sql(app, "SELECT id, body FROM outbox"))
    assert NEW_DAY in rows[a1] and NEW_DAY in rows[a2] and OLD_DAY not in rows[a1] + rows[a2]
    assert all(rows[i] == body for i in (b1, b2, c1, c2, d1, d2))
    # ... and so does the text that the mail server was handed
    assert [to for to, _text in texts] == ["arun@student.example", "coord@alpha.example"]
    assert all(NEW_DAY in text and OLD_DAY not in text for _to, text in texts)
    # after 11 December 2026, 5:00 PM no mail of a selection goes: the nomination is closed for all
    e1 = _queue(app, "arun@student.example", "KTS 5.0: you are selected by Alpha College", body, now=True)
    _at(monkeypatch, "2026-12-11T17:01:00")
    assert _run(app, _later(minutes=5))["waiting"] == "paused" and _status(app, e1) == ["queued"]


def test_the_mail_of_the_verification(server, monkeypatch):  # noqa: F811
    app = _paused(monkeypatch)
    one = _institution(app, "Alpha College", ON_LIST)
    aid = _application(app, one, "KTS5-2026-000701", "arun@student.example")
    mail = _queue(app, "arun@student.example", "KTS 5.0: application KTS5-2026-000701 verified")
    assert _run(app)["waiting"] == "paused" and _status(app, mail) == ["queued"]          # not verified (any more)
    _sql(app, "UPDATE applications SET status = 'verified' WHERE id = ?", (aid,))
    assert _run(app, _later(minutes=2))["sent"] == 1 and _status(app, mail) == ["sent"] and server.sent == ["arun@student.example"]


def test_within_the_limits_and_the_newest_of_mails_that_are_alike(server, monkeypatch):  # noqa: F811
    app = _paused(monkeypatch, per_minute=1)
    one = _institution(app, "Alpha College", ON_LIST, coord="coord@alpha.example")
    _application(app, one, "KTS5-2026-000701", "arun@student.example")
    older = _queue(app, "arun@student.example", "KTS 5.0 application received: KTS5-2026-000701")
    newer = _queue(app, "Arun@Student.example", "KTS 5.0 application received: KTS5-2026-000701")
    other = _queue(app, "coord@alpha.example", "KTS 5.0: the nomination of Arun Student is submitted (KTS5-2026-000701)")
    # one a minute: the newest of the two that are alike, then the mail to the coordinator; the older twin waits
    assert _run(app)["sent"] == 1 and _status(app, older, newer, other) == ["queued", "sent", "queued"]
    assert _run(app, _later(seconds=20))["waiting"] == "limit per minute"
    assert _run(app, _later(minutes=2))["sent"] == 1 and _status(app, older, newer, other) == ["queued", "sent", "sent"]
    # the limit of the day holds them too
    from kts.db import set_setting
    with app.app_context():
        set_setting("mail.daily_limit", "2")
    again = _queue(app, "coord@alpha.example", "KTS 5.0: the nomination of Arun Student is submitted (KTS5-2026-000701)", now=True)
    assert _run(app, _later(minutes=5))["waiting"] == "daily limit" and _status(app, again) == ["queued"]


def test_the_switch_of_the_console(server, monkeypatch):  # noqa: F811
    from kts.admin import SETTING_GROUPS
    from kts.db import DEFAULT_SETTINGS, set_setting
    assert DEFAULT_SETTINGS["mail.pause_pass"] == "1" and DEFAULT_SETTINGS["mail.paused"] == "0"
    mail = [key for key, _label, _kind in dict(SETTING_GROUPS)["Mail"]]
    assert mail.index("mail.pause_pass") == mail.index("mail.paused") + 1
    label = {key: (text, kind) for key, text, kind in dict(SETTING_GROUPS)["Mail"]}["mail.pause_pass"]
    assert label[1] == "bool" and label[0].startswith("While sending is paused, these mails still go while they are still valid, within the limits above: ")
    assert "the application is verified" in label[0] and label[0].endswith("the mails of the other kinds wait")
    app = _paused(monkeypatch)
    one = _institution(app, "Alpha College", ON_LIST)
    _application(app, one, "KTS5-2026-000701", "arun@student.example")
    mail = _queue(app, "arun@student.example", "KTS 5.0 application received: KTS5-2026-000701")
    other = _queue(app, "x@y.example", "Reminder – KTS 5.0: select your student – Alpha College")
    # the outbox of the Console says how many go all the same
    admin = _staff(app, "admin@tests.example", "superadmin")
    page = admin.get("/console/outbox").get_data(as_text=True)
    line = re.sub(r"<[^>]+>", "", page[page.index('<span id="pause-pass">'):page.index("</dd>", page.index('<span id="pause-pass">'))])
    assert line == ("the mails of the nomination and of the verification that are still valid go all the same, within the limits (Settings, "
                    "Mail): 1 still to send")
    assert _status(app, mail, other) == ["queued", "queued"]          # reading the page sends nothing and changes nothing
    # switched off: they wait with the others
    with app.app_context():
        set_setting("mail.pause_pass", "0")
    assert _run(app)["waiting"] == "paused" and _status(app, mail, other) == ["queued", "queued"] and server.sent == []
    assert 'id="pause-pass"' not in admin.get("/console/outbox").get_data(as_text=True)
    # switched on again: the mail of the nomination goes, the reminder waits; the page then has none to name
    with app.app_context():
        set_setting("mail.pause_pass", "1")
    assert _run(app, _later(minutes=2))["sent"] == 1 and _status(app, mail, other) == ["sent", "queued"]
    assert "(Settings, Mail): none left to send</span>" in admin.get("/console/outbox").get_data(as_text=True)
    # sending not paused: the line leaves the page
    with app.app_context():
        set_setting("mail.paused", "0")
    assert 'id="pause-pass"' not in admin.get("/console/outbox").get_data(as_text=True)


def test_a_sign_in_code_goes_first_and_past_the_limits_as_before(server, monkeypatch):  # noqa: F811
    app = _paused(monkeypatch, daily_limit=0)
    one = _institution(app, "Alpha College", ON_LIST)
    _application(app, one, "KTS5-2026-000701", "arun@student.example")
    mail = _queue(app, "arun@student.example", "KTS 5.0 application received: KTS5-2026-000701")
    code = _queue(app, "officer@nodal.example", "Your KTS 5.0 portal account", priority=-1)
    result = _run(app)
    assert result["sent"] == 1 and _status(app, code, mail) == ["sent", "queued"] and server.sent == ["officer@nodal.example"]


def test_the_portal_s_own_mails_from_selection_to_nomination(server, monkeypatch):  # noqa: F811
    """End to end, sending paused all the way: an institution of a list selects, nominates, and its student is verified."""
    from kts.db import query, set_setting
    from test_campus import _portal
    app = _portal()
    with app.app_context():
        set_setting("mail.paused", "1")
    inst, coord, token = _live(app)
    _at(monkeypatch, "2026-11-29T18:00:00")
    before = max(m["id"] for m in _mails(app))
    page = coord.post("/institution/winner", data={"_csrf": token, "action": "enter", "name": "Arun Student", "email": "arun@student.example",
                                                    "mobile": "9123456781", "roll_no": "21ENG003", "course": "B.Sc Physics", "lang": "en"},
                      follow_redirects=True).get_data(as_text=True)
    selection = [m for m in _mails(app) if m["id"] > before]
    assert [m["subject"] for m in selection] == [f"KTS 5.0: you are selected by {inst['name']}",
                                                 f"KTS 5.0: submit the nomination of Arun Student ({inst['ref']})"]
    # written for an institution of a list after 27 November: with the day of the lists
    assert all(NEW_DAY in m["body"] and "27 November" not in m["body"] for m in selection)
    app.config.update(SMTP)
    _sql(app, "UPDATE outbox SET status = 'sent' WHERE id <= ?", (before,))      # the mails of the set-up are not looked at here
    assert _run(app)["sent"] == 2 and server.sent == ["arun@student.example", inst["coord_email"]]
    link = re.search(r'href="(https?://[^"]+/register\?token=[A-Za-z0-9_-]+)"', page).group(1)
    _page, data = _form(coord, link)
    assert coord.post("/register", data=data, content_type="multipart/form-data").status_code == 302
    with app.app_context():
        a = query("SELECT * FROM applications", one=True)
    assert _run(app, _later(minutes=2))["sent"] == 2
    assert sorted(server.sent[2:]) == sorted(["arun@student.example", inst["coord_email"]])
    # the Nodal Officer verifies: the student is told, although sending is paused
    admin = _staff(app, "admin@tests.example", "superadmin")
    with admin.session_transaction() as s:
        csrf = s["_csrf"]
    assert admin.post(f"/console/applications/{a['id']}", data={"_csrf": csrf, "action": "verify", "remarks": ""}).status_code in (200, 302)
    last = _mails(app)[-1]
    assert last["subject"] == f"KTS 5.0: application {a['app_no']} verified" and last["status"] == "queued"
    assert _run(app, _later(minutes=4))["sent"] == 1 and server.sent[-1] == "arun@student.example"
    assert [m["status"] for m in _mails(app) if m["id"] > before] == ["sent"] * 5


def test_a_mail_to_a_coordinator_goes_to_the_coordinator_of_today(server, monkeypatch):  # noqa: F811
    """The address of a coordinator corrected in the Console since the mail was written: the mail to the old address does not hold."""
    app = _paused(monkeypatch)
    one = _institution(app, "Alpha College", ON_LIST, coord="old@alpha.example")
    _selected(app, one)
    two = _institution(app, "Beta College", TN[1], coord="old@beta.example")
    _application(app, two, "KTS5-2026-000702", "bala@student.example", name="Bala Student")
    submit = _queue(app, "old@alpha.example", f"KTS 5.0: submit the nomination of Arun Student ({ON_LIST})")
    submitted = _queue(app, "old@beta.example", "KTS 5.0: the nomination of Bala Student is submitted (KTS5-2026-000702)")
    stranger = _queue(app, "stranger@elsewhere.example", "KTS 5.0: the nomination of Bala Student is submitted (KTS5-2026-000702)")
    _sql(app, "UPDATE institutions SET coord_email = ' New@Alpha.example ' WHERE id = ?", (one,))
    _sql(app, "UPDATE institutions SET coord_email = ' New@Beta.example ' WHERE id = ?", (two,))
    assert _run(app)["waiting"] == "paused" and set(_status(app, submit, submitted, stranger)) == {"queued"} and server.sent == []
    # written to the address of today (in whatever letters the Console holds it): they go
    now = [_queue(app, "new@alpha.example", f"KTS 5.0: submit the nomination of Arun Student ({ON_LIST})"),
           _queue(app, "new@beta.example", "KTS 5.0: the nomination of Bala Student is submitted (KTS5-2026-000702)")]
    assert _run(app, _later(minutes=2))["sent"] == 2 and server.sent == ["new@alpha.example", "new@beta.example"]
    assert _status(app, *now) == ["sent", "sent"] and set(_status(app, submit, submitted, stranger)) == {"queued"}


def test_an_application_rejected_or_of_another_person(server, monkeypatch):  # noqa: F811
    app = _paused(monkeypatch)
    one = _institution(app, "Alpha College", ON_LIST)
    _application(app, one, "KTS5-2026-000701", "arun@student.example", status="rejected")
    two = _institution(app, "Beta College", TN[1])
    _application(app, two, "KTS5-2026-000702", "bala@student.example", status="verified", name="Bala Student")
    held = [_queue(app, "arun@student.example", "KTS 5.0 application received: KTS5-2026-000701"),               # rejected
            _queue(app, "arun@student.example", "KTS 5.0: application KTS5-2026-000701 verified"),
            _queue(app, "other@student.example", "KTS 5.0: application KTS5-2026-000702 verified")]              # not its student
    goes = _queue(app, "bala@student.example", "KTS 5.0: application KTS5-2026-000702 verified")
    assert _run(app)["sent"] == 1 and server.sent == ["bala@student.example"]
    assert _status(app, goes) == ["sent"] and set(_status(app, *held)) == {"queued"}


def test_of_two_mails_alike_one_goes_whatever_the_mail_server_answers(server, monkeypatch):  # noqa: F811
    """The newer twin fails for a passing reason and waits for another try: the older one does not go in its place."""
    for failure, wait in ((smtplib.SMTPResponseException(451, b"try again later"), 3), (None, 16)):
        server.sent.clear()
        app = _paused(monkeypatch)
        one = _institution(app, "Alpha College", ON_LIST)
        _application(app, one, "KTS5-2026-000701", "arun@student.example")
        older = _queue(app, "arun@student.example", "KTS 5.0 application received: KTS5-2026-000701")
        newer = _queue(app, "arun@student.example", "KTS 5.0 application received: KTS5-2026-000701")
        if failure is not None:
            server.answer = failure                                             # the server does not take the mail now
        else:
            server.login_answer = smtplib.SMTPAuthenticationError(535, b"no")   # no sign-in to the mail server in this round
        assert _run(app)["retry"] == 1 and server.sent == [] and _status(app, older, newer) == ["queued", "queued"]
        server.answer = server.login_answer = None
        assert _run(app, _later(minutes=1))["waiting"] == "paused" and server.sent == []          # the newer one waits for its time
        assert _run(app, _later(minutes=wait))["sent"] == 1 and server.sent == ["arun@student.example"]
        assert _status(app, older, newer) == ["queued", "sent"]
        assert _run(app, _later(minutes=wait + 5))["waiting"] == "paused" and server.sent == ["arun@student.example"]
    # a newer twin that the server refused for good does not hold the older one back
    app = _paused(monkeypatch)
    one = _institution(app, "Alpha College", ON_LIST)
    _application(app, one, "KTS5-2026-000701", "arun@student.example")
    older = _queue(app, "arun@student.example", "KTS 5.0 application received: KTS5-2026-000701")
    newer = _queue(app, "arun@student.example", "KTS 5.0 application received: KTS5-2026-000701")
    _sql(app, "UPDATE outbox SET status = 'failed' WHERE id = ?", (newer,))
    server.sent.clear()
    assert _run(app, _later(minutes=30))["sent"] == 1 and _status(app, older, newer) == ["sent", "failed"]
    # "Try them again" of the Console's outbox puts the refused one back in the queue: a mail alike has gone since it was written,
    # it stays there (1.2.243; until then it was sent as well)
    admin = _staff(app, "admin@tests.example", "superadmin")
    with admin.session_transaction() as s:
        csrf = s["_csrf"]
    assert admin.post("/console/outbox", data={"_csrf": csrf, "action": "again"}).status_code == 302
    assert _status(app, older, newer) == ["sent", "queued"]
    assert _run(app, _later(minutes=35))["waiting"] == "paused" and server.sent == ["arun@student.example"]
    # a mail written after the last one went - the application received again - goes as before
    fresh = _queue(app, "arun@student.example", "KTS 5.0 application received: KTS5-2026-000701", now=True)
    assert _run(app, _later(minutes=40))["sent"] == 1 and _status(app, older, newer, fresh) == ["sent", "queued", "sent"]


def test_a_twin_that_is_being_sent_holds_the_older_one(server, monkeypatch):  # noqa: F811
    """The portal stopped in the middle of a round (an update): the newer twin stays claimed; the older one does not go in its place."""
    from kts import mailq
    app = _paused(monkeypatch)
    one = _institution(app, "Alpha College", ON_LIST)
    _application(app, one, "KTS5-2026-000701", "arun@student.example")
    older = _queue(app, "arun@student.example", "KTS 5.0 application received: KTS5-2026-000701")
    newer = _queue(app, "arun@student.example", "KTS 5.0 application received: KTS5-2026-000701")
    _sql(app, "UPDATE outbox SET status = 'sending', next_try = ? WHERE id = ?", (mailq._iso(_later()), newer))
    assert _run(app, _later(minutes=1))["waiting"] == "paused" and server.sent == [] and _status(app, older, newer) == ["queued", "sending"]
    assert _run(app, _later(minutes=mailq.CLAIM_MINUTES + 1))["sent"] == 1 and _status(app, older, newer) == ["queued", "sent"]
    assert _run(app, _later(minutes=mailq.CLAIM_MINUTES + 5))["waiting"] == "paused" and server.sent == ["arun@student.example"]


def test_the_outbox_counts_the_valid_mails_and_says_what_holds_them(server, monkeypatch):  # noqa: F811
    from kts import mailq
    from kts.db import set_setting
    app = _paused(monkeypatch)
    one = _institution(app, "Alpha College", ON_LIST, coord="coord@alpha.example")
    _application(app, one, "KTS5-2026-000701", "arun@student.example")
    first = _queue(app, "arun@student.example", "KTS 5.0 application received: KTS5-2026-000701")
    _queue(app, "coord@alpha.example", "KTS 5.0: the nomination of Arun Student is submitted (KTS5-2026-000701)")
    admin = _staff(app, "admin@tests.example", "superadmin")

    def line():
        page = admin.get("/console/outbox").get_data(as_text=True)
        return re.sub(r"<[^>]+>", "", page[page.index('<span id="pause-pass">'):page.index("</dd>", page.index('<span id="pause-pass">'))])

    assert line().endswith("(Settings, Mail): 2 still to send")
    # one of them waits for another try: it is counted all the same (it was not, up to 1.2.242)
    _sql(app, "UPDATE outbox SET attempts = 1, next_try = ? WHERE id = ?", (mailq._iso(_later(minutes=10)), first))
    with app.app_context():
        assert len(mailq.passing(mailq.get_db())) == 1 and len(mailq.passing(mailq.get_db(), due=False)) == 2
    assert line().endswith("(Settings, Mail): 2 still to send")
    # the limit of 24 hours reached, or the daily quota of the mail account used up: said beside the number
    with app.app_context():
        set_setting("mail.daily_limit", "0")
    assert line().endswith("2 still to send; the limit of 24 hours is reached, they go as older mails leave the 24 hours")
    with app.app_context():
        set_setting("mail.daily_limit", "1800")
        set_setting("mail.quota_pause_until", mailq._iso(_later(minutes=40)))
    assert "2 still to send; the mail account has used its daily quota and tries again at " in line()
    assert _run(app)["waiting"] == "daily quota of the mail account used up" and server.sent == []
