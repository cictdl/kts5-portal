"""
The mail of the orientation guidelines of the Students' Engagement Programme (version 1.2.281). CICT, 15 December 2026: "send emails
the following content to the nominated students, their respective Institutional Coordinators, and the Nodal Officer of the respective
state with BCC to Director, CICT; Registrar, CICT and Dr. R. Akilan. Send batch wise to state wise. before sending the emails show me
first"; shown the mail, CICT chose "one mail per state", then: "ensure all nominated students on the Nodal officer list should be send
the email".

One mail for each row of Annexure-I (a State/UT, with the Union Territory it pairs with), in the order of the letter:

* To the Nodal Officer(s) of the State/UT (the active Nodal Officer accounts); to the Registrar of CICT when it has none;
* Bcc every student nominated by an institution of the Nodal Officers' lists of the State/UT (heis.on_list; the application not
  withdrawn, not rejected), the Institutional Coordinator of each of those institutions, and the three officers of CICT
  (data/sep_mail.json). Nobody sees another's address.
* A State/UT with more than MAX_ADDRESSES addresses in all goes in parts ("(1/2)"), each with the officers of CICT.

Every nominated student is in a batch: a nomination of a State/UT that no row of Annexure-I covers has a batch of its own. The page
counts them against the nominations, names every address that cannot be mailed, and - once a State/UT has had its mail - offers it
to those who were not among its addresses (a student nominated since, a coordinator changed): "the new ones".

Nothing is mailed but by the buttons of the Console (Console > SEP orientation mail), State/UT by State/UT, after the page has shown
every name and address. The mails pass a pause of sending (kts/mailq.py) and keep to the limits of the day and of the minute.
"""
import json
import re

from flask import current_app

from . import heis as HEI
from .db import execute, query, utcnow
from .mailq import SEP as SUBJECT

# Google takes at most 100 addresses (To, Cc and Bcc together) in a message sent over SMTP; a margin
MAX_ADDRESSES = 90
EMAIL = re.compile(r"^[^@\s,;<>\"]+@[^@\s,;<>\"]+\.[^@\s,;<>\"]+$")


def mail():
    """The text of the mail and the officers of CICT in Bcc: data/sep_mail.json."""
    return json.loads((current_app.config["DATA_DIR"] / "sep_mail.json").read_text(encoding="utf-8"))


def _address(value):
    value = (value or "").strip().lower()
    return value if EMAIL.match(value) else ""


def subject_of(label, part, parts):
    """The subject of one mail: the State/UT after the subject, the part when there are more than one."""
    return f"{SUBJECT} - {label}" + (f" ({part}/{parts})" if parts > 1 else "")


def _mails_of(label):
    """The mails of the outbox for this State/UT, newest first (the subjects that subject_of gives it)."""
    shape = re.compile(re.escape(f"{SUBJECT} - {label}") + r"( \(\d+/\d+\))?$")
    return [dict(r) for r in query("SELECT id, to_addr, bcc, subject, status, created_at, sent_at, error FROM outbox "
                                    "WHERE subject LIKE ? ORDER BY id DESC", (SUBJECT + " - %",)) if shape.match(r["subject"])]


def _split(addresses, to, cict):
    """The Bcc of each mail: these addresses in parts that keep each mail within MAX_ADDRESSES, the officers of CICT in each."""
    room = MAX_ADDRESSES - len(to) - len(cict)
    return [addresses[n:n + room] + cict for n in range(0, len(addresses), room)]


def nominations():
    """[(institution, application)] of every student nominated by an institution of the lists, not withdrawn, not rejected."""
    listed = [i for i in query("SELECT * FROM institutions WHERE application_id IS NOT NULL ORDER BY name") if HEI.on_list(i)]
    if not listed:
        return []
    ids = ",".join(str(int(i["application_id"])) for i in listed)
    apps = {a["id"]: a for a in query(f"SELECT id, app_no, status, full_name, email FROM applications WHERE id IN ({ids}) "
                                      "AND status NOT IN ('withdrawn', 'rejected')")}
    return [(i, apps[i["application_id"]]) for i in listed if i["application_id"] in apps]


