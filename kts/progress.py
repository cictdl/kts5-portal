"""
The progress of the participating institutions in the week of the assessments, and the reminders
mailed to those that are behind (version 1.2.52).

* Each accepted institution stands at one stage: nothing done yet ("none"), its online assessment
  opened ("testing"), a student selected ("selected"), that student registered ("registered"),
  the application verified by the Nodal Officer ("verified"). Console > Progress shows the
  stages State/UT by State/UT, and the institutions that are behind with their coordinators.
* The reminders go once to each institution that is behind, in the morning (at nodal.digest_time
  IST, as the Nodal Officers' mail), while remind.on is on and up to the last day of registration:
  on and after remind.test_by to those that have done nothing; on and after remind.select_by to
  those that have not selected a student (the Head of the Institution in copy); on and after
  remind.register_by to those that have not submitted the nomination of their selected student (1.2.158: the coordinator
  submits it; the student is no longer reminded). Where two are due on one morning, only the later one goes.
* CICT, or the Nodal Officer of the State/UT, can send a reminder by hand to the institutions that
  are behind (Console > Progress): once a day to each.
* CICT can mail a reminder to the institutions of the lists of the Nodal Officers that have not yet nominated a student, up to the
  day of the lists (nominate.listed_until): to the coordinator, the Head of the Institution in copy, once a day to each (1.2.267).
"""
import json
from datetime import date

from flask import current_app

from .db import get_db, get_setting, query, utcnow
from .i18n import dates_public
from .heis import label_of, nodal_state_of, nominate_hour_words, row_of, unit_name, with_covered
from .utils import inst_signin_words, now_ist, send_later

STAGES = ("none", "testing", "selected", "registered", "verified")
STAGE_NAMES = {"none": "nothing done yet", "testing": "assessing, no student selected", "selected": "selected, not registered",
               "registered": "registered, awaiting verification", "verified": "verified"}
# the applications that a Nodal Officer has verified, whatever happened to them afterwards (as kts/nodal.py)
VERIFIED = ("verified", "selected", "waitlisted", "not_selected")
# the automatic reminders, in their order, with the setting of the first day and the stages they go to
KINDS = (("start", "remind.test_by", ("none",)),
         ("select", "remind.select_by", ("none", "testing")),
         ("register", "remind.register_by", ("selected",)))


def _day(value):
    try:
        return date.fromisoformat((value or "").strip()[:10])
    except ValueError:
        return None


def long_date(day):
    return f"{day.day} {day.strftime('%B %Y')}" if day else ""


def stage_of(row):
    if row["application_id"]:
        return "verified" if row["app_status"] in VERIFIED else "registered"
    if row["winner_id"]:
        return "selected"
    if row["test_on"]:
        return "testing"
    return "none"


def _scope_sql(scope, column="i.state"):
    if scope is None:
        return "", []
    if not scope:
        return " AND 0", []
    return f" AND {column} IN ({','.join('?' * len(scope))})", list(scope)


def institutions(scope=None, state=None, ids=None):
    """The accepted institutions (of these States/UTs), each with its figures, its stage and its reminders."""
    sql, args = _scope_sql(scope)
    if state:   # a State with the Union Territory Annexure-I pairs with it (1.2.135)
        group = with_covered([state])
        sql += f" AND i.state IN ({','.join('?' * len(group))})"
        args += group
    if ids is not None:
        sql += f" AND i.id IN ({','.join('?' * len(ids))})" if ids else " AND 0"
        args += list(ids)
    rows = query(
        "SELECT i.*, a.app_no, a.status AS app_status, a.full_name AS app_name, w.name AS winner_name, w.email AS winner_email, "
        "(SELECT COUNT(*) FROM campus_students s WHERE s.institution_id = i.id) AS signed_up, "
        "(SELECT COUNT(*) FROM campus_students s JOIN campus_attempts t ON t.student_id = s.id "
        " WHERE s.institution_id = i.id AND t.status IN ('submitted', 'expired')) AS tested, "
        "(SELECT MAX(r.sent_at) FROM institution_reminders r WHERE r.institution_id = i.id) AS reminded_at, "
        "(SELECT COUNT(*) FROM institution_reminders r WHERE r.institution_id = i.id) AS reminders "
        "FROM institutions i LEFT JOIN applications a ON a.id = i.application_id "
        "LEFT JOIN campus_students w ON w.id = i.winner_id "
        "WHERE i.status = 'accepted'" + sql + " ORDER BY i.state, i.name COLLATE NOCASE", args)
    out = []
    for r in rows:
        d = dict(r)
        d["stage"] = stage_of(r)
        out.append(d)
    return out


