"""
The lists of the selected institutions given by the Nodal Officers, 28 November 2026 (1.2.241). CICT, 29 November 2026, with the
document Institutions_List_28_11_2026 - 31 lists, one for each row of Annexure-I, 990 institutions: "This is the institutions selected
by the Nodal Officers. The applications has to be from the list only." All 990 are on the portal; 157 other institutions take part
there and are not on the lists, 42 of them with a student nominated. Asked what becomes of the 157: "Don't decline, only stop them";
of the 42 applications: "Keep them".

So: data/selected_lists.json holds the lists, each institution by its reference on the portal. Only an institution of the list of
its State/UT is among the selected institutions of /institutions, and only such an institution assesses and nominates up to
nominate.listed_until (1.2.236) - until now every institution that took part in one of the 21 States/UTs whose list had been given.
Nothing is written to the database: an institution that is not on the list stays as it is, a nomination it has submitted too; its
page says that it is not on the list; the Console shows which is which.

    python -m pytest tests/test_selected_lists_1129.py -q
"""
import json
import re

from conftest import ROOT
from test_campus import _mails, _portal
from test_coordinator_nomination_1105 import _form, empty_limiter  # noqa: F401 - the limiter afresh for each test
from test_dates_hidden_1122 import _at
from test_listed_nomination_1128 import FLOW, LISTED, OFF_LIST, ON_LIST, _live
from test_public_fixes import _staff
from test_reserve_1111 import _insert
from test_timeline import _sql
from test_two_sections_1126 import _main, _names, _sections, fresh_figures  # noqa: F401 - the figures afresh for each test

LISTS = json.loads((ROOT / "data" / "selected_lists.json").read_text(encoding="utf-8"))
SIZES = {"Andhra Pradesh": 17, "Arunachal Pradesh": 7, "Assam": 16, "Bihar": 15, "Chhattisgarh": 22, "Goa": 6, "Gujarat": 46, "Haryana": 9,
         "Himachal Pradesh": 19, "Jharkhand": 24, "Karnataka": 39, "Kerala": 22, "Madhya Pradesh": 74, "Maharashtra": 115, "Manipur": 15,
         "Meghalaya": 3, "Mizoram": 3, "Nagaland": 1, "Odisha": 35, "Punjab": 8, "Rajasthan": 53, "Sikkim": 10, "Tamil Nadu": 50,
         "Telangana": 28, "Tripura": 6, "Uttar Pradesh": 187, "Uttarakhand": 5, "West Bengal": 68, "Delhi": 40, "Jammu and Kashmir": 46,
         "Puducherry": 5}
KERALA = "KTS5-HEI-00144"       # of the list of Kerala and Lakshadweep
KERALA_2 = "KTS5-HEI-08631"
KERALA_3 = "KTS5-HEI-07461"
UP = "KTS5-HEI-07373"           # of the list of Uttar Pradesh
SELECTED = "List of selected institutions given by the Nodal Officers"


def test_the_31_lists_of_28_november():
    states = json.loads((ROOT / "data" / "states.json").read_text(encoding="utf-8"))
    every = states["states"] + states["union_territories"]
    assert set(LISTS) == {"about", "date", "total", "lists"} and LISTS["date"] == "2026-11-28"
    assert "The applications has to be from the list only." in LISTS["about"]
    lists = LISTS["lists"]
    assert len(lists) == 31 and all(set(one) == {"states", "refs"} for one in lists)
    # one list for each row of Annexure-I: every State/UT once, a Union Territory with the State that Annexure-I pairs it with
    assert sorted(s for one in lists for s in one["states"]) == sorted(every) and len(every) == 36
    nodal = json.loads((ROOT / "data" / "nodal_heis.json").read_text(encoding="utf-8"))
    assert sorted([h["state"], *h.get("covers", [])] for h in nodal) == sorted(one["states"] for one in lists)
    # 990 institutions, each once, by its reference on the portal; 991 since 1.2.258 (IIT Roorkee, Uttarakhand: tests/test_iit_roorkee_1202.py),
    # 992 since 1.2.270 (Sarswati Mahavidyalaya, Ambikapur, Chhattisgarh: tests/test_release_institution_1209.py), 993 since 1.2.271
    # (the University of Kerala: tests/test_university_of_kerala_1210.py), 994 since 1.2.283 (Hidayatullah National Law University,
    # Raipur, Chhattisgarh: tests/test_hnlu_1217.py)
    assert {one["states"][0]: len(one["refs"]) for one in lists} == SIZES and sum(SIZES.values()) == 994 == LISTS["total"]
    refs = [ref for one in lists for ref in one["refs"]]
    assert len(set(refs)) == 994 and all(re.fullmatch(r"KTS5-HEI-\d{5}", ref) for ref in refs)
    assert ON_LIST in next(one["refs"] for one in lists if one["states"][0] == LISTED) and OFF_LIST not in refs
    # nothing else of an institution (the two keys above) and nothing of a person
    flat = json.dumps(LISTS)
    assert "@" not in flat and not re.search(r"(?<!\d)\d{10}(?!\d)", flat)


