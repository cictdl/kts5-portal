"""
The outbox as a queue (version 1.2.35).

Every mail of the portal is written to the table outbox and sent by one sender in the background,
never inside the request that caused it: a student who registers does not wait for the mail server.

The sender works in rounds: when a mail is queued, and at the latest every ROUND_SECONDS. In a round
it sends, over one connection, as many waiting mails as the limits allow:

* mail.daily_limit (default 1,800): mails sent in the last 24 hours. Google Workspace lets an account
  send about 2,000 a day; past that it refuses every mail for a day. The default keeps a margin for
  the mails that people send from the same account by hand.
* mail.per_minute (default 30): mails sent in the last minute, so that a list of a thousand goes out
  over the hours and not in one burst.

Mails to one person (the acknowledgement of an application, a password, a verification) have
priority 0 and go before the mails of a list (priority 1, send_later), so a list never holds them up.

A mail that fails for a passing reason (no connection, the server busy, 4xx) is tried again after
2, 4, 8, 16 minutes, MAX_ATTEMPTS times in all; one that the server refuses for good (5xx, an address
that does not exist) is marked failed at once. When Google says that the daily quota is used up, the
sender waits QUOTA_PAUSE_MINUTES and sends nothing in between. mail.paused stops the sender - but for the sign-in codes
(1.2.207) and, while mail.pause_pass is on, the mails of the nomination and of the verification that still hold (passing, 1.2.242)
and the reminder to the institutions of the lists of the Nodal Officers that have not yet nominated (1.2.267).

A mail is claimed (status 'sending') before it is sent, so that two senders never send it twice; a
claim older than CLAIM_MINUTES (the portal stopped in the middle) is given back to the queue.
"""
import smtplib
import threading
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from flask import current_app

from .db import get_db, get_setting, query

ROUND_SECONDS = 60
MAX_ATTEMPTS = 5
QUOTA_PAUSE_MINUTES = 60
LOGIN_PAUSE_MINUTES = 15
CLAIM_MINUTES = 10
# what the outbox says of a sign-in code of an institution that waited when the codes were stopped (1.2.216)
CODES_OFF = "not sent: the sign-in codes of the institutions are not mailed (Settings, Mail)"
DEFAULTS = {"mail.daily_limit": 1800, "mail.per_minute": 30}


# The mails that go while sending is paused (mail.pause_pass, 1.2.242; CICT, 29 November 2026: "make the release for nomination mails
# and other required mails" - asked which others: "Verified mail to student"; of those that wait since 26 November: "Send those
# still valid"): by their subjects, as kts/campus.py, kts/public.py and kts/admin.py write them.
SELECTED = "KTS 5.0: you are selected by "                    # to the student: selected by <institution>
SUBMIT = "KTS 5.0: submit the nomination of "                 # to the coordinator: ... <student> (<reference>)
RECEIVED = "KTS 5.0 application received: "                   # to the student: ... <application number>
SUBMITTED = ("KTS 5.0: the nomination of ", " is submitted (")      # to the coordinator: ... <student> is submitted (<application number>)
VERIFIED = ("KTS 5.0: application ", " verified")             # to the student: ... <application number> verified
# to the coordinator and the Head of an institution of the lists of the Nodal Officers that has not yet nominated (1.2.267; CICT,
# 8 December 2026: "send emails to the 379 Institutions selected by the Nodal Officers that have not yet nominated a student"):
# ... <the day of the lists> - <institution> (<reference>), as kts/progress.py writes it
LISTED = "KTS 5.0: nominate your student by "
# the orientation guidelines of the Students' Engagement Programme, one mail for each State/UT (1.2.281, kts/sepmail.py; CICT,
# 15 December 2026): ... - <State/UT>[ (<part>/<parts>)]
SEP = "KTS 5.0 Students' Engagement Programme: Orientation guidelines and step-by-step instructions for nominated students"
PASS_LIKE = (SELECTED + "%", SUBMIT + "% (%)", RECEIVED + "%", SUBMITTED[0] + "%" + SUBMITTED[1] + "%)", VERIFIED[0] + "%" + VERIFIED[1],
             LISTED + "% (%)", SEP + " - %")


def _day_of_the_lists(body, settings, inst):
    """
    A mail of the selection written up to the last day of the nomination ("... on or before 27 November 2026, 5:00 PM") that goes
    for an institution of a list after that day: with the day of the lists (nominate.listed_until) in place of the day that has
    passed. Any other mail as it is.
    """
    from .campus import _reg_end_text
    from .heis import listed_open, listed_until_words
    from .utils import now_ist, reg_over
    words = listed_until_words(settings, inst)
    if words and reg_over(settings, now_ist()) and listed_open(inst, settings):
        return body.replace(f" on or before {_reg_end_text()}", f" on or before {words}")
    return body


