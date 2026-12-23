"""
Public site: home, programme, registration, status, repository, notices.
"""
import json
import posixpath
import re
import time
from functools import lru_cache
from datetime import date, datetime
from pathlib import Path
from urllib.parse import unquote_plus, urlsplit

from markupsafe import Markup, escape

from flask import (Blueprint, Response, abort, current_app, flash, g, make_response, redirect, render_template,
                   request, send_from_directory, session, url_for)

from . import campus as CAMP
from . import companion as C
from . import dashboard as D
from . import drive as DRIVE
from . import finder as FINDER
from . import heis as HEI
from . import kural as K
from . import letters as LETTERS
from .db import (DO_NOTICE_FILE, LAUNCH_NOTICE, LISTED_NOTICE_LINK, MYGOV_QUIZ_URL, MYGOV_QUIZZES, RETIRED_LAUNCH_NOTICES, all_settings, audit, execute,
                 get_setting, mygov_quiz_links, mygov_quiz_url, query, utcnow)
from . import i18n
from . import search as S
from .i18n import get_lang, offered, t
from .utils import (DOC_EXT, IMAGE_EXT, age_on, check_captcha, client_ip, college_key, csv_bytes,
                    IST, exam_window, file_folder, fmt_date, limiter, make_app_no, new_captcha, now_ist, plain_english,
                    launch_at, qr_data_uri, reg_over, registration_state, save_upload, send_mail, valid_email, valid_mobile,
                    valid_pincode)
from .version import RELEASED, VERSION

bp = Blueprint("public", __name__)

# Dates that may be typed into the address of the Daily Kural and its calendar.
FIRST_DAY, LAST_DAY = date(2020, 1, 1), date(2100, 12, 31)


def _states():
    data = json.loads((current_app.config["DATA_DIR"] / "states.json").read_text(encoding="utf-8"))
    data["all_states"] = data["states"] + data["union_territories"]
    return data


def _key_dates(settings):
    start, end, _ = exam_window(settings)
    ended = reg_over(settings, now_ist())      # after the last day, and on it from its hour (1.2.209)
    return {
        "reg_start": settings.get("reg.start"),
        "reg_end": settings.get("reg.end"),
        "exam_date": settings.get("exam.date"),
        "exam_start": start,
        "exam_end": end,
        # the institution-level assessments end (1.2.43)
        "assess_to": settings.get("camp.to"),
        "reg_state": registration_state(settings),
        # registration is called closed on the home page only once its last day has passed (1.2.75): switched off
        # before it, as while the launch is postponed, the tile shows the window alone
        "reg_ended": ended,
        # registration switched off with the launch, which is postponed and has no date yet (1.2.69): the pages say that
        # registration opens after the launch of the portal, in place of its dates (1.2.76)
        "reg_after_launch": settings.get("reg.open") == "0" and settings.get("launch.on") == "0" and not ended,
        "kts_start": _iso_day(settings.get("kts.start")),
        "kts_end": _iso_day(settings.get("kts.end")),
        # the countdown on the home page (1.2.50)
        "kts_at": kts_at(settings),
        "kts_phase": kts_phase(settings),
    }


def kts_at(settings):
    """The moment Kashi Tamil Sangamam 5.0 begins, in IST: kts.start at kts.start_time (00:00 when empty), or None."""
    day = _iso_day(settings.get("kts.start"))
    if not day:
        return None
    hm = (settings.get("kts.start_time") or "").strip()
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", hm):
        hm = "00:00"
    return datetime.fromisoformat(f"{day}T{hm}").replace(tzinfo=IST)


def kts_phase(settings, now=None):
    """'before' Kashi Tamil Sangamam 5.0, 'during' it (to the end of the day of kts.end), or None after it."""
    at = kts_at(settings)
    if at is None:
        return None
    now = now or now_ist()
    if now < at:
        return "before"
    last = _iso_day(settings.get("kts.end")) or at.strftime("%Y-%m-%d")
    return "during" if now.strftime("%Y-%m-%d") <= last else None


def _iso_day(value):
    """The day as YYYY-MM-DD, or None when the setting is empty or cannot be read."""
    try:
        return datetime.fromisoformat((value or "")[:10]).strftime("%Y-%m-%d")
    except ValueError:
        return None


def _timeline(settings):
    """
    (upcoming, past) of the programme: the published events, and with them the dates that are
    kept as settings (registration opens and closes, the test, the Sangamam begins and ends), so
    that each of those stands in one place only. An event of several days is upcoming until its
    last day is over.
    """
    rows = [dict(r) for r in query("SELECT e.*, a.short_name AS agency FROM events e LEFT JOIN agencies a "
                                   "ON a.id = e.agency_id WHERE e.published = 1 ORDER BY e.starts_at, e.id")]
    reg_on = settings.get("reg.open") != "0"   # registration switched off (as while the launch is postponed): no dates for it
    fixed = [(key, kind, day + "T00:00", None)
             for key, kind, day in (("timeline.reg_open", "registration", reg_on and _iso_day(settings.get("reg.start"))),
                                    # the nomination by the Participating Institutions (20 November) while it is open (1.2.155)
                                    ("timeline.reg_close", "registration", (reg_on or settings.get("nominate.open") != "0")
                                     and i18n.dates_public() and _iso_day(settings.get("reg.end"))),
                                    ("timeline.inauguration", "general", _iso_day(settings.get("kts.start"))),
                                    ("timeline.valedictory", "general", _iso_day(settings.get("kts.end")))) if day]
    # the last day of the nomination at its hour (reg.end_time, 1.2.209: 27 November 2026, 5:00 PM)
    hour = HEI.end_hour({"hei.end_time": settings.get("reg.end_time")})
    if hour is not None:
        fixed = [(key, kind, starts[:10] + f"T{hour:%H:%M}" if key == "timeline.reg_close" else starts, ends)
                 for key, kind, starts, ends in fixed]
    # CICT's central online test (1.2.126), its days as the settings have them, while it is not switched off; left out of the
    # schedule unless schedule.central_test is '1' (1.2.152)
    first, last = _iso_day(settings.get("exam.date")), _iso_day(settings.get("exam.date_to"))
    if first and settings.get("exam.open") != "0" and settings.get("schedule.central_test") == "1":
        fixed.append(("timeline.exam", "examination", first + "T00:00", last + "T00:00" if last and last > first else None))
    # the last days kept off the public pages (1.2.209, dates.public): the registration of institutions, the selection and the
    # assessment leave the schedule (and the nomination above)
    if not i18n.dates_public():
        rows = [r for r in rows if r["title"] not in _step_titles(("hei_reg", "hei_select", "assess"))]
    # the selection of institutions, no step of the programme since 1.2.201 and off the Key dates since 1.2.205 (kd.select_rows),
    # leaves the schedule with them (1.2.209: the registration of institutions runs past its day)
    if settings.get("kd.select_rows") != "1":
        rows = [r for r in rows if r["title"] not in _step_titles(("hei_select",))]
    for key, kind, starts_at, ends_at in fixed:
        rows.append({"id": None, "title": i18n.text(key, "en"), "description": "", "kind": kind, "lang": "",
                     "starts_at": starts_at, "ends_at": ends_at, "venue": "", "link": "", "agency": None})
    rows.sort(key=lambda r: r["starts_at"])
    today = now_ist().strftime("%Y-%m-%dT00:00")
    # an event of the timeline that runs from its first day onwards, with no last day (1.2.81), is not over until the
    # Sangamam itself is
    onwards = _onwards_titles()
    kts_end = _iso_day(settings.get("kts.end"))
    running = not kts_end or today <= kts_end + "T00:00"
    for r in rows:
        r["onwards"] = r["title"] in onwards and not r["ends_at"] and running
    upcoming = [r for r in rows if r["onwards"] or (r["ends_at"] or r["starts_at"]) >= today]
    past = [r for r in rows if not r["onwards"] and (r["ends_at"] or r["starts_at"]) < today]
    return upcoming, past[::-1][:50]


@lru_cache(maxsize=8)
def _step_titles(keys):
    """The titles of these steps of the timeline (data/timeline.json), to leave them off the schedule (1.2.209)."""
    rows = json.loads((current_app.config["DATA_DIR"] / "timeline.json").read_text(encoding="utf-8"))
    return frozenset(r["title"] for r in rows if r["key"] in keys)


@lru_cache(maxsize=1)
def _onwards_titles():
    """The titles of the events of the timeline (data/timeline.json) that run from their first day onwards (1.2.81)."""
    rows = json.loads((current_app.config["DATA_DIR"] / "timeline.json").read_text(encoding="utf-8"))
    return frozenset(r["title"] for r in rows if r.get("onwards"))


def _stream(requested=None):
    """(stream, direction) of the corpus to show: the one asked for, else that of the interface language."""
    stream = requested or i18n.corpus_lang()
    info = K.lang_info(stream)
    if not info:
        stream, info = "en", K.lang_info("en")
    return stream, info.get("dir", "ltr")


def _day(value):
    """The date asked for; today when there is none or it cannot be read or is out of range."""
    try:
        day = date.fromisoformat(value) if value else date.today()
    except ValueError:
        return date.today()
    return day if FIRST_DAY <= day <= LAST_DAY else date.today()


def _page_before():
    """
    Path and query of the page on which the language was chosen, or None. Only a page of the
    portal itself counts, and never more than path and query is taken from the Referer header.
    'lang' is taken out of the query: left there it would win over the language just chosen.
    """
    try:
        ref = urlsplit(request.referrer or "")
    except ValueError:
        return None
    # Behind a web server that sets a Host header of its own (ARR, nginx) the visitor names the
    # portal as BASE_URL does, not as request.host.
    hosts = {request.host.lower()}
    try:
        hosts.add(urlsplit(current_app.config["BASE_URL"]).netloc.lower())
    except ValueError:
        pass
    if ref.scheme not in ("http", "https") or not ref.netloc or ref.netloc.lower() not in hosts:
        return None
    path = ref.path or "/"
    if not path.startswith("/") or path.startswith(("//", "/\\")):
        return None
    if any(ord(c) < 32 for c in path + ref.query):
        return None
    root = request.script_root  # the path prefix, when the portal is served under one
    if root and path != root and not path.startswith(root + "/"):
        return None
    own = url_for("public.set_lang")
    if path == own or path.startswith(own + "/"):
        return None
    kept = [part for part in ref.query.split("&") if part and unquote_plus(part.split("=", 1)[0]) != "lang"]
    return path + ("?" + "&".join(kept) if kept else "")


@bp.route("/lang")
@bp.route("/lang/<code>")
def set_lang(code=None):
    """Choose the interface language: /lang/bn, or /lang?code=bn from the menu."""
    code = code or request.args.get("code") or ""
    resp = redirect(_page_before() or url_for("public.home"))
    if i18n.offered(code):
        session["lang"] = code
        resp.set_cookie("lang", code, max_age=60 * 60 * 24 * 365, path="/", samesite="Lax", httponly=True,
                        secure=current_app.config["SESSION_COOKIE_SECURE"])
    return resp


def _notice_filter(settings):
    """
    SQL that leaves out the pinned notice of the launch of the KTS 5.0 web portal and registration while the launch is
    switched off (Console > Settings > launch.on), as when it is postponed: hidden, not deleted, and back when it is on.
    """
    if settings.get("launch.on") == "1":
        return "", ()
    titles = (LAUNCH_NOTICE[0],) + tuple(title for title, _ in RETIRED_LAUNCH_NOTICES)
    return " AND title NOT IN (%s)" % ", ".join("?" * len(titles)), titles


# CICT's banner of KTS 5.0 on the home page, before the Kural of the day (1.2.145): in the visitor's language when CICT gives
# one, else the English one (1.2.146; the Tamil one before); the text of the banner, in its language, as its description; the
# size of the 1080-px file
# (the English one replaced on 4 November 2026 by CICT's new one, with the official logo of the Kashi Tamil Sangamam, 1.2.152)
HOME_BANNERS = {
    "en": {"files": ("img/banner/kts5-banner-en-720.jpg", "img/banner/kts5-banner-en-1080.jpg"), "lang": "en", "size": (1080, 1146),
           "alt": "Kashi Tamil Sangamam – Thirukkural Payilvom: to study Thirukkural, the classical Tamil text of enduring ethical, social and philosophical significance, in your language. 1000 internships for students of higher education, through 1000 Higher Educational Institutions (HEIs); each internship is of ₹10,000. Each selected HEI will select one student for internship as per schedule. Thirukkural is available in 22 Indian languages of the 8th Schedule and in English. For more details and registration by HEIs, visit kts.cict.in"},
    "ta": {"files": ("img/banner/kts5-banner-ta-720.jpg", "img/banner/kts5-banner-ta-1080.jpg"), "lang": "ta", "size": (1080, 1080),
           "alt": "காசி தமிழ் சங்கமம் – திருக்குறள் பயில்வோம்: உயர்கல்வி மாணவர்களுக்கு 1000 பயிற்சி பணி வாய்ப்புகள், 1000 உயர்கல்வி நிறுவனங்கள் வாயிலாக; ஒவ்வொரு பயிற்சிப் பணிக்கும் ₹10,000 உதவித்தொகை. மேலும் விவரங்களுக்கும் உயர்கல்வி நிறுவனங்களின் பதிவுக்கும்: kts.cict.in"},
}


def home_banner(lang):
    """The banner of the home page for a language: its own, else the English one."""
    return HOME_BANNERS.get(lang) or HOME_BANNERS["en"]


def latest_circular(settings):
    """
    The newest circular of the Ministry for the circular band of the home page (1.2.152): the newest published notice of the
    category 'circular' with the letter attached; (notice, its title up to the colon, whether it carries NEW). NEW while it is
    no older than circular.new_days days.
    """
    hide, hide_args = _notice_filter(settings)
    row = query("SELECT * FROM notices WHERE published = 1 AND category = 'circular' AND attachment != '' "
                "AND (publish_at IS NULL OR publish_at <= ?)" + hide + " ORDER BY created_at DESC, id DESC LIMIT 1",
                (utcnow(), *hide_args), one=True)
    if row is None:
        return None, "", False
    try:
        days = int(settings.get("circular.new_days") or 0)
    except ValueError:
        days = 0
    since = date.fromordinal(now_ist().date().toordinal() - days).isoformat()
    return row, row["title"].split(":")[0].strip(), days > 0 and (row["publish_at"] or row["created_at"] or "")[:10] >= since


# the D.O. letter of the Ministry of 31 October 2026, as the Guidelines for Nodal Institutions cite it (1.2.152), with the officer of
# CICT it names for clarification and coordination (paragraph 9, 1.2.155)
DO_NO = "D.O. No. 16-2/2026-Skt.I (Pt.)"
DO_DATE = "2026-10-31"
DO_CONTACT = {"name": "Dr. R. Bhuvaneshwari", "email": "registrar@cict.in", "phone": "9790325518 / 9965734497"}