def test_who_is_on_the_list():
    from kts import heis as HEI
    app = _portal()
    with app.app_context():
        assert len(HEI.listed_states()) == 36 and {"Tamil Nadu", "Kerala", "Uttar Pradesh", "Lakshadweep", "Ladakh"} <= HEI.listed_states()
        assert sum(len(refs) for refs in set(HEI.selected_lists().values())) == 994      # 991 since 1.2.258, 992 since 1.2.270, 993 since 1.2.271, 994 since 1.2.283
        assert HEI.on_list({"ref": ON_LIST, "state": "Tamil Nadu"}) and HEI.on_list({"ref": f" {ON_LIST} ", "state": "Tamil Nadu"})
        # of the list of its own State/UT - the Union Territory that Annexure-I pairs with the State has the list of the two
        assert HEI.on_list({"ref": ON_LIST, "state": "Andaman and Nicobar Islands"}) and HEI.on_list({"ref": KERALA, "state": "Lakshadweep"})
        assert not HEI.on_list({"ref": ON_LIST, "state": "Kerala"}) and not HEI.on_list({"ref": KERALA, "state": "Tamil Nadu"})
        # of no list; without a reference; without a row; of no State/UT
        for row in ({"ref": OFF_LIST, "state": "Tamil Nadu"}, {"ref": "", "state": "Tamil Nadu"}, {"ref": None, "state": "Tamil Nadu"},
                    None, {"ref": ON_LIST, "state": ""}):
            assert not HEI.on_list(row), row