def _holds(conn, row, settings):
    """
    (True, the text to send) while what a mail of the nomination or of the verification says still holds - (False, its text)
    otherwise, and for any other mail.
    """
    from .heis import flow_mail
    subject, to, body = row["subject"] or "", (row["to_addr"] or "").strip().lower(), row["body"]

    def application(app_no):
        return conn.execute("SELECT id, status, email FROM applications WHERE app_no = ?", (app_no.strip(),)).fetchone()

    def stands(a):
        return a is not None and (a["status"] or "") not in ("withdrawn", "rejected")

    if subject.startswith(SEP + " - "):
        # the orientation guidelines of a State/UT (1.2.281): pressed for in the Console, they go as they are
        return True, body
    if subject.startswith(LISTED) and subject.endswith(")"):
        # the reminder to an institution of the lists: while it has still not nominated and may, to its coordinator or Head of today
        from .heis import listed_open
        inst = conn.execute("SELECT * FROM institutions WHERE ref = ? AND status = 'accepted' AND application_id IS NULL",
                            (subject.rsplit("(", 1)[1][:-1].strip(),)).fetchone()
        if inst is None or not listed_open(inst, settings):
            return False, body
        return to in {(inst[k] or "").strip().lower() for k in ("coord_email", "head_email")} - {""}, body
    if subject.startswith(RECEIVED):
        a = application(subject[len(RECEIVED):])
        return stands(a) and (a["email"] or "").strip().lower() == to, body
    if subject.startswith(VERIFIED[0]) and subject.endswith(VERIFIED[1]):
        a = application(subject[len(VERIFIED[0]):-len(VERIFIED[1])])
        return a is not None and a["status"] == "verified" and (a["email"] or "").strip().lower() == to, body
    if subject.startswith(SUBMITTED[0]) and SUBMITTED[1] in subject and subject.endswith(")"):
        a = application(subject.rsplit("(", 1)[1][:-1])
        inst = conn.execute("SELECT coord_email FROM institutions WHERE application_id = ?", (a["id"],)).fetchone() if stands(a) else None
        # to the coordinator that the institution has today: a mail to an address corrected since does not hold
        return inst is not None and (inst["coord_email"] or "").strip().lower() == to, body
    if subject.startswith(SUBMIT) and subject.endswith(")"):
        name, _sep, ref = subject[len(SUBMIT):-1].rpartition(" (")
        inst = conn.execute("SELECT i.*, s.name AS winner_name FROM institutions i JOIN campus_students s ON s.id = i.winner_id "
                            "WHERE i.ref = ? AND i.status = 'accepted' AND i.application_id IS NULL", (ref.strip(),)).fetchone()
        if (inst is not None and inst["winner_name"] == name and (inst["coord_email"] or "").strip().lower() == to
                and flow_mail(settings, inst)):
            return True, _day_of_the_lists(body, settings, inst)
        return False, body
    if subject.startswith(SELECTED):
        for inst in conn.execute("SELECT i.* FROM institutions i JOIN campus_students s ON s.id = i.winner_id WHERE i.name = ? "
                                 "AND i.status = 'accepted' AND i.application_id IS NULL AND lower(trim(s.email)) = ?",
                                 (subject[len(SELECTED):], to)).fetchall():
            if flow_mail(settings, inst):
                return True, _day_of_the_lists(body, settings, inst)
    return False, body