def key_dates_box(settings=None):
    """
    KTS 5.0 – Key dates (1.2.152, CICT's note of 4 November 2026): the timeline of the D.O. letter of 31 October 2026
    (Annexure-III D) in three groups, each day from its setting: [{'title', 'rows': [{'label', 'd1', 'd2', 'prefix'}]}].
    A row without a day is a note of its group; a step whose day is not set is left out.
    """
    s = settings or all_settings()

    def day(key):
        return _iso_day(s.get(key))

    def row(label, d1=None, d2=None, prefix=None, endpoint=None):
        return {"label": label, "d1": d1, "d2": d2, "prefix": prefix, "endpoint": endpoint}

    hei_end, select_end = day("hei.end"), day("hei.select_end")
    select_from = None
    if hei_end and select_end:
        first = HEI.selection_start(s)   # the day after the registration, or the schedule's first day of selection (1.2.171)
        select_from = first if first and first < select_end else None
    groups = [
        {"title": "kd.g1", "rows": [dict(row("kd.reg", hei_end, prefix="kd.upto"), until=True),   # with its hour (1.2.208)
                                    row("kd.select", select_from or select_end, select_end if select_from else None),
                                    row("kd.assess", day("camp.to"), prefix="kd.by"),
                                    dict(row("kd.nominate", day("reg.end"), endpoint="public.submit_guide"), until_reg=True)]},   # how (1.2.154); with its hour (1.2.209)
        {"title": "kd.g2", "rows": [row("kd.inaug", day("kts.start")), row("kd.valed", day("kts.end")),
                                    row("kd.online"), row("kd.cert")]},
        {"title": "kd.g3", "rows": [row("kd.orient", day("orientation.by"), prefix="kd.by"),
                                    row("kd.research", day("internship.start"), day("papers.due")),
                                    row("kd.submit", day("papers.due"), prefix="kd.by")]},
    ]
    for g in groups:
        g["rows"] = [r for r in g["rows"] if r["d1"] or r["label"] in ("kd.online", "kd.cert")]
    # the selection, the assessment and the nomination, hidden since 1.2.205 (CICT, 18 November 2026: "hide these ... also hide and
    # selection"; kd.select_rows): the first group is the registration alone, under the heading "Registration"
    if s.get("kd.select_rows") != "1":
        groups[0]["title"] = "tag.registration"
        groups[0]["rows"] = [r for r in groups[0]["rows"] if r["label"] not in ("kd.select", "kd.assess", "kd.nominate")]
    # the last days kept off the public pages (1.2.209, dates.public): the registration of institutions, the selection, the
    # assessment and the nomination leave the box; a group left without a row is not shown (public/_key_dates.html)
    if not i18n.dates_public():
        groups[0]["rows"] = [r for r in groups[0]["rows"] if r["label"] not in ("kd.reg", "kd.select", "kd.assess", "kd.nominate")]
    return groups


def _held_mail(*_args, **_kwargs):
    """In place of send_mail where no mail goes (1.2.236: the nomination after its last day)."""
    return None


def nomination_open(settings):
    """
    The nomination by the Participating Institutions open (1.2.154): nominate.open not '0' and reg.end, the last day of the
    nomination (20 November 2026 by the D.O. letter of 31 October 2026), not past. Then the personal registration link of the
    student a Participating Institution has selected opens the registration form, whatever reg.open and reg.public say.
    """
    if settings.get("nominate.open") == "0":
        return False
    # up to the last day, and on it up to its hour (reg.end_time, 1.2.209: 27 November 2026, 5:00 PM)
    return not reg_over(settings, now_ist())


def ui_text(key, **values):
    """The text of key with its {placeholders} put in (1.2.152): a str value is escaped, Markup goes in as it is."""
    out = str(escape(t(key)))
    for name, value in values.items():
        out = out.replace("{%s}" % name, str(value if isinstance(value, Markup) else escape(value)))
    return Markup(out)


def _ui(name):
    """The English name of a button or section of an English-only screen, in bold (1.2.152)."""
    return Markup('<b class="ui-name" lang="en" dir="ltr">{}</b>').format(name)


@bp.route("/")
def home():
    settings = all_settings()
    lang = get_lang()
    hide, hide_args = _notice_filter(settings)
    notices = query("SELECT * FROM notices WHERE published = 1 AND (publish_at IS NULL OR publish_at <= ?)" + hide +
                    " ORDER BY pinned DESC, created_at DESC LIMIT 5", (utcnow(), *hide_args))
    events = _timeline(settings)[0][:4]
    agencies = query("SELECT * FROM agencies WHERE active = 1 ORDER BY sort_order, name")
    stats = None
    # the counts of the students' registration, while it is shown (reg.public, 1.2.147)
    if settings.get("stats.public") == "1" and settings.get("reg.public") == "1":
        row = query("SELECT COUNT(*) AS n, COUNT(DISTINCT college_key) AS c, COUNT(DISTINCT state) AS s "
                    "FROM applications WHERE status != 'withdrawn'", one=True)
        stats = {"apps": row["n"], "colleges": row["c"], "states": row["s"]}
    # while the students' registration is hidden: the institutions at a glance (1.2.148), counted as the dashboard counts them
    inst_stats = None
    if settings.get("stats.public") == "1" and settings.get("reg.public") != "1":
        # the States/UTs: those that have a Participating Institution, as /institutions counts them (1.2.174)
        # with the institutions of the reserve list while it is public (1.2.178)
        # since 1.2.229 with the institutions of the 31 lists of CICT that are declined now (HEI.registered_rows; CICT, 26 November
        # 2026: "Registered total everywhere")
        listed = HEI.registered_rows()
        row = query("SELECT COUNT(*) AS reg FROM institutions WHERE status != 'identified'", one=True)
        inst_stats = {"selected": len(listed), "registered": row["reg"], "states": len({r["state"] for r in listed if r["state"] is not None})}
    k = K.daily()
    kotd_lang, kotd_dir = _stream()
    if not K.lines(k, kotd_lang):
        kotd_lang, kotd_dir = "en", "ltr"
    seminars = cict_events()
    ev_years = (min(e["start"][:4] for e in seminars), max(e["start"][:4] for e in seminars)) if seminars else None
    circular, circular_head, circ_new = latest_circular(settings)   # the circular band (1.2.152)
    # the Quiz on Thirukkural of MyGov, for the band that leads to it (1.2.215; CICT, 25 November 2026: "Highlighting link on Home
    # page"): its notice (1.2.213) while that is published and the quiz runs; in the words that the notice has now
    quiz = None
    # (1.2.249: the two quizzes of MyGov, each named while it runs, with its last date; 1.2.256: the Kashi Tamil Sangamam 5.0 quiz
    # opens in the language of this page where MyGov has it, in English - the link that CICT sent - otherwise, and its 12
    # languages are named under it, each a link)
    running = [dict(q, last=q["until"][:10], url=mygov_quiz_url(lang), langs=mygov_quiz_links()) if q["url"] == MYGOV_QUIZ_URL
               else dict(q, last=q["until"][:10], langs=[])
               for q in MYGOV_QUIZZES if now_ist().strftime("%Y-%m-%dT%H:%M") <= q["until"]]
    if running:
        quiz = query("SELECT id, title, link, lang FROM notices WHERE link = ? AND published = 1 AND (publish_at IS NULL OR publish_at <= ?)"
                     + hide + " ORDER BY pinned DESC, created_at DESC, id DESC LIMIT 1", (MYGOV_QUIZ_URL, utcnow(), *hide_args), one=True)
        quiz = dict(quiz, quizzes=running) if quiz else None
    # the languages of the lectures of the Academic Orientation, Hindi first, for the band that leads to them (1.2.214)
    acad_langs = [{"code": code, "native": (i18n.LANG_INFO.get(code) or {}).get("native", code)} for code, _rows in academic_lectures()]
    # the press release of the Ministry of 27 November 2026 in a band at the top (1.2.232), while the Console shows it (home.pib:
    # off since 1.2.248, the release is on "KTS 5.0 in the news")
    press = home_press() if settings.get("home.pib") == "1" else None
    # the nomination open again for the institutions on the lists of the Nodal Officers (1.2.236): its notice, in a band at the top,
    # while the notice is published, up to nominate.listed_until; in the words that the notice has now
    listed_band = None
    until = HEI.listed_until(settings)
    if until and now_ist().strftime("%Y-%m-%dT%H:%M") <= until:
        listed_band = query("SELECT id, title, link, lang FROM notices WHERE link = ? AND published = 1 AND (publish_at IS NULL OR publish_at <= ?)"
                            + hide + " ORDER BY pinned DESC, created_at DESC, id DESC LIMIT 1", (LISTED_NOTICE_LINK, utcnow(), *hide_args), one=True)
    # the photographs of the release of the Thirukkural in 50 languages at the inauguration, with CICT's caption, under the bands (1.2.238),
    # while the Console shows it (home.photo)
    photo = home_photo() if settings.get("home.photo") == "1" else None
    # the photographs of the valedictory function of 12 December 2026, with CICT's words, above them (1.2.279), while the Console
    # shows them (home.closing)
    closing = home_closing() if settings.get("home.closing") == "1" else None
    # the post of the Hon'ble Prime Minister on X on the commencement of KTS 5.0, one small line under them (1.2.240), while the
    # Console shows it (home.pm_post)
    pm_post = home_post(lang) if settings.get("home.pm_post") == "1" else None
    # the link to his speech on KTS 5.0, a short on YouTube, one small line under it (1.2.264), while the Console shows it
    # (home.pm_speech)
    pm_speech = home_speech() if settings.get("home.pm_speech") == "1" else None
    # the live stream of the day on YouTube, above it (1.2.233, 1.2.246), up to LIVE_UNTIL while the Console shows it (home.live)
    live = ({"title": LIVE_TITLE, "url": LIVE_URL, "streams": LIVE_STREAMS}
            if settings.get("home.live") == "1" and now_ist().strftime("%Y-%m-%dT%H:%M") <= LIVE_UNTIL else None)
    return render_template("public/home.html", settings=settings, dates=_key_dates(settings), uz=home_uzbek(), acad_langs=acad_langs, quiz=quiz,
                           press=press, live=live, listed_band=listed_band, photo=photo, closing=closing, pm_post=pm_post, pm_speech=pm_speech,
                           circular=circular, circular_head=circular_head, circ_new=circ_new,
                           # "Find your next step" (1.2.140), while shown (home.hub, hidden since 1.2.146)
                           hub=FINDER.hub(settings, lang) if settings.get("home.hub") == "1" else None,
                           kts_banner=home_banner(lang), hei_open=HEI.window(settings) == "open",   # the banner (1.2.145)
                           ev_total=len(seminars), ev_years=ev_years,
                           notices=notices, events=events, agencies=agencies, stats=stats, inst_stats=inst_stats,
                           kotd=k, kotd_lines=K.lines(k, kotd_lang), kotd_lang=kotd_lang, kotd_dir=kotd_dir,
                           featured=query("SELECT * FROM resources WHERE published = 1 AND featured = 1 "
                                          "ORDER BY sort_order, created_at DESC LIMIT 6"))


@bp.route("/guidelines-for-nodal-institutions")
def nodal_guidelines():
    """Guidelines for Nodal Institutions (1.2.152): the key points of the D.O. letter of 31 October 2026, with the letter."""
    return render_template("public/nodal_guidelines.html", settings=all_settings(), do_date=DO_DATE, do_contact=DO_CONTACT,
                           do_no=Markup('<span class="do-no" dir="ltr">{}</span>').format(DO_NO),
                           pdf_url=url_for("public.public_file", relpath=DO_NOTICE_FILE))


def online_assessment_steps(settings=None):
    """
    The Online Assessment of a Participating Institution, step by step (1.2.192; CICT, 16 November 2026: "give detailed instructions
    for Online Assessment"): the first four steps of the Institutional Coordinator on the institution's page - sign in, the status,
    the online test, the student chosen on merit - as "Submitting the selected student on the portal" gives them (1.2.152), for the
    page of the institution-level assessment and for the guide of the institutions too. [(key, the values of its placeholders)]
    """
    settings = settings or all_settings()
    inst_login = Markup('<a href="{}">{}</a>').format(url_for("campus.login"), t("nav.inst_login"))
    return [("hs.c1", {"inst_login": inst_login}),
            ("hs.c2", {}),
            ("hs.c3", {"date": fmt_date(settings.get("camp.to"), get_lang() != "en"), "online_test": _ui("The online assessment of the portal"),
                       "switch_on": _ui("Switch on"), "excel": _ui("Excel")}),
            ("hs.c4", {"students_list": _ui("Students who took the online assessment"), "select": _ui("Select"),
                       "selected": _ui("The selected student"), "send_link": _ui("Select the student")})]


@bp.route("/how-to-submit-the-student")
def submit_guide():
    """
    Submitting the selected student on the portal (1.2.152): the steps of the Institutional Coordinator (the institution's page)
    and of the Nodal Officer (the Console), the English names of their buttons put in by ui_text, the days from the settings.
    """
    settings = all_settings()
    numeric = get_lang() != "en"

    def day(key):
        return fmt_date(settings.get(key), numeric)

    nodal_login = Markup('<a href="{}">{}</a>').format(url_for("auth.login"), t("nav.nodal_login"))
    excel = _ui("Excel")
    coord = online_assessment_steps(settings) + [      # the first four: also on /examination and in the guide (1.2.192)
             ("hs.c5", {"open_reg": _ui("Submit the nomination"), "date": day("reg.end") + HEI.nominate_hour_words(get_lang(), settings)}),
             ("hs.c6", {}),
             ("hs.c7", {"withdraw": _ui("Withdraw the selection")}),
             ("hs.c8", {"presentation": _ui("Presentation video")})]
    nodal = [("hs.n1", {"nodal_login": nodal_login}),
             ("hs.n2", {"institutions": _ui("Institutions"), "marks": _ui("Marks"), "select_inst": _ui("✓ Select"),
                        "annex2": _ui("Excel (Annexure-II)"), "date": day("hei.select_end")}),
             ("hs.n3", {"progress": _ui("Progress"), "progress_excel": _ui("Excel (all, with contacts)")}),
             ("hs.n4", {"queue": _ui("Verification queue"), "verify": _ui("✓ Verify"), "reject": _ui("✗ Reject"),
                        "date": day("verify.end")}),
             ("hs.n5", {"applications": _ui("Applications"), "excel": excel, "csv": _ui("CSV")})]
    return render_template("public/submit_guide.html", settings=settings, coord_steps=coord, nodal_steps=nodal)


@bp.route("/my-college")
def my_college():
    """
    "Is your college taking part?" (1.2.140): the hub of the home page on a page of its own, with the results of the search for
    those without the script; while the Participating Institutions are public (hei.public).
    """
    settings = all_settings()
    if settings.get("hei.public") != "1":
        abort(404)
    lang = get_lang()
    q = (request.args.get("q") or "").strip()[:120]
    results = FINDER.search(q, lang) if len(q) >= 3 else None
    return render_template("public/my_college.html", h=FINDER.hub(settings, lang), results=results, q=q)


@bp.route("/my-college.json")
def my_college_json():
    """The search of the Participating Institutions as the student types (portal.js): the name, district and State/UT of each."""
    if get_setting("hei.public") != "1":
        abort(404)
    if not limiter.allow("finder", client_ip(), current_app.config["RATE_FINDER_PER_MIN"], 60):
        return Response(json.dumps({"error": "rate"}), status=429, mimetype="application/json")
    q = (request.args.get("q") or "").strip()[:120]
    data = FINDER.search(q, get_lang()) if len(q) >= 3 else {"total": 0, "results": [], "searched": None}
    return Response(json.dumps(data, ensure_ascii=False), mimetype="application/json", headers={"Cache-Control": "no-store"})