def test_an_institution_that_is_not_on_the_list_is_stopped_and_stays_as_it_is(monkeypatch):
    """Of Tamil Nadu, where every institution that took part could nominate up to 1.2.240: on no list, it is closed like the others."""
    from kts import heis as HEI
    from kts.db import all_settings, query
    app = _portal()
    inst, coord, token = _live(app, ref=OFF_LIST)
    assert inst["state"] == LISTED and inst["ref"] == OFF_LIST
    # while the nomination was open for all (26 November 2026): it selected its student and submitted the nomination
    _at(monkeypatch, "2026-11-26T10:00:00")
    page = coord.post("/institution/winner", data={"_csrf": token, "action": "enter", "name": "Arun Student", "email": "arun@student.example",
                                                    "mobile": "9123456781", "roll_no": "21ENG003", "course": "B.Sc Physics", "lang": "en"},
                      follow_redirects=True).get_data(as_text=True)
    link = re.search(r'href="(https?://[^"]+/register\?token=[A-Za-z0-9_-]+)"', page).group(1)
    _page, data = _form(coord, link)
    assert coord.post("/register", data=data, content_type="multipart/form-data").status_code == 302
    with app.app_context():
        application = query("SELECT * FROM applications", one=True)
    assert application["status"] == "submitted"
    mails = len(_mails(app))
    # 29 November 2026: the nomination is open for the institutions of the lists; not for this one
    _at(monkeypatch, "2026-11-29T15:00:00")
    with app.app_context():
        row = query("SELECT * FROM institutions WHERE id = ?", (inst["id"],), one=True)
        assert not HEI.on_list(row) and not HEI.listed_open(row, all_settings()) and HEI.flow_mail(all_settings(), row) is False
        assert HEI.listed_open(dict(row, ref=ON_LIST), all_settings())
    home = coord.get("/institution").get_data(as_text=True)
    assert 'id="listed-open"' not in home and "The nomination is open again for your institution" not in home
    off = home[home.index('<div class="alert info" id="listed-off">'):]
    off = re.sub(r"<[^>]+>", "", off[:off.index("</div>")])
    assert off == ("The nomination is open until 15 December 2026, 5:00 PM for the institutions on the lists of selected institutions given "
                   "by the Nodal Officers (the lists of 28 November 2026). Your institution is not on the list of the Nodal Officer of "
                   "Tamil Nadu: its assessment and its nomination are closed. The nomination that your institution has submitted "
                   f"({application['app_no']}) stays as it is.")
    assert '<a href="/institutions#hei-selected">the lists of 28 November 2026</a>' in home
    assert "on or before <b>10 December 2026" not in home
    # its assessment cannot go past 27 November
    page = coord.post("/institution/assessment", data={"_csrf": token, "action": "on", "test_from": "2026-11-29", "test_to": "2026-12-10"},
                      follow_redirects=True).get_data(as_text=True)
    assert "The assessment must fall between" in page
    # nothing is written: it takes part as before, its nomination is kept, no mail
    with app.app_context():
        after = query("SELECT * FROM institutions WHERE id = ?", (inst["id"],), one=True)
        kept = query("SELECT * FROM applications", one=True)
    assert (after["status"], after["decision_note"], after["application_id"], after["test_on"]) == (
        "accepted", row["decision_note"], application["id"], 0)
    assert (kept["status"], kept["app_no"], kept["institution_id"]) == ("submitted", application["app_no"], application["institution_id"])
    assert len(_mails(app)) == mails
    # after 15 December 2026, 5:00 PM the line leaves its page
    _at(monkeypatch, "2026-12-15T17:01:00")
    assert 'id="listed-off"' not in coord.get("/institution").get_data(as_text=True)


STUDENT = {"action": "enter", "name": "Arun Student", "email": "arun@student.example", "mobile": "9123456781", "roll_no": "21ENG003",
           "course": "B.Sc Physics", "lang": "en"}


def test_without_a_nomination_it_selects_no_student_and_submits_none(monkeypatch):
    from kts.db import query
    app = _portal()
    inst, coord, token = _live(app, ref=OFF_LIST)
    _at(monkeypatch, "2026-11-29T15:00:00")
    home = coord.get("/institution").get_data(as_text=True)
    assert 'id="listed-off"' in home and "stays as it is" not in home
    # no student is selected: neither the form nor the request (up to 1.2.240 the selection was taken and its link led nowhere)
    assert 'id="selection-closed"' in home and 'value="enter"' not in home and 'value="select"' not in home
    page = coord.post("/institution/winner", data=dict(STUDENT, _csrf=token), follow_redirects=True).get_data(as_text=True)
    assert "The nomination is closed for your institution: a student cannot be selected now." in page and "/register?token=" not in page
    with app.app_context():
        row = query("SELECT * FROM institutions WHERE id = ?", (inst["id"],), one=True)
        assert (row["status"], row["winner_id"], row["winner_at"], row["reg_token"]) == ("accepted", None, None, None)
        assert query("SELECT COUNT(*) AS n FROM campus_students", one=True)["n"] == 0
        assert query("SELECT COUNT(*) AS n FROM applications", one=True)["n"] == 0
    assert [m for m in _mails(app) if m["subject"].startswith(FLOW)] == []
    # put on the list (the same institution with a reference of the list of its State/UT), it selects and nominates, with its mails
    _sql(app, "UPDATE institutions SET ref = ? WHERE id = ?", (ON_LIST, inst["id"]))
    home = coord.get("/institution").get_data(as_text=True)
    assert 'id="listed-open"' in home and 'id="listed-off"' not in home and 'id="selection-closed"' not in home and 'value="enter"' in home
    page = coord.post("/institution/winner", data=dict(STUDENT, _csrf=token), follow_redirects=True).get_data(as_text=True)
    assert "Arun Student is selected and informed by e-mail." in page and 'id="nomination-closed"' not in page
    link = re.search(r'href="(https?://[^"]+/register\?token=[A-Za-z0-9_-]+)"', page).group(1)
    _page, data = _form(coord, link)
    assert coord.post("/register", data=data, content_type="multipart/form-data").status_code == 302
    assert len([m for m in _mails(app) if m["subject"].startswith(FLOW)]) == 4


