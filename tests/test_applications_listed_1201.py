"""
The applications of the students of the institutions selected by the Nodal Officers, on a page of their own in the Console
(1.2.252). CICT, 1 December 2026: "i want a separate Applications of students Institutions selected by the Nodal Officers with all
details in console". The page lists the nomination that each institution on a list of the Nodal Officers (28 November 2026) has
submitted; its export carries every detail of the application and of its institution; the page of all the applications has a
filter for the lists; a Nodal Officer sees the States/UTs of the account.

    python -m pytest tests/test_applications_listed_1201.py -q
"""
import re

from test_nodal_access import _nodal
from test_public_fixes import _staff
from test_selected_lists_1129 import _seven
from test_timeline import _sql

PAGE = "/console/applications/selected-institutions"
NEW_COLUMNS = ["Verified on", "Institution: reference", "Institution: Nodal HEI", "Institution: name on the portal", "Institution: district",
               "Institution: type", "Institution: status", "Institutional Coordinator", "Coordinator: designation", "Coordinator: mobile",
               "Coordinator: e-mail", "Head of the Institution", "Head: designation", "Head: e-mail", "Head: phone",
               "Faculty Supervisor/Guide", "Guide: designation", "Guide: e-mail", "Guide: mobile",
               "On the list of the Nodal Officer (28 Nov 2026)"]


def _portal():
    """
    Seven institutions (tests/test_selected_lists_1129.py: three on a list and taking part, one of a list that has declined, three
    that are on no list) and five applications: the nominations of Madurai Listed College (verified), Kochi Listed College
    (submitted) and Kavaratti Listed College (selected), that of Madurai Other College, which is on no list, and one of a student
    of no institution of the portal.
    """
    from kts.db import execute, utcnow
    from kts.utils import make_app_no
    app, ids = _seven()
    students = [("Anbu Listed", "tn_on", "Tamil Nadu", "verified"), ("Bindu Listed", "kl_on", "Kerala", "submitted"),
                ("Chitra Listed", "ld_on", "Lakshadweep", "selected"), ("Deepa Other", "tn_off", "Tamil Nadu", "submitted"),
                ("Ezhil Alone", None, "Tamil Nadu", "submitted")]
    apps = {}
    with app.app_context():
        for n, (name, inst, state, status) in enumerate(students, 1):
            row = execute("INSERT INTO applications(full_name, gender, dob, mobile, email, state, college_name, college_key, college_state, "
                          "pref_lang, status, institution_id, verified_at, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (name, "F", "2004-05-06", f"98765{n:05d}", f"student{n}@tests.example", state, f"College of {name}",
                           f"name:college {n}|{state.lower()}", state, "hi", status, ids.get(inst),
                           "2026-11-30T05:00:00+00:00" if status in ("verified", "selected") else None, utcnow(), utcnow()))
            execute("UPDATE applications SET app_no = ? WHERE id = ?", (make_app_no(row), row))
            apps[name] = row
            if inst:
                execute("UPDATE institutions SET application_id = ?, coord_name = ?, coord_mobile = ?, coord_email = ?, "
                        "coord_designation = 'Assistant Professor', head_designation = 'Principal', head_email = ?, head_phone = '04521234567', "
                        "guide_name = 'Dr. Guide', guide_mobile = '09876500000' WHERE id = ?",
                        (row, f"Coordinator of {name}", f"90000{n:05d}", f"coord{n}@tests.example", f"head{n}@tests.example", ids[inst]))
    return app, ids, apps


def _names(page):
    return sorted(set(re.findall(r"(Anbu Listed|Bindu Listed|Chitra Listed|Deepa Other|Ezhil Alone)", page)))


