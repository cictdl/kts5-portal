"""
How to take part (version 1.2.53): the steps of the students, the participating institutions and the
Nodal Officers, with the dates of the settings; the guide of the institutions to print; the Help page
as the D.O. letter of 9 October 2026 has it (no test of CICT, no admit card).

    python -m pytest tests -q
"""
import json
import re

import pytest
from markupsafe import escape

from conftest import ROOT, make_app

CODES = sorted(p.stem for p in (ROOT / "data" / "i18n").glob("*.json"))
PLACEHOLDERS = ("{hei_end}", "{hei_select_end}", "{camp_from}", "{camp_to}", "{reg_end}", "{verify_end}", "{questions}", "{minutes}", "{email}", "{phone}")


@pytest.fixture(scope="module")
def site():
    from kts.db import set_setting
    app = make_app(ADMIN_PASSWORD=None)
    with app.app_context():
        set_setting("reg.end", "2026-11-24")
    return app.test_client()


def _page(client, path, lang="en"):
    r = client.get(f"{path}{'&' if '?' in path else '?'}lang={lang}")
    assert r.status_code == 200, (path, lang)
    return r.get_data(as_text=True)


def test_the_three_parts_with_their_dates_and_links(site):
    page = _page(site, "/how-to-take-part")
    # no part for students since 1.2.192 (tests/test_list_1116.py)
    for heading in ("How to take part", "For participating institutions", "For Nodal Officers of the States/UTs"):
        assert heading in page
    assert "For students" not in page
    # the dates of the settings in the steps
    assert "<b>Register your institution by 21 Nov 2026</b>" in page and "<b>Submit the nomination by 24 Nov 2026</b>" in page
    assert "<b>Assess your students by 23 Nov 2026</b>" in page and "Between 22 Oct 2026" not in page
    # the Nodal Officers accept the institutions up to the last day of the selection (the revised D.O. letter, 1.2.110)
    # without a reserve list since 1.2.198 (tests/test_no_reserve_1117.py)
    # no selection of institutions since 1.2.201; the step of the Nodal Officer says so since 1.2.202
    assert "see the institutions registered for your State/UT: every institution that registers is a Participating Institution" in page
    assert "Selection of the Participating Institutions by the Nodal Institutions</div><div class=\"val\">22 Nov 2026</div>" in page
    assert "<b>Verify the registered students by 05 Dec 2026</b>" in page
    assert not any(p in page for p in PLACEHOLDERS)
    for href in ('href="/institutions"', 'href="/institutions/register"', 'href="/institution/login"',
                 'href="/nodal-institutions"', 'href="/console/login"', 'href="/how-to-take-part/institutions"',
                 "KTS5-nomination-form.pdf"):
        assert href in page, href
    # the students' registration and status hidden (1.2.147)
    assert 'href="/register"' not in page and 'href="/status"' not in _off_menu(page)      # (in the menu since 1.2.274)
    assert 'href="#students"' not in page and 'id="institutions"' in page and 'id="nodal"' in page


@pytest.mark.parametrize("code", CODES)
def test_every_language_keeps_the_dates(site, code):
    catalog = json.loads((ROOT / "data" / "i18n" / f"{code}.json").read_text(encoding="utf-8"))
    en = json.loads((ROOT / "data" / "i18n" / "en.json").read_text(encoding="utf-8"))
    for key, source in en.items():
        if key.startswith("guide."):
            assert sorted(re.findall(r"\{\w+\}", catalog[key])) == sorted(re.findall(r"\{\w+\}", source)), (code, key)
    for path in ("/how-to-take-part", "/how-to-take-part/institutions"):
        page = _page(site, path, code)
        assert not any(p in page for p in PLACEHOLDERS), (code, path)
        assert str(escape(catalog["guide.i1_t"].split("{")[0].strip()[:12])) in page, (code, path)


