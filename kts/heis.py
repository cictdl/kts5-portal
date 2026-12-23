"""
The participating Higher Educational Institutions of the States/UTs (version 1.2.41).

As the revised D.O. letter of the Ministry sets out (26 October 2026): every interested institution registers; the Nodal
Institution of each State/UT scrutinises them and selects the number of Participating Institutions that Annexure-I prescribes
(cap_of), by the Standard Operating Procedure of Annexure-V (SOP: the marks of its evaluation committee, 1.2.111), and keeps a
reserve list (status 'reserve'); each selected institution nominates one student and one Faculty Supervisor/Guide, endorsed by
the Head of the Institution.

Annexure-I of the D.O. letter of 31 October 2026 (1.2.135) pairs five Union Territories with a State under one Nodal
Institution and one number: Gujarat and Dadra and Nagar Haveli and Daman and Diu; Kerala and Lakshadweep; Punjab and
Chandigarh; Tamil Nadu and Andaman and Nicobar Islands; Jammu and Kashmir and Ladakh ("covers" in data/nodal_heis.json). An
institution and a student keep their own State/UT; the Nodal Institution, the number and the reserve list, the scope of the
Nodal Officers and the figures State/UT by State/UT are those of the row of Annexure-I (row_of, nodal_state_of, group_of,
with_covered, label_of, unit_name).

* An institution applies on the website (/institutions/register) while hei.open is on and up to
  hei.end: its name, type, State/UT, district, AISHE code, its Head and a coordinator/Faculty
  Supervisor. The Head and the coordinator get a mail with the reference; so do the Nodal Officers
  of the State/UT.
* The Nodal Officer of the State/UT (or CICT) accepts or declines it in Console > Institutions;
  the Head and the coordinator hear the decision by mail.
* The accepted institutions are listed on the website, State/UT by State/UT (/institutions,
  hei.public), and a student who registers chooses one of them, or says that the institution is
  not listed (applications.institution_id stays empty: the Nodal Officer sees it). One student per
  institution: a second registration for the same institution is refused while the first is
  neither withdrawn nor rejected.
"""
import json
import re
import secrets
from datetime import date, time, timedelta
from functools import lru_cache

from flask import current_app

from .db import JK_LIST_NOTE, NODAL_LISTS_1126, execute, get_db, get_setting, query, utcnow
from .i18n import dates_public
from .utils import college_key, inst_signin_words, now_ist, send_later, send_mail

# identified: in the list of the Nodal Institution (Annexure-II), invited, not yet registered (1.2.43); accepted: a selected
# Participating Institution; reserve: in the reserve list of the Nodal Institution, to replace one that drops out (1.2.111)
STATUSES = ["identified", "pending", "accepted", "reserve", "declined"]

# Annexure-V of the D.O. letter of 31 October 2026 (1.2.155; six criteria of 25/20/20/15/10/10 in the letter of 26 October before),
# 3. Selection criteria: (key, criterion, maximum marks, scoring parameters, evidence, the marks the parameters give). Total 100;
# recommended qualifying benchmark 60. Criterion 5, institutional and disciplinary diversity (20), is marked as its two parts: A, the
# institution type (up to 10), and B, the disciplines (up to 10). In a tie (paragraph 4): higher marks in institutional readiness, then
# in academic engagement with the Thirukkural, then in geographical representation, then the earlier complete registration.
SOP = [("readiness", "1. Institutional readiness", 20,
        "All four requirements: (i) Nodal/Institutional Coordinator identified; (ii) adequate faculty support available; (iii) arrangements "
        "made for student assessment; (iv) readiness to undertake the one-month academic engagement. 20 marks: all four fulfilled; "
        "15: any three; 10: any two; 5: any one; 0: none.",
        "Institutional undertaking and implementation plan", (0, 5, 10, 15, 20)),
       ("outreach", "2. Proposed student outreach", 20,
        "20 marks: 200 or more students proposed for mobilisation; 15: 150–199 students; 10: 100–149; 5: 50–99; 0: fewer than 50.",
        "Number of students proposed and outreach plan", (0, 5, 10, 15, 20)),
       ("academic", "3. Academic engagement with the Thirukkural", 20,
        "All four components: (i) use of prescribed resources; (ii) faculty-guided study; (iii) preparation of an article/research note; "
        "(iv) presentation. 20 marks: all four covered; 15: any three; 10: any two; 5: any one; 0: none.",
        "Academic activity plan (preference for the study of the Thirukkural in any of the 22 scheduled Indian languages)", (0, 5, 10, 15, 20)),
       ("geography", "4. Geographical representation", 20,
        "20 marks: located in or substantially serves an Aspirational District or an otherwise under-represented district/region of "
        "the State/UT; 15: strengthens the representation of a district/region with limited representation among the institutions under "
        "consideration; 10: provides additional district/regional representation; 5: the district/region is already adequately represented.",
        "Institution location, district coverage and distribution of eligible applications", (5, 10, 15, 20)),
       ("diversity_type", "5A. Institutional diversity: institution type", 10,
        "10 marks: the selection adds an institution type not represented, or not adequately represented, in the proposed State/UT "
        "list; 5: the type is already adequately represented. Types: University; College; Standalone Institution; Institution of "
        "National Importance/other specialised HEI.",
        "Institution profile, AISHE details", (5, 10)),
       ("diversity_disc", "5B. Disciplinary diversity", 10,
        "10 marks: programmes offered in four broad disciplinary groups; 7: three; 5: two; 2: one. Groups: (i) Arts, Humanities, "
        "Languages and Social Sciences; (ii) Science and Mathematics; (iii) Engineering, Technology and Technical Education; "
        "(iv) Commerce, Management, Law, Education, Medical/Allied and other professional disciplines.",
        "Programme/course information", (2, 5, 7, 10))]
SOP_BENCHMARK = 60
# selected, or on the reserve list, without the marks of Annexure-V: before 1.2.174, which asks for the marks first
UNMARKED_SQL = "status IN ('accepted', 'reserve') AND sop_total IS NULL"


def _recorded(row):
    try:
        marks = json.loads(row["sop_scores"] or "{}")
    except (ValueError, TypeError):
        return {}
    return marks if isinstance(marks, dict) else {}


def sop_legacy(row):
    """
    The marks recorded on the six criteria of the letter of 26 October 2026 (before 1.2.155), which no longer count: {criterion: marks},
    or {} for marks of the present criteria or none.
    """
    marks = _recorded(row)
    return marks if "record" in marks or ("diversity" in marks and "diversity_type" not in marks) else {}


def sop_marks(row):
    """{criterion: marks} of the institution, as the committee recorded them on the present criteria; {} when not yet."""
    marks = _recorded(row)
    if sop_legacy(row):
        return {}
    return {key: int(marks[key]) for key, *_ in SOP if isinstance(marks.get(key), int)}


def sop_order(row):
    """
    The order of Annexure-V, best first: the total, then the tie-breaks of its paragraph 4, then the earlier registration; then
    the reference, so that institutions equal in all of these have one order wherever they are listed (1.2.174).
    """
    marks = sop_marks(row)
    return (-(row["sop_total"] if row["sop_total"] is not None else -1), -marks.get("readiness", 0), -marks.get("academic", 0),
            -marks.get("geography", 0), row["created_at"] or "", row["id"])