def test_a_student_selected_earlier_stays_and_the_nomination_is_not_submitted(monkeypatch):
    from kts.db import query
    app = _portal()
    inst, coord, token = _live(app, ref=OFF_LIST)
    _at(monkeypatch, "2026-11-26T10:00:00")      # while the nomination was open for all
    page = coord.post("/institution/winner", data=dict(STUDENT, _csrf=token), follow_redirects=True).get_data(as_text=True)
    link = re.search(r'href="(https?://[^"]+/register\?token=[A-Za-z0-9_-]+)"', page).group(1)
    _at(monkeypatch, "2026-11-29T15:00:00")
    home = coord.get("/institution").get_data(as_text=True)
    assert 'id="listed-off"' in home and "<b>Arun Student</b>" in home and "Withdraw the selection" in home
    assert 'id="nomination-closed"' in home and ">Submit the nomination</a>" not in home and link.split("token=")[1] not in home
    _page, data = _form(coord, link)
    assert coord.post("/register", data=data, content_type="multipart/form-data").status_code == 403
    with app.app_context():
        assert query("SELECT COUNT(*) AS n FROM applications", one=True)["n"] == 0
        assert query("SELECT winner_id FROM institutions WHERE id = ?", (inst["id"],), one=True)["winner_id"] is not None
    # the selection may be withdrawn, as before
    page = coord.post("/institution/winner", data={"_csrf": token, "action": "clear"}, follow_redirects=True).get_data(as_text=True)
    assert "The selection is withdrawn" in page and 'id="selection-closed"' in page


def _selected_on_28_november(app, inst, mailed):
    """A student selected on 28 November 2026, 1:30 PM (IST), under the rule of that day; with or without the mails of the selection."""
    sid = _sql(app, "INSERT INTO campus_students(institution_id, name, email, mobile, roll_no, course, lang, source, created_at, ip) "
                    "VALUES(?, 'Arun Student', 'arun@student.example', '9123456781', '21ENG003', 'B.Sc Physics', 'en', 'entered', "
                    "'2026-11-28T08:00:00+00:00', '') RETURNING id", (inst["id"],))[0][0]
    _sql(app, "UPDATE institutions SET winner_id = ?, winner_at = '2026-11-28T08:00:00+00:00', reg_token = 'tok-of-28-november' WHERE id = ?",
         (sid, inst["id"]))
    if mailed:
        _sql(app, "INSERT INTO outbox(to_addr, subject, body, status, created_at, priority) VALUES(?, ?, 'Body', 'sent', "
                  "'2026-11-28T08:00:01+00:00', 0)", (inst["coord_email"], f"KTS 5.0: submit the nomination of Arun Student ({inst['ref']})"))


def test_the_page_says_what_was_done_about_the_mail_of_a_selection(monkeypatch):
    """Selections made between 27 November, 5:00 PM and this release: mailed then for the 21 States/UTs, whoever is on a list now."""
    # on the list of Uttar Pradesh, which had no list on 28 November: no mail went then - the page does not say that one did
    app = _portal()
    inst, coord, _token = _live(app, state="Uttar Pradesh", ref=UP)
    _selected_on_28_november(app, inst, mailed=False)
    _at(monkeypatch, "2026-11-29T15:00:00")
    home = coord.get("/institution").get_data(as_text=True)
    assert 'id="listed-open"' in home and "; no e-mail was sent: tell the student yourself." in home and ", and informed by e-mail" not in home
    assert ">Submit the nomination</a>" in home and 'id="nomination-closed"' not in home          # it is on the list: it may submit
    # of Tamil Nadu and on no list: the mails went on 28 November - the page does not say that none did
    app = _portal()
    inst, coord, _token = _live(app, ref=OFF_LIST)
    _selected_on_28_november(app, inst, mailed=True)
    home = coord.get("/institution").get_data(as_text=True)
    assert ", and informed by e-mail." in home and "no e-mail was sent" not in home
    assert 'id="listed-off"' in home and 'id="nomination-closed"' in home and ">Submit the nomination</a>" not in home
    # a mail of an earlier selection of the same student does not count for a later one
    _sql(app, "UPDATE institutions SET winner_at = '2026-11-28T09:00:00+00:00' WHERE id = ?", (inst["id"],))
    assert "; no e-mail was sent: tell the student yourself." in coord.get("/institution").get_data(as_text=True)