def _join_row(code):
    """The row of a State/UT page, or a redirect from a paired Union Territory, or a 404."""
    if get_setting("join.on") != "1":
        abort(404)
    state, to = DRIVE.resolve(code)
    if state is None:
        abort(404)
    return state, to


@bp.route("/join")
def join_board():
    """The State/UT pages for the registration of institutions (1.2.142): every row of Annexure-I, the emptiest first."""
    if get_setting("join.on") != "1":
        abort(404)
    settings, lang = all_settings(), get_lang()
    rows = [dict(r, label=HEI.label_of(r["state"], lang)) for r in DRIVE.table().values()]
    rows.sort(key=lambda r: ((r["reg"] / r["n"]) if r["n"] else 9, -r["n"], r["label"]))
    if settings.get("institutions.registered") != "1":   # the registrations hidden (1.2.168): by name, not the emptiest first
        rows.sort(key=lambda r: r["label"])
    total = {"reg": sum(r["reg"] for r in rows), "n": sum(r["n"] for r in rows)}
    today = now_ist().date()
    chip = (FINDER.days_chip(FINDER._day(settings, "hei.end"), today, lang)
            if DRIVE.phase(settings, today) == "recruit" and i18n.dates_public() else None)      # no days left to count (1.2.209)
    return render_template("public/join_board.html", rows=rows, total=total, chip=chip, as_of=now_ist().strftime("%H:%M"))


@bp.route("/join/<code>")
def join_state(code):
    """The page of one row of Annexure-I: the live count, the button to register, the Nodal Institution, the message to forward."""
    state, to = _join_row(code)
    if to:
        return redirect(url_for("public.join_state", code=to, **request.args))
    settings, lang = all_settings(), get_lang()
    today = now_ist().date()
    row = DRIVE.table()[state]
    ph = DRIVE.phase(settings, today)
    chip = (FINDER.days_chip(FINDER._day(settings, "hei.end"), today, lang) if ph == "recruit"
            else FINDER.days_chip(FINDER._day(settings, "camp.to"), today, lang) if ph == "assess" else None)
    chip = chip if i18n.dates_public() else None      # no days left to count while the last days are kept off (1.2.209)
    nodal = next((h["name"] for h in nodal_heis() if h["state"] == state), "")
    return render_template("public/join_state.html", row=row, ph=ph, chip=chip, label=HEI.label_of(state, lang),
                           heading=DRIVE.title(row, lang, settings, ph), sh=DRIVE.share(row, lang, settings, ph),
                           reg_url=DRIVE.register_url(row), words=FINDER.hub(settings, lang)["words"], nodal=nodal,
                           officers=_officers_of(_nodal_officers_by_state(), HEI.group_of(state)), as_of=now_ist().strftime("%H:%M"))


@bp.route("/join/<code>/poster")
def join_poster(code):
    """The A4 poster of a State/UT page, with the QR code of the page (while the institutions register)."""
    state, to = _join_row(code)
    if to:
        return redirect(url_for("public.join_poster", code=to, **request.args))
    settings, lang = all_settings(), get_lang()
    row = DRIVE.table()[state]
    if DRIVE.phase(settings, now_ist().date()) != "recruit":
        return redirect(url_for("public.join_state", code=row["code"], **request.args))
    base = current_app.config["BASE_URL"].rstrip("/")
    page = base + "/join/" + row["code"] + (f"?lang={lang}" if lang != "en" else "")
    return render_template("public/join_poster.html", code=row["code"], label=HEI.label_of(state, lang),
                           heading=DRIVE.title(row, lang, settings, "recruit"), heading_en=DRIVE.title(row, "en", settings, "recruit"),
                           hei_end=FINDER.long_day(FINDER._day(settings, "hei.end"), lang) + HEI.hour_words(settings, lang), qr=qr_data_uri(page),
                           short=re.sub(r"^https?://", "", base) + "/join/" + row["code"],
                           nodal=next((h["name"] for h in nodal_heis() if h["state"] == state), ""))


@bp.route("/about")
def about():
    return render_template("public/about.html")


@lru_cache(maxsize=1)
def reels():
    """
    The short videos of CICT on YouTube in which the Thirukkural is explained in another language
    (data/reels.json, in the order of the list of CICT), grouped by language.
    """
    rows = json.loads((current_app.config["DATA_DIR"] / "reels.json").read_text(encoding="utf-8"))
    groups = {}
    for row in rows:
        group = groups.setdefault(row["lang"], {"name": row["lang"], "native": row["native"], "videos": []})
        # a reel of CICT itself is told by its topic, in Tamil and in English (1.2.214)
        group["videos"].append({"id": row["id"], "presenter": row["presenter"], "topic": row.get("topic"), "topic_en": row.get("topic_en")})
    return {"count": len(rows), "langs": tuple(groups.values())}


@lru_cache(maxsize=1)
@lru_cache(maxsize=1)
def portal_credits():
    """
    The people who developed the portal and its content (data/credits.json, 1.2.83), shown under "Implementing
    institute" at the foot of every page, each with the e-mail address as it is (1.2.103; name[dot]x[at]cict[dot]in
    before).
    """
    rows = json.loads((current_app.config["DATA_DIR"] / "credits.json").read_text(encoding="utf-8"))
    return tuple(rows)


def home_uzbek():
    """
    The Thirukkural in Uzbek on the home page (data/home_uzbek.json, 1.2.102): the Hon'ble Prime Minister's call at
    Tashkent State University of Oriental Studies (the post of ANI on X) and CICT's short on its first meeting with the
    University on the translation (YouTube), the words quoted and the day of that meeting; None without the file.
    """
    path = current_app.config["DATA_DIR"] / "home_uzbek.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


# LIVE: the stream of the day on YouTube (1.2.233; CICT, 28 November 2026: "https://www.youtube.com/watch?v=AiCjCUD29Ng give a link on the
# home page LIVE: Inauguration of Kashi Tamil Sangamam 5.0"; 1.2.246, 30 November 2026, of the stream of the third day: "https://
# www.youtube.com/watch?v=5_KRQWoIvJk Live on a suitable place"): in a band at the top of the home page up to LIVE_UNTIL (IST), while
# the Console's switch home.live shows it. The broadcasts that are over are kept in the Gallery (data/videos.json, the group "live").
# 1.2.257 (CICT, 2 December 2026: "https://www.youtube.com/watch?v=xW5MQFW7GVQ add this at a suitable place"): the stream of the fifth day,
# on air from 3:29 PM IST, its cover "LIVE 2nd December Cultural Performance"; to 7:30 PM, as the third day's.
LIVE_TITLE = "Kashi Tamil Sangamam 5.0 · Cultural performances at Namo Ghat, Varanasi · Day 5"      # the words of the stream, in English
LIVE_URL = "https://www.youtube.com/watch?v=xW5MQFW7GVQ"
# the streams on YouTube: the Ministry's (its link the band's own)
LIVE_STREAMS = (("Ministry of Education", LIVE_URL),)
LIVE_UNTIL = "2026-12-02T19:30"


def home_press():
    """
    The press release of the Ministry of Education on the home page (data/home_press.json, 1.2.232; CICT, 27 November 2026: "Link
    on the Home page"): PIB Delhi, 27 November 2026, "Vice-President Shri C. P. Radhakrishnan to inaugurate the fifth edition of
    Kashi Tamil Sangamam 5.0" - its day, hour and office, the headline and the line under it as PIB gives them, and the link;
    None without the file.
    """
    path = current_app.config["DATA_DIR"] / "home_press.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def home_photo():
    """
    The photographs on the home page (data/home_photo.json, 1.2.238; CICT, 28 November 2026: "Paste in picture on the Home page with
    caption. 50 Thirukkural translations released on 28 November 2026 at KTS 5.0 at Varanasi.", with two photographs): the day,
    CICT's caption and, for each photograph, its file under static/, its size and the text for those who cannot see it; those whose
    file is there; None without the file of data or without a picture.
    """
    path = current_app.config["DATA_DIR"] / "home_photo.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    photos = [p for p in data["photos"] if (Path(current_app.static_folder) / p["file"]).is_file()]
    return dict(data, photos=photos) if photos else None


def home_closing():
    """
    The photographs of the valedictory function of KTS 5.0 on the home page (data/home_closing.json, 1.2.279; CICT, 15 December 2026:
    "The valedictory function of Kashi Tamil Sangamam 5.0 (KTS 5.0) · 12 Dec 2026 Chief Guests: Defence Minister Rajnath Singh and
    Union Education Minister Pralhad Joshi attended the closing ceremony. put two important photos on the home page"): the day, CICT's
    caption and its second line, and for each photograph its file under static/, its size and the text for those who cannot see it;
    those whose file is there; None without the file of data or without a picture.
    """
    path = current_app.config["DATA_DIR"] / "home_closing.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    photos = [p for p in data["photos"] if (Path(current_app.static_folder) / p["file"]).is_file()]
    return dict(data, photos=photos) if photos else None


def home_post(lang):
    """
    The post of the Hon'ble Prime Minister on X on the home page (data/home_post.json, 1.2.240; CICT, 29 November 2026: "add the tweet
    at the Home page. very small"): its address, account and day, and the sentence shown - the Prime Minister's own words in the
    language of the page where the post has them (Tamil), in English otherwise; None without the file.
    """
    path = current_app.config["DATA_DIR"] / "home_post.json"
    if not path.exists():
        return None
    post = json.loads(path.read_text(encoding="utf-8"))
    code = lang if lang in post["quote"] else "en"
    return dict(post, shown={"lang": code, "quote": post["quote"][code]})


def home_speech():
    """
    The speech of the Hon'ble Prime Minister on KTS 5.0 on the home page (data/home_speech.json, 1.2.264; CICT, 7 December 2026:
    "https://www.youtube.com/shorts/pPDZAIoSbN8 Prime Minister's Speech on KTS 5.0 give link on the home page"): the short on YouTube,
    its channel and its day; None without the file.
    """
    path = current_app.config["DATA_DIR"] / "home_speech.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


# the video guide to the portal (1.2.128): four videos on CICT's YouTube channel, data/guide_videos.json
@lru_cache(maxsize=1)
def guide_videos():
    """The parts of the video guide, [{n, url, duration, poster}], part 1 (Nodal Officers) to 4 (the resources)."""
    data = json.loads((current_app.config["DATA_DIR"] / "guide_videos.json").read_text(encoding="utf-8"))
    return tuple(dict(v, url=f"https://www.youtube.com/watch?v={v['youtube']}") for v in data["videos"])


# "KTS 5.0 in numbers" (1.2.129): the banner of the home page. What the portal holds is counted from its own files at each
# start; the hours of the recordings and the headline figures of CICT's Digital Archives come from data/figures.json
# (tools/update_figures.py refreshes them from the archives' page).
@lru_cache(maxsize=1)
def portal_figures():
    """The figures of the banner: languages, couplets and their versions, recordings, videos, study books, posters, seminars."""
    data_dir = current_app.config["DATA_DIR"]
    static = Path(current_app.static_folder)

    def rows(name):
        data = json.loads((data_dir / name).read_text(encoding="utf-8"))
        return data if isinstance(data, list) else next(v for v in data.values() if isinstance(v, list))

    corpus = K.corpus()
    figures = json.loads((data_dir / "figures.json").read_text(encoding="utf-8"))
    parts = {"lectures": len(rows("orientation_lectures.json")),
             "repository": sum(1 for r in rows("resources.json") if r["category"].startswith("video")),
             "reels": len(rows("reels.json"))}   # the video guide, off the pages since 1.2.148, no longer counted
    return {"langs": len(i18n.CATALOG), "kurals": len(corpus["kurals"]),
            "versions": len(next(iter(corpus["kurals"].values()))["tr"]),
            "audio": sum(1 for _ in (static / "audio").rglob("*.mp3")), "audio_hours": figures["audio_hours"],
            "videos": sum(parts.values()), "video_parts": parts, "books": len(rows("syllabus.json")),
            "posters": sum(1 for _ in (static / "posters").glob("*.pdf")), "events": len(cict_events()),
            "lectures": sum(len(v) for v in orientation_lectures().values()), "lecture_langs": len(orientation_lectures()),
            "reels": reels()["count"], "reel_langs": len(reels()["langs"]),
            "archives": figures["archives"], "as_of": figures["as_of"]}


REPOSITORY_TILES = 6   # the fullest categories of the repository that have a tile of their own on the banner


def repository_figures():
    """
    The Digital repository as it stands (1.2.130), counted in the database at each view (CICT adds to it in the Console):
    its items in all and by category (the fullest first), and the photographs of the gallery.
    """
    rows = query("SELECT category, COUNT(*) AS n FROM resources WHERE published = 1 GROUP BY category ORDER BY n DESC, category")
    photos = query("SELECT COUNT(*) AS n FROM gallery_photos WHERE published = 1", one=True)["n"]
    return {"total": sum(r["n"] for r in rows), "categories": len(rows), "top": [(r["category"], r["n"]) for r in rows[:REPOSITORY_TILES]],
            "photos": photos}


def in_number(n):
    """1,00,000: a figure in the grouping of India (the last three digits, then twos)."""
    s = str(int(n))
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups + [tail])


# the kinds of event and of link of the seminars and workshops of CICT (data/cict_events.json, 1.2.83), in this order
EV_TYPES = ("workshop", "seminar", "conference", "lecture", "training", "internship", "hackathon", "day", "launch",
            "exhibition", "meeting", "other")
EV_LINKS = ("announcement", "inaugural", "valedictory", "invitation", "video", "report", "news", "post", "newsletter",
            "photos")
EV_MODES = ("inperson", "online", "hybrid")


# the first year shown (1.2.87): the events of 2005-2019 stay in data/cict_events.json, and are not shown
EV_SHOWN_FROM = "2020"

# the links of an event to social media (1.2.131) stand in a row of their own, the photographs and videos of the event, each
# named by its site; the videos first, then the photographs, then the other posts; so many are shown, the others on a click
EV_SITES = {"x.com": "X", "twitter.com": "X", "facebook.com": "Facebook", "fb.watch": "Facebook", "instagram.com": "Instagram",
            "youtube.com": "YouTube", "youtu.be": "YouTube", "threads.net": "Threads", "threads.com": "Threads",
            "linkedin.com": "LinkedIn", "t.me": "Telegram"}
EV_MEDIA_ORDER = ("video", "photos", "post")
EV_MEDIA_SHOWN = 6


def _ev_site(url):
    """X, Facebook, YouTube … for a link to social media; None for any other."""
    host = urlsplit(url).netloc.lower()
    for prefix in ("www.", "m.", "mobile.", "web."):
        host = host.removeprefix(prefix)
    return EV_SITES.get(host)


def _ev_split(e):
    """The event with its links in two: `docs` (CICT's own and the news) and `media` (social media, with their `site`)."""
    links = e.get("links") or []
    media = [dict(l, site=l.get("label") or _ev_site(l["url"])) for l in links if _ev_site(l["url"])]
    media.sort(key=lambda l: EV_MEDIA_ORDER.index(l["kind"]) if l["kind"] in EV_MEDIA_ORDER else len(EV_MEDIA_ORDER))
    return dict(e, docs=[l for l in links if not _ev_site(l["url"])], media=media)