def reserve_by_unit(states):
    """
    The reserve lists, one for each row of Annexure-I in the order of `states`: [(State/UT of the row, [institutions])], each in
    the order of the marks of Annexure-V (sop_order), a paired Union Territory with its State. A reserve list has no upper limit
    (CICT, 11 November 2026, 1.2.174; ordinarily up to 20 per cent of the number of Annexure-I before). An institution put on
    the reserve list without marks (the marks may be recorded at a later stage, 1.2.175) has no place in that order: it comes
    after those that have marks, in the order of the names, and takes its place once its marks are recorded.
    """
    by = {}
    for r in query("SELECT * FROM institutions WHERE status = 'reserve'"):
        by.setdefault(nodal_state_of(r["state"]), []).append(r)
    units = list(dict.fromkeys(nodal_state_of(s) for s in states))
    return [(u, sorted((r for r in by[u] if r["sop_total"] is not None), key=sop_order)
             + sorted((r for r in by[u] if r["sop_total"] is None), key=lambda r: ((r["name"] or "").casefold(), r["id"])))
            for u in units if u in by]


# ---- the districts reached (1.2.174) ---------------------------------------------------------------------------------------------
# An institution writes its district as it likes: "Kachchh", "Kutch", "Kachchh (Bhuj)", "Vadodra", "BANGALORE URBAN". To count the
# districts, two spellings of one name are brought to one key: the words that do not name the district are left out, a name the
# district is also known by gives its present one, and of each word the letters stay without their vowels, the h of an aspirate
# and a doubled letter (Thiruvallur, Tiruvalur: trvlr).
DISTRICT_NOISE = {"district", "distt", "dist", "dt", "city", "town", "urban", "the", "and", "ji"}
# the words that tell two districts of one name apart: a name with one of them is never taken for the district of its other
# words (Bengaluru Rural, Mumbai Suburban, Kanpur Dehat, North 24 Parganas; Rae Bareli is not Bareilly)
DISTRICT_APART = {"north", "south", "east", "west", "central", "upper", "lower", "new", "old", "rural", "suburban", "metropolitan",
                  "metro", "dehat", "purba", "purbi", "purvi", "paschim", "pashchim", "paschimi", "uttar", "uttara", "dakshin", "dakshina",
                  "sub", "suburb", "suburbs", "rae"}
DISTRICT_NAMES = {
    "sas": "mohali", "metro": "metropolitan", "pargana": "parganas", "pgs": "parganas", "anantapur": "anantapuramu",
    "ananthapur": "anantapuramu", "anantpur": "anantapuramu", "gayaji": "gaya", "sub": "suburban", "suburb": "suburban",
    "suburbs": "suburban",
    "pondicherry": "puducherry", "pondy": "puducherry", "kutch": "kachchh", "kachh": "kachchh", "gulbarga": "kalaburagi",
    "bangalore": "bengaluru", "banglore": "bengaluru", "mysore": "mysuru", "belgaum": "belagavi", "shimoga": "shivamogga",
    "bellary": "ballari", "tumkur": "tumakuru", "trichy": "tiruchirappalli", "tiruchi": "tiruchirappalli", "tanjore": "thanjavur",
    "tuticorin": "thoothukudi", "madras": "chennai", "bombay": "mumbai", "calcutta": "kolkata", "baroda": "vadodara", "poona": "pune",
    "gurgaon": "gurugram", "allahabad": "prayagraj", "faizabad": "ayodhya", "trivandrum": "thiruvananthapuram",
    "calicut": "kozhikode", "quilon": "kollam", "alleppey": "alappuzha", "palghat": "palakkad", "trichur": "thrissur",
    "cannanore": "kannur", "cochin": "ernakulam", "kochi": "ernakulam", "balasore": "baleshwar", "vizag": "visakhapatnam",
    "benares": "varanasi", "banaras": "varanasi", "kashi": "varanasi", "nasik": "nashik", "aurangabad": "sambhajinagar",
    "osmanabad": "dharashiv", "ahmednagar": "ahilyanagar", "hoshangabad": "narmadapuram"}


def _once(s):
    return re.sub(r"(.)\1+", r"\1", s)


def _district_word(word):
    kept = []
    for ch in word.replace("w", "v"):
        if ch == "h" and kept and kept[-1] not in "aeiou":
            continue
        kept.append(ch)
    s = "".join(kept)
    return _once(s[:1] + re.sub(r"[aeiouy]", "", s[1:]))


def _district_aside(match):
    """What stays of a parenthesis: itself when it only tells two districts apart ("(Metro)", "(North)", "(Rural)"), else nothing."""
    words = [DISTRICT_NAMES.get(w, w) for w in re.findall(r"[a-z]+", match.group(1)) if w not in DISTRICT_NOISE]
    return " %s " % match.group(1) if words and all(w in DISTRICT_APART for w in words) else " "


def district_words(text):
    """The words that name a district, as an institution wrote it, each with its key: [(word, key)]; [] when it names none."""
    text = (text or "").lower()
    words = re.findall(r"[a-z]+", re.sub(r"\((.*?)\)", _district_aside, text)) or re.findall(r"[a-z]+", text)
    words = [DISTRICT_NAMES.get(w, w) for w in words if w not in DISTRICT_NOISE]
    return list(dict.fromkeys((w, _district_word(w)) for w in words))


def districts_reached(places):
    """
    The number of districts among (State/UT, district as written) pairs. Two spellings of one district count once. A name written
    with another beside it ("Kachchh Bhuj", "Kanpur Nagar") is the district of its first words when the State/UT has that one on
    its own, or of its other words when they are written there letter for letter ("Sri Muktsar Sahib", "Muktsar"); never when a
    word tells two districts apart (Bengaluru Rural, Mumbai Suburban, Kanpur Dehat).
    """
    by = {}
    for state, text in places:
        words = district_words(text)
        if words:
            by.setdefault(state, []).append(words)
    total = 0
    for entries in by.values():
        spelt = {"".join(w for w, _k in ws) for ws in entries}
        found = set()
        for ws in entries:
            key = _once("".join(k for _w, k in ws))
            if len(ws) > 1 and not any(w in DISTRICT_APART for w, _k in ws):
                for n in range(len(ws) - 1, 0, -1):   # the first words, the longest run first: as the State/UT has them written
                    word = "".join(w for w, _k in ws[:n])
                    if len(word) >= 5 and word in spelt:   # by the letters, not the key: Baloda Bazar is not Balod
                        key = _once("".join(k for _w, k in ws[:n]))
                        break
                else:   # another run of its words: only as the State/UT has it written, letter for letter
                    runs = [ws[i:j] for i in range(1, len(ws)) for j in range(i + 1, len(ws) + 1)]
                    for run in sorted(runs, key=len, reverse=True):
                        word = "".join(w for w, _k in run)
                        if len(word) >= 6 and word in spelt:
                            key = _once("".join(k for _w, k in run))
                            break
            found.add(key)
        total += len(found)
    return total
# what an institution writes, in English, as the student does
# Annexure-IV of the D.O. letter of 9 October 2026: the Institutional Coordinator and the Faculty Supervisor/Guide, each with
# name, designation, mobile and e-mail (1.2.46)
ENGLISH = ["name", "district", "head_name", "head_designation", "coord_name", "coord_designation", "guide_name", "guide_designation"]
REQUIRED = ["name", "itype", "state", "district", "head_name", "head_designation", "head_email", "head_phone",
            "coord_name", "coord_designation", "coord_email", "coord_mobile",
            "guide_name", "guide_designation", "guide_email", "guide_mobile"]