def _signed_up(app, inst):
    """A student of the institution in the table of those who signed up for its online assessment."""
    return _sql(app, "INSERT INTO campus_students(institution_id, name, email, mobile, roll_no, course, lang, source, created_at, ip) "
                     "VALUES(?, 'Bala Student', 'bala@student.example', '9123456782', '21ENG004', 'B.A. Tamil', 'en', 'online', "
                     "'2026-11-20T08:00:00+00:00', '') RETURNING id", (inst["id"],))[0][0]


def _winner_id(app, inst):
    return _sql(app, "SELECT winner_id FROM institutions WHERE id = ?", (inst["id"],))[0][0]


def test_up_to_the_last_day_every_selection_was_mailed(monkeypatch):
    """The day itself, without a mail in the outbox: selections up to 27 November 2026, 5:00 PM (IST) were mailed, whoever made them."""
    app = _portal()
    inst, coord, _token = _live(app, ref=OFF_LIST)
    sid = _signed_up(app, inst)
    _at(monkeypatch, "2026-11-29T15:00:00")
    for moment, told in (("2026-11-20T08:00:00+00:00", True), ("2026-11-27T11:29:59+00:00", True), ("2026-11-27T11:30:00+00:00", False)):
        _sql(app, "UPDATE institutions SET winner_id = ?, winner_at = ?, reg_token = 'tok-of-the-day' WHERE id = ?", (sid, moment, inst["id"]))
        home = coord.get("/institution").get_data(as_text=True)
        assert (", and informed by e-mail." in home) is told, moment
        assert ("; no e-mail was sent: tell the student yourself." in home) is not told, moment


def test_the_select_of_the_table_of_students_follows_the_list(monkeypatch):
    app = _portal()
    inst, coord, token = _live(app, ref=OFF_LIST)
    sid = _signed_up(app, inst)
    _at(monkeypatch, "2026-11-29T15:00:00")
    # not on the list: the student is shown, without "Select"; the request is refused
    home = coord.get("/institution").get_data(as_text=True)
    assert "<b>Bala Student</b>" in home and 'value="select"' not in home and 'id="selection-closed"' in home
    page = coord.post("/institution/winner", data={"_csrf": token, "action": "select", "student_id": str(sid)},
                      follow_redirects=True).get_data(as_text=True)
    assert "The nomination is closed for your institution: a student cannot be selected now." in page and _winner_id(app, inst) is None
    # on the list: "Select" beside the student; the selection is taken and mailed
    _sql(app, "UPDATE institutions SET ref = ? WHERE id = ?", (ON_LIST, inst["id"]))
    home = coord.get("/institution").get_data(as_text=True)
    assert 'value="select"' in home and 'id="selection-closed"' not in home
    page = coord.post("/institution/winner", data={"_csrf": token, "action": "select", "student_id": str(sid)},
                      follow_redirects=True).get_data(as_text=True)
    assert "Bala Student is selected and informed by e-mail." in page and _winner_id(app, inst) == sid