def nodal_heis():
    return json.loads((current_app.config["DATA_DIR"] / "nodal_heis.json").read_text(encoding="utf-8"))


def _empty():
    return {"participating": 0, "testing": 0, "signed_up": 0, "tested": 0, "selected": 0, "registered": 0, "verified": 0,
            "not_selected": 0, "not_registered": 0}


def board(scope=None):
    """
    The States/UTs (those of Annexure-I first, in its order, then any other with participating
    institutions), each with its allocation and its figures, and the total.
    """
    per = {}
    for r in institutions(scope):
        c = per.setdefault(nodal_state_of(r["state"]), _empty())   # a paired Union Territory counts with its State (1.2.135)
        c["participating"] += 1
        c["testing"] += 1 if r["test_on"] else 0
        c["signed_up"] += r["signed_up"]
        c["tested"] += r["tested"]
        stage = r["stage"]
        c["selected"] += 1 if stage in ("selected", "registered", "verified") else 0
        c["registered"] += 1 if stage in ("registered", "verified") else 0
        c["verified"] += 1 if stage == "verified" else 0
        c["not_selected"] += 1 if stage in ("none", "testing") else 0
        c["not_registered"] += 1 if stage == "selected" else 0
    allocation = {h["state"]: h["allocation"] for h in nodal_heis()}
    order = [h["state"] for h in nodal_heis()] + sorted(s for s in per if s not in allocation)
    if scope is not None:
        units = list(dict.fromkeys(nodal_state_of(s) for s in scope))
        order = [s for s in order if s in units] + [s for s in units if s not in order]
    states = []
    for s in order:
        if s not in per and scope is None and s not in allocation:
            continue
        states.append({"state": s, "label": label_of(s, "en"), "allocation": allocation.get(s), **per.get(s, _empty())})
    total = _empty()
    for row in states:
        for k in total:
            total[k] += row[k]
    total["allocation"] = sum(row["allocation"] or 0 for row in states)
    return {"states": states, "total": total}


# ---- the reminders --------------------------------------------------------------------------------------

def schedule(settings=None):
    """The automatic reminders: [(kind, first day)], and the last day of registration."""
    get = (settings or {}).get if settings else get_setting
    return [(kind, _day(get(key))) for kind, key, _stages in KINDS], _day(get("reg.end"))


def due_kind(stage, today, settings=None):
    """The automatic reminder due today to an institution at this stage, with the earlier kinds it stands for; else (None, [])."""
    plan, reg_end = schedule(settings)
    if reg_end and today > reg_end:
        return None, []
    due = [kind for (kind, first), (_k, _key, stages) in zip(plan, KINDS) if first and today >= first and stage in stages]
    return (due[-1], due) if due else (None, [])


def _contact():
    return f"{current_app.config['BASE_URL']}/contact"


def _nodal_line(inst):
    hei = row_of(inst["state"])   # a paired Union Territory: the Nodal Institution of its State (1.2.135)
    return f"The Nodal Institution of {unit_name(inst['state'])}, {hei['name']}, coordinates the programme in your State/UT.\n\n" if hei else ""