@lru_cache(maxsize=1)
def cict_events():
    """
    The seminars, workshops, conferences, lectures and training programmes that CICT has conducted (data/cict_events.json,
    1.2.83), newest first: compiled from CICT's notices, newsletters and annual reports, its social media and news reports.
    Only those from EV_SHOWN_FROM on.
    """
    data = json.loads((current_app.config["DATA_DIR"] / "cict_events.json").read_text(encoding="utf-8"))
    shown = [_ev_split(e) for e in data["events"] if e["start"][:4] >= EV_SHOWN_FROM]
    return tuple(sorted(shown, key=lambda e: (e["start"], e.get("end") or "", e["id"]), reverse=True))


def _ev_day(value, numeric):
    """A day (2026-10-07), a month (2026-10) or a year (2026) of an event, as the portal writes dates."""
    if len(value) == 10:
        return fmt_date(value, numeric)
    if len(value) == 7:
        return f"{value[5:]}-{value[:4]}" if numeric else date(int(value[:4]), int(value[5:]), 1).strftime("%b %Y")
    return value


def _ev_when(e, numeric):
    """The days of an event: 07–13 Oct 2026 in English, 07-10-2026 – 13-10-2026 in the other languages."""
    start, end = e["start"], e.get("end") or ""
    if not end or end == start:
        return _ev_day(start, numeric)
    if not numeric and len(start) == len(end) == 10 and start[:7] == end[:7]:
        return f"{start[8:]}–{_ev_day(end, numeric)}"
    return f"{_ev_day(start, numeric)} – {_ev_day(end, numeric)}"


@lru_cache(maxsize=1)
def orientation_lectures():
    """
    The recorded lectures of the online orientation on CICT's YouTube channel (data/orientation_lectures.json, 1.2.78),
    grouped by the language of the lecture, in the order of their sessions. A title that CICT gave in English for a lecture
    in another language (1.2.88) is marked as English (title_lang).
    """
    rows = json.loads((current_app.config["DATA_DIR"] / "orientation_lectures.json").read_text(encoding="utf-8"))
    groups = {}
    for row in sorted(rows, key=lambda r: (r["lang"], r["session"])):
        groups.setdefault(row["lang"], []).append(dict(row, title_lang=row.get("title_lang") or row["lang"]))
    return groups


@lru_cache(maxsize=1)
def banners():
    """
    The Kural Journey Banners (1.2.60): sample layouts of Thirukkural banners for airports (AAI) and Indian
    Railways, each a vector PDF with a preview, and one PDF with all of them (data/banners.json, static/banners/).
    """
    return json.loads((current_app.config["DATA_DIR"] / "banners.json").read_text(encoding="utf-8"))


@bp.route("/programme")
def programme():
    settings = all_settings()
    return render_template("public/programme.html", settings=settings, dates=_key_dates(settings), reels=reels(), banners=banners())


@bp.route("/how-to-take-part")
def guide():
    """How to take part (1.2.53): the steps of the participating institutions and the Nodal Officers (those of the students until 1.2.191)."""
    settings = all_settings()
    return render_template("public/guide.html", settings=settings, only=None, base_url=current_app.config["BASE_URL"],
                           oa_steps=online_assessment_steps(settings))


@bp.route("/how-to-take-part/institutions")
def guide_institutions():
    """The steps of the participating institutions alone, to print or to forward."""
    settings = all_settings()
    return render_template("public/guide.html", settings=settings, only="institutions", base_url=current_app.config["BASE_URL"],
                           oa_steps=online_assessment_steps(settings))


@bp.route("/stipend")
def stipend_guide():
    """
    How the selected students give their bank details for the stipend (the form itself is
    /candidate/bank). The page says whether the form is open: it opens for the selected
    students once the merit list is published and the setting stipend.open is on.
    """
    settings = all_settings()
    last = _iso_day(settings.get("stipend.last_date"))
    if settings.get("merit.published") != "1" or settings.get("stipend.open") != "1":
        state = "wait"
    elif last and now_ist().strftime("%Y-%m-%d") > last:
        state = "closed"
    else:
        state = "open"
    return render_template("public/stipend.html", state=state, last_date=last,
                           aadhaar=settings.get("stipend.aadhaar") == "1")


# ---- registration -----------------------------------------------------------

FIELDS = [
    "full_name", "gender", "dob", "category", "mobile", "whatsapp", "email", "address", "state",
    "district", "pincode", "college_name", "aishe_code", "college_type", "college_state",
    "college_district", "university", "course_level", "discipline", "year_of_study", "roll_no",
    "mother_tongue", "pref_lang", "tamil_level", "kural_level", "mentor_name",
    "mentor_designation", "mentor_email", "mentor_phone",
]
# the Faculty Supervisor/Guide is named in the nomination of the institution (1.2.22)
REQUIRED = ["full_name", "gender", "dob", "mobile", "email", "state", "college_name",
            "college_type", "college_state", "course_level", "year_of_study", "pref_lang",
            "mentor_name", "mentor_designation", "mentor_email", "mentor_phone"]
# Written by the applicant; every applicant fills them in English, whatever the language of the page
ENGLISH = ["full_name", "address", "district", "college_name", "aishe_code", "college_district", "university",
           "discipline", "roll_no", "mentor_name", "mentor_designation"]


def _validate(form, files, inst=None):
    errors = {}
    data = {f: (form.get(f) or "").strip() for f in FIELDS}
    data["pwd"] = 1 if form.get("pwd") == "1" else 0
    # registered with the link of a participating institution (1.2.43): the institution is that one
    data["institution_id"] = None
    if inst is not None:
        data.update(college_name=inst["name"], aishe_code=inst["aishe_code"], college_type=inst["itype"],
                    college_state=inst["state"], college_district=inst["district"], institution_id=inst["id"])
    for f in ENGLISH:
        data[f], english = plain_english(data[f])
        if not english:
            errors[f] = t("reg.err_english")
    for f in REQUIRED:
        if not data[f]:
            errors[f] = t("reg.err_required")
    if data["mobile"] and not valid_mobile(data["mobile"]):
        errors["mobile"] = t("reg.err_mobile")
    if data["whatsapp"] and not valid_mobile(data["whatsapp"]):
        errors["whatsapp"] = t("reg.err_mobile")
    if data["email"] and not valid_email(data["email"]):
        errors["email"] = t("reg.err_email")
    if data["mentor_email"] and not valid_email(data["mentor_email"]):
        errors["mentor_email"] = t("reg.err_email")
    if data["mentor_phone"] and not valid_mobile(data["mentor_phone"]):
        errors["mentor_phone"] = t("reg.err_mobile")
    if not valid_pincode(data["pincode"]):
        errors["pincode"] = t("reg.err_pincode")
    # no age limit since 1.2.155 (the D.O. letter of 31 October 2026 sets none): only a date that can be read
    if data["dob"] and age_on(data["dob"]) is None:
        errors["dob"] = t("reg.err_required")
    if data["pref_lang"] and data["pref_lang"] not in K.ORIENTATION_LANGS:
        errors["pref_lang"] = t("reg.err_required")
    if data["gender"] not in ("M", "F", "O"):
        errors["gender"] = t("reg.err_required")
    for f in ("declare_true", "declare_participate", "declare_consent"):
        if form.get(f) != "1":
            errors["declare"] = t("reg.err_declare")
    if form.get("website"):  # honeypot
        errors["captcha"] = t("reg.err_captcha")
    data["email"] = data["email"].lower()
    return data, errors


def _discard(*saved):
    """Remove what save_upload has stored for a request that is refused after all."""
    folder = Path(current_app.config["UPLOAD_DIR"])
    for item in saved:
        if item:
            try:
                (folder / item[0]).unlink()
            except OSError:
                pass


@bp.route("/register", methods=["GET", "POST"])
def register():
    settings = all_settings()
    state = registration_state(settings)
    ref = _states()
    langs = [K.lang_info(c) | {"code": c} for c in K.ORIENTATION_LANGS]
    mother = [K.lang_info(c) | {"code": c} for c in ["ta"] + [c for c in K.SCHEDULED if c != "ta"]]
    ctx = dict(settings=settings, state=state, ref=ref, langs=langs, mother=mother,
               dates=_key_dates(settings), data={}, errors={}, inst=None, token="")
    # the Institutional Coordinator, signed in on the institution's page, submits the nomination of the student the institution has
    # selected, with the link of the institution (1.2.158, B-3 of the D.O. letter of 31 October 2026). No student fills in the form
    # since 1.2.182 (CICT, 12 November 2026: "Not student directly but the institution can"): neither with the link, opened without
    # the coordinator signed in, nor choosing the institution while the students' registration is open (1.2.47)
    token = (request.args.get("token") or request.form.get("token") or "").strip()
    inst = CAMP.registration_token(token)
    me = CAMP.current_institution() if inst is not None else None
    by_coord = me is not None and me["id"] == inst["id"]
    # ... or CICT's staff of the settings, from the Console, for an institution of the lists of the Nodal Officers, after the last day
    # too (1.2.282, admin.institution_nominate): no mail
    staff = by_cict = None
    if inst is not None and not by_coord:
        from .auth import current_user as _staff_user, has_perm as _staff_may
        staff = _staff_user()
        by_cict = (staff is not None and staff["role"] != "nodal" and _staff_may(staff, "settings") and HEI.on_list(inst)) or None
    # the nomination open (1.2.154): up to reg.end even while the students' registration is switched off or hidden
    # ... and for an institution on the list of the Nodal Officer of its State/UT up to nominate.listed_until (1.2.236)
    open_now = state == "open" or nomination_open(settings) or HEI.listed_open(inst, settings) or bool(by_cict)
    if not ((by_coord or by_cict) and open_now):
        # anybody else: the coordinator submits the nomination (before reg.start, the page of the day it opens, as before)
        ctx.update(ended=reg_over(settings, now_ist()), by_institution=open_now and state != "not_yet",
                   token_bad=bool(token) and inst is None)
        # a form sent by anybody but the coordinator stores nothing
        return render_template("public/register_closed.html", **ctx), (403 if request.method == "POST" else 200)
    ctx.update(inst=inst, token=token, by_inst=False, token_bad=False, by_coord=by_coord, heis=[], quiet=not HEI.flow_mail(settings, inst))
    if inst is not None and request.method == "GET":
        winner = CAMP.winner_of(inst)
        if winner:
            ctx["data"] = {"full_name": winner["name"], "email": winner["email"], "mobile": winner["mobile"],
                           "roll_no": winner["roll_no"], "pref_lang": winner["lang"] if winner["lang"] in K.ORIENTATION_LANGS else ""}
        # the Faculty Supervisor/Guide that the institution nominated (1.2.46); the form may still change it
        if inst["guide_name"]:
            ctx["data"].update(mentor_name=inst["guide_name"], mentor_designation=inst["guide_designation"],
                               mentor_email=inst["guide_email"], mentor_phone=inst["guide_mobile"])

    if request.method == "POST":
        ip = client_ip()
        data, errors = _validate(request.form, request.files, inst)
        data["institution_pick"] = (request.form.get("institution_id") or "").strip()
        if not check_captcha(request.form.get("captcha")):
            errors["captcha"] = t("reg.err_captcha")
        if not errors:
            if query("SELECT 1 FROM applications WHERE email = ? AND status != 'withdrawn'", (data["email"],), one=True):
                errors["email"] = t("reg.err_dup_email")
            if query("SELECT 1 FROM applications WHERE mobile = ? AND status != 'withdrawn'", (data["mobile"],), one=True):
                errors["mobile"] = t("reg.err_dup_mobile")
        # asked before a file is stored: a refused request leaves nothing in the upload folder
        refused = not errors and limiter.blocked("register", ip, current_app.config["RATE_REGISTER_PER_HOUR"], 3600)
        photo = idproof = nomination = None
        if not errors and not refused:
            try:
                photo = save_upload(request.files.get("photo"), "photos", IMAGE_EXT, current_app.config["PHOTO_MAX_BYTES"])
            except ValueError:
                errors["photo"] = t("reg.err_photo")
            try:
                idproof = save_upload(request.files.get("idproof"), "idproofs", DOC_EXT, current_app.config["IDPROOF_MAX_BYTES"])
            except ValueError:
                errors["idproof"] = t("reg.err_idproof")
            try:
                nomination = save_upload(request.files.get("nomination"), "nominations", DOC_EXT,
                                         current_app.config["NOMINATION_MAX_BYTES"])
            except ValueError:
                errors["nomination"] = t("reg.err_nomination")
            if errors:
                _discard(photo, idproof, nomination)
        if errors or refused:
            # the limit is no mistake of the applicant: it is said at the top and no field is marked
            flash(t("reg.err_rate") if refused else t("reg.err_fix"), "error")
            ctx.update(data=data, errors=errors, captcha=new_captcha())
            return render_template("public/register.html", **ctx), 400

        now = utcnow()
        data["college_key"] = college_key(data["college_name"], data["college_state"], data["aishe_code"])
        cols = FIELDS + ["pwd", "college_key", "photo_path", "idproof_path", "nomination_path", "ip", "created_at", "updated_at", "status",
                         "institution_id"]
        values = [data[f] for f in FIELDS] + [data["pwd"], data["college_key"], photo[0], idproof[0], nomination[0], ip, now, now, "submitted",
                                              data["institution_id"]]
        row_id = execute(f"INSERT INTO applications({', '.join(cols)}) VALUES({', '.join('?' * len(cols))})", values)
        app_no = make_app_no(row_id)
        execute("UPDATE applications SET app_no = ? WHERE id = ?", (app_no, row_id))
        limiter.hit("register", ip, 3600)  # only applications that were stored are counted
        audit("application_submitted", "application", row_id, detail=app_no, ip=ip)
        if inst is not None:
            CAMP.bind_application(inst, row_id, by_coord=by_coord, quiet=bool(by_cict))
        if by_coord:
            audit("nomination_submitted", "institution", inst["id"], detail=app_no, ip=ip)
        if by_cict:
            audit("nomination_submitted_by_cict", "institution", inst["id"], detail=app_no, user=staff, ip=ip)
        from .certificate import certificate_link
        cert = certificate_link(query("SELECT * FROM applications WHERE id = ?", (row_id,), one=True), external=True)
        # the application number by mail up to the last day of the nomination, and for a listed institution up to
        # nominate.listed_until (1.2.236)
        (send_mail if HEI.flow_mail(settings, inst) and not by_cict else _held_mail)(
            data["email"],
            f"KTS 5.0 application received: {app_no}",
            f"Dear {data['full_name']},\n\n"
            + (f"Your nomination for Kashi Tamil Sangamam 5.0 (Thirukkural Payilvom) has been submitted by {inst['name']}."
               if by_coord else "Your application for Kashi Tamil Sangamam 5.0 (Thirukkural Payilvom) has been received.")
            + f"\n\nApplication number: {app_no}\nInstitution: {data['college_name']}\n"
            f"Language chosen: {K.lang_info(data['pref_lang'])['name']}\n\n"
            f"Keep this number safe. Use it with your date of birth and the last four digits of your mobile number "
            f"to follow your application at {current_app.config['BASE_URL']}/status and to sign in to the candidate "
            f"portal at {current_app.config['BASE_URL']}/candidate/login\n\n"
            + (f"Your certificate of recognition, signed by the Director of CICT, can be printed or saved as PDF "
               f"from {cert}\n\n" if cert else "")
            + "Central Institute of Classical Tamil, Chennai",
        )
        session["just_registered"] = row_id
        session["just_nominated"] = row_id if by_coord else None
        return redirect(url_for("public.register_done", app_no=app_no))

    ctx["captcha"] = new_captcha()
    return render_template("public/register.html", **ctx)