def test_an_institution_of_a_list_at_its_last_moment(monkeypatch):
    """15 December 2026, 5:00 PM: open; a minute later it selects no student either - closed, like every other institution."""
    app = _portal()
    inst, coord, token = _live(app)
    sid = _signed_up(app, inst)
    _at(monkeypatch, "2026-12-15T17:00:00")
    home = coord.get("/institution").get_data(as_text=True)
    assert 'value="select"' in home and 'value="enter"' in home and 'id="selection-closed"' not in home and 'id="listed-open"' in home
    _at(monkeypatch, "2026-12-15T17:01:00")
    home = coord.get("/institution").get_data(as_text=True)
    assert 'value="select"' not in home and 'value="enter"' not in home and 'id="selection-closed"' in home
    assert 'id="listed-open"' not in home and 'id="listed-off"' not in home          # it is on the list: no line of the other kind
    for data in ({"action": "select", "student_id": str(sid)}, STUDENT):
        page = coord.post("/institution/winner", data=dict(data, _csrf=token), follow_redirects=True).get_data(as_text=True)
        assert "The nomination is closed for your institution: a student cannot be selected now." in page, data["action"]
        assert _winner_id(app, inst) is None, data["action"]


def test_the_line_follows_the_last_day_of_the_nomination(monkeypatch):
    """
    An institution that is not on the list is stopped because the last day of the nomination (reg.end: 27 November 2026, 5:00 PM)
    has passed and only the institutions of the lists have the days up to nominate.listed_until. If CICT moves that last day in the
    Console, the nomination is open for every institution again: the line "not on the list ... closed" is then not shown.
    """
    from kts.db import set_setting
    app = _portal()
    inst, coord, _token = _live(app, ref=OFF_LIST)
    _at(monkeypatch, "2026-11-29T15:00:00")
    home = coord.get("/institution").get_data(as_text=True)
    assert 'id="listed-off"' in home and 'id="selection-closed"' in home and 'value="enter"' not in home
    with app.app_context():
        set_setting("reg.end", "2026-12-10")
    home = coord.get("/institution").get_data(as_text=True)
    assert 'id="listed-off"' not in home and 'id="selection-closed"' not in home and 'value="enter"' in home


def test_its_online_assessment_does_not_run_in_the_days_of_the_lists(monkeypatch):
    """Days after 27 November, chosen while every institution of its State/UT could (1.2.236-1.2.240)."""
    from kts import campus as CAMP
    from kts.db import all_settings, query
    app = _portal()
    inst, _coord, _token = _live(app, ref=OFF_LIST)
    _sql(app, "UPDATE institutions SET test_on = 1, test_from = '2026-11-29', test_to = '2026-12-10', test_slug = 'offlist1', "
              "test_code = '135790' WHERE id = ?", (inst["id"],))
    _at(monkeypatch, "2026-11-29T15:00:00")

    def state():
        with app.app_context():
            return CAMP.assessment_state(query("SELECT * FROM institutions WHERE id = ?", (inst["id"],), one=True), all_settings())

    assert state() == "over"
    page = app.test_client().get("/assessment/offlist1?lang=en")
    assert page.status_code == 200 and 'id="captcha"' not in page.get_data(as_text=True)      # the page "closed", not the form
    # on the list: open to its students
    _sql(app, "UPDATE institutions SET ref = ? WHERE id = ?", (ON_LIST, inst["id"]))
    assert state() == "open"
    assert 'id="captcha"' in app.test_client().get("/assessment/offlist1?lang=en").get_data(as_text=True)
    # not on the list: days up to 27 November are as they were, and days that the form never gave are not judged here
    _sql(app, "UPDATE institutions SET ref = ?, test_from = '2026-11-20', test_to = '2026-11-27' WHERE id = ?", (OFF_LIST, inst["id"]))
    _at(monkeypatch, "2026-11-27T10:00:00")
    assert state() == "open"
    _at(monkeypatch, "2026-11-29T15:00:00")
    assert state() == "over"
    _sql(app, "UPDATE institutions SET test_to = '2099-12-31' WHERE id = ?", (inst["id"],))
    assert state() == "open"


def _seven():
    from conftest import make_app
    app = make_app(ADMIN_PASSWORD=None)
    ids = {
        "tn_on": _insert(app, "Madurai Listed College", "Tamil Nadu", "Madurai", "accepted", ref=ON_LIST),
        "tn_off": _insert(app, "Madurai Other College", "Tamil Nadu", "Madurai", "accepted"),
        "kl_on": _insert(app, "Kochi Listed College", "Kerala", "Ernakulam", "accepted", ref=KERALA),      # a list that came on 28 November
        "kl_off": _insert(app, "Kochi Other College", "Kerala", "Ernakulam", "accepted"),
        "ld_on": _insert(app, "Kavaratti Listed College", "Lakshadweep", "Lakshadweep", "accepted", ref=KERALA_2),
        "an_other": _insert(app, "Port Blair College", "Andaman and Nicobar Islands", "South Andaman", "accepted", ref=KERALA_3),
        "up_declined": _insert(app, "Lucknow Declined College", "Uttar Pradesh", "Lucknow", "declined", ref=UP),
    }
    return app, ids