FIELDS = ["name", "itype", "state", "district", "aishe_code", "head_name", "head_designation", "head_email", "head_phone",
          "coord_name", "coord_designation", "coord_email", "coord_mobile",
          "guide_name", "guide_designation", "guide_email", "guide_mobile"]
EMAILS = ["head_email", "coord_email", "guide_email"]
MOBILES = ["coord_mobile", "guide_mobile"]


def ref_of(row_id):
    return f"KTS5-HEI-{row_id:05d}"


def phone_digits(value):
    """A phone number of India as 10 digits (a landline with its STD code), or '' when it is none."""
    digits = re.sub(r"\D", "", value or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits if len(digits) == 10 and digits[0] != "0" else ""


def selection_start(settings):
    """
    The first day of the selection by the Nodal Institutions (YYYY-MM-DD): the day after the last date of registration
    (hei.end) while that is not after hei.select_end; else the first day of the step of the schedule "hei_select"
    (data/timeline.json, as the Console keeps it), if it is before hei.select_end. Since 1.2.171 the registration (18
    November) runs past the selection (16-17 November). None without the two settings or such a day.
    """
    end, select_end = (settings.get("hei.end") or "")[:10], (settings.get("hei.select_end") or "")[:10]
    if not (end and select_end):
        return None
    after = (date.fromisoformat(end) + timedelta(days=1)).isoformat()
    if after <= select_end:
        return after
    seeds = json.loads((current_app.config["DATA_DIR"] / "timeline.json").read_text(encoding="utf-8"))
    title = next((e["title"] for e in seeds if e["key"] == "hei_select"), None)
    row = query("SELECT starts_at FROM events WHERE title = ? AND published = 1", (title,), one=True) if title else None
    first = (row["starts_at"] or "")[:10] if row else ""
    return first if first and first < select_end else None


def never_registered(row):
    """
    An institution that its Nodal Institution identified (the uploaded list, 1.2.43) and that has not completed its registration:
    it has no Head of the Institution, which the registration form asks for (1.2.173).
    """
    return bool(row["invited_by"]) and not (row["head_name"] or "").strip()


# the institutions selected, put on the reserve list or declined before they registered, in SQL (1.2.173)
UNREGISTERED_SQL = "status != 'identified' AND invited_by IS NOT NULL AND head_name = ''"


def busy_reason(row):
    """Why an institution cannot go back to invited: its selected student, its students, its online assessment (1.2.173); '' if none."""
    if row["application_id"] or row["winner_id"]:
        return "it has a selected student"
    if query("SELECT 1 FROM campus_students WHERE institution_id = ? LIMIT 1", (row["id"],), one=True):
        return "students have joined its assessment"
    if row["test_on"]:
        return "its online assessment is switched on"
    return ""


def back_to_invited(row):
    """
    The institution goes back to 'identified', invited again by mail with a new link, as when its Nodal Institution first invited
    it; the decision on it is cleared (1.2.173). Gives the row as it is now.
    """
    execute("UPDATE institutions SET status = 'identified', invite_token = ?, decision_note = '', decided_by = NULL, decided_at = NULL, "
            "updated_at = ? WHERE id = ?", (secrets.token_urlsafe(18), utcnow(), row["id"]))
    fresh = query("SELECT * FROM institutions WHERE id = ?", (row["id"],), one=True)
    mail_invited(fresh)
    return fresh


# ---- the invited list removed (1.2.188) -------------------------------------------------------------------------------------------
# CICT, 13 November 2026, of the 4,849 institutions of Maharashtra identified · invited: "how to remove the email list of
# maharashtra". An institution of an uploaded list on which nothing rests: identified, never registered (no Head of the
# Institution), without marks, students, an online assessment, a selected student, a nomination or a presentation.
REMOVABLE_SQL = ("status = 'identified' AND head_name = '' AND application_id IS NULL AND winner_id IS NULL AND test_on = 0 "
                 "AND sop_total IS NULL "
                 "AND NOT EXISTS (SELECT 1 FROM campus_students s WHERE s.institution_id = institutions.id) "
                 "AND NOT EXISTS (SELECT 1 FROM presentations p WHERE p.institution_id = institutions.id) "
                 "AND NOT EXISTS (SELECT 1 FROM applications a WHERE a.institution_id = institutions.id)")


def invited_counts(state):
    """
    Of the row of Annexure-I of this State/UT (a paired Union Territory with its State): the institutions of the invited list that
    remove_invited would remove, and the identified institutions it would leave.
    """
    members = group_of(state)
    marks = ",".join("?" * len(members))
    removable = query(f"SELECT COUNT(*) AS n FROM institutions WHERE state IN ({marks}) AND {REMOVABLE_SQL}", members, one=True)["n"]
    identified = query(f"SELECT COUNT(*) AS n FROM institutions WHERE state IN ({marks}) AND status = 'identified'", members, one=True)["n"]
    return removable, identified - removable


def remove_invited(state):
    """
    Removes the invited list of the row of Annexure-I of this State/UT, for good: every institution of REMOVABLE_SQL. Their
    invitation links stop working (the registration page says so and shows the form), and the invitations to them that still wait
    in the mail queue are not sent; a mail that went out stays in the record of the outbox. An institution that has registered,
    or on which anything rests, is not touched. All or nothing. Gives {"removed": institutions, "mails": invitations not sent}.
    """
    members = group_of(state)
    marks = ",".join("?" * len(members))
    conn = get_db()
    rows = conn.execute(f"SELECT id, name, invite_token, coord_email, head_email FROM institutions WHERE state IN ({marks}) AND {REMOVABLE_SQL}",
                        members).fetchall()
    tokens = {r["invite_token"] for r in rows if r["invite_token"]}
    invitations = {(address, f"KTS 5.0: {r['name']} is invited to register") for r in rows for address in (r["coord_email"], r["head_email"]) if address}
    waiting = []
    for m in conn.execute("SELECT id, to_addr, subject, body FROM outbox WHERE status = 'queued' AND subject LIKE 'KTS 5.0: % is invited to register'").fetchall():
        link = re.search(r"/institutions/register\?invite=([A-Za-z0-9_-]+)", m["body"])
        if (link and link.group(1) in tokens) or (m["to_addr"], m["subject"]) in invitations:
            waiting.append(m["id"])
    ids = [r["id"] for r in rows]
    removed = mails = 0
    try:
        for i in range(0, len(waiting), 500):
            part = waiting[i:i + 500]
            mails += conn.execute(f"DELETE FROM outbox WHERE status = 'queued' AND id IN ({','.join('?' * len(part))})", part).rowcount
        for i in range(0, len(ids), 500):
            part = ids[i:i + 500]
            conn.execute(f"DELETE FROM institution_reminders WHERE institution_id IN ({','.join('?' * len(part))})", part)
            removed += conn.execute(f"DELETE FROM institutions WHERE id IN ({','.join('?' * len(part))}) AND {REMOVABLE_SQL}", part).rowcount
    except Exception:
        conn.rollback()
        raise
    conn.commit()
    return {"removed": removed, "mails": mails}


def end_hour(settings):
    """
    The hour of the last day at which the registration of institutions closes (hei.end_time, IST; 1.2.208, CICT, 21 November
    2026: "5 pm is the deadline"), or None: at the end of the day.
    """
    m = re.fullmatch(r"\s*(\d{1,2})[:.](\d{2})\s*", settings.get("hei.end_time") or "")
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return None
    return time(int(m.group(1)), int(m.group(2)))


def hour_words(settings, lang):
    """", 5:00 PM" after the last day of the registration of institutions (", 17:00" in the other languages), or "" (1.2.208)."""
    hour = end_hour(settings)
    if hour is None:
        return ""
    if lang == "en":
        return f", {hour.hour % 12 or 12}:{hour.minute:02d} {'AM' if hour.hour < 12 else 'PM'}"
    return f", {hour.hour:02d}:{hour.minute:02d}"


def nominate_hour_words(lang, settings=None):
    """", 5:00 PM" after the last day of the nomination (reg.end_time; ", 17:00" in the other languages), or "" (1.2.209)."""
    value = settings.get("reg.end_time") if settings is not None else get_setting("reg.end_time")
    return hour_words({"hei.end_time": value}, lang)


def window(settings):
    """'open', 'off' (hei.open is off) or 'ended' (after hei.end, and from its hour hei.end_time on that day, 1.2.208)."""
    if settings.get("hei.open") != "1":
        return "off"
    end = (settings.get("hei.end") or "").strip()
    if end:
        now = now_ist()
        if now.date().isoformat() > end[:10]:
            return "ended"
        hour = end_hour(settings)
        if hour is not None and now.date().isoformat() == end[:10] and now.time().replace(second=0, microsecond=0) >= hour:
            return "ended"
    return "open"


def max_per_state():
    """The institutions accepted in one State/UT at most (hei.max_per_state), the same for every State/UT; 0: no limit."""
    try:
        return max(0, int(get_setting("hei.max_per_state") or 0))
    except ValueError:
        return 0


def cap_of(state):
    """
    The institutions that may be accepted in the State/UT at most: the number Annexure-I prescribes for it (the revised D.O.
    letter of 26 October 2026) while hei.cap_annexure is on, else hei.max_per_state; 0: no limit.
    """
    if get_setting("hei.cap_annexure") == "1" and allocation_of(state):
        return allocation_of(state)
    return max_per_state()


def nodal_heis():
    return json.loads((current_app.config["DATA_DIR"] / "nodal_heis.json").read_text(encoding="utf-8"))


def row_of(state):
    """The row of Annexure-I that covers the State/UT: its own, or the State it is paired with (1.2.135); None without one."""
    for h in nodal_heis():
        if state == h["state"] or state in h.get("covers", ()):
            return h
    return None


def nodal_state_of(state):
    """The State/UT of Annexure-I that this one belongs to: Lakshadweep gives Kerala; a State/UT of no row gives itself."""
    h = row_of(state)
    return h["state"] if h else state


def group_of(state):
    """The States/UTs of the row of Annexure-I that covers this one, the State first: Kerala or Lakshadweep gives both."""
    h = row_of(state)
    return [h["state"], *h.get("covers", [])] if h else [state]


def with_covered(states):
    """
    These States/UTs with the Union Territories that Annexure-I pairs with them, each after its State: ['Kerala'] gives
    ['Kerala', 'Lakshadweep'], ['Lakshadweep'] stays as it is (the scope of a Nodal Officer, a filter of the Console).
    """
    out = []
    for s in states:
        h = row_of(s)
        for x in [s] + (list(h.get("covers", [])) if h and h["state"] == s else []):
            if x not in out:
                out.append(x)
    return out


def label_of(state, lang=None):
    """The row of Annexure-I that covers the State/UT, as the letter names it, in the language of the reader: Kerala and Lakshadweep."""
    from .i18n import place, t
    names = [place(s, lang) for s in group_of(state)]
    label = names[0]
    for name in names[1:]:
        label = t("nodal.pair", lang).replace("{a}", label).replace("{b}", name)
    return label


def scope_label(states):
    """A Nodal Officer's States/UTs by the rows of Annexure-I: Kerala and Lakshadweep, Tamil Nadu and Andaman and Nicobar Islands."""
    return ", ".join(dict.fromkeys(label_of(s, "en") for s in states))


def unit_name(state):
    """The State/UT as a mail names it: itself, or, for a Union Territory paired in Annexure-I, the row (Kerala and Lakshadweep)."""
    return state if nodal_state_of(state) == state else label_of(state, "en")


def allocation_of(state):
    """The number of Participating Institutions to be selected in the State/UT (Annexure-I), or 0; a paired Union Territory shares its State's."""
    h = row_of(state)
    return int(h.get("allocation") or 0) if h else 0


def mail_invited(row):
    """The invitation to an institution identified by the Nodal Institution: it completes its registration with the link."""
    base = current_app.config["BASE_URL"]
    link = f"{base}/institutions/register?invite={row['invite_token']}"
    try:  # the last day of registration, from the settings (22 October 2026 until the launch moved it, 1.2.95)
        ends = date.fromisoformat(get_setting("reg.end"))
        by = f"{ends.day} {ends.strftime('%B %Y')}"
    except ValueError:
        by = "the date shown on the portal"
    for address in [a for a in dict.fromkeys([row["coord_email"], row["head_email"]]) if a]:
        send_mail(address, f"KTS 5.0: {row['name']} is invited to register",
                  f"Dear Sir/Madam,\n\nThe Nodal Institution of {unit_name(row['state'])} invites {row['name']} to register for "
                  f"Kashi Tamil Sangamam 5.0 – Thirukkural Payilvom, the nationwide Students' Engagement "
                  f"Programme of the Ministry of Education (the Sangamam at Varanasi: {_by(get_setting('kts.start'))} – "
                  f"{_by(get_setting('kts.end'))}).\n\n"
                  f"Please complete the registration of the institution on the KTS 5.0 portal with this link:\n\n{link}\n\n"
                  f"It asks for the Head of the Institution and confirms the Institutional Coordinator. "
                  + ("The Nodal Institution then "
                     "selects the Participating Institutions from those registered, under the Standard Operating Procedure "
                     "(Annexure-V of the D.O. letter of 31 October 2026) and within the number that Annexure-I prescribes; "
                     "registration does not by itself confer selection. A selected institution" if select_step() else
                     "Every institution that registers is a Participating Institution. A Participating Institution")      # 1.2.202
                  + " assesses its students on the "
                  f"Thirukkural (the portal offers a ready online test) and nominates one student on merit on the portal{' by ' + by + nominate_hour_words('en') if dates_public() else ''}. "
                  f"The steps and the dates are on the institution's page of the portal.\n\nReference: {row['ref']}\n\n"
                  f"Central Institute of Classical Tamil, Chennai")


RESERVE_MAIL_MARK = "migrate.reserve_off_1117.mail"


def mail_reserve_selected():
    """
    The mail to the institutions that came off the reserve list when it was done away with (1.2.198; CICT, 17 November 2026: "for
    the reserve list send an email"). init_db makes them selected and leaves them in a mark; here, once, at the start of the
    portal, each is told that it is selected, with the steps and the days of a selected institution (to its Head and its
    Institutional Coordinator). The mark is turned before the first mail is queued, so that none goes out twice; nothing is mailed
    after the last day of the nomination (a copy of the database of before, restored later). Gives the number of institutions told.
    """
    mark = query("SELECT value FROM settings WHERE key = ?", (RESERVE_MAIL_MARK,), one=True)
    try:
        ids = json.loads(mark["value"]) if mark else None
    except ValueError:
        ids = None
    if not isinstance(ids, list) or not ids:
        return 0
    late = now_ist().date().isoformat() > (get_setting("reg.end") or "9999")[:10]
    # the mark is turned only by the one that still finds the list in it: two starts of the portal at once send the mails once
    conn = get_db()
    turned = conn.execute("UPDATE settings SET value = ?, updated_at = ? WHERE key = ? AND value = ?",
                          ("not mailed: after the last day of the nomination" if late else f"mailing {len(ids)} institutions",
                           utcnow(), RESERVE_MAIL_MARK, mark["value"])).rowcount
    conn.commit()
    if late or turned != 1:
        return 0
    told = 0
    for iid in ids:
        row = query("SELECT * FROM institutions WHERE id = ? AND status = 'accepted'", (iid,), one=True)
        if row is None or not _to_institution(row):
            continue
        mail_decision(row, lead=(
            "Your institution is now a selected Participating Institution of Kashi Tamil Sangamam 5.0 – Thirukkural Payilvom. "
            f"The Nodal Institution of {unit_name(row['state'])} had placed it in the reserve list; the reserve list has been "
            "discontinued, and every institution that was in it is selected."))
        told += 1
    execute("UPDATE settings SET value = ?, updated_at = ? WHERE key = ?", (f"mailed {told} institutions", utcnow(), RESERVE_MAIL_MARK))
    return told


RESERVE_MAIL_AGAIN_MARK = "mail.reserve_selected_again_1117"


def mail_reserve_selected_again(first_now=0):
    """
    A second mail to the institutions that came off the reserve list, and to them only (1.2.200; CICT, 17 November 2026: "selected
    should be sent once again an email stating there are selected. The reserve list entries only", with the subject and the first
    sentences of the mail; and, of the word: "every institute is registered not selected"): the mail of a selected institution,
    which says in its subject and at its head that the institution is registered as a Participating Institution. The institutions are those of the lines "release 1.2.198" of the audit log that are still selected. Once for each
    database: the mark is put in before the first mail is queued, by the one start of the portal that finds none; nothing is
    mailed after the last day of the nomination, nor at a start at which the first mail has just gone out (first_now, the number
    told by mail_reserve_selected). Gives the number of institutions told.
    """
    conn = get_db()
    turned = conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)",
                          (RESERVE_MAIL_AGAIN_MARK, "mailing", utcnow())).rowcount
    conn.commit()
    if turned != 1:
        return 0
    late = now_ist().date().isoformat() > (get_setting("reg.end") or "9999")[:10]
    told = 0
    if not late and not first_now:
        for line in query("SELECT DISTINCT entity_id FROM audit_log WHERE actor = 'release 1.2.198' AND action = 'institution_accepted' "
                          "AND entity = 'institution' ORDER BY entity_id"):
            row = query("SELECT * FROM institutions WHERE id = ? AND status = 'accepted'", (line["entity_id"],), one=True)
            if row is None or not _to_institution(row):
                continue
            mail_decision(row, heading=f"KTS 5.0: {row['name']} is registered as a Participating Institution", lead=(
                "Further to our earlier e-mail: your institution is registered as a Participating Institution of Kashi Tamil Sangamam "
                f"5.0 – Thirukkural Payilvom. The Nodal Institution of {unit_name(row['state'])} had placed it in the reserve list. "
                "The reserve list has been discontinued, and every institution that was in it is now a registered Participating "
                "Institution."))
            told += 1
    execute("UPDATE settings SET value = ?, updated_at = ? WHERE key = ?",
            ("not mailed: after the last day of the nomination" if late else
             "not mailed: the first mail went out at this start" if first_now else f"mailed {told} institutions", utcnow(),
             RESERVE_MAIL_AGAIN_MARK))
    return told


