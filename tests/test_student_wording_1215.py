"""
"Student", not "student delegate" (version 1.2.280; CICT, 15 December 2026: "where ever student delegate is mentioned in email or
other areas in kts portal change into student not student delegate"). The Ministry's D.O. letters of 9 October, 31 October and
13 November 2026 call them students. The ten strings that named them, in all 23 languages; the certificate of participation of the
inauguration; the Console; the privacy policy. The Tamil Nadu delegations travelling to Kashi stay delegations.

    python -m pytest tests -q
"""
import re

from conftest import make_app
from test_dashboard import _portal

KEYS = ("home.stat_apps", "status.selected", "inaug.card_text", "dash.intro", "dash.grid_title", "dash.details_title",
        "dash.details_note", "dash.delegate", "pg.intro", "pg.m_app")
EN = {
    "home.stat_apps": "Students registered",
    "status.selected": "Selected · KTS 5.0 student",
    "inaug.card_text": "The students attend the inauguration of Kashi Tamil Sangamam 5.0 online. Watch the live stream and enter the "
                       "attendance code announced during it: you then receive a certificate of participation.",
    "dash.intro": "Where the programme stands in each State/UT: the Participating Institutions registered, the students who took an "
                  "institution's online test, and the students registered and verified, beside the number of Annexure-I of the D.O. "
                  "letter of the Ministry of Education.",
    "dash.grid_title": "Students registered, against the number to be selected",
    "dash.details_title": "Each State/UT: its Nodal Officer, its Participating Institutions and their students",
    "dash.details_note": "The name of a student is shown once the Nodal Officer has verified the student, with the institution, as the "
                         "students agreed on registering; no other detail of a student is shown.",
    "dash.delegate": "Student: {name}",
    "pg.intro": "How far the institutions of the Students' Engagement Programme have come, live: from registration on the portal to "
                "the assessment of their students, the registration of the students and their verification by the Nodal Officers. "
                "Counts only, never a name.",
    "pg.m_app": "Students registered",
}
# the words for "delegate" in the strings of the 23 languages before 1.2.280
DELEGATE = ("delegat", "प्रतिनिध", "नुमाइंद", "थान्दै", "প্রতিনিধি", "প্ৰতিনিধি", "ପ୍ରତିନିଧି", "মীহুৎ", "ᱯᱨᱚᱛᱤᱱᱤᱫᱷᱤ", "பிரதிநிதி",
            "ప్రతినిధ", "ಪ್ರತಿನಿಧಿ", "പ്രതിനിധി", "પ્રતિનિધિ", "ਪ੍ਰਤੀਨਿਧ", "مندوب", "نُمایَند")


def _text(page):
    """What a reader sees of a page: no script, style, comment, tag or attribute."""
    page = re.sub(r"(?s)<script.*?</script>|<style.*?</style>|<!--.*?-->", " ", page)
    return re.sub(r"<[^>]+>", " ", page)


def test_the_english_strings():
    from kts.i18n import CATALOG
    assert {k: CATALOG["en"][k] for k in KEYS} == EN


def test_no_language_calls_the_students_delegates():
    from kts.i18n import CATALOG
    assert len(CATALOG) == 23
    for code, catalogue in CATALOG.items():
        for key in KEYS:
            value = catalogue[key].lower()
            assert not [w for w in DELEGATE if w in value], (code, key, catalogue[key])
        assert catalogue["dash.delegate"].count("{name}") == 1, code


def test_the_delegations_to_kashi_stay_delegations():
    from kts.i18n import CATALOG
    en = CATALOG["en"]
    assert "Twelve delegations from Tamil Nadu" in en["home.j1"] and "delegate logistics" in en["agency.iitm.role"]
    assert "the KTS 5.0 delegations travelling to Kashi" in en["agency.irctc.role"]


def test_the_dashboard_and_the_progress_page_say_student():
    app = _portal()
    client = app.test_client()
    dash = client.get("/dashboard?lang=en").get_data(as_text=True)
    assert "✓ <bdi>Student: Campus Student 1</bdi>" in dash and "Students registered, against the number to be selected" in dash
    for path in ("/dashboard?lang=en", "/progress?lang=en", "/?lang=en"):
        seen = _text(client.get(path).get_data(as_text=True)).lower()
        assert "student delegate" not in seen, path
    for path in ("/dashboard?lang=en", "/progress?lang=en"):
        assert "delegat" not in _text(client.get(path).get_data(as_text=True)).lower(), path


def test_the_privacy_policy():
    client = make_app(ADMIN_PASSWORD=None).test_client()
    for lang, word, student in (("en", "delegat", "select the students"), ("hi", "प्रतिनिध", "विद्यार्थियों का चयन करने"),
                                ("ta", "பிரதிநிதி", "மாணவர்களைத் தேர்வு செய்யவும்")):
        page = client.get(f"/privacy-policy?lang={lang}").get_data(as_text=True)
        assert student in page and word not in page.lower(), lang