def test_the_page_of_its_own():
    app, ids, apps = _portal()
    admin = _staff(app, "admin@tests.example", "superadmin")
    r = admin.get(PAGE)
    assert r.status_code == 200
    page = r.get_data(as_text=True)
    assert "<title>Applications · institutions selected by the Nodal Officers" in page
    # the nominations of the three institutions of the lists; not that of an institution on no list, nor that of no institution
    assert _names(page) == ["Anbu Listed", "Bindu Listed", "Chitra Listed"]
    head = page[page.index('id="listed-head"'):]
    head = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", head[:head.index("</div>")]))
    assert "Applications of the students of the institutions selected by the Nodal Officers (the lists of 28 November 2026)" in head
    # four institutions are on the lists (one of them has declined and has no application), three applications
    assert "3 application(s) from the 4 institutions on the lists: submitted 1 · verified 1 · selected 1." in head
    assert "3 application(s) · page 1 of 1" in page
    # each row with the reference of its institution, and a link to the whole application
    for name, inst in (("Anbu Listed", "tn_on"), ("Bindu Listed", "kl_on"), ("Chitra Listed", "ld_on")):
        ref = _sql(app, "SELECT ref FROM institutions WHERE id = ?", (ids[inst],))[0][0]
        row = page[page.index(f"<td>{name}<"):]
        row = row[:row.index("</tr>")]
        assert f"<code>{ref}</code>" in row, name
        assert f'href="/console/applications/{apps[name]}"' in page, name
    # the filters work on it: one status, one State
    assert _names(admin.get(PAGE + "?status=verified").get_data(as_text=True)) == ["Anbu Listed"]
    assert _names(admin.get(PAGE + "?state=Kerala").get_data(as_text=True)) == ["Bindu Listed", "Chitra Listed"]      # Kerala with Lakshadweep
    assert _names(admin.get(PAGE + "?q=Deepa").get_data(as_text=True)) == []
    # the head counts all the nominations of the lists whatever is filtered
    assert "<b>3</b> application(s) from the <b>4</b> institutions" in re.sub(r"\s+", " ", admin.get(PAGE + "?status=verified").get_data(as_text=True))
    # in the menu, under Participants, with the page of all the applications; one of the two is marked
    assert f'<a class="item active" href="{PAGE}">📋 Applications · Nodal lists</a>' in page
    assert '<a class="item " href="/console/applications">🗂 Applications</a>' in page
    every = admin.get("/console/applications").get_data(as_text=True)
    assert f'<a class="item " href="{PAGE}">📋 Applications · Nodal lists</a>' in every
    assert '<a class="item active" href="/console/applications">🗂 Applications</a>' in every and 'id="listed-head"' not in every


def test_the_filter_on_the_page_of_all_the_applications():
    app, _ids, _apps = _portal()
    admin = _staff(app, "admin@tests.example", "superadmin")
    every = admin.get("/console/applications").get_data(as_text=True)
    assert _names(every) == ["Anbu Listed", "Bindu Listed", "Chitra Listed", "Deepa Other", "Ezhil Alone"]
    assert '<select id="sel_filter" name="sel"><option value="">Any</option><option value="listed" >On the lists</option>' in every
    assert _names(admin.get("/console/applications?sel=listed").get_data(as_text=True)) == ["Anbu Listed", "Bindu Listed", "Chitra Listed"]
    assert _names(admin.get("/console/applications?sel=other").get_data(as_text=True)) == ["Deepa Other", "Ezhil Alone"]
    # a value of no meaning is no filter
    assert len(_names(admin.get("/console/applications?sel=1%20OR%201").get_data(as_text=True))) == 5
    # the page of the lists has no such filter of its own
    assert 'name="sel"' not in admin.get(PAGE).get_data(as_text=True)