def counted_statuses():
    """
    The statuses that the public pages count as Participating Institutions: 'accepted', and 'reserve' while the reserve list is
    public (hei.reserve_public), not told apart (1.2.178; CICT, 12 November 2026: "no separate reserve list. add with the
    selected institutions"). The Console, the reminders and the mails keep the two apart.
    """
    return ("accepted", "reserve") if get_setting("hei.reserve_public") == "1" else ("accepted",)


def reserve_by_row():
    """{State/UT of a row of Annexure-I: the institutions of its reserve list} while the reserve list is public, else {} (1.2.178)."""
    if get_setting("hei.reserve_public") != "1":
        return {}
    out = {}
    for r in query("SELECT state, COUNT(*) AS n FROM institutions WHERE status = 'reserve' GROUP BY state"):
        unit = nodal_state_of(r["state"])
        out[unit] = out.get(unit, 0) + r["n"]
    return out


def accepted_by_state(states, reserve=False):
    """
    The accepted institutions, State/UT by State/UT in the order of `states`: [(state, [rows])]. With reserve, those of the
    reserve list too, in the same list, in the order of the names, not told apart (the list of /institutions since 1.2.177;
    CICT, 12 November 2026: "The reserve list also should be added to the registered list. No separate reserve list needed").
    """
    statuses = ("accepted", "reserve") if reserve else ("accepted",)
    rows = query(f"SELECT * FROM institutions WHERE status IN ({','.join('?' * len(statuses))}) ORDER BY name COLLATE NOCASE", statuses)
    by = {}
    for r in rows:
        by.setdefault(r["state"], []).append(r)
    return [(s, by[s]) for s in states if s in by]