# ---- the participating institutions (1.2.41, kts/heis.py) --------------------------------------------------

@bp.route("/institutions")
def institutions():
    settings = all_settings()
    if settings.get("hei.public") != "1":
        abort(404)
    ref = _states()
    nodal = {s: n["name"] for n in nodal_heis() for s in HEI.group_of(n["state"])}   # a paired Union Territory: its State's (1.2.135)
    # the list: with the institutions of the reserve list, in the table of their State/UT, not told apart (1.2.177; a list of
    # their own in 1.2.174-1.2.176)
    taking = HEI.accepted_by_state(ref["all_states"], reserve=settings.get("hei.reserve_public") == "1")
    # since 1.2.229 in two sections: the Participating Institutions registered - those that take part and, with them, the
    # institutions of the 31 lists of CICT that are declined now (HEI.registered_rows) - which "At a glance" counts too; then the
    # lists of the selected institutions given by the Nodal Officers
    listed = HEI.registered_by_state(ref["all_states"])
    return render_template("public/institutions.html", groups=listed, sections=HEI.two_sections(listed, taking), nodal=nodal, ref=ref,
                           state_anchor=state_anchor, total=sum(len(items) for _state, items in listed), window=HEI.window(settings),
                           settings=settings, most=HEI.max_per_state(), pi=_institutions_at_a_glance(listed, ref))   # the list counted (1.2.178)


def _institutions_at_a_glance(groups, ref):
    """
    The Participating Institutions at a glance (1.2.149), over their list: the figures of the dashboard (kts/dashboard.py) -
    the Participating Institutions against the number of Annexure-I, the institutions registered, the rows of Annexure-I and the
    districts reached, the types of institution, the registrations day by day, and every row of Annexure-I as a bar.
    """
    fig = D.figures()
    series = D.pipeline()
    annex = [r for r in fig["states"] if r["to_select"]]
    listed = {state for state, _items in groups}
    accepted = [(state, h) for state, items in groups for h in items]
    types = {}
    for _state, h in accepted:
        kind = h["itype"] or "Other"
        types[kind] = types.get(kind, 0) + 1
    total_types = sum(types.values()) or 1
    ordered = sorted(types.items(), key=lambda kv: (-kv[1], kv[0]))
    if len(ordered) > 8:   # eight colours: the seven commonest, then the rest together as "Other"
        head = [kv for kv in ordered if kv[0] != "Other"][:7]
        ordered = head + [("Other", total_types - sum(c for _k, c in head))]
    type_rows = [{"n": ref["college_types"].index(k) + 1 if k in ref["college_types"] else 0, "name": k, "count": c,
                  "pct": round(100 * c / total_types)} for k, c in ordered]
    rows = []
    # no number to be selected for a row on the public pages (1.2.179): each bar against the row with the most
    shown = get_setting("institutions.registered") == "1"
    top = max([r["inst_sel"] for r in annex] + [r["inst_reg"] for r in annex if shown] + [0]) or 1
    for r in annex:
        rows.append({"state": r["state"], "to_select": r["to_select"], "selected": r["inst_sel"], "registered": r["inst_reg"],
                     "share": min(100, round(100 * r["inst_sel"] / top)),
                     "reg_share": min(100, round(100 * r["inst_reg"] / top)),
                     # a paired row (1.2.135): the list of its State, else of its Union Territory
                     "anchor": next((state_anchor(s) for s in HEI.group_of(r["state"]) if s in listed), None),
                     "code": DRIVE.code_of(r["state"])})
    rows.sort(key=lambda r: (-r["selected"], -r["registered"], r["state"]))
    selected, to_select = fig["total"]["inst_sel"], fig["total"]["to_select"]
    share = min(1, selected / to_select) if to_select else 0
    inst = series["series"]["inst"]
    return {"selected": selected, "registered": fig["total"]["inst_reg"], "to_select": to_select,
            "share": round(share, 4), "pct": round(100 * share), "offset": round(326.73 * (1 - share), 2),
            "rows_with": sum(1 for r in annex if r["inst_sel"]), "rows": len(annex),
            # the States and Union Territories that have a Participating Institution, of the 36: a Union Territory paired in
            # Annexure-I counts as itself (1.2.174; the rows of Annexure-I, of 31, before)
            "states_with": len(listed), "states_all": len(ref["all_states"]),
            # a district once, whatever its spelling (1.2.174)
            "districts": HEI.districts_reached((state, h["district"]) for state, h in accepted),
            "types": type_rows, "spark": inst, "days": series["days"], "states": rows, "now": now_ist().strftime("%H:%M")}


@bp.route("/institutions/register", methods=["GET", "POST"])
def hei_register():
    settings = all_settings()
    ref = _states()
    ctx = dict(settings=settings, ref=ref, data={}, errors={}, window=HEI.window(settings), invite="")
    # identified by the Nodal Institution (1.2.43): the invitation fills in what the Nodal Institution gave
    invite = (request.args.get("invite") or request.form.get("invite") or "").strip()
    identified = None
    if invite and len(invite) <= 64:
        identified = query("SELECT * FROM institutions WHERE invite_token = ? AND status = 'identified'", (invite,), one=True)
    if invite and identified is None:
        flash("This invitation link is not valid or has been used: register the institution with the form, or write to the Nodal Officer.", "error")
        invite = ""
    # from a State/UT page (1.2.142): the State/UT filled in, and the registration marked as coming from the page
    ctx["via"] = "join" if (request.args.get("via") or request.form.get("via")) == "join" else ""
    if identified is not None:
        ctx["data"] = {f: identified[f] for f in HEI.FIELDS}
        ctx["invite"] = invite
    elif request.method == "GET" and (request.args.get("state") or "").strip() in ref["all_states"]:
        ctx["data"] = {"state": request.args["state"].strip()}
    if identified is None and ctx["window"] != "open":
        return render_template("public/hei_register.html", **ctx)
    if request.method == "POST":
        ip = client_ip()
        form = request.form
        data = {f: (form.get(f) or "").strip() for f in HEI.FIELDS}
        errors = {}
        for f in HEI.ENGLISH:
            data[f], english = plain_english(data[f])
            if not english:
                errors[f] = t("reg.err_english")
        for f in HEI.REQUIRED:
            if not data[f]:
                errors[f] = t("reg.err_required")
        if data["itype"] and data["itype"] not in ref["college_types"]:
            errors["itype"] = t("reg.err_required")
        if data["state"] and data["state"] not in ref["all_states"]:
            errors["state"] = t("reg.err_required")
        for f in HEI.EMAILS:
            data[f] = data[f].lower()
            if data[f] and not valid_email(data[f]):
                errors[f] = t("reg.err_email")
        if data["head_phone"]:
            digits = HEI.phone_digits(data["head_phone"])
            if digits:
                data["head_phone"] = digits
            else:
                errors["head_phone"] = t("hei.err_phone")
        for f in HEI.MOBILES:
            if data[f] and not valid_mobile(data[f]):
                errors[f] = t("reg.err_mobile")
        data["aishe_code"] = data["aishe_code"].upper().replace(" ", "")[:20]
        if form.get("declare") != "1":
            errors["declare"] = t("hei.err_declare")
        if form.get("website") or not check_captcha(form.get("captcha")):
            errors["captcha"] = t("reg.err_captcha")
        if not errors:
            dup = HEI.duplicate(data, exclude_id=identified["id"] if identified else None)
            if dup:
                errors["name"] = t("hei.err_dup").replace("{ref}", dup["ref"])
        refused = not errors and limiter.blocked("hei", ip, current_app.config["RATE_HEI_PER_HOUR"], 3600)
        if errors or refused:
            flash(t("reg.err_rate") if refused else t("reg.err_fix"), "error")
            ctx.update(data=data, errors=errors, captcha=new_captcha())
            return render_template("public/hei_register.html", **ctx), 400
        now = utcnow()
        # every institution that registers is a Participating Institution at once (1.2.201; CICT, 17 November 2026: "every
        # institute is registered not selected"); where Settings keep the selection by the Nodal Institution (hei.select_step), it
        # awaits that selection as before
        status = "pending" if HEI.select_step() else "accepted"
        told = HEI.mail_received if status == "pending" else HEI.mail_registered
        if identified is not None:
            # invited by the Nodal Institution: registered, it awaits the selection like any other (1.2.155; selected at once before,
            # which the D.O. letter of 31 October 2026 does not allow - the selection is under Annexure-V, within Annexure-I)
            execute(f"UPDATE institutions SET {', '.join(f + ' = ?' for f in HEI.FIELDS)}, inst_key = ?, status = ?, decided_at = ?, "
                    f"invite_token = NULL, ip = ?, updated_at = ? WHERE id = ?",
                    [data[f] for f in HEI.FIELDS] + [HEI.key_of(data), status, None if status == "pending" else now, ip, now,
                                                     identified["id"]])
            audit("institution_registered", "institution", identified["id"], detail=identified["ref"], ip=ip)
            told(query("SELECT * FROM institutions WHERE id = ?", (identified["id"],), one=True))
            session["hei_applied"] = identified["id"]
            return redirect(url_for("public.hei_done", ref=identified["ref"]))
        cols = HEI.FIELDS + ["inst_key", "status", "decided_at", "ip", "created_at", "updated_at", "source"]
        rid = execute(f"INSERT INTO institutions({', '.join(cols)}) VALUES({', '.join('?' * len(cols))})",
                      [data[f] for f in HEI.FIELDS] + [HEI.key_of(data), status, None if status == "pending" else now, ip, now, now,
                                                       ctx["via"]])
        execute("UPDATE institutions SET ref = ? WHERE id = ?", (HEI.ref_of(rid), rid))
        limiter.hit("hei", ip, 3600)
        audit("institution_applied", "institution", rid, detail=HEI.ref_of(rid), ip=ip)
        told(query("SELECT * FROM institutions WHERE id = ?", (rid,), one=True))
        session["hei_applied"] = rid
        return redirect(url_for("public.hei_done", ref=HEI.ref_of(rid)))
    ctx["captcha"] = new_captcha()
    return render_template("public/hei_register.html", **ctx)


@bp.route("/institutions/register/done/<ref>")
def hei_done(ref):
    row = query("SELECT * FROM institutions WHERE ref = ?", (ref,), one=True)
    if row is None or session.get("hei_applied") != row["id"]:
        return redirect(url_for("public.home"))
    # "Pass it on" (1.2.142): the page of the institution's State/UT, while the institutions register
    pass_on = None
    settings = all_settings()
    if settings.get("join.on") == "1" and DRIVE.phase(settings, now_ist().date()) == "recruit":
        drow = DRIVE.table().get(HEI.nodal_state_of(row["state"]))
        if drow:
            pass_on = dict(DRIVE.share(drow, get_lang(), settings, "recruit"), code=drow["code"], label=HEI.label_of(drow["state"]),
                           date=FINDER.long_day(FINDER._day(settings, "hei.end"), get_lang()) + HEI.hour_words(settings, get_lang()))
    return render_template("public/hei_done.html", row=row, pass_on=pass_on)


@bp.route("/register/done/<app_no>")
def register_done(app_no):
    row = query("SELECT * FROM applications WHERE app_no = ?", (app_no,), one=True)
    if row is None or session.get("just_registered") != row["id"]:
        return redirect(url_for("public.status"))
    return render_template("public/register_done.html", app=row, nominated=session.get("just_nominated") == row["id"],
                           # no mail of the application number after the last day, but for a listed institution (1.2.236)
                           quiet=not HEI.flow_mail(all_settings(), query("SELECT * FROM institutions WHERE id = ?", (row["institution_id"],), one=True)
                                                   if row["institution_id"] else None),
                           qr=qr_data_uri(f"{current_app.config['BASE_URL']}/status?app={app_no}"),
                           lang_name=K.lang_info(row["pref_lang"])["name"], settings=all_settings())


# ---- status -----------------------------------------------------------------

STATUS_KEYS = {
    "submitted": "status.submitted", "verified": "status.verified", "rejected": "status.rejected",
    "selected": "status.selected", "waitlisted": "status.waitlisted", "not_selected": "status.not_selected",
    "withdrawn": "status.withdrawn",
}


@bp.route("/status", methods=["GET", "POST"])
def status():
    settings = all_settings()
    result = error = None
    if request.method == "POST":
        # Only look-ups that found nothing are counted: per address, and per application number
        # and address together as at the candidates' sign-in, whose details this page compares
        # as well. The bucket is the page's own: mistakes made here do not close the sign-in.
        ip = client_ip()
        app_no = (request.form.get("app_no") or "").strip().upper()
        number_here = f"{app_no[:32]}|{ip}"
        if (limiter.blocked("status", ip, current_app.config["RATE_STATUS_FAILS_PER_15MIN"], 15 * 60)
                or limiter.blocked("status_app", number_here, current_app.config["RATE_CAND_FAILS_APP_PER_15MIN"], 15 * 60)):
            error = t("reg.err_rate")
        else:
            dob = (request.form.get("dob") or "").strip()
            last4 = (request.form.get("last4") or "").strip()
            row = query("SELECT * FROM applications WHERE app_no = ? AND dob = ? AND substr(mobile, -4) = ?",
                        (app_no, dob, last4), one=True)
            if row is None:
                limiter.hit("status", ip, 15 * 60)
                limiter.hit("status_app", number_here, 15 * 60)
                error = t("status.not_found")
            else:
                exam = query("SELECT * FROM exam_sessions WHERE application_id = ?", (row["id"],), one=True)
                result = {"app": row, "exam": exam, "status_text": t(STATUS_KEYS.get(row["status"], "common.status")),
                          "show_score": settings.get("exam.show_score") == "1"}
    return render_template("public/status.html", result=result, error=error, settings=settings,
                           prefill=request.args.get("app", ""), dates=_key_dates(settings))


# ---- examination / merit ----------------------------------------------------

def exam_intro():
    """
    The paragraph of "The assessment at the institution" (1.2.195; CICT's wording of 16 November 2026): how an institution assesses
    its students, and the ready online assessment of the portal, whose words - between {a} and {/a} in the text of each language -
    are a link to the Online Assessment of the page of the institution-level assessment.
    """
    link = Markup('<a href="{}#online-assessment">').format(url_for("public.examination"))
    return ui_text("exam.intro", **{"a": link, "/a": Markup("</a>")})


@bp.route("/examination")
def examination():
    settings = all_settings()
    start, end, is_open = exam_window(settings)
    return render_template("public/examination.html", settings=settings, start=start, end=end,
                           is_open=is_open, dates=_key_dates(settings), syllabus_langs=[b["stream"] for b in syllabus_books()],
                           oa_steps=online_assessment_steps(settings), intro=exam_intro())