def mails_for(inst, kind, reminder=True):
    """[(address, subject, body)] of one reminder to one institution."""
    base = current_app.config["BASE_URL"]
    camp_to, reg_end = _day(get_setting("camp.to")), _day(get_setting("reg.end"))
    # the last days left out while they are kept off the mails (1.2.209, dates.public)
    shown = dates_public()
    reg_day = long_date(reg_end) + nominate_hour_words("en")      # the last day of the nomination with its hour
    by_camp, by_reg = (f" by {long_date(camp_to)}", f" by {reg_day}") if shown else ("", "")
    head = "Reminder – " if reminder else ""
    sign_in = (f"Sign in to the institution's page with this e-mail address{inst_signin_words(short=True)}: "
               f"{base}/institution/login\n\n")
    footer = f"Questions: {_contact()}\n\nCentral Institute of Classical Tamil, Chennai"
    dear = f"Dear {inst['coord_name'] or 'Coordinator'},\n\n"
    if kind in ("start", "select"):
        if inst["test_on"]:
            state = (f"Your online assessment is open from {long_date(_day(inst['test_from']))} to {long_date(_day(inst['test_to']))}: {inst['signed_up']} "
                     f"student{'s' if inst['signed_up'] != 1 else ''} signed up, {inst['tested']} tested. No student is selected yet.")
        else:
            state = "The portal does not show an assessment or a selected student for your institution yet."
        subject = (f"{head}KTS 5.0: select your student{by_camp} – {inst['name']}" if kind == "select"
                   else f"{head}KTS 5.0: assess your students and select one{by_camp} – {inst['name']}")
        body = (dear + f"{inst['name']} ({inst['ref']}) is a participating institution of Kashi Tamil Sangamam 5.0 – Thirukkural "
                f"Payilvom. {state}\n\n"
                f"What remains to be done:\n"
                f"  1. Assess your interested students on the Thirukkural{', on or before ' + long_date(camp_to) if shown else ''}: with the online "
                f"assessment of the portal (switch it on at the institution's page and give the students its link and access code), "
                f"or in any other suitable mode.\n"
                f"  2. Select one student on merit on the institution's page; the portal informs the student by e-mail.\n"
                f"  3. Submit the nomination of the student on the institution's page{' on or before ' + reg_day if shown else ''}, with the "
                f"nomination form signed by the Head of the Institution and the details of the Faculty Supervisor/Guide.\n\n"
                + sign_in + _nodal_line(inst) + footer)
        out = [(inst["coord_email"], subject, body)]
        if kind == "select" and inst["head_email"] and inst["head_email"] != inst["coord_email"]:
            out.append((inst["head_email"], subject, f"Dear {inst['head_name'] or 'Head of the Institution'},\n\n"
                        f"For your information: the reminder below has gone to the Institutional Coordinator of {inst['name']}, "
                        f"{inst['coord_name']}.\n\n" + "-" * 60 + "\n\n" + body))
        return out
    # the nomination of the selected student is not submitted (1.2.158: the Institutional Coordinator submits it)
    subject = f"{head}KTS 5.0: submit the nomination of {inst['winner_name']}{by_reg}"
    return [(inst["coord_email"], subject,
             dear + f"{inst['name']} selected {inst['winner_name']} for Kashi Tamil Sangamam 5.0 – Thirukkural Payilvom, but the "
             f"nomination of the student is not submitted yet.{' The last date is ' + reg_day + '.' if shown else ''}\n\n"
             f"Submit it on the institution's page: press \u201cSubmit the nomination\u201d and fill in the student's form with a "
             f"photograph, an ID proof, the nomination form signed by the Head of the Institution, and the name, designation, "
             f"e-mail and mobile of the Faculty Supervisor/Guide.\n\n" + sign_in + _nodal_line(inst) + footer)]


def _mark(conn, inst_id, kind, user_id=None):
    """True when this reminder was not recorded yet (and is now): so it goes once, whichever sender asks first."""
    cur = conn.execute("INSERT OR IGNORE INTO institution_reminders(institution_id, kind, sent_at, sent_by) VALUES(?,?,?,?)",
                       (inst_id, kind, utcnow(), user_id))
    return cur.rowcount == 1


def send_due(today, scope=None):
    """The automatic reminders due today; gives the number of institutions reminded."""
    conn = get_db()
    messages, count = [], 0
    for inst in institutions(scope):
        kind, kinds = due_kind(inst["stage"], today)
        if not kind:
            continue
        fresh = _mark(conn, inst["id"], kind)
        for earlier in kinds[:-1]:
            _mark(conn, inst["id"], earlier)
        if fresh:
            messages += mails_for(inst, kind)
            count += 1
    conn.commit()
    send_later(messages)
    return count


def behind(rows):
    """The institutions that have not registered their student yet, with the reminder that fits each."""
    return [r for r in rows if r["stage"] in ("none", "testing", "selected")]