# ---- the Participating Institutions registered and the lists of the Nodal Officers, on the public pages (1.2.229) -----------------

# The States/UTs whose Nodal Officer has given the list of the selected institutions and whose list was the list of the portal
# already, so that nothing was to change (CICT sent them on 26 November 2026: Arunachal Pradesh, Assam, Goa, Gujarat with Dadra and
# Nagar Haveli and Daman and Diu, Odisha). The others are Jammu and Kashmir with Ladakh (1.2.218) and those of NODAL_LISTS_1126.
NODAL_LISTS_SAME_1126 = ("Arunachal Pradesh", "Assam", "Goa", "Gujarat", "Dadra and Nagar Haveli and Daman and Diu", "Odisha")


@lru_cache(maxsize=4)
def _selected_lists(path):
    """{State/UT: the references of the institutions of its list} of data/selected_lists.json; {} without the file."""
    out = {}
    if not path.is_file():
        return out
    for one in json.loads(path.read_text(encoding="utf-8"))["lists"]:
        refs = frozenset(one["refs"])
        for state in one["states"]:
            out[state] = refs
    return out


def selected_lists():
    """
    The lists of the selected institutions given by the Nodal Officers, 28 November 2026 (data/selected_lists.json, 1.2.241; CICT,
    29 November 2026, with the 31 lists - one for each row of Annexure-I, 990 institutions: "This is the institutions selected by
    the Nodal Officers. The applications has to be from the list only."): {State/UT: the references of the institutions of its
    list}; a Union Territory that Annexure-I pairs with a State has the list of the two. Since 1.2.258 also IIT Roorkee on the list
    of Uttarakhand, 991 institutions (CICT, 2 December 2026: "Add IIT Roorkee to list"); since 1.2.270 also Sarswati Mahavidyalaya,
    Ambikapur (KTS5-HEI-00147) on the list of Chhattisgarh, 992 institutions (CICT, 9 December 2026: "The institute wants to nominate
    new student as per the advice of the Nodal offficer of the state"); since 1.2.271 also the University of Kerala (KTS5-HEI-08849) on
    the list of Kerala and Lakshadweep, 993 institutions (CICT, 10 December 2026: "add a new student for Kerala state ... nodal officer
    authorized"); since 1.2.283 also Hidayatullah National Law University, Raipur (KTS5-HEI-08656) on the list of Chhattisgarh, 994
    institutions (CICT, 17 December 2026: "Hidayatullah National Law University Raipur, Chhattisgarh i want add new student").
    """
    return _selected_lists(current_app.config["DATA_DIR"] / "selected_lists.json")