@bp.route("/merit-list")
def merit():
    settings = all_settings()
    published = settings.get("merit.published") == "1"
    rows = []
    q = (request.args.get("q") or "").strip()
    state = (request.args.get("state") or "").strip()
    outcome = request.args.get("outcome") or "selected"
    if published:
        sql = ("SELECT m.rank, m.score, m.outcome, a.app_no, a.full_name, a.college_name, a.college_state, a.state "
               "FROM merit_list m JOIN applications a ON a.id = m.application_id WHERE 1=1")
        args = []
        if outcome == "selected":   # no waiting list since 1.2.155
            sql += " AND m.outcome = ?"
            args.append(outcome)
        if q:
            sql += " AND (a.full_name LIKE ? OR a.college_name LIKE ? OR a.app_no LIKE ?)"
            args += [f"%{q}%"] * 3
        if state:
            sql += " AND a.college_state = ?"
            args.append(state)
        # State/UT by State/UT and institution by institution (the revised D.O. letter, 1.2.111): no merit rank among them
        sql += " ORDER BY a.college_state, a.college_name COLLATE NOCASE, m.rank LIMIT 2000"
        rows = query(sql, args)
    return render_template("public/merit.html", settings=settings, published=published, rows=rows,
                           q=q, state=state, outcome=outcome, ref=_states())


