"""
IIT Roorkee on the list of the Nodal Officer of Uttarakhand (1.2.258). CICT, 2 December 2026: "in submitted Applications, is there any
Applications · institutions selected by the Nodal Officers. then add" - "i found a student IIT Roorkee"; asked what to add: "Add IIT
Roorkee to list". IIT Roorkee (KTS5-HEI-08740) took part and had submitted its nomination on 27 November 2026, but was not among the
four institutions of the list of Uttarakhand of 28 November 2026; it is now the fifth, and its nomination is among those of the
lists - on the Console's page of the Nodal lists, in its count and in its export.

    python -m pytest tests/test_iit_roorkee_1202.py -q
"""
import json
import re

from conftest import ROOT, make_app
from test_public_fixes import _staff
from test_reserve_1111 import _insert
from test_timeline import _sql

REF = "KTS5-HEI-08740"
PAGE = "/console/applications/selected-institutions"


def test_on_the_list_of_uttarakhand():
    lists = json.loads((ROOT / "data" / "selected_lists.json").read_text(encoding="utf-8"))
    (uk,) = [one for one in lists["lists"] if one["states"] == ["Uttarakhand"]]
    assert len(uk["refs"]) == 5 and uk["refs"][-1] == REF and lists["total"] == 994      # 992 since 1.2.270, 993 since 1.2.271, 994 since 1.2.283
    assert sum(len(one["refs"]) for one in lists["lists"]) == 994 and sum(one["refs"].count(REF) for one in lists["lists"]) == 1
    assert "also IIT Roorkee of Uttarakhand (KTS5-HEI-08740)" in lists["about"] and lists["date"] == "2026-11-28"
    from kts import heis as HEI
    app = make_app(ADMIN_PASSWORD=None)
    with app.app_context():
        assert HEI.on_list({"ref": REF, "state": "Uttarakhand"}) and not HEI.on_list({"ref": REF, "state": "Uttar Pradesh"})
        assert len(HEI.selected_lists()["Uttarakhand"]) == 5


def _roorkee():
    """IIT Roorkee as the live portal has it: accepted, its nomination submitted on 27 November 2026; and an institution of
    Uttarakhand on no list, with its own nomination."""
    from kts.db import execute
    from kts.utils import make_app_no
    app = make_app(ADMIN_PASSWORD=None)
    ids = {"iit": _insert(app, "IIT Roorkee", "Uttarakhand", "Haridwar", "accepted", ref=REF),
           "other": _insert(app, "Dehradun Other College", "Uttarakhand", "Dehradun", "accepted")}
    apps = {}
    with app.app_context():
        for n, (name, inst) in enumerate((("Ira Roorkee", "iit"), ("Om Other", "other")), 1):
            row = execute("INSERT INTO applications(full_name, gender, dob, mobile, email, state, college_name, college_key, college_state, "
                          "pref_lang, status, institution_id, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (name, "F", "2004-05-06", f"98760{n:05d}", f"uk{n}@tests.example", "Uttarakhand", name.split()[1] + " college",
                           f"name:uk {n}|uttarakhand", "Uttarakhand", "hi", "submitted", ids[inst],
                           "2026-11-27T05:57:00+00:00", "2026-11-27T05:57:00+00:00"))
            execute("UPDATE applications SET app_no = ? WHERE id = ?", (make_app_no(row), row))
            execute("UPDATE institutions SET application_id = ? WHERE id = ?", (row, ids[inst]))
            apps[name] = row
    return app, ids, apps


def test_its_nomination_on_the_page_of_the_nodal_lists():
    app, ids, apps = _roorkee()
    admin = _staff(app, "admin@tests.example", "superadmin")
    page = admin.get(PAGE).get_data(as_text=True)
    names = sorted(set(re.findall(r"(Ira Roorkee|Om Other)", page)))
    assert names == ["Ira Roorkee"]
    row = page[page.index("<td>Ira Roorkee<"):]
    assert f"<code>{REF}</code>" in row[:row.index("</tr>")]
    head = page[page.index('id="listed-head"'):]
    head = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", head[:head.index("</div>")]))
    assert "1 application(s) from the 1 institutions on the lists: submitted 1." in head
    # the page of all the applications: on the lists, or not
    listed = admin.get("/console/applications?sel=listed").get_data(as_text=True)
    other = admin.get("/console/applications?sel=other").get_data(as_text=True)
    assert "Ira Roorkee" in listed and "Om Other" not in listed and "Om Other" in other and "Ira Roorkee" not in other
    # the export with all the details says so
    r = admin.get("/console/applications/export.csv?sel=listed&details=inst")
    assert r.status_code == 200
    text = r.get_data(as_text=True)
    lines = [line for line in text.splitlines() if "Ira Roorkee" in line]
    assert len(lines) == 1 and REF in lines[0] and lines[0].rstrip().endswith("Yes") and "Om Other" not in text
    # nothing of the institution or of the application has changed; no mail
    assert _sql(app, "SELECT status, application_id FROM institutions WHERE id = ?", (ids["iit"],)) == [("accepted", apps["Ira Roorkee"])]
    assert _sql(app, "SELECT status FROM applications WHERE id = ?", (apps["Ira Roorkee"],)) == [("submitted",)]
    assert _sql(app, "SELECT COUNT(*) FROM outbox") == [(0,)]


def test_among_the_selected_institutions_of_the_public_page():
    from test_two_sections_1126 import _main, _names, _sections
    app, _ids, _apps = _roorkee()
    sections = _sections(_main(app))
    # registered: both; selected (the section of the lists): IIT Roorkee alone, under Uttarakhand
    assert sorted(_names(sections["registered"])) == ["Dehradun Other College", "IIT Roorkee"]
    assert _names(sections["selected"]) == ["IIT Roorkee"] and 'id="sel-uttarakhand"' in sections["selected"]