def test_the_export_with_all_details():
    from kts.utils import xlsx_rows
    app, ids, _apps = _portal()
    admin = _staff(app, "admin@tests.example", "superadmin")
    page = admin.get(PAGE).get_data(as_text=True)
    link = re.search(r'href="(/console/applications/export\.xlsx\?[^"]+)">Excel \(all details\)</a>', page)
    assert link and "sel=listed" in link.group(1) and "details=inst" in link.group(1) and "CSV (all details)" in page
    r = admin.get(link.group(1).replace("&amp;", "&"))
    assert r.status_code == 200 and "KTS5-applications-selected-institutions-" in r.headers["Content-Disposition"]
    rows = xlsx_rows(r.data)
    head = rows[0]
    assert head[:3] == ["App No", "Status", "Name"] and head[35] == "Submitted" and head[36:] == NEW_COLUMNS and len(head) == 56
    by_name = {row[2]: dict(zip(head, row)) for row in rows[1:]}
    assert sorted(by_name) == ["Anbu Listed", "Bindu Listed", "Chitra Listed"]
    a = by_name["Anbu Listed"]
    ref = _sql(app, "SELECT ref FROM institutions WHERE id = ?", (ids["tn_on"],))[0][0]
    assert (a["Status"], a["Verified on"], a["Institution: reference"], a["Institution: name on the portal"]) == (
        "verified", "2026-11-30", ref, "Madurai Listed College")
    assert (a["Institution: district"], a["Institution: type"], a["Institution: status"]) == ("Madurai", "Government college", "accepted")
    assert (a["Institutional Coordinator"], a["Coordinator: designation"], a["Coordinator: e-mail"]) == (
        "Coordinator of Anbu Listed", "Assistant Professor", "coord1@tests.example")
    assert (a["Head of the Institution"], a["Head: designation"], a["Head: e-mail"], a["Faculty Supervisor/Guide"]) == (
        "Dr. Head", "Principal", "head1@tests.example", "Dr. Guide")
    # the numbers as text, as they were typed: a leading nought stays
    assert (a["Mobile"], a["Coordinator: mobile"], a["Head: phone"], a["Guide: mobile"]) == ("9876500001", "9000000001", "04521234567", "09876500000")
    assert a["On the list of the Nodal Officer (28 Nov 2026)"] == "Yes" and a["Institution: Nodal HEI"]
    assert by_name["Bindu Listed"]["Verified on"] == "" and by_name["Chitra Listed"]["Status"] == "selected"
    # with a filter of the page, the export follows it
    one = xlsx_rows(admin.get("/console/applications/export.xlsx?sel=listed&details=inst&status=submitted").data)
    assert [row[2] for row in one[1:]] == ["Bindu Listed"]
    # every other application, with its institution where it has one
    other = xlsx_rows(admin.get("/console/applications/export.xlsx?sel=other&details=inst").data)
    rest = {row[2]: dict(zip(other[0], row)) for row in other[1:]}
    assert sorted(rest) == ["Deepa Other", "Ezhil Alone"]
    assert rest["Deepa Other"]["Institution: name on the portal"] == "Madurai Other College"
    assert rest["Deepa Other"]["On the list of the Nodal Officer (28 Nov 2026)"] == "No"
    # (a row ends at its last cell with something in it: the cells after it are not in the sheet)
    assert not rest["Ezhil Alone"].get("Institution: reference") and not rest["Ezhil Alone"].get("On the list of the Nodal Officer (28 Nov 2026)")
    # the export of before is as it was: 36 columns
    plain = xlsx_rows(admin.get("/console/applications/export.xlsx").data)
    assert len(plain[0]) == 36 and plain[0][-1] == "Submitted" and len(plain) == 6
    csv = admin.get("/console/applications/export.csv?sel=listed&details=inst").get_data(as_text=True)
    assert "Institution: reference" in csv.splitlines()[0] and csv.count("Listed College") == 3


def test_a_nodal_officer_sees_the_states_of_the_account():
    app, _ids, _apps = _portal()
    officer = _nodal(app, "nodal.tn@tests.example", ["Tamil Nadu"])
    r = officer.get(PAGE)
    assert r.status_code == 200
    page = r.get_data(as_text=True)
    assert _names(page) == ["Anbu Listed"]
    assert "<b>1</b> application(s) from the <b>1</b> institutions on the list(s) of your State/UT" in re.sub(r"\s+", " ", page)
    assert "📋 Applications · Nodal lists" in page
    kerala = _nodal(app, "nodal.kl@tests.example", ["Kerala"])
    assert _names(kerala.get(PAGE).get_data(as_text=True)) == ["Bindu Listed", "Chitra Listed"]
    assert _names(kerala.get("/console/applications?sel=other").get_data(as_text=True)) == []


def test_who_may_open_it():
    app, _ids, _apps = _portal()
    assert app.test_client().get(PAGE).status_code in (302, 401, 403)                  # nobody signed in
    agency = _staff(app, "agency@tests.example", "agency")                             # a role without the applications
    assert agency.get(PAGE).status_code in (302, 403)