def remind_now(rows, user, today=None):
    """A reminder by hand to the institutions that are behind, once a day to each; gives the number reminded."""
    today = today or now_ist().date()
    conn = get_db()
    messages, count = [], 0
    for inst in behind(rows):
        kind = "register" if inst["stage"] == "selected" else "select"
        if _mark(conn, inst["id"], f"manual:{today.isoformat()}", user["id"] if user else None):
            messages += mails_for(inst, kind)
            count += 1
    conn.commit()
    send_later(messages)
    return count


# ---- the institutions of the lists of the Nodal Officers that have not yet nominated a student (1.2.267) ----------------------------
# CICT, 8 December 2026: "send emails to the 379 Institutions selected by the Nodal Officers that have not yet nominated a student
# from the portal. before sending show me the mail"; shown the mail: "Approve a shorter version", "Coordinator + Head copy".
LISTED_SUBJECT = "KTS 5.0: nominate your student by "      # as kts/mailq.py knows it (LISTED): these mails go while sending is paused
# Three institutions of the lists are without a nomination of their own and are not reminded: the nomination of the college stands
# under another registration of it (the document of the institutions not yet nominated gives the same notes).
LISTED_SKIP = {
    "KTS5-HEI-08826": "the student's application stands under the college's earlier registration, KTS5-HEI-00076",
    "KTS5-HEI-08717": "the same college as KTS5-HEI-06956, which has nominated",
    "KTS5-HEI-08716": "the same college as KTS5-HEI-06956, which has nominated",
}


def listed_pending(rows=None):
    """
    The institutions of the lists of the Nodal Officers that have not yet nominated a student - accepted, on the list of the Nodal
    Officer of its State/UT, no nomination submitted - while the day of the lists (nominate.listed_until) has not passed; without
    the three of LISTED_SKIP. None after that day.
    """
    from .db import all_settings
    from .heis import listed_open
    settings = all_settings()
    return [r for r in behind(institutions() if rows is None else rows) if r["ref"] not in LISTED_SKIP and listed_open(r, settings)]


def _listed_text(name, ref, unit, coordinator, winner=None):
    """(subject, body) of the reminder to the coordinator of an institution of the lists."""
    from .heis import listed_until_words
    from .utils import inst_code_mail
    base = current_app.config["BASE_URL"]
    until = listed_until_words()
    how = ("sign in with this e-mail address: a code is mailed to it" if inst_code_mail()
           else "sign in with this e-mail address and the coordinator's mobile number")
    if winner:      # a student is selected: the nomination alone remains
        state = f"and has selected {winner} but has not yet submitted the nomination"
        ask = f"Please submit the nomination of {winner} on the institution's page on or before {until} (IST):"
    else:
        state = "and has not yet nominated a student"
        ask = f"Please assess your students, select one and submit the nomination on the institution's page on or before {until} (IST):"
    body = (f"Dear {coordinator or 'Coordinator'},\n\n"
            f"{name} ({ref}) is on the list of institutions selected by the Nodal Officer of {unit} for Kashi Tamil Sangamam 5.0 – "
            f"Thirukkural Payilvom, {state}.\n\n"
            f"{ask}\n{base}/institution/login\n({how})\n\n"
            f"Questions: {_contact()}\n\nCentral Institute of Classical Tamil, Chennai")
    return f"{LISTED_SUBJECT}{until} – {name} ({ref})", body


def listed_mails(inst):
    """[(address, subject, body)] of the reminder to one institution of the lists: its coordinator, and its Head in copy."""
    coordinator = (inst["coord_name"] or "").strip()
    subject, body = _listed_text(inst["name"], inst["ref"], unit_name(inst["state"]), coordinator,
                                 inst["winner_name"] if inst["stage"] == "selected" else None)
    to = (inst["coord_email"] or "").strip()
    out = [(to, subject, body)] if to else []
    head = (inst["head_email"] or "").strip()
    if out and head and head.lower() != to.lower():
        out.append((head, subject, f"Dear {(inst['head_name'] or '').strip() or 'Head of the Institution'},\n\n"
                    f"For your information: the reminder below has gone to the Institutional Coordinator of {inst['name']}"
                    f"{', ' + coordinator if coordinator else ''}.\n\n" + "-" * 60 + "\n\n" + body))
    return out