@bp.route("/merit-list.csv")
def merit_csv():
    if get_setting("merit.published") != "1":
        abort(404)
    rows = query("SELECT a.app_no, a.full_name, a.college_name, a.college_state, m.outcome "
                 "FROM merit_list m JOIN applications a ON a.id = m.application_id "
                 "ORDER BY a.college_state, a.college_name COLLATE NOCASE, m.rank")
    data = csv_bytes(["S. No.", "Application No", "Name", "Institution", "State", "Outcome"],
                     [(n,) + tuple(r) for n, r in enumerate(rows, 1)])
    return Response(data, mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=KTS5-merit-list.csv"})


# ---- repository -------------------------------------------------------------

# the videos of CICT on the Thirukkural, on Thiruvalluvar and in Indian Sign Language have tabs of their own, and so have
# the Thirukkural stories of its channel PM eVidya CICT - Tamil (1.2.94)
CATEGORIES = ["translation", "publication", "app", "corpus", "video", "video_kural", "video_pmevidya", "video_valluvar", "video_sign",
              "audio", "music", "film", "comic", "poster", "daily", "story", "study", "link"]


@bp.route("/resources")
def resources():
    cat = request.args.get("cat") or ""
    lang = request.args.get("l") or ""
    q = (request.args.get("q") or "").strip()
    sql = "SELECT * FROM resources WHERE published = 1"
    args = []
    if cat in CATEGORIES:
        sql += " AND category = ?"
        args.append(cat)
    if lang:
        sql += " AND (lang = ? OR lang = '')"
        args.append(lang)
    if q:
        sql += " AND (title LIKE ? OR description LIKE ?)"
        args += [f"%{q}%"] * 2
    sql += " ORDER BY featured DESC, sort_order, created_at DESC"
    rows = query(sql, args)
    counts = {r["category"]: r["n"] for r in query("SELECT category, COUNT(*) AS n FROM resources WHERE published = 1 GROUP BY category")}
    return render_template("public/resources.html", rows=rows, cat=cat, flang=lang, q=q,
                           categories=CATEGORIES, counts=counts, langs=K.languages())


@bp.route("/seminars-workshops")
def cict_events_page():
    """
    The seminars and workshops of CICT (1.2.84): year by year, newest first, and month by month in each year (1.2.106); by
    year, by kind and by words. The page opens on the latest year (all of them make a page of 1.4 MB); "all" (y=all), a
    kind or words look in every year.
    """
    events = cict_events()
    year = request.args.get("y") or ""
    kind = request.args.get("k") or ""
    q = (request.args.get("q") or "").strip()
    years, kinds = {}, {}
    for e in events:
        years[e["start"][:4]] = years.get(e["start"][:4], 0) + 1
        kinds[e["type"]] = kinds.get(e["type"], 0) + 1
    if year == "all":
        year = ""
    elif year not in years:
        year = "" if (kind or q) else max(years)
    words = q.casefold().split()
    numeric = get_lang() != "en"
    groups = []
    for e in events:
        if (year and e["start"][:4] != year) or (kind and e["type"] != kind):
            continue
        if words:
            text = " ".join([e.get("title") or "", e.get("title_ta") or "", e.get("venue") or "", e.get("with") or "",
                             e.get("dept") or "", " ".join(e.get("people") or [])]).casefold()
            if not all(w in text for w in words):
                continue
        # a year, then its months (an event known only by its year would stand under the year alone: num 0)
        if not groups or groups[-1]["year"] != e["start"][:4]:
            groups.append({"year": e["start"][:4], "count": 0, "months": []})
        months = groups[-1]["months"]
        if not months or months[-1]["key"] != e["start"][:7]:
            months.append({"key": e["start"][:7], "num": int(e["start"][5:7]) if len(e["start"]) >= 7 else 0, "items": []})
        months[-1]["items"].append((e, _ev_when(e, numeric)))
        groups[-1]["count"] += 1
    resp = make_response(render_template("public/cict_events.html", groups=groups, total=sum(g["count"] for g in groups),
                                         years=sorted(years.items(), reverse=True), kinds=[k for k in EV_TYPES if kinds.get(k)],
                                         kind_counts=kinds, year=year, kind=kind, q=q, all_count=len(events)))
    if get_setting("events.public") != "1":   # hidden from the public pages (1.2.151): out of the search engines too
        resp.headers["X-Robots-Tag"] = "noindex"
    return resp


# ---- the search of the portal (1.2.90) ------------------------------------------------------------------------------

# at most so many results of each kind are shown; the number of the others is said
SEARCH_LIMITS = {"pages": 10, "notices": 10, "resources": 12, "kural": 20, "events": 12, "lectures": 10, "reels": 12}


@lru_cache(maxsize=32)
def _kural_index(stream):
    """For each couplet the text that a search looks in: the Tamil, the transliteration, the chapter, the English and the
    stream of the visitor's language."""
    rows = []
    for n, k in sorted(K.corpus()["kurals"].items()):
        parts = [k["l1"], k["l2"], " ".join(k.get("tl") or []), k["chapter_name"], k["chapter_name_en"],
                 " ".join(K.lines(k, "en"))]
        if stream not in ("en", "ta"):
            parts.append(" ".join(K.lines(k, stream)))
        rows.append((n, S.norm(" ".join(parts))))
    return tuple(rows)


def _search_group(key, title, hits):
    limit = SEARCH_LIMITS[key]
    return {"key": key, "title": title, "items": hits[:limit], "count": len(hits), "more": max(0, len(hits) - limit)}


def _kural_hit(k, stream, words):
    tamil = Markup('<span class="ta" lang="ta">{}<br>{}</span>').format(S.highlight(k["l1"], words), S.highlight(k["l2"], words))
    shown = stream if K.lines(k, stream) and stream != "ta" else "en"
    lines = K.lines(k, shown)
    info = K.lang_info(shown) or {}
    trans = Markup('<span lang="{}" dir="{}">{}</span>').format(K.lang_tag(shown), info.get("dir", "ltr"),
                                                                 S.highlight(" ".join(lines), words)) if lines else ""
    return {"url": url_for("public.kural_single", n=k["n"]),
            "title": Markup("{} {} · <span class=\"ta\" lang=\"ta\">{}</span>").format(t("common.verse"), k["n"],
                                                                                           S.highlight(k["chapter_name"], words)),
            "text": Markup("{}<br>{}").format(tamil, trans) if trans else tamil}


@bp.route("/search")
def search():
    """Search across the whole portal (1.2.90): every word of the query must be found; the results by kind."""
    q = " ".join((request.args.get("q") or "").split())[:S.MAX_QUERY]
    words = S.query_words(q)
    number = int(q) if q.isdigit() and 1 <= int(q) <= 1330 else None
    lang = get_lang()
    groups = []
    if words or number:
        # the pages of the portal: their names in the language of the page and in English
        pages, seen = [], set()
        for _heading, items in _sitemap():
            for endpoint, args, label in items:
                url = url_for(endpoint, **args)
                if url in seen:
                    continue
                seen.add(url)
                if S.matches(S.norm(t(label) + " " + t(label, "en")), words):
                    pages.append({"url": url, "title": S.highlight(t(label), words),
                                  "meta": t(label, "en") if lang != "en" and t(label, "en") != t(label) else ""})
        groups.append(_search_group("pages", t("search.pages"), pages))
        # the notices that the notice board shows
        hide, hide_args = _notice_filter(all_settings())
        rows = query("SELECT * FROM notices WHERE published = 1 AND (publish_at IS NULL OR publish_at <= ?)" + hide +
                     " ORDER BY pinned DESC, created_at DESC", (utcnow(), *hide_args))
        hits = [{"url": url_for("public.notice", nid=r["id"]), "title": S.highlight(r["title"], words),
                 "meta": r["created_at"][:10] and fmt_date(r["created_at"][:10], lang != "en"), "text": S.snippet(r["body"], words)}
                for r in rows if S.matches(S.norm(r["title"] + " " + r["body"]), words)]
        groups.append(_search_group("notices", t("nav.notices"), hits))
        # the entries of the Digital repository
        rows = query("SELECT * FROM resources WHERE published = 1 ORDER BY featured DESC, sort_order, created_at DESC")
        hits = [{"url": url_for("public.resource_open", rid=r["id"]), "title": S.highlight(r["title"], words),
                 "meta": t("res.cat_" + r["category"]) if r["category"] in CATEGORIES else "",
                 "text": S.snippet(r["description"], words)}
                for r in rows if S.matches(S.norm(r["title"] + " " + r["description"]), words)]
        groups.append(_search_group("resources", t("res.title"), hits))
        # the Thirukkural: the couplet of the number first, then those in which every word is found
        stream = i18n.corpus_lang()
        kurals = K.corpus()["kurals"]
        hits = [_kural_hit(kurals[number], stream, words)] if number else []
        hits += [_kural_hit(kurals[n], stream, words) for n, text in _kural_index(stream)
                 if n != number and S.matches(text, words)]
        groups.append(_search_group("kural", t("nav.kural"), hits))
        # the seminars and workshops of CICT, while shown (events.public, hidden since 1.2.151)
        numeric = lang != "en"
        hits = []
        for e in cict_events() if get_setting("events.public") == "1" else []:
            text = " ".join([e.get("title") or "", e.get("title_ta") or "", e.get("venue") or "", e.get("with") or "",
                             e.get("dept") or "", " ".join(e.get("people") or [])])
            if S.matches(S.norm(text), words):
                title = e.get("title") or e.get("title_ta")
                hits.append({"url": url_for("public.cict_events_page", y=e["start"][:4]) + "#" + e["id"],
                             "title": S.highlight(title, words),
                             "meta": Markup('<bdi dir="ltr">{}</bdi> · {}').format(_ev_when(e, numeric), t("ev.type_" + e["type"])),
                             "text": S.highlight(e["title_ta"], words) if e.get("title") and e.get("title_ta") else ""})
        groups.append(_search_group("events", t("ev.title"), hits))
        # the recorded lectures of the orientation
        hits = []
        for code, rows in orientation_lectures().items():
            info = K.lang_info(code) or {}
            for r in rows:
                if S.matches(S.norm(" ".join([r["title"], info.get("name", ""), info.get("native", ""), "orientation"])), words):
                    hits.append({"url": f"https://www.youtube.com/watch?v={r['youtube']}", "external": True,
                                 "title": S.highlight(r["title"], words),
                                 "meta": S.highlight(f"{info.get('native', code)} · {info.get('name', code)}", words)})
        groups.append(_search_group("lectures", t("res.orient_title"), hits))
        # the reels and shorts
        hits = []
        for group in reels()["langs"]:
            for v in group["videos"]:
                if S.matches(S.norm(" ".join([group["name"], group["native"], v["presenter"], "thirukkural reels shorts"])), words):
                    hits.append({"url": f"https://www.youtube.com/shorts/{v['id']}", "external": True,
                                 "title": S.highlight(f"{group['native']} · {group['name']}", words),
                                 "meta": S.highlight(v["presenter"], words)})
        groups.append(_search_group("reels", t("prog.a6.t"), hits))
    groups = [g for g in groups if g["count"]]
    return render_template("public/search.html", q=q, groups=groups, total=sum(g["count"] for g in groups))


@bp.route("/resources/<int:rid>")
def resource_open(rid):
    row = query("SELECT * FROM resources WHERE id = ? AND published = 1", (rid,), one=True)
    if row is None:
        abort(404)
    execute("UPDATE resources SET downloads = downloads + 1 WHERE id = ?", (rid,))
    if row["file_path"]:
        folder = Path(current_app.config["UPLOAD_DIR"])
        return send_from_directory(folder, row["file_path"], as_attachment=False, download_name=row["file_name"] or None)
    if row["url"]:
        # an address of the portal itself (written /static/...) keeps the path prefix of the portal
        return redirect(request.script_root + row["url"] if row["url"].startswith("/") else row["url"])
    abort(404)


@bp.route("/files/<path:relpath>")
def public_file(relpath):
    """Public attachments (notices, resources, shared documents marked public)."""
    # the folder is tested on the path as it will be opened: "notices/../photos/x" is "photos/x"
    relpath = posixpath.normpath(relpath)
    if not relpath.startswith(("notices/", "resources/", "gallery/")):
        abort(404)
    if relpath.startswith("gallery/") and not query("SELECT 1 FROM gallery_photos WHERE file_path = ? AND published = 1",
                                                     (relpath,), one=True):
        # a photograph that is not published, or one that is gone, is not served
        abort(404)
    return send_from_directory(file_folder(relpath), relpath)


@bp.route("/thirukkural")
def kural_browser():
    ch = request.args.get("ch", "1")
    try:
        ch_n = max(1, min(133, int(ch)))
    except ValueError:
        ch_n = 1
    stream, stream_dir = _stream(request.args.get("l"))
    chapter = K.chapter(ch_n)
    rows = [(k, K.lines(k, stream)) for k in chapter["kurals"]]
    return render_template("public/kural.html", chapter=chapter, rows=rows, stream=stream, stream_dir=stream_dir,
                           langs=K.languages(), chapters=K.chapters(), pals=K.corpus()["meta"]["pals"],
                           variants=K.VARIANTS)


# KTS 5.0 in the news (1.2.99): the press releases and (1.2.100) the news reports of data/news.json (each in the languages
# it was published in) and the
# newspaper clippings of the gallery album NEWS_ALBUM (which CICT fills in Console > Gallery), day by day, the latest first
NEWS_ALBUM = "KTS 5.0 in the news"


@bp.route("/in-the-news")
def news():
    lang = get_lang()
    days = {}
    for item in json.loads((current_app.config["DATA_DIR"] / "news.json").read_text(encoding="utf-8")):
        versions = item["versions"]
        shown = (next((v for v in versions if v["lang"] == lang), None) or next((v for v in versions if v["lang"] == "en"), None)
                 or versions[0])
        days.setdefault(item["date"], {"press": [], "clips": []})["press"].append({**item, "shown": shown})
    for p in query("SELECT * FROM gallery_photos WHERE published = 1 AND album = ? ORDER BY sort_order, id", (NEWS_ALBUM,)):
        days.setdefault(p["taken_on"] or "", {"press": [], "clips": []})["clips"].append(p)
    return render_template("public/news.html", days=sorted(days.items(), reverse=True), news_album=NEWS_ALBUM,
                           settings=all_settings())


# the syllabus of the institution-level assessment (1.2.98): CICT's study book "Thirukkural Payilvom – Let's Learn
# Thirukkural" in Tamil and in translation, static/syllabus/KTS5-Thirukkural-Payilvom-<lang>.pdf, as data/syllabus.json lists
# them (tools/add_syllabus.py adds a language)
def syllabus_books():
    """The books of data/syllabus.json whose PDF is there: [{lang, pages, translator, file, thumb, kb, stream}], in the order CICT
    asked for (kural.syllabus_rank, 3 Nov 2026): Hindi, Sanskrit, Gujarati, Bengali, Kannada, Telugu, the others, English, Tamil.
    `stream` names the book: the language, or the stream of its script where the book says so ("script", 1.2.169: the Kashmiri
    book is in the Perso-Arabic script, ksn)."""
    rows = sorted(json.loads((current_app.config["DATA_DIR"] / "syllabus.json").read_text(encoding="utf-8")),
                  key=lambda r: K.syllabus_rank(r["lang"]))
    folder = Path(current_app.static_folder) / "syllabus"
    books = []
    for r in rows:
        name = f"KTS5-Thirukkural-Payilvom-{r['lang']}"
        pdf = folder / f"{name}.pdf"
        if pdf.exists():
            books.append({**r, "file": f"syllabus/{name}.pdf", "thumb": f"syllabus/thumbs/{name}.jpg",
                          "kb": max(1, pdf.stat().st_size // 1024), "stream": r.get("script") or r["lang"]})
    return books


@bp.route("/syllabus")
def syllabus():
    """The syllabus of the institution-level assessment: the study book in each language it has, in the order CICT asked for
    (3 Nov 2026) for every visitor; the visitor's own book framed, with a link to it at the top."""
    books = syllabus_books()
    lang = get_lang()
    mine = any(b["lang"] == lang for b in books)
    return render_template("public/syllabus.html", books=books, mine=mine, yours=lang if mine else None, settings=all_settings(),
                           yours_stream=next((b["stream"] for b in books if b["lang"] == lang), lang))


# the posters and charts (1.2.67): four A3 PDFs in each language of the portal, static/posters/KTS5-poster-<n>-<lang>.pdf,
# made by the build script from the portal's own interface strings and corpus; their titles are these keys
POSTERS = ((1, "site.tagline"), (2, "post.p2"), (3, "post.p3"), (4, "post.p4"))


@bp.route("/posters")
def posters():
    """Posters and charts for schools, colleges and libraries, in the language asked for (?l=) or that of the interface."""
    stream, _direction = _stream(request.args.get("l"))
    lang = next((base for base, var in K.VARIANTS.items() if var == stream), stream)
    if lang not in K.ORIENTATION_LANGS:
        lang = "en"
    folder = Path(current_app.static_folder) / "posters"
    items = []
    for n, key in POSTERS:
        name = f"KTS5-poster-{n}-{lang}"
        pdf = folder / f"{name}.pdf"
        if pdf.exists():
            items.append({"n": n, "title": t(key), "file": f"posters/{name}.pdf", "thumb": f"posters/thumbs/{name}.jpg",
                          "kb": max(1, pdf.stat().st_size // 1024)})
    # named as the interface names them (Kashmiri in Nastaliq, Konkani in Devanagari, as the posters are), with the tag of that stream
    langs = [(c, i18n.LANG_INFO.get(c, {}).get("corpus", c), i18n.LANG_INFO.get(c, {}).get("native", c), i18n.LANG_INFO.get(c, {}).get("name", c))
             for c in K.ORIENTATION_LANGS]
    return render_template("public/posters.html", items=items, poster_lang=lang, langs=langs, settings=all_settings())


@bp.route("/launch")
def launch():
    """
    The stage screen of the launch of the KTS 5.0 web portal and registration by the Hon'ble Minister of Education (1.2.69): the
    logos, the theme, the Minister and the day, and a button that opens the curtain, shows the address and its QR code,
    and then opens the home page as launched (?launched=1; ?stay=1 keeps the screen). It changes nothing on the portal:
    registration opens at launch.at for everyone. Shown on the screen of the hall; not listed in the sitemap.
    """
    settings = all_settings()
    base = current_app.config["BASE_URL"].rstrip("/")
    at = launch_at(settings)
    resp = make_response(render_template("public/launch.html", at=at, done=at is not None and now_ist() >= at, settings=settings,
                                         qr=qr_data_uri(base or "https://kts.cict.in"), base=base,
                                         hi=lambda key: i18n.text(key, "hi"), ta=lambda key: i18n.text(key, "ta"),
                                         stay=request.args.get("stay") == "1"))
    resp.headers["X-Robots-Tag"] = "noindex"
    return resp


@bp.route("/thirukkural-108")
def kural108():
    """The 108 Thirukkural (1.2.64): one couplet from each of the first 108 chapters, with CICT's Tamil commentary,
    in the stream chosen; the syllabus an institution may choose for its assessment."""
    stream, stream_dir = _stream(request.args.get("l"))
    rows = []
    for item in K.kural108():
        k = K.kural(item["n"])
        rows.append((k, K.lines(k, stream), item["urai"]))
    return render_template("public/kural108.html", rows=rows, stream=stream, stream_dir=stream_dir, langs=K.languages(),
                           variants=K.VARIANTS, pals=K.corpus()["meta"]["pals"], settings=all_settings())


@bp.route("/thirukkural/<int:n>")
def kural_single(n):
    k = K.kural(n)
    if k is None:
        abort(404)
    streams = []
    # the script variants too: the Kashmiri and Konkani interfaces show exactly those in the browser
    for info in K.languages(variants=True):
        ln = K.lines(k, info["code"])
        if ln:
            streams.append((info, ln))
    return render_template("public/kural_single.html", k=k, streams=streams,
                           prose=(k.get("prose") or {}) if isinstance(k.get("prose"), dict) else {})


# The Thirukkural study companion (1.2.119): a question in any of the 23 languages, answered with the couplets that
# speak of it (kts/companion.py), on the portal alone and free to use; Console > Settings > companion.on. The subjects
# offered to start from are chapters.
COMPANION_TOPICS = (79, 31, 40, 11, 62, 30, 16, 9, 104, 2)
COMPANION_CHECK = 3      # questions of the self-check


def _companion_card(n, stream):
    k = K.kural(n)
    tac = (k.get("tr") or {}).get("tac") or []
    prose = k.get("prose") if isinstance(k.get("prose"), dict) else {}
    return {"k": k, "lines": K.lines(k, stream) if stream not in ("ta", "en") else [], "english": K.lines(k, "en"),
            "commentary": tac[0] if tac else prose.get("tac", "")}


def _companion_check(numbers, lang, seed):
    """
    A short self-check on the couplets shown: choose the second line. Made as the practice test makes its questions,
    never one that the question bank asks of the same couplet in the same way in this language.
    """
    if not numbers or lang not in K.ORIENTATION_LANGS:
        return []
    taken = {(r["qtype"], r["kural_no"]) for r in query(
        "SELECT DISTINCT qtype, kural_no FROM questions WHERE lang = ? AND kural_no IS NOT NULL", (lang,))}
    out = []
    for r in K.generate_questions(lang, 2 * len(numbers), seed, kurals=numbers):
        if r["qtype"] != "complete" or (r["qtype"], r["kural_no"]) in taken:
            continue
        stem, _, first = r["text"].partition("\n\n")
        options = [r[f"opt_{L.lower()}"] for L in "ABCD"]
        out.append({"stem": stem, "first": first, "options": options, "correct": r["correct"],
                    "answer": options["ABCD".index(r["correct"])], "n": r["kural_no"]})
        if len(out) == COMPANION_CHECK:
            break
    return out


@bp.route("/companion")
def companion():
    if get_setting("companion.on") != "1":
        abort(404)
    q = " ".join((request.args.get("q") or "").split())[:C.MAX_QUERY]
    more = request.args.get("more") == "1"
    lang = get_lang()
    stream, stream_dir = _stream()
    answer = C.ask(q, stream) if q else {"kurals": [], "chapters": [], "number": None}
    shown = answer["kurals"][:C.MAX_SHOWN if more else C.SHOWN]
    return render_template("public/companion.html", q=q, more=more, stream=stream, stream_dir=stream_dir,
                           cards=[_companion_card(n, stream) for n in shown], left=len(answer["kurals"]) - len(shown),
                           chapters=[K.chapter(ch) for ch in answer["chapters"]], number=answer["number"],
                           check=_companion_check(shown[:C.SHOWN], lang, q) if shown else [],
                           topics=[K.chapter(ch) for ch in COMPANION_TOPICS])


@bp.route("/dashboard")
def dashboard():
    """KTS 5.0 by State/UT (1.2.122): the live figures of each State/UT, counts only (kts/dashboard.py)."""
    if get_setting("dashboard.public") != "1":
        abort(404)
    data = D.figures()
    return render_template("public/dashboard.html", states=data["states"], covered=data["covered"], total=data["total"],
                           now=now_ist().strftime("%H:%M"),
                           details=D.details(_nodal_officers_by_state()))


@bp.route("/progress")
def progress():
    """The progress of the institutions (1.2.138): an infographic of counts, never a name (kts/dashboard.py pipeline)."""
    if get_setting("dashboard.public") != "1":
        abort(404)
    # without the institutions registered while they are hidden (1.2.168)
    return render_template("public/progress.html", p=D.pipeline_view(get_setting("institutions.registered") == "1"),
                           now=now_ist().strftime("%H:%M"))


@bp.route("/progress.json")
def progress_json():
    """The figures of /progress for its script, which asks every minute; the texts in the language of the visitor."""
    if get_setting("dashboard.public") != "1":
        abort(404)
    data = D.pipeline_json(t, get_setting("institutions.registered") == "1")
    if get_setting("reg.public") != "1":   # the students' registration hidden (1.2.147)
        hidden = ("delegates", "verified", "app_registered", "unregistered", "not_registered", "app_today", "app_week")
        data["flat"] = {k: v for k, v in data["flat"].items() if not any(h in k for h in hidden)}
        for part in ("shares", "widths", "series"):
            data[part] = {k: v for k, v in data[part].items() if not any(h in k for h in hidden) and k != "app"}
    if get_setting("figures.assessment") != "1":   # the figures of the institutions' online assessment hidden (1.2.189)
        hidden = ("testing", "tested", "signed_up")
        data["flat"] = {k: v for k, v in data["flat"].items() if not any(h in k for h in hidden)}
        for part in ("shares", "widths"):
            data[part] = {k: v for k, v in data[part].items() if not any(h in k for h in hidden)}
    if get_setting("progress.flow") != "1":        # the card of the stages hidden (1.2.190): its figures go with it
        gone = ("selected", "not_selected", "not_registered", "behind", "unregistered")
        data["flat"] = {k: v for k, v in data["flat"].items() if not k.startswith("st_") and k not in gone}
        data["widths"] = {}
    if get_setting("figures.percent") != "1":      # no percentage, no ring (1.2.189): the numbers and the bars stay
        data["flat"] = {k: v for k, v in data["flat"].items() if not k.endswith("_pct")}
        data["shares"] = {}
    return Response(json.dumps(data, ensure_ascii=False), mimetype="application/json",
                    headers={"Cache-Control": "no-store"})


@bp.route("/daily-kural")
def daily_kural():
    stream, stream_dir = _stream(request.args.get("l"))
    day = _day(request.args.get("d"))
    k = K.daily(day)
    # `stream` stays the choice in the menu; the text falls back to English as on the home page
    shown, shown_dir = stream, stream_dir
    if not K.lines(k, shown):
        shown, shown_dir = "en", "ltr"
    # the Daily Kural kits of the repository are named only when there are some (1.2.69)
    kits = query("SELECT COUNT(*) AS n FROM resources WHERE published = 1 AND category = 'daily'", one=True)["n"]
    return render_template("public/daily.html", k=k, day=day, stream=stream, stream_dir=stream_dir, kits=kits,
                           shown=shown, shown_dir=shown_dir, lines=K.lines(k, shown),
                           langs=K.languages(), variants=K.VARIANTS, n=K.daily_number(day))


@bp.route("/daily-kural/calendar.csv")
def daily_calendar():
    lang, _ = _stream(request.args.get("l"))
    start = _day(request.args.get("start"))
    rows = K.calendar_rows(lang, start, 200)
    data = csv_bytes(["Day", "Date", "Kural No", "Chapter (Tamil)", "Chapter (English)", "Tamil", f"Translation ({K.lang_info(lang)['name']})"],
                     [(r["day"], r["date"], r["kural"], r["chapter"], r["chapter_en"], r["tamil"], r["translation"]) for r in rows])
    return Response(data, mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=daily-kural-200-days-{lang}.csv"})


@bp.route("/orientation")
def orientation():
    settings = all_settings()
    sessions = query("SELECT e.*, a.short_name AS agency FROM events e LEFT JOIN agencies a ON a.id = e.agency_id "
                     "WHERE e.published = 1 AND e.kind = 'orientation' ORDER BY e.starts_at")
    videos = query("SELECT * FROM resources WHERE published = 1 AND category IN ('video', 'study') ORDER BY lang, sort_order")
    by_lang = {}
    for s in sessions:
        by_lang.setdefault(s["lang"] or "", []).append(s)
    vids = {}
    for v in videos:
        vids.setdefault(v["lang"] or "", []).append(v)
    langs = [K.lang_info(c) | {"code": c} for c in K.ORIENTATION_LANGS]
    return render_template("public/orientation.html", settings=settings, by_lang=by_lang, vids=vids, langs=langs,
                           lectures=orientation_lectures())


@lru_cache(maxsize=1)
def academic_lectures():
    """
    The video lectures of the academic orientation (1.2.214; CICT, 25 November 2026: "Thirukkural Payilvom - 108 Thirukkural |
    First Hindi then all languages"): the four lectures of CICT on the 108 Thirukkural in each language
    (data/academic_orientation.json), Hindi first, then the other languages in the order of the languages of the portal.
    """
    rows = json.loads((current_app.config["DATA_DIR"] / "academic_orientation.json").read_text(encoding="utf-8"))
    order = ["hi"] + [code for code in i18n.LANG_INFO if code != "hi"]
    groups = {}
    for row in sorted(rows, key=lambda r: (order.index(r["lang"]) if r["lang"] in order else len(order), r["session"])):
        groups.setdefault(row["lang"], []).append(row)
    return tuple((code, tuple(items)) for code, items in groups.items())


@bp.route("/academic-orientation")
def academic_orientation():
    """
    The academic orientation of the selected students by CICT (1.2.156): its own item in the menu; since 1.2.214 the video lectures
    of CICT on the 108 Thirukkural, language by language, each with its first and last chapter and its length.
    """
    lang = get_lang()
    groups = []
    for code, rows in academic_lectures():
        info = i18n.LANG_INFO.get(code) or {"native": code, "name": code}
        lectures = []
        for r in rows:
            first, last = K.chapter(r["chapters"][0]), K.chapter(r["chapters"][1])
            lectures.append({"youtube": r["youtube"], "session": r["session"], "first": r["chapters"][0], "last": r["chapters"][1],
                             "first_name": K.chapter_label(first, lang) if first else "", "last_name": K.chapter_label(last, lang) if last else "",
                             "minutes": round(r["seconds"] / 60)})
        groups.append({"code": code, "native": info["native"], "name": info["name"], "lectures": lectures})
    return render_template("public/academic_orientation.html", settings=all_settings(), groups=groups)


# ---- notices / schedule / partners / contact --------------------------------

@bp.route("/notices")
def notices():
    cat = request.args.get("cat") or ""
    hide, hide_args = _notice_filter(all_settings())
    sql = "SELECT * FROM notices WHERE published = 1 AND (publish_at IS NULL OR publish_at <= ?)" + hide
    args = [utcnow(), *hide_args]
    if cat:
        sql += " AND category = ?"
        args.append(cat)
    sql += " ORDER BY pinned DESC, created_at DESC"
    rows = query(sql, args)
    cats = [r["category"] for r in query("SELECT DISTINCT category FROM notices WHERE published = 1" + hide + " ORDER BY category",
                                         hide_args)]
    return render_template("public/notices.html", rows=rows, cat=cat, cats=cats)


@bp.route("/notices/<int:nid>")
def notice(nid):
    hide, hide_args = _notice_filter(all_settings())
    row = query("SELECT * FROM notices WHERE id = ? AND published = 1" + hide, (nid, *hide_args), one=True)
    if row is None:
        abort(404)
    return render_template("public/notice.html", n=row)


@bp.route("/schedule")
def schedule():
    settings = all_settings()
    upcoming, past = _timeline(settings)
    return render_template("public/schedule.html", upcoming=upcoming, past=past, settings=settings,
                           dates=_key_dates(settings))


@lru_cache(maxsize=1)
def nodal_heis():
    """The State/UT-wise Nodal Higher Educational Institutions (data/nodal_heis.json), as the Ministry listed them."""
    return tuple(json.loads((current_app.config["DATA_DIR"] / "nodal_heis.json").read_text(encoding="utf-8")))


def _officers_of(officers, states):
    """The Nodal Officers of these States/UTs (one row of Annexure-I), each once."""
    out = []
    for s in states:
        out += [o for o in officers.get(s, []) if o not in out]
    return out


def _nodal_table():
    """
    The Nodal Institutions of Annexure-I with the allocation of each State/UT and the participating institutions accepted so
    far; the total of both (1.2.45). A row is named as the letter names it, with the Union Territory it pairs with a State,
    whose institutions count with the State's (1.2.135).
    """
    heis = nodal_heis()
    now = {}
    # the Participating Institutions registered (HEI.registered_rows): with the reserve list while it is public (1.2.178) and, since
    # 1.2.229, with the institutions of the 31 lists of CICT that are declined now
    by_state = {}
    for r in HEI.registered_rows():
        by_state[r["state"]] = by_state.get(r["state"], 0) + 1
    for state, n in by_state.items():      # one look at Annexure-I for a State/UT, not for an institution
        now[HEI.nodal_state_of(state)] = now.get(HEI.nodal_state_of(state), 0) + n
    officers = _nodal_officers_by_state()
    rows = [dict(h, label=HEI.label_of(h["state"]), now=now.get(h["state"], 0), anchor=state_anchor(h["state"]), code=DRIVE.code_of(h["state"]),
                 officers=_officers_of(officers, HEI.group_of(h["state"]))) for h in heis]
    return rows, {"allocation": sum(int(h.get("allocation") or 0) for h in heis), "now": sum(r["now"] for r in rows)}


def _nodal_officers_by_state():
    """
    The Nodal Officers of the States/UTs as the public pages show them (1.2.70): the active Nodal Officer accounts (Console >
    Users, or the sheet of the Nodal Officers) with the name, designation, e-mail and phone given for them, State/UT by
    State/UT; none while CICT has switched this off (Console > Settings > nodal.officers_public).
    """
    if get_setting("nodal.officers_public") != "1":
        return {}
    by_state = {}
    for u in query("SELECT name, designation, email, phone, states FROM users WHERE role = 'nodal' AND active = 1 ORDER BY name"):
        person = {"name": u["name"], "designation": u["designation"] or "", "email": u["email"], "phone": u["phone"] or ""}
        for state in (u["states"] or "").split("|"):
            if state:
                by_state.setdefault(state, []).append(person)
    return by_state


def state_anchor(state):
    """The anchor of a State/UT on the page of the participating institutions: st-andhra-pradesh."""
    return "st-" + re.sub(r"[^a-z0-9]+", "-", state.lower()).strip("-")


@bp.route("/partners")
def partners():
    rows = query("SELECT * FROM agencies WHERE active = 1 ORDER BY sort_order, name")
    nodal, total = _nodal_table()
    return render_template("public/partners.html", rows=rows, nodal=nodal, nodal_total=total,
                           public_list=get_setting("hei.public") == "1")


@bp.route("/nodal-institutions")
def nodal_institutions():
    """The State/UT-wise list of Nodal Higher Educational Institutions (Annexure-I of the D.O. letter of 9 October 2026)."""
    nodal, total = _nodal_table()
    now = now_ist()
    return render_template("public/nodal_institutions.html", nodal=nodal, nodal_total=total,
                           public_list=get_setting("hei.public") == "1", window=HEI.window(all_settings()),
                           # the Nodal Officers on the portal (1.2.139), while CICT shows the officers on the public pages
                           status=LETTERS.officers_status(nodal) if get_setting("nodal.officers_public") == "1" else None,
                           now_date=LETTERS.day_text(now.date(), get_lang()), now_time=now.strftime("%H:%M"))


@bp.route("/nodal-institutions/letter.docx")
def nodal_letter():
    """
    The sample letter of the Nodal Institution to its Participating Institutions, as a Word file, for a row of Annexure-I in a
    language of the portal (1.2.137, kts/letters.py); the Nodal Officer as the public pages show them.
    """
    state = (request.args.get("state") or "").strip()
    lang = (request.args.get("lang") or get_lang()).strip()
    if not offered(lang) or state not in {h["state"] for h in nodal_heis()}:
        abort(404)
    officers = _nodal_officers_by_state().get(state) or []
    data = LETTERS.letter_docx(state, lang, officers[0] if officers else None)
    return Response(data, mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f"attachment; filename={LETTERS.filename(state, lang)}", "Cache-Control": "no-store"})


@bp.route("/nodal-institutions/officers-report.docx")
def nodal_officers_report():
    """The Nodal Officers on the portal as a one-page report in Word (1.2.139), while CICT shows the officers on the public pages."""
    if get_setting("nodal.officers_public") != "1":
        abort(404)
    lang = (request.args.get("lang") or get_lang()).strip()
    if not offered(lang):
        abort(404)
    nodal, _total = _nodal_table()
    return Response(LETTERS.officers_report_docx(nodal, lang), mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f"attachment; filename=KTS5-nodal-officers-{lang}.docx", "Cache-Control": "no-store"})


@bp.route("/contact", methods=["GET", "POST"])
def contact():
    settings = all_settings()
    sent = False
    errors = {}
    data = {}
    if request.method == "POST":
        data = {k: (request.form.get(k) or "").strip() for k in ("name", "email", "phone", "subject", "body", "topic")}
        if not data["name"]:
            errors["name"] = t("reg.err_required")
        if not valid_email(data["email"]):
            errors["email"] = t("reg.err_email")
        if not data["subject"] or not data["body"]:
            errors["body"] = t("reg.err_required")
        if not check_captcha(request.form.get("captcha")) or request.form.get("website"):
            errors["captcha"] = t("reg.err_captcha")
        refused = not errors and not limiter.allow("contact", client_ip(), current_app.config["RATE_CONTACT_PER_HOUR"], 3600)
        if refused:
            # the limit is no mistake of the visitor: it is said at the top and no field is marked
            flash(t("reg.err_rate"), "error")
        elif not errors:
            mid = execute("INSERT INTO messages(name, email, phone, subject, body, topic, ip, created_at) VALUES(?,?,?,?,?,?,?,?)",
                          (data["name"], data["email"], data["phone"], data["subject"], data["body"],
                           data["topic"] or "general", client_ip(), utcnow()))
            _notify_helpdesk(settings, mid, data)
            sent = True
            data = {}
    return render_template("public/contact.html", settings=settings, sent=sent, errors=errors, data=data,
                           captcha=new_captcha())


def _notify_helpdesk(settings, mid, data):
    """
    The message as an e-mail to the helpdesk address of the settings, so that nobody has to
    watch the console for it. The visitor's address stands in the body and not as the sender:
    the portal sends from its own account; a reply goes to the visitor from the helpdesk's own
    mail. Nothing is sent when the address is empty or not an address.
    """
    to = (settings.get("contact.notify") or "").strip()
    if not valid_email(to):
        return
    link = f"{current_app.config['BASE_URL'].rstrip('/')}/console/messages"
    body = "\n".join([
        f"A message has come through the contact form of the KTS 5.0 portal (no. {mid}).",
        "",
        f"From: {data['name']} <{data['email']}>" + (f", {data['phone']}" if data["phone"] else ""),
        f"Topic: {data['topic'] or 'general'}",
        f"Subject: {data['subject']}",
        "",
        data["body"],
        "",
        f"Reply to the visitor at {data['email']}. The message is kept in the console: {link}",
    ])
    send_mail(to, f"[KTS 5.0 contact] {data['subject'][:120]}", body)


@bp.route("/healthz")
def healthz():
    query("SELECT 1")
    return {"ok": True, "time": utcnow(), "version": VERSION}


@bp.route("/robots.txt")
def robots():
    # /lang/<code> only switches the language and leads back to the page the visitor came from
    base = current_app.config["BASE_URL"].rstrip("/")
    return Response("User-agent: *\nDisallow: /console/\nDisallow: /candidate/\nDisallow: /hub/\nDisallow: /lang\n"
                    f"Sitemap: {base}/sitemap.xml\n", mimetype="text/plain")


# ---- website policies, help and sitemap (GIGW 3.0, version 1.2.34) -------------------------------------

POLICY_PAGES = {"terms": "/terms-of-use", "privacy": "/privacy-policy", "copyright": "/copyright-policy",
                "hyperlinking": "/hyperlinking-policy", "accessibility": "/accessibility-statement", "help": "/help",
                "sitemap": "/sitemap"}
# the texts of the policies are written in these languages (templates/public/policies/<page>.<lang>.html);
# in the other interface languages the English text is shown, with a note in the language of the page
POLICY_LANGS = ("en", "hi", "ta")

# the sitemap: (heading, [(endpoint, arguments, label)]), the public pages only
SITEMAP = [
    ("pol.sm_programme", [("public.home", {}, "nav.home"), ("public.about", {}, "nav.about"),
                          ("public.programme", {}, "nav.programme"), ("public.dashboard", {}, "dash.title"), ("public.progress", {}, "pg.title"),
                          ("public.schedule", {}, "nav.schedule"),
                          ("public.notices", {}, "nav.notices"), ("public.news", {}, "news.title"), ("public.partners", {}, "nav.partners"),
                          ("public.gallery", {}, "nav.gallery"), ("public.contact", {}, "nav.contact")]),
    ("pol.sm_students", [("public.my_college", {}, "hub.page_title"), ("public.guide", {}, "guide.title"), ("practice.home", {}, "prac.title"), ("public.kural108", {}, "k108.title"),
                         ("public.syllabus", {}, "syl.title"), ("public.posters", {}, "res.cat_poster"),
                         ("public.register", {}, "nav.register"), ("public.status", {}, "nav.status"),
                         ("public.examination", {}, "nav.exam"), ("public.merit", {}, "nav.merit"),
                         ("public.stipend_guide", {}, "stip.title"), ("candidate.login", {}, "nav.candidate"),
                         ("public.nodal_institutions", {}, "nav.nodal"), ("public.join_board", {}, "join.board_title"),
                         ("public.institutions", {}, "nav.institutions"), ("public.hei_register", {}, "hei.cta"),
                         ("public.nodal_guidelines", {}, "ng.title"), ("public.submit_guide", {}, "hs.title"),
                         ("campus.login", {}, "camp.login_title")]),
    ("pol.sm_learning", [("public.academic_orientation", {}, "nav.acad"), ("public.orientation", {}, "nav.orientation"),
                         ("public.resources", {}, "nav.resources"),
                         ("public.cict_events_page", {}, "ev.title"),
                         ("public.kural_browser", {}, "nav.kural"), ("public.companion", {}, "comp.title"),
                         ("public.daily_kural", {}, "nav.daily"),
                         ("quiz.join", {}, "quiz.title")]),
    ("pol.sm_help", [("public.search", {}, "search.title")] +
     [("public.policy", {"page": p}, "pol." + p) for p in POLICY_PAGES if p != "sitemap"]),
]


def site_updated():
    """
    The day on which the portal last changed, for the line "Last updated" (GIGW): the day of the
    release, or a later day on which a notice, an entry of the repository, an event or a photograph
    was published or changed. Worked out at most every five minutes.
    """
    cache = current_app.extensions.setdefault("kts_updated", {})
    moment = time.monotonic()
    if cache.get("at") is not None and moment - cache["at"] < 300:
        return cache["day"]
    days = [RELEASED]
    for table, column in (("notices", "updated_at"), ("resources", "updated_at"), ("events", "updated_at"),
                          ("gallery_photos", "created_at")):
        row = query(f"SELECT MAX({column}) AS d FROM {table} WHERE published = 1", one=True)
        if row and row["d"]:
            days.append(str(row["d"])[:10])
    cache.update(at=moment, day=max(days))
    return cache["day"]


def policy(page):
    if page == "sitemap":
        groups = [(heading, [(url_for(ep, **args), label) for ep, args, label in links]) for heading, links in _sitemap()]
        return render_template("public/sitemap.html", page=page, groups=groups, updated=site_updated())
    lang = get_lang()
    return render_template("public/policy.html", page=page, body_lang=lang if lang in POLICY_LANGS else "en",
                           settings=all_settings(), updated=site_updated())


for _page, _path in POLICY_PAGES.items():
    bp.add_url_rule(_path, "policy", policy, defaults={"page": _page})


STUDENT_PAGES = ("public.register", "public.status")


def _sitemap():
    """SITEMAP without the students' registration and status while they are hidden (reg.public, 1.2.147), and without the
    seminars and workshops of CICT while they are hidden (events.public, 1.2.151)."""
    hidden = set()
    if get_setting("reg.public") != "1":
        hidden.update(STUDENT_PAGES)
    if get_setting("events.public") != "1":
        hidden.add("public.cict_events_page")
    if not hidden:
        return SITEMAP
    return [(heading, [link for link in links if link[0] not in hidden]) for heading, links in SITEMAP]


@bp.route("/sitemap.xml")
def sitemap_xml():
    """The public pages for search engines; each page carries all the languages (?lang=)."""
    base = current_app.config["BASE_URL"].rstrip("/")
    day = site_updated()
    paths = [url_for(ep, **args) for _heading, links in _sitemap() for ep, args, _label in links]
    paths.append(url_for("public.policy", page="sitemap"))
    if get_setting("join.on") == "1":   # the 31 State/UT pages (1.2.142)
        paths += [url_for("public.join_state", code=r["code"]) for r in DRIVE.table().values() if r["code"]]
    body = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for path in dict.fromkeys(paths):
        body.append(f"  <url><loc>{escape(base + path)}</loc><lastmod>{day}</lastmod></url>")
    body.append("</urlset>")
    return Response("\n".join(body) + "\n", mimetype="application/xml")


@bp.route("/favicon.ico")
def favicon():
    """Browsers and crawlers ask for this address by themselves; the pages name static/img/favicon.png."""
    return send_from_directory(Path(current_app.static_folder) / "img", "favicon.png", mimetype="image/png",
                               max_age=24 * 60 * 60)