def on_list(inst):
    """
    The institution is on the list of the selected institutions given by the Nodal Officer of its State/UT (selected_lists): by its
    reference on the portal. An institution that takes part and is not on the list stays as it is - it is not declined, and a
    nomination that it has submitted is kept (CICT, 29 November 2026: "Don't decline, only stop them", "Keep them") - but it is not
    among the selected institutions of /institutions and it does not assess or nominate.
    """
    if inst is None:
        return False
    return (inst["ref"] or "").strip() in selected_lists().get(inst["state"], ())


def listed_states():
    """
    The States/UTs whose Nodal Officer has given the list of the selected institutions (1.2.229; CICT, 26 November 2026: "I want two
    section. Participating Institutions registered (verified) and Nodal Officer given list of selected institutions"): 21 of them up
    to 1.2.240, every State/UT with the lists of 28 November 2026 (selected_lists, 1.2.241).
    """
    return frozenset(selected_lists())


def moment_words(value):
    """ "1 December 2026, 5:00 PM": a moment 'YYYY-MM-DDTHH:MM' (IST) as the mails and the pages give it; '' for none."""
    from datetime import datetime
    if not value:
        return ""
    until = datetime.strptime(value, "%Y-%m-%dT%H:%M")
    return f"{until.day} {until:%B %Y}, " + until.strftime("%I:%M %p").lstrip("0")


def reopened_until(inst):
    """
    The moment up to which CICT has opened the nomination again for this institution alone (institutions.reopened_until, 1.2.284;
    CICT, 17 December 2026, of Hidayatullah National Law University, Raipur: "yes, reopen it for HNLU"), 'YYYY-MM-DDTHH:MM' in IST;
    '' when none is set or it cannot be read. It counts for an institution of the lists, accepted, alone (listed_open).
    """
    from datetime import datetime
    try:
        value = ((inst["reopened_until"] if inst is not None else "") or "").strip()
    except (IndexError, KeyError):
        return ""
    try:
        datetime.strptime(value, "%Y-%m-%dT%H:%M")
    except ValueError:
        return ""
    return value


def listed_until(settings=None, inst=None):
    """
    The last moment at which the institutions on the lists of the Nodal Officers assess and nominate (nominate.listed_until, 1.2.236),
    'YYYY-MM-DDTHH:MM' in IST; '' when none is set or it cannot be read. For an institution (`inst`) whose nomination CICT has opened
    again up to a later moment of its own (reopened_until, 1.2.284), that moment.
    """
    from datetime import datetime
    value = ((settings.get("nominate.listed_until") if settings is not None else get_setting("nominate.listed_until")) or "").strip()
    try:
        datetime.strptime(value, "%Y-%m-%dT%H:%M")
    except ValueError:
        value = ""
    return max(value, reopened_until(inst))


def listed_until_words(settings=None, inst=None):
    """ "1 December 2026, 5:00 PM": nominate.listed_until as a mail gives it (1.2.242) - the institution's own, if later (1.2.284);
    '' when none is set."""
    return moment_words(listed_until(settings, inst))


def listed_open(inst, settings=None):
    """
    The institution is on the list of the Nodal Officer of its State/UT - accepted and on that list (on_list), as the section
    "List of selected institutions given by the Nodal Officers" of /institutions shows it - and nominate.listed_until has not passed
    (1.2.236; CICT, 28 November 2026: "the selected from List of selected institutions given by the Nodal Officers can nominate the
    students for 3 days from now onwards"): it may set its online assessment and submit the nomination up to then. Up to 1.2.240
    every institution that took part in a State/UT whose list had been given; since 1.2.241 the institutions of the lists of
    28 November 2026 alone (CICT, 29 November 2026: "The applications has to be from the list only"). Since 1.2.284 up to the
    institution's own moment, where CICT has opened the nomination again for it alone (reopened_until).
    """
    until = listed_until(settings, inst)
    return (bool(until) and inst is not None and inst["status"] == "accepted" and on_list(inst)
            and now_ist().strftime("%Y-%m-%dT%H:%M") <= until)


def lists_open(settings=None):
    """The nomination of the institutions of the lists is open now: nominate.listed_until has not passed (1.2.285)."""
    until = listed_until(settings)
    return bool(until) and now_ist().strftime("%Y-%m-%dT%H:%M") <= until


def cict_nomination_blocker(inst):
    """
    Why CICT cannot submit the nomination of this institution from the Console (1.2.282): '' when it can - on the list of the Nodal
    Officer of its State/UT, accepted, no application bound to it (a withdrawn one is released on its page first, 1.2.270).
    """
    if not on_list(inst):
        return "It is not on the list of the Nodal Officer of its State/UT."
    if inst["status"] != "accepted":
        return f"It is {inst['status']}, not accepted: accept it first."
    if inst["application_id"]:
        app = query("SELECT app_no, status FROM applications WHERE id = ?", (inst["application_id"],), one=True)
        if app is None:
            return "An application is bound to it."
        return (f"It has a nomination already: {app['app_no']} ({app['status']})."
                + (" Release the withdrawn application on its page first." if app["status"] == "withdrawn" else ""))
    return ""


def flow_mail(settings=None, inst=None):
    """
    The mails of the selection of the student and of the nomination - to the student (selected; the application number) and to the
    coordinator (to submit; submitted, registered) - go up to the last day of the nomination (reg.end, at its hour), and for an
    institution on the list of the Nodal Officer of its State/UT up to nominate.listed_until (1.2.236; CICT: "send mail for
    nomination only"); none for any other institution after the last day.
    """
    from .db import all_settings
    from .utils import reg_over
    settings = settings if settings is not None else all_settings()
    return not reg_over(settings, now_ist()) or listed_open(inst, settings)


def _name_key(name):
    """The name of an institution as a list is compared with the database: without case, its white space as single spaces."""
    return re.sub(r"\s+", " ", name or "").strip().casefold()


@lru_cache(maxsize=4)
def _registered_lists(path):
    """{State/UT: (the number of its list, {name of an institution, as _name_key: how many times the list has it})}."""
    out = {}
    if not path.is_file():
        return out
    for n, one in enumerate(json.loads(path.read_text(encoding="utf-8"))["lists"]):
        wanted = {}
        # with the institutions accepted since the lists were made ("since", 1.2.230): one of them that is declined for the list of
        # its Nodal Officer stays with the institutions registered, as those of the lists do
        for name, _district, _itype in one["institutions"] + one.get("since", []):
            wanted[_name_key(name)] = wanted.get(_name_key(name), 0) + 1
        for state in one["states"]:
            out[state] = (n, wanted)
    return out


def registered_lists():
    """
    The 31 lists of CICT of 26 November 2026 (data/registered_lists.json: the workbooks of Annexure-II of the Console, one for each
    row of Annexure-I - the name, the district and the type of each institution; of their 1,373 rows the ten that carry the name of
    a person in place of an institution are left out): "Make these lists as Participating registered Insitutions".
    """
    return _registered_lists(current_app.config["DATA_DIR"] / "registered_lists.json")