def passing(conn, now=None, refresh=False, due=True):
    """
    The mails of the queue that go while sending is paused (mail.pause_pass, 1.2.242): the mails of the nomination - to the student
    that they are selected and their application number, to the coordinator to submit the nomination and that it is submitted - and
    the mail that tells a student that the application is verified, each only while what it says still holds (_holds); of mails
    that are alike (the same address and subject) the newest, and none when a mail alike has gone since it was written (1.2.243); a
    mail to a coordinator only to the coordinator that the institution has today. In the order of the queue. With refresh, a mail
    of the selection whose last day has passed is rewritten in the queue with the day of the lists (_day_of_the_lists). due=False:
    also the mails that wait for another try (for the count of the Console's outbox).

    A mail that does not hold any more stays in the queue, like every mail of another kind: it waits for "Resume sending".
    """
    from .db import all_settings
    now = now or _now()
    settings = all_settings()
    # mails to one person (priority 0): a mail of a list - a reminder, the morning mail - never passes, whatever its subject
    rows = conn.execute("SELECT id, to_addr, subject, body, attempts, created_at FROM outbox WHERE status = 'queued' AND priority = 0 "
                        "AND (? = 0 OR next_try IS NULL OR next_try <= ?) AND (" + " OR ".join("subject LIKE ?" for _ in PASS_LIKE)
                        + ") ORDER BY id", (1 if due else 0, _iso(now), *PASS_LIKE)).fetchall()
    if not rows:
        return []
    # Of mails that are alike (the same address and subject) the newest, decided over the whole queue and not over what is due in
    # this round: an older twin does not go while a newer one has gone, is being sent, or waits - also for another try after a
    # failure for a passing reason. One pass over the table for all of them.
    # Nor does a mail go when a mail alike has gone since it was written (`gone`, 1.2.243): the newest twin refused for good by the
    # mail server lets the older one go in its place, and "Try them again" of the Console then puts the refused one back in the
    # queue - it stays there. A mail written after the last one went (the student selected again, the application verified again)
    # goes as before.
    newest = {(r["address"], r["subject"]): (r["top"], r["gone"] or "") for r in conn.execute(
        "SELECT lower(trim(to_addr)) AS address, subject, MAX(id) AS top, MAX(CASE WHEN status = 'sent' THEN sent_at END) AS gone "
        "FROM outbox WHERE priority = 0 AND status IN ('queued', 'sending', 'sent') "
        "AND (" + " OR ".join("subject LIKE ?" for _ in PASS_LIKE) + ") GROUP BY lower(trim(to_addr)), subject", PASS_LIKE).fetchall()}
    out = []
    for r in rows:
        top, gone = newest.get(((r["to_addr"] or "").strip().lower(), r["subject"]), (None, ""))
        if not (r["subject"] or "").startswith(SEP + " - ") and (top != r["id"] or gone > (r["created_at"] or "")):
            continue
        holds, body = _holds(conn, r, settings)
        if not holds:
            continue
        if refresh and body != r["body"]:
            conn.execute("UPDATE outbox SET body = ? WHERE id = ?", (body, r["id"]))
        out.append({"id": r["id"], "to_addr": r["to_addr"], "subject": r["subject"], "body": body, "attempts": r["attempts"]})
    if refresh:
        conn.commit()
    return out


def _iso(moment):
    return moment.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def _now():
    return datetime.now(timezone.utc)


def _number(key):
    try:
        return max(0, int(get_setting(key) or DEFAULTS[key]))
    except (TypeError, ValueError):
        return DEFAULTS[key]


def figures(now=None):
    """What the outbox page shows: waiting mails, sent in the last 24 hours and minute, the limits."""
    now = now or _now()
    day = query("SELECT COUNT(*) AS n FROM outbox WHERE status = 'sent' AND sent_at > ?",
                (_iso(now - timedelta(hours=24)),), one=True)["n"]
    minute = query("SELECT COUNT(*) AS n FROM outbox WHERE status = 'sent' AND sent_at > ?",
                   (_iso(now - timedelta(minutes=1)),), one=True)["n"]
    waiting = {r["priority"]: r["n"] for r in query(
        "SELECT priority, COUNT(*) AS n FROM outbox WHERE status IN ('queued', 'sending') GROUP BY priority")}
    paused_until = get_setting("mail.quota_pause_until") or ""
    return {"sent_day": day, "sent_minute": minute, "daily_limit": _number("mail.daily_limit"),
            "per_minute": _number("mail.per_minute"), "paused": get_setting("mail.paused") == "1",
            "pause_pass": get_setting("mail.pause_pass") == "1",      # the mails of the nomination go while paused (1.2.242)
            "quota_pause": paused_until if paused_until > _iso(now) else "",
            # the sign-in codes (priority -1, 1.2.207) are mails to one person too
            "waiting_one": sum(n for p, n in waiting.items() if p <= 0), "waiting_list": sum(n for p, n in waiting.items() if p > 0)}


def _permanent(exc):
    """True when the server refuses the mail for good (5xx), not for a passing reason."""
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        return all(code >= 500 for code, _msg in exc.recipients.values())
    code = getattr(exc, "smtp_code", None)
    return isinstance(code, int) and code >= 500 and not _quota(exc)


def _quota(exc):
    text = str(exc).lower()
    return "5.4.5" in text or "sending quota" in text or "sending limit" in text or "daily user" in text