def remind_listed(user, today=None):
    """
    The reminder to the institutions of the lists that have not yet nominated, once a day to each: queued as mails to one person, so
    that they go before the mails of lists and - each while it still holds (kts/mailq.py, LISTED) - while sending is paused. Gives
    (the institutions reminded, the mails queued).
    """
    today = today or now_ist().date()
    conn = get_db()
    now = utcnow()
    count = mails = 0
    for inst in listed_pending():
        messages = listed_mails(inst)
        if not messages or not _mark(conn, inst["id"], f"listed:{today.isoformat()}", user["id"] if user else None):
            continue
        for to_addr, subject, body in messages:
            conn.execute("INSERT INTO outbox(to_addr, subject, body, status, created_at, priority) VALUES(?,?,?,?,?,0)",
                         (to_addr, subject, body, "queued", now))
        count += 1
        mails += len(messages)
    conn.commit()
    if mails:
        from . import mailq
        mailq.wake()
    return count, mails


def listed_card(today=None):
    """
    What the Console's page of the progress shows of this reminder: how many institutions of the lists have not yet nominated,
    how many of them have had the reminder today and how many are due now, the day of the lists, and the mail as it goes (with
    the places of the names); None when the day of the lists has passed or none is set.
    """
    from .heis import listed_until, listed_until_words
    if not listed_until() or now_ist().strftime("%Y-%m-%dT%H:%M") > listed_until():
        return None
    today = today or now_ist().date()
    pending = listed_pending()
    had = {r["institution_id"] for r in query("SELECT institution_id FROM institution_reminders WHERE kind = ?", (f"listed:{today.isoformat()}",))}
    sent = query("SELECT COUNT(DISTINCT institution_id) AS n FROM institution_reminders WHERE kind LIKE 'listed:%'", one=True)["n"]
    subject, body = _listed_text("[Name of the institution]", "[KTS5-HEI-number]", "[State/UT]", "[Institutional Coordinator]")
    return {"pending": len(pending), "today": sum(1 for r in pending if r["id"] in had),
            "due": sum(1 for r in pending if r["id"] not in had and (r["coord_email"] or "").strip()),
            "sent": sent, "until": listed_until_words(), "subject": subject, "body": body}


def daily(app, now=None):
    """
    The automatic reminders: in the morning, after nodal.digest_time IST, while remind.on is on and
    up to the last day of registration. The sender of the mail queue calls it at each round; the
    reminders themselves are recorded, so that each goes once. Gives the number of institutions reminded.
    """
    now = now or now_ist()
    with app.app_context():
        if get_setting("remind.on") != "1":
            return 0
        today = now.date()
        plan, reg_end = schedule()
        firsts = [first for _kind, first in plan if first]
        if not firsts or today < min(firsts) or (reg_end and today > reg_end):
            return 0
        at = (get_setting("nodal.digest_time") or "08:00").strip()
        try:
            hour, minute = (int(x) for x in at.split(":")[:2])
        except ValueError:
            hour, minute = 8, 0
        if (now.hour, now.minute) < (hour, minute):
            return 0
        # one look a day: only the sender that writes today's date here looks
        conn = get_db()
        cur = conn.execute("INSERT INTO settings(key, value, updated_at) VALUES('remind.sent_day', ?, ?) "
                           "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at "
                           "WHERE settings.value != excluded.value", (today.isoformat(), utcnow()))
        conn.commit()
        if cur.rowcount != 1:
            return 0
        count = send_due(today)
        from .db import audit
        audit("institution_reminders", "institution", None, detail={"institutions": count, "day": today.isoformat()})
        return count


def sent_counts(scope=None):
    """How many institutions (of these States/UTs) each kind of reminder has gone to."""
    sql, args = _scope_sql(scope)
    out = {"start": 0, "select": 0, "register": 0, "manual": 0}
    for r in query("SELECT CASE WHEN r.kind LIKE 'manual:%' THEN 'manual' ELSE r.kind END AS k, COUNT(DISTINCT r.institution_id) AS n "
                   "FROM institution_reminders r JOIN institutions i ON i.id = r.institution_id WHERE 1=1" + sql + " GROUP BY k", args):
        out[r["k"]] = r["n"]
    return out