def registered_rows():
    """
    The Participating Institutions registered, as the public pages list and count them since 1.2.229, in the order of the names:
    the institutions that take part now (counted_statuses) and, with them, the institutions of the 31 lists of CICT
    (registered_lists) that are no longer among them - declined since the lists were made, most of them on 26 November 2026 as not
    on the list of the selected institutions of their Nodal Officer (CICT, asked of them: "Show only"; of the institutions accepted
    since the lists were made: "Yes, show them").

    An institution of a list is known by its name among the institutions of the States/UTs of that list, as many times as the list
    has the name: where an institution of that name takes part now, it is that one; where more are declined under one name than
    the list has left, those declined for the list of a Nodal Institution come first, then the earliest registered. A declined one
    that would stand on the page exactly as one already there - the same name, district and type: a second registration of one
    institution - is not repeated.

    Nothing of this is written anywhere: in the Console, at the sign-in of an institution, for the nominations, the reminders and
    the mails a declined institution is declined as before.
    """
    counted = counted_statuses()
    lists = registered_lists()
    # what the public pages show and count of an institution, nothing of a person
    rows = query("SELECT id, ref, name, itype, state, district, status, decision_note FROM institutions WHERE status != 'identified' "
                 "ORDER BY name COLLATE NOCASE, id")
    keep, have, shown = set(), {}, set()
    for r in rows:
        if r["status"] in counted:
            keep.add(r["id"])
            if r["state"] in lists:
                key = (lists[r["state"]][0], _name_key(r["name"]))
                have[key] = have.get(key, 0) + 1
                shown.add(key + (_name_key(r["district"]), _name_key(r["itype"])))
    notes = (JK_LIST_NOTE,) + tuple(nodal_list["note"] for nodal_list in NODAL_LISTS_1126)
    others = sorted((r for r in rows if r["status"] not in counted and r["state"] in lists),
                    key=lambda r: (0 if r["decision_note"] in notes else 1, r["id"]))
    for r in others:
        n, wanted = lists[r["state"]]
        name = _name_key(r["name"])
        key = (n, name)
        same = key + (_name_key(r["district"]), _name_key(r["itype"]))
        if have.get(key, 0) < wanted.get(name, 0) and same not in shown:
            have[key] = have.get(key, 0) + 1
            shown.add(same)
            keep.add(r["id"])
    return [r for r in rows if r["id"] in keep]


def registered_by_state(states):
    """The Participating Institutions registered (registered_rows), State/UT by State/UT in the order of `states`: [(state, [rows])]."""
    by = {}
    for r in registered_rows():
        by.setdefault(r["state"], []).append(r)
    return [(s, by[s]) for s in states if s in by]


def two_sections(registered, taking):
    """
    The two sections of /institutions (1.2.229): the Participating Institutions registered, every State/UT (`registered`, of
    registered_by_state; their anchors are those of before, st-...), then the lists of the selected institutions given by the Nodal
    Officers - of the institutions that take part now (`taking`, of accepted_by_state; anchors sel-...), those on the list of
    their State/UT (on_list: the lists of 28 November 2026, every State/UT, 1.2.241; up to 1.2.240 every institution that took part
    in a State/UT whose list had been given, one that registered after the list with it). A State/UT without such an institution
    and a section without a State/UT are left out.
    """
    selected = [(state, [row for row in items if on_list(row)]) for state, items in taking]
    sections = [{"key": "registered", "title": "hei.sec_registered", "anchor": "st-", "groups": list(registered)},
                {"key": "selected", "title": "hei.sec_selected", "anchor": "sel-", "groups": [group for group in selected if group[1]]}]
    return [dict(section, total=sum(len(items) for _state, items in section["groups"])) for section in sections if section["groups"]]


def key_of(data):
    return college_key(data["name"], data["state"], data.get("aishe_code") or "")


def duplicate(data, exclude_id=None):
    """
    An application of the same institution that is identified, pending, selected or on the reserve list (the last since 1.2.174),
    or that was declined as not on the list of its Nodal Institution (Jammu and Kashmir and Ladakh, 1.2.218; Puducherry and Andhra
    Pradesh, 1.2.220): it cannot register again under its name; CICT can accept it again in the Console.
    """
    notes = (JK_LIST_NOTE,) + tuple(nodal_list["note"] for nodal_list in NODAL_LISTS_1126)
    return query("SELECT * FROM institutions WHERE inst_key = ? AND (status IN ('identified', 'pending', 'accepted', 'reserve') "
                 f"OR (status = 'declined' AND decision_note IN ({','.join('?' * len(notes))}))) AND id != ?",
                 (key_of(data), *notes, exclude_id or 0), one=True)


def _details(row):
    return (f"Institution: {row['name']}\nType: {row['itype']}\nState/UT: {row['state']}\nDistrict: {row['district']}\n"
            + (f"AISHE code: {row['aishe_code']}\n" if row["aishe_code"] else "")
            + f"Head of the Institution: {row['head_name']}, {row['head_designation']}\n"
            f"Institutional Coordinator: {row['coord_name']}" + (f", {row['coord_designation']}" if row["coord_designation"] else "")
            + f" ({row['coord_email']}, {row['coord_mobile']})\n"
            + (f"Faculty Supervisor/Guide: {row['guide_name']}, {row['guide_designation']} ({row['guide_email']}, {row['guide_mobile']})\n"
               if row["guide_name"] else ""))


def _by_when(key, comma=""):
    """
    " by 27 November 2026" (after a comma with comma=","), the last day of a setting as a mail gives it; nothing while the last
    days are kept off the mails (1.2.209, dates.public).
    """
    hour = nominate_hour_words("en") if key == "reg.end" else ""
    return f"{comma} by {_by(get_setting(key))}{hour}" if dates_public() else ""


def _by(day):
    """25 November 2026, as a mail says a last day; the day as it is when it cannot be read."""
    try:
        d = date.fromisoformat((day or "")[:10])
        return f"{d.day} {d.strftime('%B %Y')}"
    except ValueError:
        return day or "the date shown on the portal"


def _to_institution(row):
    return [a for a in dict.fromkeys([row["head_email"], row["coord_email"]]) if a]


REGISTERED_LEAD = "Your institution is registered as a Participating Institution of Kashi Tamil Sangamam 5.0 – Thirukkural Payilvom."
PENDING_MAIL_MARK = "mail.pending_registered_1117"


def select_step():
    """
    Whether the Nodal Institutions select the Participating Institutions from those registered (hei.select_step). Off since
    1.2.201 (CICT, 17 November 2026: "every institute is registered not selected"): every institution that registers is a
    Participating Institution at once.
    """
    return get_setting("hei.select_step") == "1"


def registered_heading(row):
    return f"KTS 5.0: {row['name']} is registered as a Participating Institution"


def mail_registered(row):
    """
    The mails of a registration where every institution that registers is a Participating Institution at once (1.2.201): the
    institution is told so, with the steps and the days of a Participating Institution; the Nodal Officers of its State/UT are
    told of it.
    """
    base = current_app.config["BASE_URL"]
    mail_decision(row, lead=REGISTERED_LEAD, heading=f"{registered_heading(row)} ({row['ref']})")
    officers = [u for u in query("SELECT * FROM users WHERE role = 'nodal' AND active = 1")
                if row["state"] in with_covered([s for s in (u["states"] or "").split("|") if s])]
    send_later([(u["email"], f"KTS 5.0: {row['name']} has registered ({row['state']})",
                 f"Dear {u['name']},\n\nAn institution of {row['state']} has registered as a Participating Institution of KTS 5.0.\n\n"
                 f"Reference: {row['ref']}\n{_details(row)}\n"
                 f"It is in the list of the institutions of your State/UT in the console; it assesses its students and nominates one "
                 f"on merit, and you verify the nomination: {base}/console/institutions\n\nCICT, Chennai")
                for u in officers])