def run_once(app, now=None):
    """
    One round of the sender. Gives what happened: {"sent": n, "failed": n, "retry": n, "waiting": reason}.
    Safe to call at any time and from tests; the background sender calls it in a loop.
    """
    now = now or _now()
    result = {"sent": 0, "failed": 0, "retry": 0, "waiting": ""}
    with app.app_context():
        conn = get_db()
        # claims of a sender that stopped in the middle go back to the queue
        conn.execute("UPDATE outbox SET status = 'queued' WHERE status = 'sending' AND (next_try IS NULL OR next_try < ?)",
                     (_iso(now - timedelta(minutes=CLAIM_MINUTES)),))
        conn.commit()
        # the sign-in codes of the institutions are not mailed while the setting inst.code_mail is off (1.2.216; CICT, 26 November
        # 2026: "i want sign-in codes stopped"): one that still waits is not sent
        if get_setting("inst.code_mail") != "1":
            from .utils import INST_CODE_SUBJECT
            conn.execute("UPDATE outbox SET status = 'failed', error = ?, next_try = NULL WHERE status = 'queued' AND priority < 0 "
                         "AND subject = ?", (CODES_OFF, INST_CODE_SUBJECT))
            conn.commit()
        cfg = app.config
        if not cfg.get("SMTP_HOST"):
            result["waiting"] = "mail is not configured"
            return result
        # a sign-in code that waits (priority -1, 1.2.207; CICT: "no wait") goes past the limits of the portal and a pause of the
        # Console; only Google's refusal of the day holds it, as it holds every mail of the account. Since 1.2.216 these are the
        # mails of the accounts of the Nodal Officers; the codes of the institutions only while inst.code_mail is on
        urgent = query("SELECT COUNT(*) AS n FROM outbox WHERE status = 'queued' AND priority < 0 AND (next_try IS NULL OR next_try <= ?)",
                       (_iso(now),), one=True)["n"]
        paused = get_setting("mail.paused") == "1"
        # while sending is paused, the mails of the nomination and of the verification that still hold go all the same, within the
        # limits of the day and of the minute (mail.pause_pass, 1.2.242)
        passed = passing(conn, now, refresh=True) if paused and get_setting("mail.pause_pass") == "1" else []
        if paused and not urgent and not passed:
            result["waiting"] = "paused"
            return result
        pause = get_setting("mail.quota_pause_until") or ""
        if pause > _iso(now):
            result["waiting"] = "daily quota of the mail account used up"
            return result
        f = figures(now)
        room = min(f["daily_limit"] - f["sent_day"], f["per_minute"] - f["sent_minute"])
        if paused:
            passed = passed[:max(room, 0)]
            if not urgent and not passed:
                result["waiting"] = "daily limit" if f["sent_day"] >= f["daily_limit"] else "limit per minute"
                return result
            # the codes that wait, past the limits as before; then the mails that pass the pause
            rows = [dict(r) for r in query("SELECT id, to_addr, subject, body, attempts FROM outbox WHERE status = 'queued' "
                                           "AND (next_try IS NULL OR next_try <= ?) AND priority < 0 ORDER BY priority, id LIMIT ?",
                                           (_iso(now), urgent))] + passed
        else:
            if room <= 0 and not urgent:
                result["waiting"] = "daily limit" if f["sent_day"] >= f["daily_limit"] else "limit per minute"
                return result
            rows = query("SELECT id, to_addr, subject, body, attempts FROM outbox WHERE status = 'queued' "
                         "AND (next_try IS NULL OR next_try <= ?) AND (priority < 0 OR ? > 0) ORDER BY priority, id LIMIT ?",
                         (_iso(now), room, max(room, 0) + urgent))
        claimed = []
        for r in rows:
            cur = conn.execute("UPDATE outbox SET status = 'sending', next_try = ? WHERE id = ? AND status = 'queued'",
                               (_iso(now), r["id"]))
            if cur.rowcount == 1:
                claimed.append(r)
        conn.commit()
        if not claimed:
            return result

        def later(row, exc, minutes=None):
            attempts = (row["attempts"] or 0) + 1
            if minutes is None and (attempts >= MAX_ATTEMPTS or _permanent(exc)):
                conn.execute("UPDATE outbox SET status = 'failed', attempts = ?, error = ?, next_try = NULL WHERE id = ?",
                             (attempts, str(exc)[:500], row["id"]))
                result["failed"] += 1
                return
            wait = minutes if minutes is not None else 2 ** attempts
            conn.execute("UPDATE outbox SET status = 'queued', attempts = ?, error = ?, next_try = ? WHERE id = ?",
                         (attempts, str(exc)[:500], _iso(now + timedelta(minutes=wait)), row["id"]))
            result["retry"] += 1

        from .utils import _smtp
        try:
            smtp = _smtp(cfg)
            if cfg.get("SMTP_USER"):
                smtp.login(cfg["SMTP_USER"], cfg["SMTP_PASSWORD"] or "")
        except Exception as exc:  # noqa: BLE001 - no connection or no sign-in: not the fault of any mail
            # every claimed mail waits LOGIN_PAUSE_MINUTES, without counting an attempt; a wrong password
            # must not make the waiting mails fail for good
            for r in claimed:
                conn.execute("UPDATE outbox SET status = 'queued', error = ?, next_try = ? WHERE id = ?",
                             (str(exc)[:500], _iso(now + timedelta(minutes=LOGIN_PAUSE_MINUTES)), r["id"]))
                result["retry"] += 1
            conn.commit()
            result["waiting"] = "no connection to the mail server"
            return result
        try:
            for i, r in enumerate(claimed):
                msg = EmailMessage()
                msg["From"] = cfg["SMTP_FROM"]
                msg["To"] = r["to_addr"]
                msg["Subject"] = r["subject"]
                # the Bcc of the mail (1.2.281): smtplib sends to these addresses too and does not pass the header on
                bcc = conn.execute("SELECT bcc FROM outbox WHERE id = ?", (r["id"],)).fetchone()
                if bcc and bcc[0]:
                    msg["Bcc"] = bcc[0]
                msg.set_content(r["body"])
                try:
                    refused = smtp.send_message(msg)
                except Exception as exc:  # noqa: BLE001
                    if _quota(exc):
                        # Google refuses for a day: this one and the rest wait, nothing is tried before the pause ends
                        until = _iso(now + timedelta(minutes=QUOTA_PAUSE_MINUTES))
                        conn.execute("INSERT INTO settings(key, value, updated_at) VALUES('mail.quota_pause_until', ?, ?) "
                                     "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                                     (until, _iso(now)))
                        for rest in claimed[i:]:
                            conn.execute("UPDATE outbox SET status = 'queued', error = ?, next_try = ? WHERE id = ?",
                                         (str(exc)[:500], until, rest["id"]))
                            result["retry"] += 1
                        result["waiting"] = "daily quota of the mail account used up"
                        break
                    later(r, exc)
                    if isinstance(exc, (smtplib.SMTPServerDisconnected, OSError)):
                        for rest in claimed[i + 1:]:
                            later(rest, exc)
                        break
                    continue
                # the addresses that the mail server refused while it took the mail for the others (1.2.281): named on the row
                gone_wrong = ("refused: " + ", ".join(sorted(refused)))[:500] if isinstance(refused, dict) and refused else ""
                conn.execute("UPDATE outbox SET status = 'sent', sent_at = ?, error = ?, next_try = NULL WHERE id = ?",
                             (_iso(_now()), gone_wrong, r["id"]))
                result["sent"] += 1
                conn.commit()
        finally:
            conn.commit()
            try:
                smtp.quit()
            except Exception:  # noqa: BLE001
                pass
    return result


def start(app):
    """
    The sender in the background: one thread, started by serve.py (and run.py) when the portal is
    served, never by create_app, so that tests and scripts have none. Not without a mail server.
    """
    if app.config.get("TESTING") or not app.config.get("SMTP_HOST") or not app.config.get("MAIL_QUEUE", True):
        return None
    state = app.extensions.get("kts_mailq")
    if state:
        return state["thread"]
    event = threading.Event()

    def loop():
        while True:
            try:
                # the morning mail to the Nodal Officers of the States/UTs, once a day (kts/nodal.py)
                from . import nodal
                nodal.daily(app)
            except Exception:  # noqa: BLE001
                app.logger.exception("mail sender: the morning mail of the Nodal Officers failed")
            try:
                # the reminders to the participating institutions that are behind (kts/progress.py)
                from . import progress
                progress.daily(app)
            except Exception:  # noqa: BLE001
                app.logger.exception("mail sender: the reminders to the institutions failed")
            try:
                run_once(app)
            except Exception:  # noqa: BLE001 - the sender never stops for one bad round
                app.logger.exception("mail sender: round failed")
            event.wait(ROUND_SECONDS)
            event.clear()

    thread = threading.Thread(target=loop, name="kts-mailq", daemon=True)
    app.extensions["kts_mailq"] = {"thread": thread, "event": event}
    thread.start()
    return thread


def wake(app=None):
    """A mail was queued: the sender starts a round at once instead of at the end of its minute."""
    app = app or current_app._get_current_object()
    state = app.extensions.get("kts_mailq")
    if state:
        state["event"].set()