def batches():
    """
    The batches, one for each row of Annexure-I that has a nominated student, in the order of the letter, then one for each other
    State/UT that has one: {"state", "label", "officers", "to", "rows" (one for each nomination: the institution, the student, the
    coordinator), "people" (the addresses of the students and coordinators, each once), "parts" (the Bcc of each mail),
    "skipped" (an address that is not one), "mails" (those already in the outbox), "new" (the addresses that none of those mails
    reached or is to reach), "new_parts", "recipients"}.
    """
    data = mail()
    cict = list(dict.fromkeys(a for a in (_address(x) for x in data["bcc"]) if a))
    fallback = _address(data["to_without_officer"])
    noms = nominations()
    officers = [dict(u) for u in query("SELECT name, email, states FROM users WHERE role = 'nodal' AND active = 1 ORDER BY name")]
    groups = [(h["state"], HEI.group_of(h["state"]), HEI.label_of(h["state"], "en")) for h in HEI.nodal_heis()]
    covered = {s for _state, group, _label in groups for s in group}
    for state in sorted({i["state"] for i, _a in noms} - covered):      # a State/UT that no row of Annexure-I names
        groups.append((state, [state], state))
    out = []
    for state, group, label in groups:
        rows = [{"ref": i["ref"], "institution": i["name"], "district": i["district"] or "", "app_no": a["app_no"], "status": a["status"],
                 "student": a["full_name"], "student_email": (a["email"] or "").strip(), "coordinator": i["coord_name"] or "",
                 "coord_email": (i["coord_email"] or "").strip()} for i, a in noms if i["state"] in group]
        if not rows:
            continue
        mine = [o for o in officers if set((o["states"] or "").split("|")) & set(group)]
        to = list(dict.fromkeys(a for a in (_address(o["email"]) for o in mine) if a)) or [fallback]
        bcc_cict = [a for a in cict if a not in to]
        people, skipped = [], []
        for r in rows:
            for who, value in (("student", r["student_email"]), ("coordinator", r["coord_email"])):
                a = _address(value)
                if not a:
                    skipped.append({"who": who, "institution": r["institution"], "ref": r["ref"], "name": r["student" if who == "student"
                                    else "coordinator"], "address": value})
                elif a not in people and a not in to and a not in cict:
                    people.append(a)
        mails = _mails_of(label)
        reached = set()
        for m in mails:
            if m["status"] != "failed":
                reached |= {x.strip().lower() for x in f"{m['to_addr']},{m['bcc'] or ''}".split(",") if x.strip()}
        new = [a for a in people if a not in reached] if mails else []
        out.append({"state": state, "label": label, "officers": mine, "to": to, "rows": rows, "people": people,
                    "parts": _split(people, to, bcc_cict) or [bcc_cict], "skipped": skipped, "cict": bcc_cict, "mails": mails,
                    "new": new, "new_parts": _split(new, to, bcc_cict), "recipients": len(to) + len(people) + len(bcc_cict),
                    "refused": [m["error"] for m in mails if (m["error"] or "").startswith("refused")]})
    return out


def queue(state, new_only=False):
    """
    The mail(s) of one State/UT into the outbox (priority 0: they pass a pause of sending): to all its addresses, or (new_only) to
    those that its earlier mails did not reach. Gives (the batch, the number of mails), (None, 0) if there is nothing to send.
    """
    batch = next((b for b in batches() if b["state"] == state), None)
    parts = (batch["new_parts"] if new_only else batch["parts"]) if batch else []
    if not parts:
        return batch, 0
    body = mail()["body"]
    for k, bcc in enumerate(parts, 1):
        execute("INSERT INTO outbox(to_addr, subject, body, status, created_at, priority, bcc) VALUES(?, ?, ?, 'queued', ?, 0, ?)",
                (", ".join(batch["to"]), subject_of(batch["label"], k, len(parts)), body, utcnow(), ", ".join(bcc)))
    from . import mailq
    mailq.wake()
    return batch, len(parts)