def mail_pending_registered():
    """
    The mail to the institutions that awaited the selection when it was done away with (1.2.201; CICT, 17 November 2026, asked
    whether they are mailed: "Yes, mail them"). init_db makes them Participating Institutions and leaves them in a mark; here,
    once, at the start of the portal, each is told that it is registered as a Participating Institution, with the steps and the
    days (to its Head and its Institutional Coordinator). The mark is turned before the first mail is queued, by the one start
    that still finds the list in it; nothing is mailed after the last day of the nomination. Gives the number told.
    """
    mark = query("SELECT value FROM settings WHERE key = ?", (PENDING_MAIL_MARK,), one=True)
    try:
        ids = json.loads(mark["value"]) if mark else None
    except ValueError:
        ids = None
    if not isinstance(ids, list) or not ids:
        return 0
    late = now_ist().date().isoformat() > (get_setting("reg.end") or "9999")[:10]
    conn = get_db()
    turned = conn.execute("UPDATE settings SET value = ?, updated_at = ? WHERE key = ? AND value = ?",
                          ("not mailed: after the last day of the nomination" if late else f"mailing {len(ids)} institutions",
                           utcnow(), PENDING_MAIL_MARK, mark["value"])).rowcount
    conn.commit()
    if late or turned != 1:
        return 0
    told = 0
    for iid in ids:
        row = query("SELECT * FROM institutions WHERE id = ? AND status = 'accepted'", (iid,), one=True)
        if row is None or not _to_institution(row):
            continue
        mail_decision(row, lead=REGISTERED_LEAD, heading=registered_heading(row))
        told += 1
    execute("UPDATE settings SET value = ?, updated_at = ? WHERE key = ?", (f"mailed {told} institutions", utcnow(), PENDING_MAIL_MARK))
    return told


def mail_received(row):
    base = current_app.config["BASE_URL"]
    for address in _to_institution(row):
        send_mail(address, f"KTS 5.0: application of {row['name']} received ({row['ref']})",
                  f"Dear Sir/Madam,\n\nThe application of your institution to take part in Kashi Tamil Sangamam 5.0 – "
                  f"Thirukkural Payilvom has been received.\n\nReference: {row['ref']}\n{_details(row)}\n"
                  f"The Nodal Institution of {unit_name(row['state'])} scrutinises the registered institutions and selects, by "
                  f"{_by(get_setting('hei.select_end'))}, the number of Participating Institutions that Annexure-I of the D.O. letter of "
                  f"31 October 2026 prescribes, under the Standard Operating Procedure (Annexure-V); registration does not by itself "
                  f"confer selection. You will receive another mail with the decision. A selected institution is listed at "
                  f"{base}/institutions; it assesses its interested students and nominates one student on merit from its own page "
                  f"on the portal ({base}/institution/login).\n\nCentral Institute of Classical Tamil, Chennai")
    officers = [u for u in query("SELECT * FROM users WHERE role = 'nodal' AND active = 1")
                if row["state"] in with_covered([s for s in (u["states"] or "").split("|") if s])]
    send_later([(u["email"], f"KTS 5.0: {row['name']} applies to participate ({row['state']})",
                 f"Dear {u['name']},\n\nAn institution of {row['state']} has applied to take part in KTS 5.0.\n\n"
                 f"Reference: {row['ref']}\n{_details(row)}\n"
                 f"Scrutinise it and record the marks of the Evaluation Committee on the criteria of Annexure-V in the console; the "
                 f"Participating Institutions are selected in the order of the marks, within the number of Annexure-I, by "
                 f"{_by(get_setting('hei.select_end'))}: {base}/console/institutions?status=pending\n\nCICT, Chennai")
                for u in officers])


def mail_decision(row, lead=None, heading=None):
    """
    The mail of a decision to the Head of the Institution and the Institutional Coordinator. lead: the first sentences of the mail
    of a selected institution, where it is not a selection by the Nodal Institution that is told (1.2.198, mail_reserve_selected);
    heading: its subject, where that is another too (1.2.200, mail_reserve_selected_again).
    """
    base = current_app.config["BASE_URL"]
    if row["status"] == "reserve":
        subject = f"KTS 5.0: {row['name']} is in the reserve list"
        body = (f"Dear Sir/Madam,\n\nThe Nodal Institution of {unit_name(row['state'])} has placed your institution in the reserve list of the "
                f"Participating Institutions of Kashi Tamil Sangamam 5.0 – Thirukkural Payilvom, in accordance with the Standard "
                f"Operating Procedure. If a selected institution withdraws, does not respond or does not nominate its student, the "
                f"next institution of the reserve list may be included; you will then receive another mail."
                + (f" Your institution is listed on the portal with the institutions of your State/UT: {base}/institutions"
                   if get_setting("hei.public") == "1" and get_setting("hei.reserve_public") == "1" else "")
                + f"\n\nReference: {row['ref']}\n"
                f"\nFor any question, please write to the Nodal Officer of your State/UT or to CICT.\n\nCentral Institute of Classical Tamil, Chennai")
    elif row["status"] == "accepted":
        subject = heading or f"KTS 5.0: {row['name']} is a Participating Institution"
        body = ("Dear Sir/Madam,\n\n"
                + (lead or f"The Nodal Institution of {unit_name(row['state'])} has selected your institution as a Participating "
                           f"Institution of Kashi Tamil Sangamam 5.0 – Thirukkural Payilvom.")
                + f"\n\nReference: {row['ref']}\n{_details(row)}\n"
                f"Please assess your interested students on the Thirukkural{_by_when('camp.to')} (a short written test, "
                f"an oral interaction, a presentation, an essay, a quiz or a combination of these; fair, documented and approved by "
                f"the Head of the Institution or an authorised committee) and nominate one student on merit, with one Faculty "
                f"Supervisor/Guide{_by_when('reg.end', ',')}.\n\n"
                f"How to nominate: sign in to the institution's page at {base}/institution/login with the e-mail address of the "
                f"Institutional Coordinator or of the Head of the Institution{inst_signin_words()}. "
                f"There you may switch on the portal's ready online test for your students; then select the student on merit and "
                f"submit the nomination there: the Institutional Coordinator fills in the student's form with a photograph, an ID "
                f"proof and the nomination form signed and sealed by the Head of the Institution "
                f"({base}/static/KTS5-nomination-form.pdf). The steps: "
                f"{base}/how-to-submit-the-student\n\n"
                f"The participating institutions are listed at {base}/institutions\n\nCentral Institute of Classical Tamil, Chennai")
    else:
        subject = f"KTS 5.0: application of {row['name']} ({row['ref']})"
        body = ("Dear Sir/Madam,\n\n"
                + (f"The Nodal Institution of {unit_name(row['state'])} could not select your institution as a Participating "
                   f"Institution of KTS 5.0. Registration does not by itself confer selection." if select_step() else
                   f"The Nodal Institution of {unit_name(row['state'])} could not accept the registration of your institution as a "
                   f"Participating Institution of KTS 5.0.")      # no selection of institutions since 1.2.201
                + f"\n\nReference: {row['ref']}\n"
                + (f"Remark: {row['decision_note']}\n" if row["decision_note"] else "")
                + "\nFor any question, please write to the Nodal Officer of your State/UT or to CICT.\n\n"
                "Central Institute of Classical Tamil, Chennai")
    for address in _to_institution(row):
        send_mail(address, subject, body)