def test_the_guide_of_the_institutions_to_print(site):
    page = _page(site, "/how-to-take-part/institutions")
    assert "<h1>Guide for participating institutions</h1>" in page and "data-print" in page
    # no step "Select one student on merit" since 1.2.192: the choice of the student is the last of the instructions of step 3
    assert "Sign in to the institution&#39;s page" in page and "Select one student on merit" not in page
    assert '<b class="hs-st">Select one student</b>' in page
    assert "For students" not in page and "Check that your institution takes part" not in page
    assert "Verify the registered students" not in page
    assert "/how-to-take-part</bdi>" in page


def test_the_help_page_follows_the_letter_of_the_ministry(site):
    # the Institutional Coordinator submits the nomination (1.2.158)
    for lang, words in (("en", ("How to take part", "For participating institutions", "Its Institutional Coordinator submits the student's nomination")),
                        ("hi", ("भाग कैसे लें", "सहभागी संस्थानों के लिए", "संस्थान के पृष्ठ पर विद्यार्थी का नामांकन प्रस्तुत करते हैं")),
                        ("ta", ("பங்கேற்கும் முறை", "பங்கேற்கும் கல்வி நிறுவனங்களுக்கு", "மாணவரின் பரிந்துரையைச் சமர்ப்பிக்க வேண்டும்"))):
        page = _page(site, "/help", lang)
        for w in words:
            assert w in page, (lang, w)
        for gone in ("11:30", "12:00 IST", "admit card", "प्रवेश-पत्र", "அனுமதிச் சீட்டு"):
            assert gone not in page, (lang, gone)
        assert 'href="/how-to-take-part"' in page and 'href="/institution/login"' in page and 'href="/how-to-take-part/institutions"' in page


def test_the_guide_is_found_from_the_menu_the_home_page_and_the_sitemap(site):
    home = _page(site, "/")
    assert home.count('href="/how-to-take-part"') >= 2   # the menu and the button of the hero
    assert 'href="/how-to-take-part"' in _page(site, "/examination")
    assert 'class="btn" href="/how-to-take-part"' in _page(site, "/register")   # no form for a student since 1.2.182
    assert 'href="/how-to-take-part"' in _page(site, "/sitemap")
    assert "/how-to-take-part" in site.get("/sitemap.xml").get_data(as_text=True)


def test_the_closed_registration_page_leads_to_the_guide():
    from kts.db import set_setting
    app = make_app(ADMIN_PASSWORD=None)
    with app.app_context():
        set_setting("reg.start", "2099-01-01")
    page = app.test_client().get("/register?lang=en").get_data(as_text=True)
    assert "Registration opens on" in page and 'class="btn" href="/how-to-take-part"' in page


def test_the_home_page_tells_the_institutions_what_they_do(site):
    """The paragraph for the Higher Educational Institutions under the hero (1.2.55), with its links."""
    home = _page(site, "/")
    # the selection of the Participating Institutions by the Nodal Institutions (the revised D.O. letter, 1.2.111)
    text = ("All interested Higher Educational Institutions register on this portal, and every institution that registers is a "
            "Participating Institution. The Participating Institutions access the multilingual "      # 1.2.202
            "study resources hosted here, assess their interested students on the theme “Thirukkural Payilvom – Thirukkural "
            "Abhyas Karen”, and register one student nominated on merit, duly endorsed by the Head of the Institution. Detailed "
            "programme guidelines and timelines are available here.")
    assert "<h2" in home and "For Higher Educational Institutions</h2>" in home and text in home
    section = home.split('class="section hei-intro"')[1].split("</section>")[0]
    assert re.findall(r'href="([^"]+)"', section) == ["/how-to-take-part", "/schedule", "/resources", "/institutions/register"]
    assert ">Programme guidelines<" in section and ">Timelines<" in section
    # right under the hero, before the dates
    assert home.index("hei-intro") < home.index('class="kd-box"')   # the key dates (1.2.152)
    catalog = json.loads((ROOT / "data" / "i18n" / "ta.json").read_text(encoding="utf-8"))
    assert catalog["home.hei_title"] in _page(site, "/", "ta")
from test_students_hidden import _off_menu  # noqa: E402
