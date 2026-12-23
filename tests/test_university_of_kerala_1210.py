"""
The University of Kerala on the list of the Nodal Officer of Kerala and Lakshadweep (1.2.271). CICT, 10 December 2026, the last day
of the nomination, with the nomination form of the University of Kerala (KTS5-HEI-08849, Thiruvananthapuram, accepted on 27 November
2026, its student selected, its nomination closed since it was on no list): "add a new student for Kerala state ... nodal officer
authorized". It is now the 22nd institution of the list (993 on the lists) and submits its nomination as the others do, up to
nominate.listed_until.

    python -m pytest tests/test_university_of_kerala_1210.py -q
"""
import json

from conftest import ROOT, make_app
from test_dates_hidden_1122 import _at
from test_listed_nomination_1128 import _live

REF = "KTS5-HEI-08849"


def test_on_the_list_of_kerala():
    lists = json.loads((ROOT / "data" / "selected_lists.json").read_text(encoding="utf-8"))
    (kl,) = [one for one in lists["lists"] if one["states"] == ["Kerala", "Lakshadweep"]]
    assert len(kl["refs"]) == 22 and kl["refs"][-1] == REF and lists["total"] == 994      # 994 since 1.2.283
    assert sum(len(one["refs"]) for one in lists["lists"]) == 994 and sum(one["refs"].count(REF) for one in lists["lists"]) == 1
    assert "also the University of Kerala (KTS5-HEI-08849)" in lists["about"] and lists["date"] == "2026-11-28"
    from kts import heis as HEI
    app = make_app(ADMIN_PASSWORD=None)
    with app.app_context():
        assert HEI.on_list({"ref": REF, "state": "Kerala"}) and HEI.on_list({"ref": REF, "state": "Lakshadweep"})
        assert not HEI.on_list({"ref": REF, "state": "Tamil Nadu"}) and len(HEI.selected_lists()["Kerala"]) == 22


def test_it_selects_and_nominates_up_to_the_last_moment(monkeypatch):
    from kts import heis as HEI
    from kts.db import all_settings, query
    from test_campus import _portal
    app = _portal()
    inst, coord, token = _live(app, state="Kerala", ref=REF)
    _at(monkeypatch, "2026-12-10T16:00:00")
    with app.app_context():
        row = query("SELECT * FROM institutions WHERE id = ?", (inst["id"],), one=True)
        assert HEI.listed_open(row, all_settings()) and HEI.flow_mail(all_settings(), row)
    page = coord.post("/institution/winner", data={"_csrf": token, "action": "enter", "name": "Kerala Scholar", "email": "scholar@tests.example",
                                                   "mobile": "9000000303", "lang": "ml"}, follow_redirects=True).get_data(as_text=True)
    assert "Kerala Scholar is selected" in page
    _at(monkeypatch, "2026-12-31T17:01:00")
    with app.app_context():
        assert not HEI.listed_open(row, all_settings())