def test_the_selected_institutions_of_the_page_are_those_of_the_lists():
    from kts.db import query
    app, _ids = _seven()
    with app.app_context():
        before = {r["id"]: (r["status"], r["updated_at"]) for r in query("SELECT id, status, updated_at FROM institutions")}
        count = {t: query(f"SELECT COUNT(*) AS n FROM {t}", one=True)["n"] for t in ("outbox", "audit_log", "settings", "applications")}
    main = _main(app)
    sections = _sections(main)
    assert list(sections) == ["registered", "selected"]
    registered, selected = sections["registered"], sections["selected"]
    # the institutions registered: all that take part, as before
    assert "<p><b>6 institutions from 4 States/UTs</b></p>" in registered
    assert sorted(_names(registered)) == sorted(["Madurai Listed College", "Madurai Other College", "Kochi Listed College",
                                                 "Kochi Other College", "Kavaratti Listed College", "Port Blair College"])
    # the selected: those of the list of their State/UT that take part - not one that takes part and is on no list, not one with a
    # reference of the list of another State/UT, not one of a list that is declined
    assert "<p><b>3 institutions from 3 States/UTs</b></p>" in selected and f">{SELECTED}</h2>" in selected
    assert re.findall(r'<h3 id="([a-z-]+)"', selected) == ["sel-kerala", "sel-tamil-nadu", "sel-lakshadweep"]
    assert _names(selected) == ["Kochi Listed College", "Madurai Listed College", "Kavaratti Listed College"]
    assert '<h3 id="sel-tamil-nadu" style="margin-top:28px;font-size:1.3rem">Tamil Nadu <span class="small muted">(1)</span></h3>' in selected
    assert "Lucknow Declined College" not in main
    # nothing is written by showing it
    with app.app_context():
        assert {r["id"]: (r["status"], r["updated_at"]) for r in query("SELECT id, status, updated_at FROM institutions")} == before
        assert {t: query(f"SELECT COUNT(*) AS n FROM {t}", one=True)["n"] for t in count} == count


def test_the_console_shows_which_is_which():
    from kts.utils import xlsx_rows
    app, _ids = _seven()
    admin = _staff(app, "admin@tests.example", "superadmin")
    page = admin.get("/console/institutions").get_data(as_text=True)

    def mark(name):
        row = page[page.index(f"<b>{name}</b>"):]
        return re.findall(r'<span class="pill (?:green|grey)" title="[^"]+">([^<]+)</span>', row[:row.index('<div class="small muted">')])

    assert mark("Madurai Listed College") == ["on the list"] and mark("Kochi Listed College") == ["on the list"]
    assert mark("Kavaratti Listed College") == ["on the list"]
    assert mark("Madurai Other College") == ["not on the list"] and mark("Port Blair College") == ["not on the list"]
    assert mark("Lucknow Declined College") == []          # it does not take part: no mark
    assert page.count('title="On the list of selected institutions given by the Nodal Officer, 28 November 2026">on the list</span>') == 3
    assert page.count(">not on the list</span>") == 3
    # the Excel export: a last column
    rows = xlsx_rows(admin.get("/console/institutions/export.xlsx").data)
    assert rows[0][-2:] == ["Source", "On the list of the Nodal Officer (28 Nov 2026)"]
    by_name = {r[3]: r[-1] for r in rows[1:]}
    assert by_name == {"Madurai Listed College": "Yes", "Madurai Other College": "No", "Kochi Listed College": "Yes",
                       "Kochi Other College": "No", "Kavaratti Listed College": "Yes", "Port Blair College": "No",
                       "Lucknow Declined College": "Yes"}
