"""
SQLite persistence for the KTS 5.0 portal.

One connection per request (stored on flask.g), WAL journal so that the
admin console and the public site never block each other, and a schema that
is created on first start. Migrations are additive: add a column below and
`_ensure_columns` applies it to existing databases.
"""
import json
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from flask import current_app, g
from werkzeug.security import check_password_hash, generate_password_hash

from config import DEFAULT_BASE_URL

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL DEFAULT '',
    updated_at  TEXT
);

CREATE TABLE IF NOT EXISTS agencies (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    code         TEXT UNIQUE NOT NULL,
    name         TEXT NOT NULL,
    short_name   TEXT NOT NULL,
    kind         TEXT NOT NULL DEFAULT 'institute',
    role_desc    TEXT NOT NULL DEFAULT '',
    contact_name TEXT DEFAULT '',
    email        TEXT DEFAULT '',
    phone        TEXT DEFAULT '',
    website      TEXT DEFAULT '',
    sort_order   INTEGER NOT NULL DEFAULT 100,
    active       INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email         TEXT UNIQUE NOT NULL,
    name          TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL DEFAULT 'viewer',
    agency_id     INTEGER REFERENCES agencies(id),
    phone         TEXT DEFAULT '',
    active        INTEGER NOT NULL DEFAULT 1,
    must_change_password INTEGER NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL,
    last_login_at TEXT
);

-- the participating Higher Educational Institutions of the States/UTs (1.2.41, kts/heis.py)
CREATE TABLE IF NOT EXISTS institutions (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    ref              TEXT UNIQUE,
    name             TEXT NOT NULL,
    itype            TEXT NOT NULL DEFAULT '',
    state            TEXT NOT NULL,
    district         TEXT NOT NULL DEFAULT '',
    aishe_code       TEXT NOT NULL DEFAULT '',
    inst_key         TEXT NOT NULL,
    head_name        TEXT NOT NULL DEFAULT '',
    head_designation TEXT NOT NULL DEFAULT '',
    head_email       TEXT NOT NULL DEFAULT '',
    head_phone       TEXT NOT NULL DEFAULT '',
    coord_name       TEXT NOT NULL DEFAULT '',
    coord_email      TEXT NOT NULL DEFAULT '',
    coord_mobile     TEXT NOT NULL DEFAULT '',
    status           TEXT NOT NULL DEFAULT 'pending',
    decision_note    TEXT NOT NULL DEFAULT '',
    decided_by       INTEGER,
    decided_at       TEXT,
    ip               TEXT NOT NULL DEFAULT '',
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_institutions_state ON institutions(state, status);
CREATE INDEX IF NOT EXISTS idx_institutions_key ON institutions(inst_key);

-- the online assessment of the participating institutions (1.2.43, kts/campus.py)
CREATE TABLE IF NOT EXISTS campus_students (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    institution_id  INTEGER NOT NULL REFERENCES institutions(id),
    name            TEXT NOT NULL,
    email           TEXT NOT NULL DEFAULT '',
    mobile          TEXT NOT NULL DEFAULT '',
    roll_no         TEXT NOT NULL DEFAULT '',
    course          TEXT NOT NULL DEFAULT '',
    lang            TEXT NOT NULL DEFAULT 'en',
    source          TEXT NOT NULL DEFAULT 'online',
    created_at      TEXT NOT NULL,
    ip              TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_campus_students_inst ON campus_students(institution_id);
CREATE TABLE IF NOT EXISTS campus_attempts (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id      INTEGER NOT NULL UNIQUE REFERENCES campus_students(id),
    lang            TEXT NOT NULL,
    paper_json      TEXT NOT NULL,
    answers_json    TEXT NOT NULL DEFAULT '{}',
    started_at      TEXT NOT NULL,
    deadline_at     TEXT NOT NULL,
    submitted_at    TEXT,
    status          TEXT NOT NULL DEFAULT 'in_progress',
    score           REAL,
    correct_count   INTEGER,
    time_taken_sec  INTEGER,
    ip              TEXT DEFAULT '',
    user_agent      TEXT DEFAULT ''
);

-- the video recording of the one-hour presentation of each institution's selected student, submitted by the institution as a link
-- (1.2.158; Annexure-III C-4 of the D.O. letter of 31 October 2026): submitted, then accepted or returned by CICT
CREATE TABLE IF NOT EXISTS presentations (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    institution_id  INTEGER NOT NULL UNIQUE REFERENCES institutions(id),
    application_id  INTEGER REFERENCES applications(id),
    title           TEXT NOT NULL,
    held_on         TEXT NOT NULL,
    minutes         INTEGER NOT NULL,
    audience        INTEGER,
    video_url       TEXT NOT NULL,
    material_url    TEXT NOT NULL DEFAULT '',
    note            TEXT NOT NULL DEFAULT '',
    status          TEXT NOT NULL DEFAULT 'submitted',
    review_note     TEXT NOT NULL DEFAULT '',
    reviewed_by     INTEGER,
    reviewed_at     TEXT,
    submitted_at    TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    ip              TEXT NOT NULL DEFAULT ''
);

-- the reminders mailed to the participating institutions, each once (1.2.52, kts/progress.py)
CREATE TABLE IF NOT EXISTS institution_reminders (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    institution_id  INTEGER NOT NULL REFERENCES institutions(id),
    kind            TEXT NOT NULL,
    sent_at         TEXT NOT NULL,
    sent_by         INTEGER,
    UNIQUE(institution_id, kind)
);

CREATE TABLE IF NOT EXISTS applications (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    app_no          TEXT UNIQUE,
    status          TEXT NOT NULL DEFAULT 'submitted',
    -- personal
    full_name       TEXT NOT NULL,
    gender          TEXT NOT NULL,
    dob             TEXT NOT NULL,
    category        TEXT DEFAULT '',
    pwd             INTEGER NOT NULL DEFAULT 0,
    -- contact
    mobile          TEXT NOT NULL,
    whatsapp        TEXT DEFAULT '',
    email           TEXT NOT NULL,
    address         TEXT DEFAULT '',
    state           TEXT NOT NULL,
    district        TEXT DEFAULT '',
    pincode         TEXT DEFAULT '',
    -- institution
    college_name    TEXT NOT NULL,
    college_key     TEXT NOT NULL,
    aishe_code      TEXT DEFAULT '',
    college_type    TEXT DEFAULT '',
    college_state   TEXT DEFAULT '',
    college_district TEXT DEFAULT '',
    university      TEXT DEFAULT '',
    course_level    TEXT DEFAULT '',
    discipline      TEXT DEFAULT '',
    year_of_study   TEXT DEFAULT '',
    roll_no         TEXT DEFAULT '',
    -- language
    mother_tongue   TEXT DEFAULT '',
    pref_lang       TEXT NOT NULL,
    tamil_level     TEXT DEFAULT '',
    kural_level     TEXT DEFAULT '',
    -- mentor
    mentor_name     TEXT DEFAULT '',
    mentor_designation TEXT DEFAULT '',
    mentor_email    TEXT DEFAULT '',
    mentor_phone    TEXT DEFAULT '',
    -- files
    photo_path      TEXT DEFAULT '',
    idproof_path    TEXT DEFAULT '',
    -- workflow
    remarks         TEXT DEFAULT '',
    verified_by     INTEGER REFERENCES users(id),
    verified_at     TEXT,
    exam_score      REAL,
    exam_rank       INTEGER,
    ip              TEXT DEFAULT '',
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_app_status ON applications(status);
CREATE INDEX IF NOT EXISTS idx_app_state ON applications(state);
CREATE INDEX IF NOT EXISTS idx_app_college ON applications(college_key);
CREATE INDEX IF NOT EXISTS idx_app_email ON applications(email);
CREATE INDEX IF NOT EXISTS idx_app_mobile ON applications(mobile);

CREATE TABLE IF NOT EXISTS questions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    lang        TEXT NOT NULL,
    qtype       TEXT NOT NULL DEFAULT 'gk',
    text        TEXT NOT NULL,
    opt_a       TEXT NOT NULL,
    opt_b       TEXT NOT NULL,
    opt_c       TEXT NOT NULL,
    opt_d       TEXT NOT NULL,
    correct     TEXT NOT NULL,
    kural_no    INTEGER,
    difficulty  INTEGER NOT NULL DEFAULT 1,
    source      TEXT NOT NULL DEFAULT 'manual',
    active      INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_q_lang ON questions(lang, active);

CREATE TABLE IF NOT EXISTS exam_sessions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id  INTEGER NOT NULL UNIQUE REFERENCES applications(id),
    lang            TEXT NOT NULL,
    paper_json      TEXT NOT NULL,
    answers_json    TEXT NOT NULL DEFAULT '{}',
    started_at      TEXT NOT NULL,
    deadline_at     TEXT NOT NULL,
    submitted_at    TEXT,
    status          TEXT NOT NULL DEFAULT 'in_progress',
    score           REAL,
    correct_count   INTEGER,
    time_taken_sec  INTEGER,
    ip              TEXT DEFAULT '',
    user_agent      TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS merit_list (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    rank            INTEGER NOT NULL,
    application_id  INTEGER NOT NULL REFERENCES applications(id),
    score           REAL NOT NULL,
    college_key     TEXT NOT NULL,
    outcome         TEXT NOT NULL,
    run_id          TEXT NOT NULL,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notices (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    body        TEXT NOT NULL DEFAULT '',
    category    TEXT NOT NULL DEFAULT 'general',
    lang        TEXT NOT NULL DEFAULT 'en',
    pinned      INTEGER NOT NULL DEFAULT 0,
    published   INTEGER NOT NULL DEFAULT 1,
    publish_at  TEXT,
    attachment  TEXT DEFAULT '',
    link        TEXT DEFAULT '',
    created_by  INTEGER REFERENCES users(id),
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS resources (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    category    TEXT NOT NULL DEFAULT 'link',
    lang        TEXT NOT NULL DEFAULT '',
    url         TEXT DEFAULT '',
    file_path   TEXT DEFAULT '',
    file_name   TEXT DEFAULT '',
    file_size   INTEGER DEFAULT 0,
    thumbnail   TEXT DEFAULT '',
    published   INTEGER NOT NULL DEFAULT 1,
    featured    INTEGER NOT NULL DEFAULT 0,
    sort_order  INTEGER NOT NULL DEFAULT 100,
    downloads   INTEGER NOT NULL DEFAULT 0,
    created_by  INTEGER REFERENCES users(id),
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    kind        TEXT NOT NULL DEFAULT 'general',
    lang        TEXT NOT NULL DEFAULT '',
    starts_at   TEXT NOT NULL,
    ends_at     TEXT,
    venue       TEXT DEFAULT '',
    link        TEXT DEFAULT '',
    agency_id   INTEGER REFERENCES agencies(id),
    published   INTEGER NOT NULL DEFAULT 1,
    created_by  INTEGER REFERENCES users(id),
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    workstream  TEXT NOT NULL DEFAULT 'general',
    agency_id   INTEGER REFERENCES agencies(id),
    assignee_id INTEGER REFERENCES users(id),
    status      TEXT NOT NULL DEFAULT 'open',
    priority    TEXT NOT NULL DEFAULT 'normal',
    due_date    TEXT,
    created_by  INTEGER REFERENCES users(id),
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_task_agency ON tasks(agency_id, status);

CREATE TABLE IF NOT EXISTS task_updates (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id     INTEGER NOT NULL REFERENCES tasks(id),
    user_id     INTEGER REFERENCES users(id),
    note        TEXT NOT NULL DEFAULT '',
    old_status  TEXT DEFAULT '',
    new_status  TEXT DEFAULT '',
    attachment  TEXT DEFAULT '',
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    agency_id   INTEGER REFERENCES agencies(id),
    visibility  TEXT NOT NULL DEFAULT 'all',
    file_path   TEXT NOT NULL,
    file_name   TEXT NOT NULL,
    file_size   INTEGER NOT NULL DEFAULT 0,
    uploaded_by INTEGER REFERENCES users(id),
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    email       TEXT NOT NULL,
    phone       TEXT DEFAULT '',
    subject     TEXT NOT NULL,
    body        TEXT NOT NULL,
    topic       TEXT NOT NULL DEFAULT 'general',
    handled     INTEGER NOT NULL DEFAULT 0,
    reply_note  TEXT DEFAULT '',
    ip          TEXT DEFAULT '',
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS outbox (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    to_addr     TEXT NOT NULL,
    subject     TEXT NOT NULL,
    body        TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'queued',
    error       TEXT DEFAULT '',
    created_at  TEXT NOT NULL,
    sent_at     TEXT
);

CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER,
    actor       TEXT NOT NULL DEFAULT '',
    action      TEXT NOT NULL,
    entity      TEXT NOT NULL DEFAULT '',
    entity_id   INTEGER,
    detail      TEXT NOT NULL DEFAULT '',
    ip          TEXT DEFAULT '',
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_time ON audit_log(created_at);

-- Stipend: the bank details of a selected student, one row for each application. The account
-- number and the Aadhaar number are sealed (kts/secure.py); in plain text stand their last four
-- digits only. account_hash is the keyed look-up value that finds one account given twice.
CREATE TABLE IF NOT EXISTS bank_details (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id  INTEGER NOT NULL UNIQUE REFERENCES applications(id),
    holder_name     TEXT NOT NULL,
    account_enc     TEXT NOT NULL,
    account_last4   TEXT NOT NULL,
    account_hash    TEXT NOT NULL,
    ifsc            TEXT NOT NULL,
    bank_name       TEXT NOT NULL,
    branch          TEXT NOT NULL DEFAULT '',
    account_type    TEXT NOT NULL DEFAULT 'savings',
    aadhaar_enc     TEXT NOT NULL DEFAULT '',
    aadhaar_last4   TEXT NOT NULL DEFAULT '',
    proof_path      TEXT NOT NULL DEFAULT '',
    proof_name      TEXT NOT NULL DEFAULT '',
    proof_size      INTEGER NOT NULL DEFAULT 0,
    status          TEXT NOT NULL DEFAULT 'submitted',
    remark          TEXT NOT NULL DEFAULT '',
    submitted_at    TEXT NOT NULL,
    reviewed_by     INTEGER REFERENCES users(id),
    reviewed_at     TEXT,
    paid_ref        TEXT NOT NULL DEFAULT '',
    paid_on         TEXT NOT NULL DEFAULT '',
    paid_by         INTEGER REFERENCES users(id),
    ip              TEXT DEFAULT '',
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_bank_status ON bank_details(status);
CREATE INDEX IF NOT EXISTS idx_bank_account ON bank_details(account_hash);

-- Stipend: every payment list (the export of the entries approved and not yet paid) as it went
-- out: the entries in it, each with its updated_at, as JSON [[id, updated_at], ...], and the
-- amount per student of that day (column amount, added in LATER_COLUMNS). 'Paid' for a list
-- marks those entries only, and only those that have not changed since, at that amount; the
-- list is then settled (paid_ref 'discarded' for a list that never went to the bank). No number
-- of an account stands here.
CREATE TABLE IF NOT EXISTS stipend_batches (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    entries     TEXT NOT NULL,
    rows        INTEGER NOT NULL,
    created_by  INTEGER REFERENCES users(id),
    created_at  TEXT NOT NULL,
    paid_ref    TEXT NOT NULL DEFAULT '',
    paid_on     TEXT NOT NULL DEFAULT '',
    settled_at  TEXT
);

-- Classroom quiz (kts/quiz.py): a live quiz that a host shows on a projector and a class answers
-- on phones. The questions are made when the quiz is created and kept here as JSON; the times of
-- the question on the screens are milliseconds of the server clock. players counts those who
-- joined, and stays when their names and answers are deleted after 30 days.
CREATE TABLE IF NOT EXISTS quiz_rooms (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT NOT NULL,
    host_kind   TEXT NOT NULL,
    host_id     INTEGER NOT NULL,
    host_name   TEXT NOT NULL DEFAULT '',
    lang        TEXT NOT NULL,
    scope       TEXT NOT NULL DEFAULT 'all',
    seconds     INTEGER NOT NULL DEFAULT 30,
    questions   TEXT NOT NULL,
    phase       TEXT NOT NULL DEFAULT 'lobby',
    q_index     INTEGER NOT NULL DEFAULT -1,
    q_start_ms  INTEGER,
    q_end_ms    INTEGER,
    players     INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    created_ms  INTEGER NOT NULL,
    ended_at    TEXT
);
CREATE INDEX IF NOT EXISTS idx_quiz_code ON quiz_rooms(code, ended_at);
CREATE INDEX IF NOT EXISTS idx_quiz_host ON quiz_rooms(host_kind, host_id);

CREATE TABLE IF NOT EXISTS quiz_players (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id     INTEGER NOT NULL REFERENCES quiz_rooms(id),
    token       TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    score       INTEGER NOT NULL DEFAULT 0,
    right_count INTEGER NOT NULL DEFAULT 0,
    time_ms     INTEGER NOT NULL DEFAULT 0,
    removed     INTEGER NOT NULL DEFAULT 0,
    joined_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_quiz_players ON quiz_players(room_id, removed);

CREATE TABLE IF NOT EXISTS quiz_answers (
    room_id     INTEGER NOT NULL,
    player_id   INTEGER NOT NULL REFERENCES quiz_players(id) ON DELETE CASCADE,
    q_index     INTEGER NOT NULL,
    choice      INTEGER NOT NULL,
    correct     INTEGER NOT NULL,
    points      INTEGER NOT NULL,
    ms          INTEGER NOT NULL,
    PRIMARY KEY (player_id, q_index)
);
CREATE INDEX IF NOT EXISTS idx_quiz_answers ON quiz_answers(room_id, q_index);

-- The student delegates who attended the inauguration of KTS 5.0 online (kts/certificate.py):
-- recorded by the student with the code announced during the live stream (via 'code'), or by
-- staff from a list of application numbers (via 'staff'). Each receives a certificate of
-- participation.
CREATE TABLE IF NOT EXISTS inaug_attendance (
    application_id INTEGER PRIMARY KEY REFERENCES applications(id),
    via         TEXT NOT NULL,
    marked_at   TEXT NOT NULL,
    marked_by   INTEGER REFERENCES users(id)
);

-- Research papers of the student delegates (kts/papers.py): one per application, the file sent
-- last, its version and the review; every file sent stays in paper_files.
CREATE TABLE IF NOT EXISTS papers (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL UNIQUE REFERENCES applications(id),
    title         TEXT NOT NULL,
    lang          TEXT NOT NULL,
    abstract      TEXT NOT NULL,
    keywords      TEXT NOT NULL DEFAULT '',
    couplets      TEXT NOT NULL DEFAULT '',
    mentor_name   TEXT NOT NULL DEFAULT '',
    mentor_designation TEXT NOT NULL DEFAULT '',
    mentor_email  TEXT NOT NULL DEFAULT '',
    file_path     TEXT NOT NULL,
    file_name     TEXT NOT NULL,
    file_size     INTEGER NOT NULL,
    version       INTEGER NOT NULL DEFAULT 1,
    status        TEXT NOT NULL DEFAULT 'submitted',
    score         INTEGER,
    remarks       TEXT NOT NULL DEFAULT '',
    reviewed_by   INTEGER REFERENCES users(id),
    reviewed_at   TEXT,
    submitted_at  TEXT NOT NULL,
    first_submitted_at TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_papers_status ON papers(status);

-- Gallery (kts/gallery.py): photographs in albums (the album is the event named on them), the
-- files in uploads/gallery/, served at /files/gallery/ when published.
-- the visitors of a day, counted without keeping who they were (kts/visits.py, 1.2.31)
CREATE TABLE IF NOT EXISTS visit_days (
    day       TEXT PRIMARY KEY,
    visitors  INTEGER NOT NULL DEFAULT 0,
    views     INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS gallery_photos (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    album       TEXT NOT NULL,
    caption     TEXT NOT NULL DEFAULT '',
    taken_on    TEXT NOT NULL DEFAULT '',
    file_path   TEXT NOT NULL,
    file_name   TEXT NOT NULL,
    file_size   INTEGER NOT NULL,
    published   INTEGER NOT NULL DEFAULT 1,
    sort_order  INTEGER NOT NULL DEFAULT 100,
    created_by  INTEGER REFERENCES users(id),
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_gallery_album ON gallery_photos(album, published);

CREATE TABLE IF NOT EXISTS paper_files (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    paper_id    INTEGER NOT NULL REFERENCES papers(id),
    version     INTEGER NOT NULL,
    file_path   TEXT NOT NULL,
    file_name   TEXT NOT NULL,
    file_size   INTEGER NOT NULL,
    uploaded_at TEXT NOT NULL
);
"""

# Columns added after the first release: (table, column, DDL type/default)
LATER_COLUMNS = [
    ("applications", "withdrawn_at", "TEXT"),
    ("applications", "admit_card_no", "TEXT"),
    # the nomination form signed by the head of the institution, uploaded at registration (1.2.22)
    ("applications", "nomination_path", "TEXT"),
    # the stipend as it was paid: the setting stipend.amount may change afterwards
    ("bank_details", "paid_amount", "INTEGER"),
    # the stipend per student as a payment list went out: the list is paid at that sum, not at the
    # setting of the day it is marked
    ("stipend_batches", "amount", "INTEGER"),
    # the outbox as a queue (kts/mailq.py, 1.2.35): mails to one person (0) before those of a list (1),
    # the attempts made and the moment of the next one
    ("outbox", "priority", "INTEGER NOT NULL DEFAULT 0"),
    ("outbox", "attempts", "INTEGER NOT NULL DEFAULT 0"),
    ("outbox", "next_try", "TEXT"),
    # the addresses in Bcc of a mail, ", " between them (1.2.281, kts/sepmail.py): the sender puts them on the mail
    ("outbox", "bcc", "TEXT NOT NULL DEFAULT ''"),
    # the moment up to which CICT has opened the nomination again for this institution of the lists alone, 'YYYY-MM-DDTHH:MM' IST
    # (1.2.284, heis.reopened_until); '' none
    ("institutions", "reopened_until", "TEXT NOT NULL DEFAULT ''"),
    # the States/UTs of a Nodal Officer ('|' between them; 1.2.38)
    ("users", "states", "TEXT NOT NULL DEFAULT ''"),
    # the participating institution that the student chose (1.2.41); empty: "not listed"
    ("applications", "institution_id", "INTEGER"),
    # the institutions identified by the Nodal Institution, their online assessment and their selected student (1.2.43)
    ("institutions", "invite_token", "TEXT"),
    ("institutions", "invited_by", "INTEGER"),
    ("institutions", "test_on", "INTEGER NOT NULL DEFAULT 0"),
    ("institutions", "test_from", "TEXT"),
    ("institutions", "test_to", "TEXT"),
    ("institutions", "test_slug", "TEXT"),
    ("institutions", "test_code", "TEXT"),
    ("institutions", "winner_id", "INTEGER"),
    ("institutions", "winner_at", "TEXT"),
    ("institutions", "reg_token", "TEXT"),
    ("institutions", "application_id", "INTEGER"),
    # the Institutional Coordinator's designation and the Faculty Supervisor/Guide of the institution (1.2.46, Annexure-IV)
    ("institutions", "coord_designation", "TEXT NOT NULL DEFAULT ''"),
    ("institutions", "guide_name", "TEXT NOT NULL DEFAULT ''"),
    ("institutions", "guide_designation", "TEXT NOT NULL DEFAULT ''"),
    ("institutions", "guide_email", "TEXT NOT NULL DEFAULT ''"),
    ("institutions", "guide_mobile", "TEXT NOT NULL DEFAULT ''"),
    # the designation of a Nodal Officer, as the Ministry's format asks (1.2.43)
    ("users", "designation", "TEXT NOT NULL DEFAULT ''"),
    ("users", "signin_reminded_at", "TEXT"),   # the last sign-in reminder to a Nodal Officer who has never signed in (1.2.136)
    # the syllabus of the institution's online assessment (1.2.64): 'all' (the 1,330 couplets) or '108' (the 108 Thirukkural)
    ("institutions", "test_syllabus", "TEXT NOT NULL DEFAULT 'all'"),
    # the marks of the evaluation committee of the Nodal Institution on the six criteria of Annexure-V of the revised D.O. letter
    # (1.2.111): sop_scores a JSON object of the criteria (kts/heis.py SOP), sop_total their sum out of 100
    ("institutions", "sop_scores", "TEXT NOT NULL DEFAULT ''"),
    ("institutions", "sop_total", "INTEGER"),
    ("institutions", "sop_note", "TEXT NOT NULL DEFAULT ''"),
    ("institutions", "sop_by", "INTEGER"),
    ("institutions", "sop_at", "TEXT"),
    # where an institution's registration came from: 'join' when from its State/UT page (1.2.142)
    ("institutions", "source", "TEXT NOT NULL DEFAULT ''"),
]

# CICT on social media: (setting, name of the service, address). The links stand in the footer of
# every page and on the contact page; an administrator can change an address or empty it (the
# link then disappears) under Settings.
SOCIAL_LINKS = [
    ("social.x", "X", "https://x.com/cictofficial"),
    ("social.instagram", "Instagram", "https://instagram.com/cict_chennai/"),
    ("social.youtube", "YouTube", "https://youtube.com/@cicttamil"),
    ("social.facebook", "Facebook", "https://facebook.com/chennaicict"),
    ("social.threads", "Threads", "https://threads.com/@cict_chennai"),
    ("social.whatsapp", "WhatsApp", "https://whatsapp.com/channel/0029Vb0wjUvGOj9r7LmmgU0e"),
    ("social.linkedin", "LinkedIn", "https://linkedin.com/in/central-institute-of-classical-tamil-chennai-1b735a367/"),
    ("social.telegram", "Telegram", "https://t.me/Classicaltamil"),
    ("social.arattai", "Arattai", "https://aratt.ai/@cict_chennai"),
]

# The nodal officers of KTS 5.0 at CICT, shown on the contact page under the institute. Each has
# four settings (name, designation, e-mail, phone) that an administrator can change; an officer
# whose name is empty is not shown.
NODAL_OFFICERS = [
    ("nodal.1", {"name": "Dr. R. Bhuvaneshwari", "designation": "Registrar", "email": "registrar@cict.in", "phone": "9790325518"}),
    ("nodal.2", {"name": "Dr. R. Akilan", "designation": "Programmer", "email": "akilan.r@cict.in", "phone": "9965734497"}),
]
NODAL_FIELDS = [("name", "Name"), ("designation", "Designation"), ("email", "E-mail"), ("phone", "Phone")]
# The head of the institute, shown in the same way above the nodal officers; the same four settings.
INSTITUTE_HEAD = [
    ("director", {"name": "Prof. R. Chandrasekaran", "designation": "Director", "email": "director@cict.in", "phone": "044-22540125"}),
]

DEFAULT_SETTINGS = {
    "site.banner": "Applications for KTS 5.0 — Thirukkural Payilvom are open. One student from every participating institution.",
    "site.banner_on": "1",
    "reg.open": "1",
    # the dates of the tentative timeline of KTS 5.0 (28.11.2026 – 12.12.2026)
    "reg.start": "2026-10-22",
    # the D.O. letter of the Ministry of 9 October 2026: the institutions register their selected students by 22 October; the
    # revised D.O. letter (26 October 2026): each selected Participating Institution nominates its student by 20 November;
    # the Ministry's revision of 10 November 2026 (1.2.172): on 24 November; up to 27 November 2026, 5:00 PM since 1.2.209 (CICT,
    # 22 November 2026: "Extend both to 27 Nov, 5 PM")
    "reg.end": "2026-11-27",
    # the hour of that day at which the nomination closes (IST; 1.2.209); empty: at the end of the day
    "reg.end_time": "17:00",
    # the central online test of CICT (1.2.120, the user's "the online exam should be 10-20 november"): open from 10 November
    # 00:00 to 20 November 23:59 IST, at any time in these days
    "exam.date": "2026-11-10",
    "exam.date_to": "2026-11-20",
    "exam.start_time": "00:00",
    "exam.end_time": "23:59",
    "exam.duration_min": "30",
    "exam.questions": "50",
    "exam.marks_per_q": "2",
    "exam.negative": "0",
    "exam.show_score": "1",
    # the central test, retired by the D.O. letter of 9 October 2026 (1.2.43; the institutions assess, kts/campus.py), open
    # again in its days (1.2.120)
    # CICT's central online test (1.2.120), switched off since 1.2.155: the D.O. letter of 31 October 2026 has none (the user, 4 November)
    "exam.open": "0",
    # the central test also for registered students not yet verified (1.2.119; the user's "let unverified registered
    # students take it too", 29 October 2026)
    "exam.unverified": "1",
    "exam.instructions_url": "",
    "merit.published": "0",
    "merit.select_count": "1000",
    "merit.wait_count": "300",
    "merit.note": "",
    # the form for the bank details of the selected students; closed until an administrator opens it
    "stipend.open": "0",
    "stipend.last_date": "",
    "stipend.amount": "10000",
    "stipend.aadhaar": "1",
    # the academic orientation of the revised D.O. letter is CICT's two lectures with their live Q&A (1.2.71, 1.2.111)
    "orientation.note": "CICT holds language-wise online academic orientation sessions (2 lectures + 20-minute live Q&A), with its multilingual study material and educational videos, before the one-month research and academic engagement begins.",
    # the academic orientation by CICT, with the study material and educational videos: by 10 December 2026 (the revised D.O.
    # letter, Annexure-III D)
    "orientation.by": "2026-12-14",
    "contact.email": "office@cict.in",
    "contact.phone": "044-22540125",
    # the address that receives a copy of every message of the contact form (empty: none)
    "contact.notify": "kts@cict.in",
    "contact.address": "Central Institute of Classical Tamil (CICT) – Main Office, Chemmozhi Salai, Perumbakkam, Chennai – 600100, India",
    **{key: address for key, _name, address in SOCIAL_LINKS},
    **{f"{prefix}.{field}": value for prefix, officer in INSTITUTE_HEAD + NODAL_OFFICERS for field, value in officer.items()},
    "kts.start": "2026-11-28",
    # the hour of the inauguration, for the countdown on the home page (empty: 00:00 IST)
    "kts.start_time": "",
    # the launch of the KTS 5.0 web portal and registration by the Hon'ble Minister of Education (1.2.69): registration opens then, the
    # banner announces it before, the home page says it was launched until launch.until; /launch is the stage screen
    "launch.on": "1",
    "launch.at": "2026-10-22T12:00",
    "launch.until": "2026-10-29",
    "kts.end": "2026-12-12",
    "schedule.tentative": "1",
    # every registered student receives a certificate of recognition (kts/certificate.py)
    "cert.on": "1",
    # and every student selected in the published merit list a certificate of merit
    "cert.merit_on": "1",
    # and every student delegate whose attendance at the inauguration (online) is recorded, a
    # certificate of participation; the address of the live stream, and the attendance code that
    # is announced during it (empty: the students cannot record their attendance themselves)
    "cert.inaug_on": "1",
    "inaug.link": "",
    "inaug.code": "",
    # the confirmation letter of the selected students, and the dates of the internship it names
    "letter.on": "1",
    "letter.date": "2026-12-06",
    "internship.start": "2026-12-15",
    "papers.due": "2027-01-14",
    "present.due": "2027-01-14",
    # the research papers (kts/papers.py): auto = from internship.start to papers.due, 1 open, 0 closed;
    # a note and a link to the guidelines, shown above the form
    "papers.open": "auto",
    "papers.note": "",
    "papers.guide_url": "",
    # the classroom quiz (kts/quiz.py): open, hosted also by the selected students, players in one quiz
    "quiz.on": "1",
    "quiz.candidates": "1",
    # anybody may host a classroom quiz, without an account (1.2.30)
    "quiz.public": "1",
    # the Nodal Officers of the States/UTs (1.2.39): verification closes the day before the test
    "verify.end": "2026-12-05",
    "nodal.digest": "1",
    "nodal.digest_time": "08:00",
    # the copies of the database (1.2.40, kts/backup.py)
    "backup.on": "1",
    "backup.times": "02:00, 14:00",
    "backup.keep": "28",
    # the participating institutions (1.2.41, kts/heis.py)
    "hei.open": "1",
    # 21 November 2026 since 1.2.203 (CICT, 18 November 2026: "Up to 21 Nov 2026 Last date for the registration of institutions");
    # 18 November since 1.2.171 (CICT, 10 November 2026); 15 November in the D.O. letter of 31 October
    # 27 November 2026, 5:00 PM since 1.2.209 (CICT, 22 November 2026: "Up to 27 Nov 2026, 5:00 PM ... extend")
    "hei.end": "2026-11-27",
    # the hour of that day at which the registration of institutions closes (IST; 1.2.208, CICT, 21 November 2026: "5 pm is the
    # deadline"); empty: at the end of the day
    "hei.end_time": "17:00",
    # the last days of the registration of institutions, of the assessment and of the nomination on the public pages and in the
    # mails (1.2.209; CICT, 22 November 2026: first "But dont post the date outside", then "change and show in the portal",
    # "show everywhere"): on; switched off, no public page and no mail gives them, only the Console
    "dates.public": "1",
    "hei.max_per_state": "0",
    # the revised D.O. letter (26 October 2026): the Nodal Institution selects only the number of Participating Institutions
    # that Annexure-I prescribes for its State/UT (data/nodal_heis.json), between the close of registration and this day
    # off since 1.2.178 (CICT, 12 November 2026: "accepted institutions ceiling should not be there"); switched off once on a
    # database of before (migrate.cap_off_1112). Switched on again in the Settings of the live portal, it stood in the way of the
    # selection once the reserve list was no more: off again, once, with hei.max_per_state (migrate.cap_off_1117), and neither is
    # a setting of the Console any more (1.2.199; CICT, 17 November 2026: "No higher ceiling add for all the states")
    "hei.cap_annexure": "0",
    # 22 November 2026 since 1.2.203 (CICT, 18 November 2026: "22 Nov 2026 Selection of the Participating Institutions by the Nodal
    # Institutions"); 19 November by the Ministry's revision of 10 November 2026 (1.2.172; 16-17 before)
    "hei.select_end": "2026-11-22",
    "hei.public": "1",
    # the reserve list of each row of Annexure-I on /institutions, in the order of the marks, without them (1.2.174)
    "hei.reserve_public": "1",
    # the reserve list itself, off since 1.2.198 (CICT, 17 November 2026: "remove the reserve list condition", "in console reserve
    # column should be removed"): the Console offers none, and the institutions that were on it became selected, once
    # (migrate.reserve_off_1117). Switched on in the Console, the button "Reserve list" and the column "Reserve" come back
    "hei.reserve_list": "0",
    # the selection of the Participating Institutions by the Nodal Institutions, off since 1.2.201 (CICT, 17 November 2026: "The
    # committee will only select the student. so every institute is registered not selected"): every institution that registers
    # is a Participating Institution at once, and those that awaited the selection became so, once
    # (migrate.pending_registered_1117). Switched on in the Console, the selection is as it was
    "hei.select_step": "0",
    # an institution is selected, or put on the reserve list, only once its marks of Annexure-V are recorded (1.2.174); off since
    # 1.2.175, CICT, 12 November 2026: "marks will be added later stage"
    "hei.marks_first": "0",
    # the State/UT pages for the registration of institutions, /join (1.2.142)
    "join.on": "1",
    # the Nodal Officer of each Nodal HEI, with the contact details given for the account, on the public pages (1.2.70)
    "nodal.officers_public": "1",
    # the D.O. letter of 9 October 2026 (1.2.43): registration by the institutions' links; their online assessment
    "reg.by_institution": "1",
    "camp.on": "1",
    "camp.from": "2026-10-22",
    # the assessment by 23 November since the Ministry's revision of 10 November 2026 (1.2.172); by 27 November since 1.2.209
    "camp.to": "2026-11-27",
    "camp.show_score": "1",
    # the reminders to the participating institutions that are behind (1.2.52, kts/progress.py)
    "remind.on": "1",
    # the day before the last day of the assessment, that day, and the day of the nomination (1.2.172: 22, 23, 24 November)
    "remind.test_by": "2026-11-22",
    "remind.select_by": "2026-11-23",
    "remind.register_by": "2026-11-24",
    # the practice test for students (1.2.54, kts/practice.py)
    "practice.on": "1",
    "practice.questions": "10",
    "practice.minutes": "6",
    # the Thirukkural study companion (1.2.119, kts/companion.py)
    "companion.on": "1",
    "hei.orientation": "",
    # the sender of mails (kts/mailq.py, 1.2.35): below the 2,000 mails a day of a Google Workspace account
    "mail.daily_limit": "1800",
    "mail.per_minute": "30",
    "mail.paused": "0",
    # while sending is paused, the mails of the nomination that still hold and the mail that tells a student that the application
    # is verified go all the same, within the limits (kts/mailq.py passing, 1.2.242; CICT, 29 November 2026: "make the release for
    # nomination mails and other required mails"); '0': they wait with the others
    "mail.pause_pass": "1",
    # the sign-in codes mailed to the participating institutions (kts/campus.py). Off since 1.2.216 (CICT, 26 November 2026: "i want
    # sign-in codes stopped"; "only sign in code for the nodal officers should go"): an institution signs in with the e-mail address
    # and the coordinator's mobile number of its registration, and no mail is sent; "1" brings the mailed code back
    "inst.code_mail": "0",
    # the count of visitors in the footer of every page (1.2.31)
    "site.visitors": "1",
    "quiz.max_players": "200",
    "stats.public": "1",
    # the home page (1.2.146): "Find your next step" (the hub of 1.2.140) and the video of the launch of the portal (1.2.69),
    # hidden; '1' shows them again
    "home.hub": "0",
    "home.launch_video": "0",
    # the students' registration on the public pages (1.2.147): hidden - the students are selected through the institutions;
    # /register and /status work either way (for the links sent to the students selected); '1' shows it all again
    "reg.public": "0",
    # the seminars and workshops of CICT on the public pages (1.2.151): hidden; the page /seminars-workshops works either way;
    # '1' shows them again
    "events.public": "0",
    # "Institution-level assessment" in the menu and the footer's quick links (1.2.156, the user, 4 November 2026: "Hide -
    # Institution-level assessment menu items"): hidden; the page /examination works either way; '1' shows them again
    "menu.assessment": "0",
    # CICT's central online test in the schedule and the upcoming events (1.2.152): left out ("Should remove the content ... Central
    # Online Test", CICT, 4 November 2026); '1' puts it back
    "schedule.central_test": "0",
    # the nomination by the Participating Institutions (1.2.154): the personal registration link of the student a Participating
    # Institution has selected opens the form up to reg.end, even while the students' own registration is off; '0' closes it
    "nominate.open": "1",
    # the institutions on the lists of the Nodal Officers (the section "List of selected institutions given by the Nodal Officers" of
    # /institutions) assess their students and nominate one up to this moment, IST, 'YYYY-MM-DDTHH:MM' (1.2.236; CICT, 28 November
    # 2026: "can nominate the students for 3 days from now onwards"; "1 Dec 2026, 5:00 PM"); empty: no such time (heis.listed_open).
    # Extended to 5 December 2026, 5:00 PM (1.2.251; CICT, 1 December 2026: "Extend"), once on a database of before
    # (migrate.listed_until_1205); to 10 December 2026, 5:00 PM (1.2.262; CICT, 7 December 2026: "extend the date to 10 December 2026
    # at 5.00 pm"), once on a database of before (migrate.listed_until_1210); to 11 December 2026, 5:00 PM (1.2.272; CICT, 10 December
    # 2026: "extend to 11 December 2026, 5:00 PM"), once on a database of before (migrate.listed_until_1211); to 15 December 2026,
    # 5:00 PM (1.2.275; CICT, 11 December 2026: "extend the date of Nomination from the Nodal list is 15 Dec 2026"), once on a
    # database of before (migrate.listed_until_1215); to 31 December 2026, 5:00 PM (1.2.285; CICT, 23 December 2026: "extend the date
    # of Nomination from the Nodal list is 31 Dec 2026"), once on a database of before (migrate.listed_until_1231)
    "nominate.listed_until": "2026-12-31T17:00",
    # the days for which the newest circular of the Ministry carries a blinking NEW on the home page (1.2.152); 0: never
    "circular.new_days": "30",
    # the newest circular of the Ministry, with its PDF, first in the circular band of the home page (1.2.162, the user, 5 November
    # 2026: "hide: D.O. letter of the Ministry of Education, 31 October 2026"): hidden; the notice stays under Notices; '1' shows it
    "home.circular": "0",
    # the press release of the Ministry of Education of 27 November 2026 (PIB: the Vice-President to inaugurate KTS 5.0) in a band
    # at the top of the home page (1.2.232; CICT, 27 November 2026: "Link on the Home page"); '0' takes it off. Off since 1.2.248
    # (CICT, 30 November 2026: "from home to take it news"): the release stays on "KTS 5.0 in the news"; switched off once on a
    # database of before (migrate.pib_off_1130), '1' in the Console shows the band again
    "home.pib": "0",
    # the live stream of the inauguration of KTS 5.0 on YouTube in a band at the top of the home page, up to 28 November 2026, 6:00 PM
    # (1.2.233; CICT, 28 November 2026: "give a link on the home page LIVE: Inauguration of Kashi Tamil Sangamam 5.0"); '0' takes it off
    "home.live": "1",
    # the photographs of the release of the Thirukkural in 50 languages at the inauguration of KTS 5.0 on the home page, with CICT's
    # caption (1.2.238; CICT, 28 November 2026: "Paste in picture on the Home page with caption"); '0' takes it off
    "home.photo": "1",
    # the photographs of the valedictory function of KTS 5.0 (12 December 2026) on the home page, above those of the inauguration,
    # with CICT's words (1.2.279; CICT, 15 December 2026: "put two important photos on the home page"); '0' takes them off
    "home.closing": "1",
    # the post of the Hon'ble Prime Minister on X of 28 November 2026 on the commencement of KTS 5.0, one small line on the home page
    # (1.2.240; CICT, 29 November 2026: "add the tweet at the Home page. very small"); '0' takes it off
    "home.pm_post": "1",
    # the speech of the Hon'ble Prime Minister on KTS 5.0, a short on YouTube (Dinamalar, 6 December 2026), one small line under
    # it (1.2.264; CICT, 7 December 2026: "Prime Minister's Speech on KTS 5.0 give link on the home page"); '0' takes it off
    "home.pm_speech": "1",
    # the figures CICT asked to hide on 7 November 2026 ("Hide the above said two graphs"): the card "Institutions registered"
    # (with today and the last 7 days) of At a glance on /institutions, and on the home page too (1.2.165: "at home page hide 258
    # Institutions registered"), and the ring "Participating Institutions under a Nodal Officer" on /nodal-institutions (1.2.164);
    # '1' shows each again. Since 1.2.168 (10 November 2026: "hide institutions registered", "Everywhere public") the number of
    # institutions registered is on no public page while institutions.registered is '0': /progress and its JSON, /institutions,
    # /dashboard, /join, /my-college; the Console keeps every figure
    "institutions.registered": "0",
    "nodal.covered": "0",
    # the card "Yet to nominate a Nodal Officer" and the button "Download the one-page report (Word)" of the page of the Nodal
    # Institutions, hidden (1.2.195; CICT, 16 November 2026)
    "nodal.pending": "0",
    "nodal.report": "0",
    # the selection, the assessment and the nomination in the Key dates, with the heading "Registration and selection", hidden
    # (1.2.205; CICT, 18 November 2026)
    "kd.select_rows": "0",
    # the public dashboard KTS 5.0 by State/UT (1.2.122, kts/dashboard.py)
    "dashboard.public": "1",
    # its student delegates by name, once verified (1.2.124)
    "dashboard.names": "1",
    # "Marks recorded: N of M" for each State/UT: the institutions selected or on the reserve list whose marks of Annexure-V
    # are recorded (1.2.175; CICT, 12 November 2026); off since 1.2.191 (CICT, 16 November 2026: "hide all the marks"), and
    # switched off once on a database of before (migrate.marks_off_1116)
    "dashboard.marks": "0",
    # hidden since 1.2.189 (CICT, 16 November 2026, of the dashboard and of /progress: "hide this one", "hide this portion", "hide
    # all the percentage calculations"); '1' shows each again. The figures of the institutions' online assessment: the students who
    # took an institution's online test (the card and the column of the dashboard) and the institutions assessing their students
    # online (the ring and the stage of /progress), with their keys of /progress.json;
    "figures.assessment": "0",
    # the table "The figures of each State/UT" of the dashboard;
    "dashboard.table": "0",
    # and the percentages: the rings and the percentages of the stages of /progress (the numbers stay), the scale under the map of
    # the dashboard; since 1.2.192 also the ring, "N of 1,000" and the percentages of the types of institution of /institutions
    # and the rings of /nodal-institutions
    "figures.percent": "0",
    # the card "From registration to verification" of /progress (1.2.190; CICT, 16 November 2026, of "72 Student selected on merit"
    # and "354 Participating Institutions yet to select their student": "hide the card"): its stages and the line of the
    # institutions yet to select their student, with their keys of /progress.json; '1' shows it again
    "progress.flow": "0",
    "site.draft_note_on": "1",
    "home.pm_on": "1",
    "home.pm_quote": "Kashi Tamil Sangamam furthers the spirit of \u2018Ek Bharat, Shreshtha Bharat\u2019.",
    "home.pm_quote_by": "Hon\u2019ble Prime Minister Shri Narendra Modi",
    "home.pm_caption": "Hon\u2019ble Prime Minister Shri Narendra Modi presenting the Russian translation of the Thirukkural to the President of Russia, Mr Vladimir Putin, at the BRICS Summit 2026, Bharat Mandapam, New Delhi.",
}


# Defaults of earlier versions. A database that still holds one of them, unchanged by the
# administrator, receives the present default when the portal starts.
RETIRED_DEFAULTS = {
    # the banner up to 1.2.47: one student from every participating institution since the D.O. letter of 9 October 2026
    "site.banner": ["Applications for KTS 5.0 — Thirukkural Payilvom are open. One student from every college in India."],
    "contact.email": ["kts5@cict.in"],
    "contact.phone": ["+91-44-2254 2781"],
    "contact.address": ["Central Institute of Classical Tamil, 40 Institutional Area, Taramani, Chennai 600 113"],
    # the pattern of the test up to version 1.1.0: 25 questions of 4 marks, now 50 of 2 (100 marks either way)
    "exam.questions": ["25"],
    "exam.marks_per_q": ["4"],
    # the dates up to version 1.1.4, before the timeline of the programme was fixed, and those of the
    # timeline up to 1.2.31 (registration 10-16 October, test 19 October), moved by the timeline of
    # 8 October 2026 (registration 15-21 October, test 22 October)
    "reg.start": ["2026-09-25", "2026-10-10", "2026-10-15", "2026-10-14"],
    "reg.end": ["2026-11-15", "2026-10-16", "2026-10-21", "2026-10-22", "2026-10-29", "2026-11-20", "2026-11-24"],   # 24: up to 1.2.208
    "exam.date": ["2026-11-29", "2026-10-19", "2026-10-22"],
    "letter.date": ["2026-10-22", "2026-10-25", "2026-11-01"],
    "internship.start": ["2026-10-23", "2026-10-26", "2026-11-02", "2026-12-12"],
    # the test begins at 11:30 (8 October 2026); the window still closes at 12:00
    "exam.start_time": ["11:00"],
    # the D.O. letter of 9 October 2026 (1.2.43): the institutions register their students by 22 October, the Nodal
    # Officers verify until the consolidation, no central test, no cap on the institutions of a State/UT
    "verify.end": ["2026-10-21", "2026-10-24", "2026-10-31"],
    "hei.max_per_state": ["50"],
    # the online orientation has two lectures, not ten (14 October 2026)
    "orientation.note": ["Language-wise online orientation sessions (10 lectures + 20-minute live Q&A) will be scheduled after the merit list is published.",
                         "Language-wise online orientation sessions (2 lectures + 20-minute live Q&A) will be scheduled after the merit list is published."],
    # the launch of 14 October 2026 was postponed; the Hon'ble Minister of Education launched the portal and its registration
    # on 22 October 2026 (1.2.95): registration 22-29 October, and every later date a week on
    "launch.at": ["2026-10-14T17:00"],
    "launch.until": ["2026-10-22"],
    "hei.end": ["2026-10-21", "2026-10-29", "2026-11-10", "2026-11-15", "2026-11-18",       # 18 November up to 1.2.202
                "2026-11-21"],                                                              # 21 November up to 1.2.208
    "hei.select_end": ["2026-11-15", "2026-11-17", "2026-11-19"],                           # 19 November up to 1.2.202
    "orientation.by": ["2026-12-10"],
    "camp.from": ["2026-10-15"],
    "camp.to": ["2026-10-21", "2026-10-29", "2026-11-20", "2026-11-19", "2026-11-23"],   # 23 November up to 1.2.208
    # the reminders: one key each (the second of a pair written twice up to 1.2.171 had hidden the first); the days of the
    # letter of 31 October 2026 moved by the Ministry's revision of 10 November (1.2.172)
    "remind.test_by": ["2026-10-17", "2026-10-24", "2026-11-16", "2026-11-18"],
    "remind.select_by": ["2026-10-20", "2026-10-27", "2026-11-18", "2026-11-19"],
    "remind.register_by": ["2026-10-21", "2026-10-28", "2026-11-19", "2026-11-20"],
    "papers.due": ["2026-11-05", "2026-11-12", "2027-01-11"],
    "present.due": ["2026-11-15", "2026-11-22", "2027-01-11"],
}

# The dates of the revised D.O. letter of the Ministry of Education (26 October 2026, Annexure-III): put in once over the values
# of each database, also where CICT had set others in the Console; changed in the Console afterwards, they stay so
REVISED_DO_DATES = ("hei.end", "hei.select_end", "camp.to", "reg.end", "verify.end", "letter.date", "internship.start",
                    "papers.due", "present.due", "remind.test_by", "remind.select_by", "remind.register_by")

# The dates of the D.O. letter of 31 October 2026 (Annexure-III D, 1.2.133): put in once over the values of each database, as
# those of 26 October were; changed in the Console afterwards, they stay so
REVISED_DO2_DATES = ("hei.end", "hei.select_end", "camp.to", "internship.start", "papers.due", "present.due",
                     "remind.test_by", "remind.select_by", "remind.register_by", "orientation.by")

# The days of the central online test (1.2.120): put in once over the values of each database, as the dates of the revised
# D.O. letter; changed in the Console afterwards, they stay so
EXAM_DAYS = ("exam.date", "exam.date_to", "exam.start_time", "exam.end_time", "exam.open")

# Titles of the events of data/timeline.json as earlier versions put them in, by the key of the event: an event
# that still holds one receives the present title, so that the schedule keeps finding its translation.
RETIRED_EVENT_TITLES = {
    "selection": ["Selection of the 1,000 students", "Consolidation of the selected students by CICT, with State-wise and language-wise representation"],
    "letters": ["Issue of confirmation letters"],
    "live": ["Live sessions: 20 question-and-answer sessions", "Live online orientation with an interactive question-and-answer session"],
    # the revised D.O. letter (26 October 2026)
    "assess": ["Completion of the institution-level assessments: each institution selects one student on merit",
               "Last date for the assessment of interested students by each selected Participating Institution"],      # without "selected" since 1.2.202
    # the D.O. letter of 31 October 2026 has no preliminary list of institutions (1.2.155)
    "hei_list": ["Nodal Institutions furnish the details of their Nodal Officer and the preliminary list of institutions"],
    "internship": ["Commencement of the one-month internship and research period"],
    "papers": ["Submission of research papers"],
    # no reserve list since 1.2.198 (CICT, 17 November 2026)
    "hei_select": ["Scrutiny and selection of the Participating Institutions by the Nodal Institutions, with a reserve list"],
}

# Days of the events of data/timeline.json as earlier versions put them in, by the key of the event:
# (starts_at, ends_at). An event that still holds them receives the days of the present file; an event
# moved in the console is left alone. The timeline of 8 October 2026 moved these three.
RETIRED_EVENT_DAYS = {
    "selection": [("2026-10-20T00:00", "2026-10-21T00:00"), ("2026-10-23T00:00", "2026-10-24T00:00")],
    # the Nationwide Students' Engagement Programme: 15 October 2026 onwards, no longer until 15 November (1.2.81)
    "engage": [("2026-10-15T00:00", "2026-11-15T00:00")],
    "letters": [("2026-10-22T00:00", None), ("2026-10-25T00:00", None)],
    "internship": [("2026-10-23T00:00", None), ("2026-10-26T00:00", None)],
    # the launch of 22 October 2026 (1.2.95): the assessment, the selection and every step after it a week on (the second
    # days of selection, letters and internship above, and these)
    "assess": [("2026-10-21T00:00", None)],
    "live": [("2026-10-26T00:00", None)],
    "papers": [("2026-11-05T00:00", None)],
    "forward": [("2026-11-06T00:00", None)],
    "eval_start": [("2026-11-07T00:00", None)],
    "eval_end": [("2026-11-12T00:00", None)],
    "booklet": [("2026-11-13T00:00", "2026-11-16T00:00")],
    "present": [("2026-11-15T00:00", None)],
    "printed": [("2026-11-20T00:00", None)],
}
# The D.O. letter of the Ministry of Education of 31 October 2026, pinned among the notices and circulars with the letter itself
# (data/notices/, 1.2.133): the title and the body of the notice, put in once for each database as the circular is
# The Ministry's extension of the registration deadline and revised timeline (e-mail of the Department of Higher Education of
# 10 November 2026 to the Nodal Universities and CICT, 1.2.172): a pinned notice with its text, put in once for each database
EXT_NOTICE = (
    "Extension of the registration deadline and revised timeline: Ministry of Education, 10 November 2026",
    "\n".join([
        "Following the virtual meeting of 10 November 2026 with the 31 Nodal Universities and CICT, chaired by the Additional "
        "Secretary (TEL), the Ministry of Education, Government of India (Department of Higher Education), has extended the last "
        "date for the registration of institutions on this portal from 15 November 2026 to 18 November 2026, and revised the "
        "timeline at Annexure-III of the D.O. letter No. 16-2/2026-Skt.I (Pt.) of 31 October 2026:",
        "",
        "• Registration of institutions on kts.cict.in and outreach: up to 18 November 2026 (earlier 15 November).",
        "• Scrutiny and selection of the Participating Institutions by the Nodal Institutions (Annexure-I numbers, SOP at "
        "Annexure-V, reserve list): 19 November 2026 (earlier 16–17 November).",
        "• Assessment of the interested students: by 23 November 2026 (earlier 19 November).",
        "• Nomination of one student per institution on the portal: 24 November 2026 (earlier 20 November).",
        "",
        "Unchanged: the inaugural function of KTS 5.0 on 28 November and the valedictory function on 12 December 2026 (virtual "
        "joining); the academic orientation and access to the study material by 14 December 2026; the one-month research and "
        "academic engagement from 15 December 2026 to 14 January 2027, with the submission of the article/research note, the "
        "activity report and the supporting records by 14 January 2027 and the stipend of Rs. 10,000 through DBT after "
        "verification; the academic review, compilation and recognition as notified by CICT.",
        "",
        "The Nodal Universities give wide publicity to the extended deadline among the higher educational institutions of their "
        "State/UT, complete the scrutiny and selection in accordance with the SOP within the revised timeline, and furnish the "
        "final list of selected institutions in the format at Annexure-II and the details of the State/UT Nodal Officer, if not "
        "already shared.",
        "",
        "For any clarification: Dr. R. Bhuvaneshwari, Registrar, Central Institute of Classical Tamil, Chennai "
        "(registrar@cict.in, mobile 9790325518 / 9965734497).",
    ]),
)
# the line above the timeline of the letter of 31 October: that the Ministry has revised it since (1.2.189), and as it read before
DO_TIMELINE_LINE = ("Annexure-III, the timeline of this letter, which the Ministry has revised since (registration of institutions up to "
                    "18 November 2026, selection on 19 November, assessment by 23 November, nomination on 24 November: the D.O. letter "
                    "of 13 November 2026, among these notices):")
DO_TIMELINE_LINE_1189 = "Annexure-III, the revised timeline:"
DO_NOTICE = (
    "D.O. letter of the Ministry of Education, 31 October 2026: Students' Engagement Programme under KTS 5.0 (revised Annexure-I and timeline)",
    "\n".join([
        "D.O. No. 16-2/2026-Skt.I (Pt.) of 31 October 2026 from the Additional Secretary, Department of Higher Education, Ministry of "
        "Education, to the Vice-Chancellors/Directors of the Nodal Higher Educational Institutions, revising the letter of 9 October "
        "2026 on the nationwide Students' Engagement Programme of Kashi Tamil Sangamam 5.0 (28 November – 12 December 2026). The "
        "letter with its annexures is attached.",
        "",
        "Annexure-I: the State/UT-wise list of the Nodal Higher Educational Institutions and the final number of Participating "
        "Institutions to be selected by each, 1,000 in all. Registration is open to institutions without any State/UT-wise ceiling; "
        "registration does not by itself confer selection.",
        "",
        DO_TIMELINE_LINE,
        "• Up to 15 November 2026: registration of interested institutions on this portal; wide outreach by the Nodal Institutions.",
        "• 16–17 November 2026: scrutiny and selection of the Participating Institutions by the Nodal Institutions, as per "
        "Annexure-I, with a reserve list (SOP at Annexure-V).",
        "• By 19 November 2026: each selected Participating Institution completes the assessment of its interested students.",
        "• 20 November 2026: each Participating Institution nominates one student on merit through this portal.",
        "• 28 November 2026: inaugural function of KTS 5.0; 12 December 2026: valedictory function. All Nodal Institutions, "
        "Participating Institutions and nominated students join virtually; the link will be communicated separately.",
        "• By 14 December 2026: academic orientation by CICT and access to the study material and educational videos.",
        "• 15 December 2026 – 14 January 2027: the one-month research and academic engagement: structured study, an original "
        "article/research note of four to five pages under a Faculty Supervisor/Guide, and a one-hour presentation at the "
        "institution, recorded; the institution submits the video recording of the presentation to CICT.",
        "• By 14 January 2027: submission of the article/research note, the activity report and the supporting records.",
        "",
        "Each eligible selected student is entitled to a stipend of Rs. 10,000, disbursed through Direct Benefit Transfer after "
        "verification of the prescribed outputs and validation of the student's bank account details by the Participating "
        "Institution through this portal.",
        "",
        "For any clarification: Dr. R. Bhuvaneshwari, Registrar, Central Institute of Classical Tamil (CICT), Chennai, "
        "registrar@cict.in, mobile 9790325518 / 9965734497.",
    ]),
)
DO_NOTICE_FILE = "notices/KTS5-DO-letter-31-October-2026.pdf"
# The D.O. letter of the Ministry of Education of 13 November 2026 to the Secretaries in charge of Higher Education of the States and
# Union Territories, with the revised timeline as its annexure (1.2.189; CICT, 16 November 2026: "check the dates and change. Pin the
# do letter"): pinned among the notices and circulars with the letter itself. Every day of its annexure is the day the portal has
# had since the Ministry's e-mail of 10 November (1.2.171, 1.2.172): tests/test_do_13nov_1116.py holds them against each other.
DO13_NOTICE = (
    "D.O. letter of the Ministry of Education, 13 November 2026: Students' Engagement Programme under KTS 5.0 (revised timeline)",
    "\n".join([
        "D.O. No. 16-2/2026-Skt.I (Pt.) of 13 November 2026 from the Additional Secretary, Department of Higher Education, Ministry of "
        "Education, to the Secretaries in charge of Higher Education of the States and Union Territories, with copies to the Director "
        "of CICT and the Vice-Chancellors/Directors of the Nodal Institutions, on the nationwide Students' Engagement Programme of "
        "Kashi Tamil Sangamam 5.0 (28 November – 12 December 2026, Varanasi; theme: Thirukkural Payilvom – Thirukkural Abhyas Karen). "
        "The letter with its annexure is attached.",
        "",
        "The letter requests the States and Union Territories to advise all their higher educational institutions to register on this "
        "portal (kts.cict.in) by 18 November 2026 and to ensure the participation of their students.",
        "",
        "Under the programme, 1,000 internships are awarded to students of 1,000 selected participating higher educational "
        "institutions for studying the Thirukkural in a language known to them, one student from each selected institution, each "
        "with a stipend of Rs. 10,000; these students take part in the inaugural and valedictory functions through virtual mode. "
        "All other students can take part in an online quiz on the Thirukkural on the MyGov portal (mygov.in). The study and "
        "resource materials, in text and audio-visual formats, are on this portal in all 22 scheduled Indian languages and in English.",
        "",
        "Annexure, the revised timeline:",
        "• 18 November 2026: registration of institutions on kts.cict.in and outreach.",
        "• 19 November 2026: scrutiny and selection of the Participating Institutions.",
        "• 23 November 2026: assessment of the interested students.",
        "• 24 November 2026: nomination of one student per institution on the CICT portal.",
        "• 28 November 2026: inaugural function of KTS 5.0 (virtual joining).",
        "• 12 December 2026: valedictory function of KTS 5.0 (virtual joining).",
        "• 14 December 2026: academic orientation and access to the study material.",
        "• 15 December 2026: commencement of the one-month research and academic engagement.",
        "• 15 December 2026 – 14 January 2027: preparation of the article/research note and the one-hour presentation.",
        "• 14 January 2027: submission of the article/research note, the activity report and the supporting records; stipend "
        "(Rs. 10,000) through DBT after verification.",
        "• Academic review, compilation and recognition: as notified by CICT.",
        "",
        "For any clarification: Dr. R. Bhuvaneshwari, Registrar, Central Institute of Classical Tamil (CICT), Chennai, "
        "registrar@cict.in, mobile 9790325518 / 9965734497.",
    ]),
)
DO13_NOTICE_FILE = "notices/KTS5-DO-letter-13-November-2026.pdf"
# The circular of the All India Council for Technical Education of 13 November 2026 to the technical universities and the
# AICTE-approved institutions (1.2.197; CICT, 17 November 2026, with the circular: "pin the letter"): pinned among the notices and
# circulars with the circular itself. Its days are the days of the portal (tests/test_aicte_13nov_1117.py); the D.O. letter of
# 31 October that it encloses gives that letter's own days, and the notice says so.
AICTE13_NOTICE = (
    "Circular of AICTE, 13 November 2026: registration and student participation in Kashi Tamil Sangamam 5.0",
    "\n".join([
        "F. No. AICTE/P&AP/Misc/2026 of 13 November 2026 from the Member Secretary, All India Council for Technical Education "
        "(AICTE), to the Vice-Chancellors of the Technical Universities and the Principals/Directors of the AICTE-approved higher "
        "educational institutions, on registration and student participation in Kashi Tamil Sangamam 5.0 (28 November – 12 December "
        "2026; theme: Thirukkural Payilvom – Thirukkural Abhyas Karen – Let's Learn the Thirukkural). The circular with its "
        "enclosures is attached.",
        "",
        "The circular encourages all interested AICTE-approved higher educational institutions to register on this portal "
        "(kts.cict.in) at the earliest, and preferably well before the last date of registration, 18 November 2026, and requests "
        "them to accord top priority to the matter. It notes that:",
        "• registration is open to all interested higher educational institutions; the Nodal Higher Educational Institution of the "
        "State/UT scrutinises and selects the Participating Institutions against the prescribed allocation, under the notified "
        "Standard Operating Procedure, and registration does not automatically guarantee selection;",
        "• each selected Participating Institution invites its interested students and assesses, fairly and transparently, their "
        "interest in and understanding of the Thirukkural, by 23 November 2026;",
        "• each selected Participating Institution nominates one student on merit through this portal by 24 November 2026;",
        "• the prescribed study resources, in text and audio-visual formats, are available in the 22 scheduled Indian languages, "
        "including Tamil and Hindi, and in English;",
        "• the one-month research and academic engagement runs from 15 December 2026 to 14 January 2027: the selected students "
        "prepare an original article/research note of 4–5 pages under faculty guidance and deliver a one-hour presentation/lecture "
        "at their institutions;",
        "• eligible selected students are entitled to a stipend of Rs. 10,000, subject to fulfilment of the programme requirements "
        "and validation of the bank account details.",
        "",
        "The institutions are requested to register in time on the portal; to encourage students of all faculties and departments "
        "to take part, with particular emphasis on students of diverse Indian language backgrounds; to spread the information "
        "through their websites, social media, notice boards and student groups; and to facilitate the assessment and the "
        "nomination of the students within the timeline, wherever selected as Participating Institutions.",
        "",
        "Enclosed with the circular: the D.O. letter of 31 October 2026 of the Department of Higher Education, Ministry of "
        "Education, with its Annexures I to V; the revised timeline; and a publicity creative for KTS 5.0. The D.O. letter of "
        "31 October gives that letter's own days (nomination by 20 November 2026), which the Ministry has revised since: the days "
        "in force are those of the circular and of the revised timeline (registration of institutions up to 18 November, "
        "selection by 19 November, assessment by 23 November, nomination by 24 November 2026).",
        "",
        "For any clarification: Dr. R. Bhuvaneshwari, Registrar, Central Institute of Classical Tamil (CICT), Chennai, "
        "registrar@cict.in, mobile 9790325518 / 9965734497.",
    ]),
)
AICTE13_NOTICE_FILE = "notices/KTS5-AICTE-circular-13-November-2026.pdf"
# The registration of institutions extended to 21 November 2026 (1.2.203), as a notice of its own, pinned (1.2.204; CICT,
# 18 November 2026, offered such a notice: "do"; "It is the ministry who told the extension"). Its days are the days of the
# portal (tests/test_ext_21nov_1118.py).
# The registration of institutions, the assessment and the nomination extended to 27 November 2026 (1.2.209), as a notice of its
# own, pinned (1.2.210; CICT, 22 November 2026: "add a pinned notice for the extension to 27 November"; who extended: "Ministry of
# Education"). Its days are the days of the portal (tests/test_ext_27nov_1122.py).
# The Kashi Tamil Sangamam 5.0 Quiz on Thirukkural of MyGov, as a notice of its own, pinned (1.2.213; CICT, 24 November 2026, with
# the poster of the Ministry of Education and MyGov: "add this" - "Pinned notice"). Its words are those of the quiz page of MyGov.
# Since 1.2.256 (CICT, 2 December 2026, with the link: "remove old and add this on the home page" - "gallery and news as well") the
# quiz is at a page of its own in 12 languages (1 December 2026 - 14 January 2027). MYGOV_QUIZ_URL is the link that CICT sent, that
# page in English: the notice leads to it. mygov_quiz_url(lang) is the same page in the language of the reader where MyGov has it.
# MYGOV_QUIZ_URL_1124 is the page of before (24 November, in English only), to which the notice led up to 1.2.255, and
# MYGOV_QUIZ_POSTER_1124 the poster of that day in the Gallery, which names the days of then.
MYGOV_QUIZ_URL_1124 = "https://quiz.mygov.in/quiz/kashi-tamil-sangamam-5-0-quiz-on-thirukkural/"
MYGOV_QUIZ_POSTER_1124 = "kts5-moe-mygov-quiz-thirukkural.webp"
MYGOV_QUIZ_PAGE = "https://quiz.mygov.in/quiz/kashi-tamil-sangamam-5-0/"
MYGOV_QUIZ_URL = MYGOV_QUIZ_PAGE + "?lang=English#scroll-quiz"
# the languages of the quiz as its page names them ("Choose your Language"), by the code of the portal
MYGOV_QUIZ_LANGS = {"en": "English", "hi": "Hindi", "as": "Assamese", "bn": "Bengali", "gu": "Gujarati", "kn": "Kannada", "ta": "Tamil",
                    "te": "Telugu", "ml": "Malayalam", "pa": "Punjabi", "mr": "Marathi", "or": "Odia"}


def mygov_quiz_url(lang):
    """The page of the quiz in the language of the reader where MyGov has it, in English otherwise (1.2.256)."""
    return f"{MYGOV_QUIZ_PAGE}?lang={MYGOV_QUIZ_LANGS.get(lang, 'English')}#scroll-quiz"


def mygov_quiz_links():
    """The 12 languages of the quiz, each with its page, in the order of MyGov (1.2.256; CICT: "I want 12 languages mentioned")."""
    return [{"code": code, "name": name, "url": mygov_quiz_url(code)} for code, name in MYGOV_QUIZ_LANGS.items()]


# The list of the Nodal Officer of Jammu and Kashmir (Central University of Jammu, which is the Nodal Institution of Ladakh too),
# "KTS Institutions Selected Details", 26 November 2026: the references of its 46 institutions, 42 of Jammu and Kashmir and 4 of
# Ladakh (1.2.218). The institutions of the two UTs registered up to JK_LIST_UNTIL and not on it are declined once (init_db).
JK_SELECTED_1126 = frozenset((
    "KTS5-HEI-00479", "KTS5-HEI-05556", "KTS5-HEI-06827", "KTS5-HEI-07058", "KTS5-HEI-07071", "KTS5-HEI-07305", "KTS5-HEI-07306", "KTS5-HEI-07310",
    "KTS5-HEI-07320", "KTS5-HEI-07323", "KTS5-HEI-07408", "KTS5-HEI-07435", "KTS5-HEI-08098", "KTS5-HEI-08101", "KTS5-HEI-08109", "KTS5-HEI-08112",
    "KTS5-HEI-08117", "KTS5-HEI-08122", "KTS5-HEI-08128", "KTS5-HEI-08133", "KTS5-HEI-08134", "KTS5-HEI-08136", "KTS5-HEI-08141", "KTS5-HEI-08148",
    "KTS5-HEI-08151", "KTS5-HEI-08158", "KTS5-HEI-08160", "KTS5-HEI-08161", "KTS5-HEI-08162", "KTS5-HEI-08170", "KTS5-HEI-08174", "KTS5-HEI-08181",
    "KTS5-HEI-08195", "KTS5-HEI-08197", "KTS5-HEI-08198", "KTS5-HEI-08212", "KTS5-HEI-08218", "KTS5-HEI-08236", "KTS5-HEI-08249", "KTS5-HEI-08250",
    "KTS5-HEI-08420", "KTS5-HEI-08427", "KTS5-HEI-08493", "KTS5-HEI-08521", "KTS5-HEI-08585", "KTS5-HEI-08691"))
JK_LIST_UNTIL = "2026-11-26T08:30:00+00:00"      # 2:00 PM IST, when CICT sent the list
JK_LIST_NOTE = ("Not among the 46 institutions of the list of the Nodal Institution of Jammu and Kashmir and Ladakh (Central University "
                "of Jammu), 26 November 2026")
# The lists of the Nodal Institutions of other States/UTs, 26 November 2026 (1.2.220): for each, its institutions by name, each with
# the Head's e-mail, the coordinator's e-mail and the coordinator's mobile that the list gives ("" where it gives none, or where
# nothing is to change). The institutions of the State/UT registered up to "until" and not on the list are declined once with the
# "note", and those on it take the details of the list (init_db). Puducherry: "This is the new list Puducherry. decline others. add
# the new list details" - the details: "E-mails and mobile". Andhra Pradesh: the portal's own Annexure-II of 22 November.
# Chhattisgarh: the list the Nodal Institution sent to CICT on 23 November.
NODAL_LISTS_1126 = (
    {"key": "py", "state": "Puducherry", "until": "2026-11-26T08:50:00+00:00",      # 2:20 PM IST, when CICT sent the list
     "note": "Not among the 5 institutions of the list of the Nodal Institution of Puducherry (Pondicherry University), 26 November 2026",
     "listed": (
         ("Perunthalaivar Kamarajar college of Education", "kandedu@gmail.com", "bavanig80@gmail.com", "9944267630"),
         ("Pondicherry University", "registrar@pondiuni.ac.in", "lakshmi.duttai@pondiuni.ac.in", "9944758909"),
         ("Perunthalaivar Kamarajar Arts College", "pkartscollege@gmail.com", "sivkmr.ji@gmail.com", "9159106424 / 9994477028"),
         ("IDHAYA COLLEGE OF ARTS AND SCIENCE FOR WOMEN", "idhayacollegepdy@gmail.com", "sripadma388@gmail.com", "9789688373"),
         ("Rashtriya Raksha University", "py.campusdirector@rru.ac.in", "tcro7.py@rru.ac.in", "9894881203 / 7550225772"))},
    {"key": "ap", "state": "Andhra Pradesh", "until": "2026-11-26T08:55:00+00:00",      # 2:25 PM IST, when CICT sent the list
     "note": "Not among the 17 institutions of the list of the Nodal Institution of Andhra Pradesh (Central University of Andhra Pradesh), 26 November 2026",
     "listed": (
         ("ACHARYA NAGARJUNA UNIVERSITY", "", "", ""),
         ("Audisankara University", "", "", ""),
         ("Central Tribal University of Andhra Pradesh", "", "", ""),
         ("Central Unibversity of Andhra Pradesh", "", "", ""),
         ("Dr RVR NRI Institute of Technology", "", "", ""),
         ("Gandhi Institute of Technology and Management Deemed to be University", "", "", ""),
         ("Godavari Global University", "", "", ""),
         ("Government College (A), Ananthapuramu", "", "", ""),
         ("IIITDM kurnool", "", "", ""),
         ("Krea University", "", "", ""),
         ("National Sanskrit University, Turupati", "", "", ""),
         ("Sarat Chandra Degree College", "", "", ""),
         ("SGT & JVB DEGREE COLLEGE(149)THULLUR", "", "", ""),
         ("Sri Gorantla Venkanna Oriental College", "", "", ""),
         ("Sri Sathya Sai Institute of Higher Learning", "", "", ""),
         ("SVJV SANSKRIT COLLEGE", "", "", ""),
         ("Vignan institute of engineering for women", "", "", ""))},
    {"key": "cg", "state": "Chhattisgarh", "until": "2026-11-26T09:00:00+00:00",      # 2:30 PM IST, when CICT sent the list
     "note": "Not among the 20 institutions of the list of the Nodal Institution of Chhattisgarh (Guru Ghasidas Vishwavidyalaya), 26 November 2026",
     "listed": (
         ("ACHARYA PANTH SHRI GRINDH MUNI NAAM SAHEB GOVT. P.G. COLLEGE, KAWARDHA DIST. KABIRDHAM (C.G.)", "", "", ""),
         ("Amity University Chhattisgarh", "", "", ""),
         ("Chaitanya Science and Arts College Autonomous Pamgarh", "", "", ""),
         ("DR. C. V. RAMAN UNIVERSITY", "", "", ""),
         ("Government V.Y.T. P.G. Autonomous College Durg", "", "", ""),
         ("GOVT BILASA GIRLS P G (AUTONOMOUS) COLLEGE BILASPUR CHHATTISGARH", "", "", ""),
         ("Govt Lahiri P.G. Collage", "", "", ""),
         ("Govt Model Residential Girls College Kondagaon C.G.", "", "", ""),
         ("Govt Rajmata Vijaya Raje Sindhiya Girls College Kawardha", "", "", ""),
         ("GOVT WWP GIRLS' PG COLLEGE DURG (C.G.)", "", "", ""),
         ("Govt. Arvind College Kirandul", "", "", ""),
         ("Govt. D.B. Girls' P. G. College, Raipur, C.G.", "", "", ""),
         ("Govt.N.P.G.College of Sciege Raipur", "", "", ""),
         ("Guru Ghasidas Vishwavidyalaya", "", "", ""),
         ("Hemchand Yadav Vishwavidyalaya Durg", "", "", ""),
         ("Kalinga University", "", "", ""),
         ("MATS University", "", "", ""),
         ("Naveen Govt college Mardapal", "", "", ""),
         ("Naveen Govt. Girls College Mungeli", "", "", ""),
         ("Shri Shankaracharya Professional University, Bhilai", "", "", ""))},
    {"key": "hp", "state": "Himachal Pradesh", "until": "2026-11-26T09:05:00+00:00",      # 2:35 PM IST, when CICT sent the list
     "note": "Not among the 19 institutions of the list of the Nodal Institution of Himachal Pradesh (Central University of Himachal Pradesh), 26 November 2026", "release": "release 1.2.221",
     "listed": (
         ("Career Point University, Hamirpur", "", "", ""),
         ("Central University of Himachal Pradesh", "", "", ""),
         ("Dronacharya College of Education Rait,Kangra HP", "", "", ""),
         ("Gorkashnath Govt college Nahan", "", "", ""),
         ("Government  Sanskrit College Sunder Nagar", "", "", ""),
         ("GOVERNMENT DEGREE COLLEGE MULTHAN (CHHOTA BHANGAL AREA)", "", "", ""),
         ("Govt College Chamba", "", "", ""),
         ("Govt. College Daulatpur Chowk", "", "", ""),
         ("Govt. College Dharamshala", "", "", ""),
         ("Govt. Degree College Ani at Haripur", "", "", ""),
         ("Govt. Degree College Salooni", "", "", ""),
         ("Govt. Degree College Shahpur", "", "", ""),
         ("GOVT. SANSKRIT COLLEGE CHAMBA", "", "", ""),
         ("Govt. Sanskrit College Dangar, Bilaspur H.P.", "", "", ""),
         ("Govt. Sanskrit College Tungesh", "", "", ""),
         ("Himachal Institute of Hotel Management Vidyanagar,Shahpur, Kangra", "", "", ""),
         ("IIT Mandi", "", "", ""),
         ("MAHARISHI MARKANDESHAWAR UNIVERSITY", "", "", ""),
         ("Sanatan dharam adarsh sanskrit college, Dohgi", "", "", ""))},
    {"key": "jh", "state": "Jharkhand", "until": "2026-11-26T09:30:00+00:00",      # 3:00 PM IST, when CICT sent the list
     "note": "Not among the 24 institutions of the list of the Nodal Institution of Jharkhand (Central University of Jharkhand), 26 November 2026", "release": "release 1.2.222",
     "match": {"Jharkhand state Open university": {"district": "RANCHI"}},
     "listed": (
         ("Central University of Jharkhand", "", "", ""),
         ("Indian Institute of Technology (Indian School of Mines), Dhanbad", "", "", ""),
         ("Kolhan University, Chaibasa", "", "", ""),
         ("Vinoba Bhave University", "", "", ""),
         ("Jamshedpur Women's University", "", "", ""),
         ("Dr. Shyama Prasad Mukherjee University, Ranchi", "", "", ""),
         ("SAHIBGANJ COLLEGE, SAHIBGANJ", "", "", ""),
         ("Amity University Jharkhand", "", "", ""),
         ("Binod Bihari Mahto Koyalanchal University", "", "", ""),
         ("Jharkhand state Open university", "", "", ""),
         ("Sarala Birla University, Ranchi, Jharkhand", "", "", ""),
         ("RAM KRISHNA DHARMARTH FOUNDATION(RKDF) UNIVERSITY", "", "", ""),
         ("INDIAN INSTITUTE OF INFORMATION TECHNOLOGY", "", "", ""),
         ("Santhal pargana college, Dumka", "", "", ""),
         ("Jharkhand Raksha Shakti University", "", "", ""),
         ("RANCHI UNIVERSITY", "", "", ""),
         ("National Institute of Advanced Manufacturing Technology", "", "", ""),
         ("Guru Gobind Singh Educational Society's Technical Campus", "", "", ""),
         ("JHARKHAND RAI UNIVERSITY", "", "", ""),
         ("GURU NANAK COLLEGE, DHANBAD", "", "", ""),
         ("Bindeshwari Dubey Awasiya Mahavidyalaya, Pichhri, Bermo, Bokaro", "", "", ""),
         ("Government Engineering College Godda", "", "", ""),
         ("KRISHNA BALLAV COLLEGE, BERMO", "", "", ""),
         ("Netaji Subhas University Jamshedpur", "", "", ""))},
    {"key": "mp", "state": "Madhya Pradesh", "until": "2026-11-26T09:40:00+00:00",      # 3:10 PM IST, when CICT sent the list
     "note": "Not among the 74 institutions of the list of the Nodal Institution of Madhya Pradesh (Dr. Harisingh Gour Vishwavidyalaya), 26 November 2026", "release": "release 1.2.222",
     "match": {"Devi Ahilya Vishwavidyalaya, Indore": {"aishe_code": "U-0270", "first": True}, "Dr Harisingh Gour University, Sagar, Madhya Pradesh": {"coord_email": "rvmuni.reddy@dhsgsu.edu.in", "first": True}, "Lakshmi Narain college of technology": {"itype": "Engineering college"}, "Government polytechnic College Shajapur": {"itype": "Engineering college"}},
     "listed": (
         ("Awadhesh Pratap Singh University", "", "", ""),
         ("Central Sanskrit University, Bhopal Campus", "", "", ""),
         ("Devi Ahilya Vishwavidyalaya, Indore", "", "", ""),
         ("Dr Harisingh Gour University, Sagar, Madhya Pradesh", "", "", ""),
         ("Dr. B.R. Ambadekar University of Social Sciences", "", "", ""),
         ("Dr. C V Raman University Khandwa", "", "", ""),
         ("Government Geetanjali Girls' P.G. Autonomous College Bhopal", "", "", ""),
         ("Government Holkar (Model, Autonomous) Science College Indore", "", "", ""),
         ("GOVERNMENT MAHARANI LAXMI BAI GIRLS PG AUTONOMOUS COLLEGE BHOPAL", "", "", ""),
         ("Government polytechnic College Shajapur", "", "", ""),
         ("GOVT M H COLLEGE OF HOME SCIENCE & SCIENCE FOR WOMEN AUTONOMOUS JABALPUR", "", "", ""),
         ("Govt MB Arts & Commerce, Autonomous collage", "", "", ""),
         ("Govt PG college Damoh", "", "", ""),
         ("Govt Rajnarayan Smriti College Waidhan Singrauli", "", "", ""),
         ("Govt. P.G.College Datia", "", "", ""),
         ("Govt. S.K. College Mauganj MP", "", "", ""),
         ("Govt.Auto.PG College Satna", "", "", ""),
         ("Govt.college Kurai", "", "", ""),
         ("Govt.college Lalbarra", "", "", ""),
         ("GOVT.VIVEKANAND MAHAVIDYALAYA MAIHAR .", "", "", ""),
         ("IES UNIVERSITY, BHOPAL", "", "", ""),
         ("Indian Institute of Science Education and Research, Bhopal", "", "", ""),
         ("Institute For Excellence In Higher Education, Bhopal", "", "", ""),
         ("JIWAJI UNIVERSITY, GWALIOR (MP)", "", "", ""),
         ("Krantivir Tatya Tope Vishwavidyalaya", "", "", ""),
         ("Lakshmi Narain college of technology", "", "", ""),
         ("Maharaja Chhatrasal Bundelkhand University, Chhatarpur (MP)", "", "", ""),
         ("Mahatma Gandhi Chitrakoot Gramodaya Vishwavidyalaya", "", "", ""),
         ("Mata Jijabai Govt. Girls P.G. College Indore", "", "", ""),
         ("National Institute of Design Madhya Pradesh", "", "", ""),
         ("Pandit S. N. Shukla University, Shahdol (Pandit Shambhu Nath Shukla University, Shahdol)", "", "", ""),
         ("PM College Of Excellence Rani Drugawati Govt P G College Mandla", "", "", ""),
         ("PMCOE Amar Shaheed Chandrashekhar Azad Government P.G.College, Niwari, District Niwari M.P.", "", "", ""),
         ("PMCOE B.K.S.N. GOVT COLLEGE SHAJAPUR", "", "", ""),
         ("PMCoE Chhatrasal Govt. P.G. College Panna (M.P.)", "", "", ""),
         ("PMCOE GOVENMENT NEHRU PG COLLEGE ASHOKNAGAR", "", "", ""),
         ("PMCoE Government Bapu College Nowgong", "", "", ""),
         ("PMCOE Government College, Vidisha", "", "", ""),
         ("PMCOE Govt Autonomous P.G. College Chhindwara", "", "", ""),
         ("PMCOE Govt Hamidia College Bhopal", "", "", ""),
         ("PMCOE Govt Madhav College Ujjain", "", "", ""),
         ("PMCOE GOVT NEHRU PG COLLEGE BURHAR", "", "", ""),
         ("PMCOE GOVT PG COLLEGE MORENA", "", "", ""),
         ("PMCOE GOVT PG COLLEGE RAJGARH", "", "", ""),
         ("PMCOE GOVT POST GRADUATE COLLEGE", "", "", ""),
         ("PMCOE Govt. College Umaria", "", "", ""),
         ("PMCOE GOVT. P.G. COLLEGE KHARGONE", "", "", ""),
         ("PMCOE GOVT. P.G. College Sheopur", "", "", ""),
         ("PMCOE Govt. PG. College Tikamgarh Madhya Pradesh", "", "", ""),
         ("PMCOE GOVT. SMSPG COLLEGE SHIVPURI M.P.", "", "", ""),
         ("PMCOE Govt.Nehru PG College Agar Malwa", "", "", ""),
         ("PMCOE Jaywanti Haksar Govt PG College Betul", "", "", ""),
         ("PMCOE Maharaja Bhoj Govt. P. G. College Dhar", "", "", ""),
         ("PMCOE MJS GOVT PG COLLEGE BHIND", "", "", ""),
         ("PMCOE PT.J.N.GOVT.COLLEGE NEPANAGAR", "", "", ""),
         ("PMCOE Shri Atal Bihari Vajpayee Govt. Arts and Commerce College. Indore M.P.", "", "", ""),
         ("PMCOE SKP Govt PG College Dewas", "", "", ""),
         ("PMCOE Swami Vivekanand Govt PG College Neemuch", "", "", ""),
         ("PMCoE, Government Jatashankar Trivedi Post Graduate College Balaghat", "", "", ""),
         ("PMCOE, GOVT TULSI COLLEGE ANUPPUR (M.P.)", "", "", ""),
         ("PMCOE, Govt. College Makroniya Bujurg, Sagar", "", "", ""),
         ("PMCoE, Govt. Mahakoshal Arts & Commerce Autonomous College Jabalpur", "", "", ""),
         ("PMCOE, Govt. Narmada College Narmadapuram", "", "", ""),
         ("PMCOE,S.C.A., Govt. P.G. College Jhabua (M.P.)", "", "", ""),
         ("Rabindranath Tagore University", "", "", ""),
         ("Rani Awantibai Lodhi University Sagar (M.P.)", "", "", ""),
         ("RANI DURGAVATI VISHWAVIDYALAYA, JABALPUR", "", "", ""),
         ("Regional Institute of Education, (NCERT) Bhopal", "", "", ""),
         ("Samrat Vikramaditya Vishwavidyalaya Ujjain", "", "", ""),
         ("Sarojini Naidu Govt. Girls Post Graduate (Autonomous) College, Shivaji Nagar", "", "", ""),
         ("School of journalism and mass communication davv Indore", "", "", ""),
         ("SCHOOL OF PLANNING AND ARCHITECTURE", "", "", ""),
         ("VIJAYARAJE GOVT GIRLS PG COLLEGE MORAR GWALIOR", "", "", ""),
         ("VIT Bhopal University", "", "", ""))},
    {"key": "mh", "state": "Maharashtra", "until": "2026-11-26T09:40:00+00:00",      # 3:10 PM IST, when CICT sent the list
     "note": "Not among the 138 institutions of the list of the Nodal Institution of Maharashtra (Mahatma Gandhi Antarrashtriya Hindi Vishwavidyalaya), 26 November 2026", "release": "release 1.2.222",
     "match": {"NKES COLLEGE OF ARTS COMMERCE AND SCIENCE": {"first": True}, "Sanpada college of commerce and technology": {"first": True}},
     "listed": (
         ("Shri shahaji chhatrapati mahavidyalaya Kolhapur", "", "", ""),
         ("A T Pawar Women's College", "", "", ""),
         ("CENTRAL SANSKRIT UNIVERSITY NASHIK CAMPUS", "", "", ""),
         ("Mahatma Gandhi Antarrashtriya Hindi Vishwavidyalaya", "", "", ""),
         ("Indian Institute of Technology Bombay", "", "", ""),
         ("Lok Mahavidyalaya Wardha", "", "", ""),
         ("PDEA'S Waghire college saswad", "", "", ""),
         ("Datey College Yavatmal", "", "", ""),
         ("KAVIKULAGURU KALIDAS SANSKRIT UNIVERSITY", "", "", ""),
         ("Bajaj Institute Of Technology", "", "", ""),
         ("Mahatma Jyotiba Fule College of Social Work Yavatmal", "", "", ""),
         ("MES Senior College, Pune", "", "", ""),
         ("KINKAR COLLEGE OF EDUCATION SELOO", "", "", ""),
         ("VMV Commerce JMT Arts and JJP Science College", "", "", ""),
         ("P.M.B.S.Arts,Commerce & Computer Science College,Nagpur.", "", "", ""),
         ("MET INSTITUTE OF PGDM", "", "", ""),
         ("Kasturi Charitable trust Guardian Degree college of Art's Commerce and Science", "", "", ""),
         ("NKES COLLEGE OF ARTS COMMERCE AND SCIENCE", "", "", ""),
         ("Ramkrishna Wagh College of Arts and Commerce", "", "", ""),
         ("G H Raisoni College of Engineering and Management Nagpur", "", "", ""),
         ("Thadomal Shahani Engineering College", "", "", ""),
         ("ORANGE CITY COLLEGE OF SOCIAL WORK, NAGPUR", "", "", ""),
         ("Institute of Science Nagpur", "", "", ""),
         ("SIES Graduate School of Technology", "", "", ""),
         ("SWAYAM SIDDHI MITRA SANGH'S DEGREE COLLEGE", "", "", ""),
         ("Kavayitri Bahinabai Chaudhari North Maharashtra University", "", "", ""),
         ("Mohsinbhai Zaweri Mahavidyalaya Desaiganj", "", "", ""),
         ("Loknete Ma.Hanmantrao Patil Charitable Trust_x0092_s, Adarsh Institute of Technology & Reserch Centre Tal. Khanapur Dist. Sangli", "", "", ""),
         ("MES's The D.G. Ruparel College of arts, Science and Commerce", "", "", ""),
         ("Shri Chhatrapati Shivaji College Omerga", "", "", ""),
         ("Mahatma Basweshwar Mahavidyalaya,Latur", "", "", ""),
         ("SENIOR ARTS MAHILA MAHAVIDYALAY, SHAHADA", "", "", ""),
         ("Shri Guru Gobind Singhji Institute of Engineering & Technology", "", "", ""),
         ("Athavale College of Social Work, Chimur", "", "", ""),
         ("B.G.PATLE COLLEGE OF EDUCATION (B.Ed) GUMADHAWDA TIRORA TAH-TIRORA DIST-GONDIA", "", "", ""),
         ("KAVYA MAHILA MAHAVIDYALYA", "", "", ""),
         ("Post Graduate Teaching Department of English", "", "", ""),
         ("MTES' Smt. Godavaribai Ganpatrao Khadse College, Muktainagar, Tal-Muktainagar, Dist: Jalgaon 425306", "", "", ""),
         ("MARATHI BHASHA VIDYAPEETH, RIDDHPUR, AMRAVATI", "", "", ""),
         ("Swami Ramanand Teerth Mahavidyala Ambajogai", "", "", ""),
         ("Dr. Rafiq Zakaria College for Women College", "", "", ""),
         ("KCES COLLEGE OF ENGINEERING & MANAGEMENT JALGAON", "", "", ""),
         ("COEP TECHNOLOGICAL UNIVERSITY", "", "", ""),
         ("University of Mumbai", "", "", ""),
         ("Amdar Deepakbhai kesarkar science college Dodamarg", "", "", ""),
         ("Malini Kishor Sanghvi College of Commerce and Economics", "", "", ""),
         ("Pillai HOC College of Arts, Science and Commerce (Autonomous) Rasayani", "", "", ""),
         ("Bharatiya Vidya Bhavan's M. M. College of Arts, N.M. Institute of Science and H. R. J. College of Commerce, Bhavan's College (Empowered Autonomous) Munshi Nagar Andheri (West), Mumbai-400058", "", "", ""),
         ("Jeevan Jyot Educational Chartitable Trust Reena Mehta College of Arts, Science, Commerce and Management Studies", "", "", ""),
         ("LATE PARVATABAI MADANKAR ARTS COLLEGE WARTHI", "", "", ""),
         ("Gandhi Natha Rangaji Homoeopathy College, Solapur", "", "", ""),
         ("HOUSABAI COLLEGE OF PHYSIOTHERAPY", "", "", ""),
         ("LATE MRS HOUSABAI HOMOEOPATHIC MEDICAL COLLEGE AND HOSPITAL NIMSHIRGAON", "", "", ""),
         ("SBES College of Science , Chhatrapati Sambhajinagar", "", "", ""),
         ("Shree Siddheshwar Womens college of engineering solapur", "", "", ""),
         ("HVPM's Degree College of Physical Education, Amravati", "", "", ""),
         ("Shree Goraksha College of Pharmacy and Research Center Khamgaon", "", "", ""),
         ("SNJB's Shriman Sureshdada Jain College of Pharmacy", "", "", ""),
         ("Shri Pancham Khemraj Mahavidyalaya, Sawantwadi (Autonomous)", "", "", ""),
         ("Annasaheb Magar Mahavidyalaya", "", "", ""),
         ("R. P.  Gogate College of Arts and Science and R. V. Jogalekar College of Commerce (Autonomous) Ratnagiri", "", "", ""),
         ("Suman madhav mahila mahavidyalay Zari nanded", "", "", ""),
         ("Navnirman Shikshan Sansthas College of Arts,Commerce & Science Sangameshwar", "", "", ""),
         ("HSNC UNIVERSITY, Worli, Mumbai", "", "", ""),
         ("Atharva University Mumbai", "", "", ""),
         ("Sanpada college of commerce and technology", "", "", ""),
         ("JVM's Mehta Degree College, Airoli", "", "", ""),
         ("PUNE VIDYARTHI GRIHA'S COLLEGE OF SCIENCE AND TECHNOLOGY", "", "", ""),
         ("SEMT's M.B.Harris College of Arts & A.E.Kalsekar College of Commerce & Management", "", "", ""),
         ("Dr. Dadasaheb Waradkar Arts & Commerce College, Katta", "", "", ""),
         ("Renukadevi Mahavidyalya", "", "", ""),
         ("Pundalik Ambaji Karle Arts & Commerce College,Shirgaon", "", "", ""),
         ("Chandrabhan sharma college", "", "", ""),
         ("K.P.B.Hinduja College of Commerce", "", "", ""),
         ("Shri gpm degree college", "", "", ""),
         ("Oaasis Mahavidyalaya, ( Night) , Bela, Bhandara.", "", "", ""),
         ("Bharati Vidyapeeth College of Engineering, Navimumbai", "", "", ""),
         ("Dr. L. H. Hiranandani College of Pharmacy", "", "", ""),
         ("Humera Khan College of Education, Jogeshwari, Mumbai, Maharashtra", "", "", ""),
         ("THAKUR COLLEGE OF ENGINEERING AND TECHNOLOGY", "", "", ""),
         ("B N Bandodkar College of Dcience Thane", "", "", ""),
         ("K J Somaiya Institute of Technology, Mumbai", "", "", ""),
         ("SVKM's DWRKADAS J SANGHVI COLLEGE OF ENGINEERING", "", "", ""),
         ("Mahatma Gandhi Institute of Medical Sciences,Wardha,Wardha", "", "", ""),
         ("Dr.Ambedkar college of social work wardha", "", "", ""),
         ("B.K.L. Walawalkar College of Physiotherapy, At Post Kasarwadi, Sawarde, Tal. Chiplun, Ratnagiri-415606", "", "", ""),
         ("VIDYAVIHAR MAHAVIDYALAY KALAMB DIST YAVATMAL", "", "", ""),
         ("Janata Shikshan Prasarak Mandal Umardaris Janta BEd College, Mahavir society, Nanded", "", "", ""),
         ("Shiv Mahavidyalya", "", "", ""),
         ("R. K. Talreja College of Arts, Science & Commerce, Ulhasnagar (West) - 421 003", "", "", ""),
         ("PTVA's Sathaye College (Autonomous)", "", "", ""),
         ("Satish Pradhan Dnyanasadhana College Thane (Autonomous)", "", "", ""),
         ("Our Lady og Grace Trust's St. gonsalo Garcia College of Arts & Commerce, Vasai, Dist- Palghar, maharashtra, PIN 401201", "", "", ""),
         ("Smt.Yashoda Arts commerce and science mahila mahavidyalay Kodamendhi", "", "", ""),
         ("Guru Nanak College of Arts, Science and Commerce (Autonomous)", "", "", ""),
         ("SIES COLLEGE OF ARTS SCIENCE AND COMMERCE SION WEST", "", "", ""),
         ("ST. Wilfred's college of arts commerce and science", "", "", ""),
         ("SUNDARRAO MORE ARTS, COMMERCE & SCIENCE COLLEGE POLADPUR RAIGAD", "", "", ""),
         ("Tilak Education Society's  J.K. College of Science and Commerce, Ghansoli", "", "", ""),
         ("Vidya Vikas College of Arts, Science, Commerce, B.M.M, B.M.S", "", "", ""),
         ("Vidya Vikas Education Trusts Lords Universal College", "", "", ""),
         ("Abhinav college of Arts, Commerce and Science", "", "", ""),
         ("Ghanshyamdas Saraf College", "", "", ""),
         ("Jeevandeep Arts Commerce and science college Khardi", "", "", ""),
         ("JSSP COLLEGE GOVELI", "", "", ""),
         ("K.M.E Society's G.M.Momin Women's College, Bhiwandi", "", "", ""),
         ("M. L. DAHANUKAR COLLEGE OF COMMERCE", "", "", ""),
         ("Mahendra Pratap Sharada Prashad Singh college of commerce and Science", "", "", ""),
         ("Ramanand Arya DAV College", "", "", ""),
         ("Rayat Shikshan Sanstha's, Karmaveer Bhaurao Patil College, Vashi, Navi Mumbai", "", "", ""),
         ("Royal College of Science & Commerce,Dombivili East", "", "", ""),
         ("Shree L. R. Tiwari Degree College of Arts, Commerce and Science", "", "", ""),
         ("Sm shetty college of science commerce and management studies powai", "", "", ""),
         ("Smt. Mithibai Motiram Kundnani College of Commerce & Economics", "", "", ""),
         ("Sree Narayana Guru College of Commerce(Autonomous)", "", "", ""),
         ("Thakur College of Science and Commerce", "", "", ""),
         ("Vidyavardhini's Annasaheb Vartak College of Arts, Kedarnath Malhotra College of Commerce, E. S. Andrades College of Science", "", "", ""),
         ("Vivek College of Commerce", "", "", ""),
         ("VPM's R Z Shah College of Arts, Science & Commerce, Mithagar Road, Mulund East - 400081", "", "", ""),
         ("ZSCT's Thakur Shyamnarayan Degree College", "", "", ""),
         ("NES Ratnam College of Arts Science and Commerce", "", "", ""),
         ("S.S.T.College of Arts and Commerce", "", "", ""),
         ("Shri Rajasthani Seva Sangh's S.P.D.T College of Arts, Commerce and Science", "", "", ""),
         ("Smt. Janakibai Rama Salvi College", "", "", ""),
         ("VIVEKANAND EDUCATION SOCIETY'S COLLEGE OF ARTS, SCIENCE AND COMMERCE", "", "", ""),
         ("Shree Shankar Narayan Education Trusts' Shankar Narayan College of Arts and Commerce", "", "", ""),
         ("SIES Nerul College of Arts Science and Commerce Autonomous", "", "", ""),
         ("The S.I.A. College of Higher Education", "", "", ""),
         ("Vidya Prasarak Mandal s K.G.Joshi College of Arts and N.G. Bedekar college of Commerce Autonomous Thane", "", "", ""),
         ("St. John College of Engineering and Management", "", "", ""),
         ("G H Raisoni College of Engineering", "", "", ""),
         ("Smt. K. L. Tiwari Degree College of Commerce & Science", "", "", ""),
         ("BHARAT COLLEGE OF ARTS AND COMMERCE", "", "", ""),
         ("Bhavna trust junior and degree college of commerce and science", "", "", ""),
         ("CHEMBUR KARNATAKA SANGHA'S CHEMBUR KARNATAKA NIGHT COLLEGE", "", "", ""),
         ("J.S.S SHRI RAM COLLEGE OF COMMERCE .", "", "", ""),
         ("M. V. Mandali's Colleges of Commerce and Science", "", "", ""),
         ("Nava Samaj Mandal Degree College", "", "", ""))},
    {"key": "tr", "state": "Tripura", "until": "2026-11-26T09:50:00+00:00",      # 3:20 PM IST, when CICT sent the list
     "note": "Not among the 7 institutions of the list of the Nodal Institution of Tripura (Tripura University), 26 November 2026", "release": "release 1.2.223",
     "listed": (
         ("BIR BIKRAM MEMORIAL COLLEGE", "", "", ""),
         ("Central Sanskrit University, Ekalavya Campus,Vill- Sipai Para, P.O- Lembucherra,West Tripura-799210", "", "", ""),
         ("Department of Sanskrit", "", "", ""),
         ("Maharaja Bir Bikram College", "", "", ""),
         ("Ramthakur College, Agartala", "", "", ""),
         ("Swami Vivekananda Mahavidyalaya, Mohanpur, Tripura", "", "", ""),
         ("Women's College", "", "", ""))},
    {"key": "tg", "state": "Telangana", "until": "2026-11-26T09:52:00+00:00",      # 3:22 PM IST, when CICT sent the list
     "note": "Not among the 28 institutions of the list of the Nodal Institution of Telangana (University of Hyderabad), 26 November 2026", "release": "release 1.2.224",
     "match": {"Kaveri University": {"ref": "KTS5-HEI-07007"}, "Bhavan's Vivekananda College of Science, Humanities and Commerce": {"ref": "KTS5-HEI-08217"}, "Center for Study of Social Inclusion University of Hyderabad": {"ref": "KTS5-HEI-08507"}, "KU College of Engineering and Technology, Kakatiya University Campus, Warangal": {"ref": "KTS5-HEI-07073"}, "Malla Reddy (MR) Deemed to be University": {"ref": "KTS5-HEI-07387"}, "Malla Reddy Engineering College": {"ref": "KTS5-HEI-07389"}, "Marri Laxman Reddy Institute of Technology and Management": {"ref": "KTS5-HEI-08565"}, "University College of Arts and Social Sciences, Osmania University": {"ref": "KTS5-HEI-08172"}, "UNIVERSITY COLLEGE OF SCIENCE, OU": {"ref": "KTS5-HEI-08528"}, "University of Hyderabad": {"ref": "KTS5-HEI-00172"}, "Trinity College Of Engineering And Technology Autonomous": {"ref": "KTS5-HEI-08201"}, "The English and Foreign Languages University": {"ref": "KTS5-HEI-06593"}, "St.Joseph's Degree & Pg College For Women": {"ref": "KTS5-HEI-08640"}, "MEGHA INSTITUTE OF ENGINEERING AND TECHNOLOGY FOR WOMEN": {"ref": "KTS5-HEI-06814"}, "Helen Keller's Institute of Research & Rehabilitation for the Disabled Children": {"ref": "KTS5-HEI-08581"}, "G.Narayanamma Institute of Technology and Science": {"ref": "KTS5-HEI-06854"}, "ICFAITech IFHE": {"ref": "KTS5-HEI-00478"}, "Avinash college of commerce": {"district": "Rangareddy"}, "Mahindra University": {"ref": "KTS5-HEI-08484"}, "Sammakka Sarakka Central Tribal University": {"ref": "KTS5-HEI-07433"}, "Vignana Bharathi Institute of Technology": {"ref": "KTS5-HEI-00461"}, "KESHAV MEMORIAL INSTITUTE OF COMMERSE SCIENCES": {"ref": "KTS5-HEI-06888"}, "Department of Anthropology University of Hyderabad": {"ref": "KTS5-HEI-08608"}, "Department of History University of Hyderabad": {"ref": "KTS5-HEI-08569"}, "Gurram bala narasaya institute of pharmacy": {"ref": "KTS5-HEI-01142"}, "Geethanjali College of Engineering and Technology": {"ref": "KTS5-HEI-08564"}, "Heartfulness Academy of Research and Innovation": {"ref": "KTS5-HEI-06823"}, "MVS arts and science degree college": {"ref": "KTS5-HEI-00457"}},
     "listed": (
         ("Kaveri University", "", "", ""),
         ("Bhavan's Vivekananda College of Science, Humanities and Commerce", "", "", ""),
         ("Center for Study of Social Inclusion University of Hyderabad", "", "", ""),
         ("KU College of Engineering and Technology, Kakatiya University Campus, Warangal", "", "", ""),
         ("Malla Reddy (MR) Deemed to be University", "", "", ""),
         ("Malla Reddy Engineering College", "", "", ""),
         ("Marri Laxman Reddy Institute of Technology and Management", "", "", ""),
         ("University College of Arts and Social Sciences, Osmania University", "", "", ""),
         ("UNIVERSITY COLLEGE OF SCIENCE, OU", "", "", ""),
         ("University of Hyderabad", "", "", ""),
         ("Trinity College Of Engineering And Technology Autonomous", "", "", ""),
         ("The English and Foreign Languages University", "", "", ""),
         ("St.Joseph's Degree & Pg College For Women", "", "", ""),
         ("MEGHA INSTITUTE OF ENGINEERING AND TECHNOLOGY FOR WOMEN", "", "", ""),
         ("Helen Keller's Institute of Research & Rehabilitation for the Disabled Children", "", "", ""),
         ("G.Narayanamma Institute of Technology and Science", "", "", ""),
         ("ICFAITech IFHE", "", "", ""),
         ("Avinash college of commerce", "", "", ""),
         ("Mahindra University", "", "", ""),
         ("Sammakka Sarakka Central Tribal University", "", "", ""),
         ("Vignana Bharathi Institute of Technology", "", "", ""),
         ("KESHAV MEMORIAL INSTITUTE OF COMMERSE SCIENCES", "", "", ""),
         ("Department of Anthropology University of Hyderabad", "", "", ""),
         ("Department of History University of Hyderabad", "", "", ""),
         ("Gurram bala narasaya institute of pharmacy", "", "", ""),
         ("Geethanjali College of Engineering and Technology", "", "", ""),
         ("Heartfulness Academy of Research and Innovation", "", "", ""),
         ("MVS arts and science degree college", "", "", ""))},
    {"key": "sk", "state": "Sikkim", "until": "2026-11-26T09:57:00+00:00",      # 3:27 PM IST, when CICT sent the list
     "note": "Not among the 10 institutions of the list of the Nodal Institution of Sikkim (Sikkim University), 26 November 2026", "release": "release 1.2.224",
     "match": {"The ICFAI University Sikkim": {"ref": "KTS5-HEI-07313"}, "Sikkim National Law University": {"ref": "KTS5-HEI-07382"}, "Sri Venkateshwara University": {"ref": "KTS5-HEI-07332"}, "Sanchaman Limboo Government College, Aarigaon Gyalshing": {"ref": "KTS5-HEI-07299"}, "Sikkim government college Namchi": {"ref": "KTS5-HEI-08424"}, "National Institute of Technology Sikkim": {"ref": "KTS5-HEI-06820"}, "Namgyal Institute of Tibetology": {"ref": "KTS5-HEI-08120"}, "Sikkim Government Science College, Chakung": {"ref": "KTS5-HEI-07451"}, "Sikkim Institute of Science and Technology": {"ref": "KTS5-HEI-08592"}, "Loyola College of Education": {"ref": "KTS5-HEI-08131"}},
     "listed": (
         ("The ICFAI University Sikkim", "", "", ""),
         ("Sikkim National Law University", "", "", ""),
         ("Sri Venkateshwara University", "", "", ""),
         ("Sanchaman Limboo Government College, Aarigaon Gyalshing", "", "", ""),
         ("Sikkim government college Namchi", "", "", ""),
         ("National Institute of Technology Sikkim", "", "", ""),
         ("Namgyal Institute of Tibetology", "", "", ""),
         ("Sikkim Government Science College, Chakung", "", "", ""),
         ("Sikkim Institute of Science and Technology", "", "", ""),
         ("Loyola College of Education", "", "", ""))},
    {"key": "rj", "state": "Rajasthan", "until": "2026-11-26T09:58:00+00:00",      # 3:28 PM IST, when CICT sent the list
     "note": "Not among the 53 institutions of the list of the Nodal Institution of Rajasthan (Central University of Rajasthan), 26 November 2026", "release": "release 1.2.224",
     "listed": (
         ("Agriculture University, Kota", "", "", ""),
         ("BABA GANGADAS GOVT. GIRLS COLLEGE SHAHPURA JAIPUR", "", "", ""),
         ("CENTRAL SANSKRIT UNIVERSITY, JAIPUR CAMPUS", "", "", ""),
         ("CH. BALLURAM GODARA GOVERNMENT GIRLS COLLEGE", "", "", ""),
         ("COLLEGE OF AGRICULTURE HINDOLI", "", "", ""),
         ("College of Agriculture, Ummedganj-Kota", "", "", ""),
         ("COLLEGE OF HORTICULTURE AND FORESTRY. JHALAWAR", "", "", ""),
         ("Engineering College Bharatpur", "", "", ""),
         ("Government Bangur PG College Pali", "", "", ""),
         ("Government College Arain", "", "", ""),
         ("Government College Bundi", "", "", ""),
         ("Government College Dholpur", "", "", ""),
         ("Government College Kanota, Jaipur", "", "", ""),
         ("Government College Sojat City (Pali)", "", "", ""),
         ("Government College Vidhyadhar Nagar", "", "", ""),
         ("Government College, Nahargarh", "", "", ""),
         ("Government College, Rawatsar", "", "", ""),
         ("Government College, Tonk", "", "", ""),
         ("GOVERNMENT COMMERCE COLLEGE, ALWAR", "", "", ""),
         ("GOVERNMENT DUNGAR COLLEGE BIKANER", "", "", ""),
         ("GOVERNMENT GIRLS COLLEGE, GALIYAKOT", "", "", ""),
         ("Government Girls College, Nasirabad", "", "", ""),
         ("Government Law College Ajmer", "", "", ""),
         ("GOVERNMENT LAW COLLEGE NAGAUR", "", "", ""),
         ("GOVERNMENT LAW COLLEGE PALI", "", "", ""),
         ("Government Law College, Sri Ganganagar", "", "", ""),
         ("GOVT COLLEGE BANI PARK, JAIPUR", "", "", ""),
         ("Govt College karauli", "", "", ""),
         ("Govt College kareda, bhilwara", "", "", ""),
         ("Govt College, Phagi", "", "", ""),
         ("GOVT GIRLS COLLEGE BEHROR", "", "", ""),
         ("Govt Law College, Bikaner", "", "", ""),
         ("Govt. Girls College Magra Punjala Jodhpur", "", "", ""),
         ("GOVT. GIRLS COLLEGE, BUNDI", "", "", ""),
         ("Govt. Girls College, Kishanpole, Jaipur", "", "", ""),
         ("GOVT. LOHIA COLLEGE, CHURU", "", "", ""),
         ("Govt. Maharani Sudarshan College for Women Bikaner", "", "", ""),
         ("Guru Nanak Girl's P.G. College", "", "", ""),
         ("Indian Institute of Technology Jodhpur", "", "", ""),
         ("Janardan Rai Nagar Rajasthan Vidyapeeth", "", "", ""),
         ("Mangilal Bagdi Govt. College, Nokha", "", "", ""),
         ("Manipal University Jaipur", "", "", ""),
         ("RAJMATA VIJAYARAJE SCINDIA MEDICAL COLLEGE Bhilwara", "", "", ""),
         ("Regional Institute of Education, Ajmer (A Constituent Unit of NCERT)", "", "", ""),
         ("S.M.P.B.J. GOVT. COLLEGE SHEOGANJ", "", "", ""),
         ("SAMRAT PRITHVIRAJ CHAUHAN GOVERNMENT COLLEGE, AJMER", "", "", ""),
         ("SGV GOVT PG COLLEGE OSIAN", "", "", ""),
         ("Sh.P.S.B.GOVT COLLEGE SHAHPURA (BHILWARA)", "", "", ""),
         ("SHAHEED CAPTAIN RIPUDAMAN SINGH GOVT. COLLEGE SAWAI MADHOPUR", "", "", ""),
         ("SHRIMATI NARBADA DEVI BIHANI GOVERNMENT POSTGRADUATE COLLEGE, NOHAR", "", "", ""),
         ("SPDM Govt. Girls College Kotputli", "", "", ""),
         ("SRI BALDEV RAM MIRDHA GOVERNMENT COLLEGE, NAGAUR", "", "", ""),
         ("Swami Vivekanand College Sagwara Dungarpur", "", "", ""))},
    {"key": "an", "state": "Andaman and Nicobar Islands", "until": "2026-11-26T14:00:00+00:00",      # 7:30 PM IST, when CICT sent the list
     "note": "Not among the 1 institution of the list of the Nodal Institution of Andaman and Nicobar Islands (Central University of Tamil Nadu), 26 November 2026", "release": "release 1.2.230",
     "listed": (
         ("Jawaharlal Nehru Rajkeeya Mahavidyala", "", "", ""),)},
    {"key": "tn", "state": "Tamil Nadu", "until": "2026-11-26T14:00:00+00:00",      # 7:30 PM IST, when CICT sent the list
     "note": "Not among the 59 institutions of the list of the Nodal Institution of Tamil Nadu (Central University of Tamil Nadu), 26 November 2026", "release": "release 1.2.230",
     "match": {"Dhanalakshmi Srinivasan agricultural College": {"aishe_code": "C-60420", "first": True}},
     "listed": (
         ("SARASWATHY COLLEGE OF ARTS AND SCIENCE OLAKKUR TINDIVANAM TALUK VILLUPURAM DIST 604 305", "", "", ""),
         ("M.G.R. College, Hosur", "", "", ""),
         ("Madurai Sivakasi Nadars Pioneer Meenakshi Women's College, Poovanthi", "", "", ""),
         ("SRIMATH SIVAGNANA BALAYA SWAMIGAL TAMIL, ARTS SCIENCE COLLEGE", "", "", ""),
         ("BWDA Arts & Science College", "", "", ""),
         ("Arignar Anna Govt. Arts College, Villupuram -605602", "", "", ""),
         ("THANTHAI HANS ROEVER COLLEGE", "", "", ""),
         ("Marudhar Kesari Jain College For Women - Autonomous", "", "", ""),
         ("Government arts and science college, tirukoilur", "", "", ""),
         ("Sri S. Ramasamy Naidu Memorial College", "", "", ""),
         ("Government Arts and science college Kuthalam", "", "", ""),
         ("A.D.M COLLEGE FOR WOMEN (AUTONOMOUS)NAGAPATTINAM", "", "", ""),
         ("SACRED HEART ARTS AND SCIENCE COLLEGE - PERANI", "", "", ""),
         ("Arulmigu Kalasalingam College Of Arts and Science", "", "", ""),
         ("Vidhyaa Giri College of Arts and science, Puduvayal", "", "", ""),
         ("SYED HAMEEDHA ARTS AND SCIENCE COLLEGE", "", "", ""),
         ("A.V.C.College (Autonomous)", "", "", ""),
         ("Central University of Tamil Nadu", "", "", ""),
         ("GANDHIGRAM RURAL INSTITUTE", "", "", ""),
         ("Manonmaniam Sundaranar University College", "", "", ""),
         ("SASTRA UNIVERSITY", "", "", ""),
         ("Yadava College", "", "", ""),
         ("Karpagam Academy of Higher Education", "", "", ""),
         ("Dr.R.K.S COLLEGE OF ARTS AND SCIENCE", "", "", ""),
         ("SWAMI VIVEKANANDA ARTS AND SCIENCE COLLEGE, ORATHUR, VILLUPURAM", "", "", ""),
         ("Thassim Beevi Abdul Kader College for Women, Kilakarai", "", "", ""),
         ("DON BOSCO COLLEGE(CO-ED), YELAGIRI HILLS", "", "", ""),
         ("SHRIMATHI DEVKUNVAR NANALAL BHATT VAISHNAV COLLEGE FOR WOMEN", "", "", ""),
         ("Thiagarajar College", "", "", ""),
         ("K.R.COLLEGE OF ARTS & SCIENCE", "", "", ""),
         ("AGURCHAND MANMULL JAIN COLLEGE", "", "", ""),
         ("Dr.Kalaignar Government Arts College Kulithalai", "", "", ""),
         ("KONGUNADU ARTS AND SCIENCE COLLEGE (AUTONOMOUS)", "", "", ""),
         ("Chevalier T. Thomas Elizabeth College for Women", "", "", ""),
         ("SIR ISSAC NEWTON ARTS & SCIENCE COLLEGE", "", "", ""),
         ("SRI MUTHUKUMARAN ARTS AND SCIENCE COLLEGE", "", "", ""),
         ("St. Joseph College of Arts and Science for Women", "", "", ""),
         ("CSI BISHOP NEWBIGIN COLLEGE OF EDUCATION", "", "", ""),
         ("Government Arts and Science College", "", "", ""),
         ("SRI RAMAKRISHNA MISSION VIDYALAYA COLLEGE OF ARTS AND SCIENCE", "", "", ""),
         ("AUXILIUM COLLEGE (Autonomous)", "", "", ""),
         ("Fatima College (Autonomous), Mary Land, Madurai, 625 018.", "", "", ""),
         ("ANNAI VAILANKANNI  ARTS AND SCIENCE COLLEGE", "", "", ""),
         ("Sethu Institute of Technology", "", "", ""),
         ("VELS INSTITUTE OF SCIENCE, TECHNOLOGY AND ADVANCED STUDIES(VISTAS)", "", "", ""),
         ("Shiv Nadar University, Chennai", "", "", ""),
         ("The M.D.T. Hindu College", "", "", ""),
         ("Noorul Islam Centre for Higher Education (NICHE) (Deemed-to-be University under Section 3 of the UGC Act, 1956)", "", "", ""),
         ("B.S. Abdur Rahman Crescent Institute of Science and Technology.", "", "", ""),
         ("Dhanalakshmi Srinivasan university", "", "", ""),
         ("KONGUNADU INTEGRATED COLLEGE OF EDUCATION", "", "", ""),
         ("WAVOO WAJEEHA WOMEN'S COLLEGE OF ARTS AND SCIENCE", "", "", ""),
         ("VLB JANAKIAMMAL  COLLEGE OF ARTS AND SCIENCE", "", "", ""),
         ("PARK'S COLLEGE", "", "", ""),
         ("St.Peter's Institute of Higher Education and Research", "", "", ""),
         ("Aksheyaa college of arts and science", "", "", ""),
         ("Government College of Education, Muthambal sathiram", "", "", ""),
         ("Dhanalakshmi Srinivasan agricultural College", "", "", ""),
         ("Alagappa University", "", "", ""))})
# the two quizzes of MyGov on the Thirukkural (1.2.249; the post of the Ministry of Education that CICT sent on 30 November 2026 for
# the home page: "The Kashi Tamil Sangamam 5.0 Quiz on Thirukkural is now live on MyGov.in! Participate in two engaging quizzes"):
# the name of each, its page on quiz.mygov.in and its last minute, IST, as that page gives them ("End Date : 31 Dec 2026, 11:45 pm";
# "End Date : 14 Jan 2027, 11:45 pm" - the second ran to 12 December 2026 before). The band of the home page names each while it runs.
# Since 1.2.256 the Kashi Tamil Sangamam 5.0 quiz first, at its page in 12 languages (which gives its days, "From Dec 1, 2026 To
# Jan 14, 2027", and no hour: the last minute is that of the page of before).
MYGOV_QUIZZES = (
    {"title": "Kashi Tamil Sangamam 5.0 – Quiz on Thirukkural, in 12 languages", "url": MYGOV_QUIZ_URL, "until": "2027-01-14T23:45"},
    {"title": "Thirukkural Quiz – The Wisdom of Life", "url": "https://quiz.mygov.in/quiz/thirukkural-quiz-the-wisdom-of-life/",
     "until": "2026-12-31T23:45"},
)
# the last minute of the last of them: the band of the home page is shown up to then (1.2.215)
MYGOV_QUIZ_UNTIL = max(q["until"] for q in MYGOV_QUIZZES)
# the notice of 1.2.213 as it came on 24 November 2026: where it still stands so, it takes the words of 30 November once (1.2.249)
MYGOV_QUIZ_NOTICE_1124 = (
    "Kashi Tamil Sangamam 5.0 – Quiz on Thirukkural on MyGov, 24 November – 12 December 2026",
    "\n".join([
        "The Ministry of Education invites everyone to take the Kashi Tamil Sangamam 5.0 Quiz on Thirukkural on the quiz portal of "
        "MyGov, from 24 November 2026 to 12 December 2026, 11:45 PM.",
        "",
        "• Open to all Indian citizens; one attempt for each participant.",
        "• 10 questions in 300 seconds, in English; sign in with a MyGov account to play.",
        "• Rewards: a participation certificate; ₹1,000 to each of the first 10 winners, chosen by MyGov from those who answer all "
        "the questions correctly within the time (MyGov's terms and conditions apply).",
        "",
        "Play the quiz: " + MYGOV_QUIZ_URL_1124,
        "",
        "To prepare, read the Thirukkural in your language on this portal.",
    ]),
)
# the notice as it stood from 30 November 2026 (1.2.249) to 1.2.255, the Kashi Tamil Sangamam 5.0 quiz at its page of before: where
# it still stands so, it takes the words of 2 December once (1.2.256)
MYGOV_QUIZ_NOTICE_1130 = (
    "Kashi Tamil Sangamam 5.0 – Quizzes on Thirukkural, now live on MyGov",
    "\n".join([
        "The Ministry of Education has announced that the Kashi Tamil Sangamam 5.0 Quiz on Thirukkural is live on MyGov.in: two "
        "quizzes on the quiz portal of MyGov, to explore the teachings and values of the celebrated Tamil literary classic.",
        "",
        "• Thirukkural Quiz – The Wisdom of Life – available in 11 languages; last date: 31 December 2026, 11:45 PM. Play: "
        + MYGOV_QUIZZES[1]["url"],
        "• Kashi Tamil Sangamam 5.0 – Quiz on Thirukkural – last date: 14 January 2027, 11:45 PM. Play: " + MYGOV_QUIZ_URL_1124,
        "",
        "• Open to all Indian citizens; 10 questions in 300 seconds in each quiz; sign in with a MyGov account to play.",
        "• Rewards: a participation certificate in both; in the Kashi Tamil Sangamam 5.0 quiz, ₹1,000 to each of the first 10 "
        "winners, chosen by MyGov from those who answer all the questions correctly within the time (MyGov's terms and conditions "
        "apply).",
        "",
        "To prepare, read the Thirukkural in your language on this portal.",
    ]),
)
# the notice since 1.2.256: the Kashi Tamil Sangamam 5.0 quiz first, in its 12 languages, with its days as its new page gives them
MYGOV_QUIZ_NOTICE = (
    "Kashi Tamil Sangamam 5.0 – Quizzes on Thirukkural, now live on MyGov",
    "\n".join([
        "The Ministry of Education has announced that the Kashi Tamil Sangamam 5.0 Quiz on Thirukkural is live on MyGov.in: two "
        "quizzes on the quiz portal of MyGov, to explore the teachings and values of the celebrated Tamil literary classic.",
        "",
        "• Kashi Tamil Sangamam 5.0 – Quiz on Thirukkural – in 12 languages (" + ", ".join(list(MYGOV_QUIZ_LANGS.values())[:-1])
        + " and " + list(MYGOV_QUIZ_LANGS.values())[-1] + "); 1 December 2026 to 14 January 2027. Play: " + MYGOV_QUIZ_PAGE,
        "• Thirukkural Quiz – The Wisdom of Life – available in 11 languages; last date: 31 December 2026, 11:45 PM. Play: "
        + MYGOV_QUIZZES[1]["url"],
        "",
        "• Open to all Indian citizens; 10 questions in 300 seconds in each quiz; sign in with a MyGov account to play.",
        "• Rewards: a participation certificate in both; in the Kashi Tamil Sangamam 5.0 quiz, ₹1,000 to each of the first 10 "
        "winners, chosen by MyGov from those who answer all the questions correctly within the time (MyGov's terms and conditions "
        "apply).",
        "",
        "To prepare, read the Thirukkural in your language on this portal.",
    ]),
)
# The nomination open again for the institutions on the lists of the Nodal Officers, to 1 December 2026, 5:00 PM (1.2.236; to
# 5 December 2026, 5:00 PM since 1.2.251; to 10 December 2026, 5:00 PM since 1.2.262; to 11 December 2026, 5:00 PM since 1.2.272;
# to 15 December 2026, 5:00 PM since 1.2.275; to 31 December 2026, 5:00 PM since 1.2.285): its notice,
# which leads to the sign-in of the institutions (LISTED_NOTICE_LINK); the band of the home page shows its title up to
# nominate.listed_until
LISTED_NOTICE_LINK = "/institution/login"
# (the notice as it came on 28 November 2026; LISTED_NOTICE, below it, is the notice since the extension of 1 December)
LISTED_NOTICE_1128 = (
    'Nomination open again until 1 December 2026, 5:00 PM for the institutions on the lists of the Nodal Officers',
    "\n".join([
        'The institutions on the lists of selected institutions given by the Nodal Officers (Participating Institutions: https://kts.cict.in/institutions#hei-selected) may assess their students and nominate one student on this portal until 1 December 2026, 5:00 PM (IST).',
        '',
        "• Sign in on the institution's page, https://kts.cict.in/institution/login, with the e-mail address and the mobile number of the Institutional Coordinator given at registration.",
        '• Assess your interested students on the Thirukkural: switch on the online assessment with its days up to 1 December 2026 and give your students the link and the access code shown, or assess them in any other suitable mode.',
        '• Select the student and submit the nomination on the institution\'s page ("Submit the nomination"), with the nomination form signed and sealed by the Head of the Institution, a photograph, an ID proof and the details of the Faculty Supervisor/Guide.',
        '• The student is informed by e-mail when selected, and receives the application number by e-mail once the nomination is submitted.',
        '',
        'The nomination of the other institutions remains closed.',
    ]),
)
# Extended to 5 December 2026, 5:00 PM (1.2.251; CICT, 1 December 2026, of the band of the home page: "Nomination open again until
# 5 December 2026, 5:00 PM for the institutions on the lists of the Nodal Officers - Extend"): the same notice with the new day
# and a sentence that says the last date has been extended. Its words of the sign-in - the e-mail address and the mobile number of
# the coordinator - are the sign-in of the portal again since this release (migrate.code_mail_off_1201)
LISTED_NOTICE_1201 = tuple(
    text.replace("1 December 2026", "5 December 2026")
        .replace("until 5 December 2026, 5:00 PM (IST).",
                 "until 5 December 2026, 5:00 PM (IST). The last date has been extended from 1 December 2026.")
    for text in LISTED_NOTICE_1128)
# Extended to 10 December 2026, 5:00 PM (1.2.262; CICT, 7 December 2026: "Nomination for the Applications · institutions selected by
# the Nodal Officers - extend the date to 10 December 2026 at 5.00 pm"): the notice of 1 December with the new day, and its sentence
# says that the last date has been extended from 5 December 2026
LISTED_NOTICE_1207 = tuple(
    text.replace("The last date has been extended from 1 December 2026.", "The last date has been extended from 5 December 2026.")
        .replace("5 December 2026, 5:00 PM", "10 December 2026, 5:00 PM")
        .replace("with its days up to 5 December 2026", "with its days up to 10 December 2026")
    for text in LISTED_NOTICE_1201)
# Extended to 11 December 2026, 5:00 PM (1.2.272; CICT, 10 December 2026, after the close of 5:00 PM: "extend to 11 December 2026,
# 5:00 PM"): the notice of 7 December with the new day, and its sentence says that the last date has been extended from 10 December
LISTED_NOTICE_1210 = tuple(
    text.replace("The last date has been extended from 5 December 2026.", "The last date has been extended from 10 December 2026.")
        .replace("10 December 2026, 5:00 PM", "11 December 2026, 5:00 PM")
        .replace("with its days up to 10 December 2026", "with its days up to 11 December 2026")
    for text in LISTED_NOTICE_1207)
# Extended to 15 December 2026, 5:00 PM (1.2.275; CICT, 11 December 2026: "extend the date of Nomination from the Nodal list is
# 15 Dec 2026"): the notice of 10 December with the new day, and its sentence says that the last date has been extended from
# 11 December
LISTED_NOTICE_1211 = tuple(
    text.replace("The last date has been extended from 10 December 2026.", "The last date has been extended from 11 December 2026.")
        .replace("11 December 2026, 5:00 PM", "15 December 2026, 5:00 PM")
        .replace("with its days up to 11 December 2026", "with its days up to 15 December 2026")
    for text in LISTED_NOTICE_1210)
# Extended to 31 December 2026, 5:00 PM (1.2.285; CICT, 23 December 2026: "extend the date of Nomination from the Nodal list is
# 31 Dec 2026"): the notice of 11 December with the new day, and its sentence says that the last date has been extended from
# 15 December
LISTED_NOTICE = tuple(
    text.replace("The last date has been extended from 11 December 2026.", "The last date has been extended from 15 December 2026.")
        .replace("15 December 2026, 5:00 PM", "31 December 2026, 5:00 PM")
        .replace("with its days up to 15 December 2026", "with its days up to 31 December 2026")
    for text in LISTED_NOTICE_1211)
EXT27_NOTICE = (
    "Registration of institutions extended to 27 November 2026, 5:00 PM by the Ministry of Education",
    "\n".join([
        "The Ministry of Education, Government of India, has extended the last date for the registration of institutions on "
        "this portal (kts.cict.in) for the Students' Engagement Programme of Kashi Tamil Sangamam 5.0 (Thirukkural Payilvom) "
        "from 21 November 2026 to 27 November 2026, 5:00 PM.",
        "",
        "Accordingly, on this portal:",
        "• Registration of institutions on kts.cict.in: up to 27 November 2026, 5:00 PM (earlier 21 November).",
        "• Assessment of the interested students by each Participating Institution: by 27 November 2026 (earlier 23 November).",
        "• Nomination of one student by each Participating Institution on the portal: up to 27 November 2026, 5:00 PM (earlier "
        "24 November).",
        "",
        "Unchanged: the inaugural function of KTS 5.0 on 28 November and the valedictory function on 12 December 2026 (virtual "
        "joining).",
        "",
        "Every institution that registers is a Participating Institution. Institutions that have not yet registered may do so "
        "on this portal: Register › Register your institution.",
    ]),
)
EXT21_NOTICE = (
    "Registration of institutions extended to 21 November 2026 by the Ministry of Education",
    "\n".join([
        "The Ministry of Education, Government of India, has extended the last date for the registration of institutions on "
        "this portal (kts.cict.in) for the Students' Engagement Programme of Kashi Tamil Sangamam 5.0 (Thirukkural Payilvom) "
        "from 18 November 2026 to 21 November 2026, 5:00 PM.",
        "",
        "• Registration of institutions on kts.cict.in: up to 21 November 2026, 5:00 PM (earlier 18 November).",
        "• Selection of the Participating Institutions by the Nodal Institutions: 22 November 2026 (earlier 19 November).",
        "",
        "Unchanged: the assessment of the interested students by each Participating Institution, by 23 November 2026; the "
        "nomination of one student per institution on the portal, 24 November 2026; the inaugural function of KTS 5.0 on "
        "28 November and the valedictory function on 12 December 2026 (virtual joining).",
        "",
        "Every institution that registers is a Participating Institution. Institutions that have not yet registered may do so "
        "on this portal: Register › Register your institution.",
    ]),
)

# its text up to 1.2.207, without the hour: a notice that a database holds unchanged takes the hour (1.2.208)
EXT21_BODY_1207 = EXT21_NOTICE[1].replace("21 November 2026, 5:00 PM", "21 November 2026")

# the revised D.O. letter of the Ministry (26 October 2026, Annexure-III D): the days of the steps it keeps, as 1.2.95 put them
for _key, _days in (("assess", ("2026-10-29T00:00", None)), ("selection", ("2026-10-30T00:00", "2026-10-31T00:00")),
                    ("live", ("2026-11-02T00:00", None)), ("internship", ("2026-11-02T00:00", None)),
                    ("papers", ("2026-11-12T00:00", None))):
    RETIRED_EVENT_DAYS[_key].append(_days)

# the D.O. letter of 31 October 2026 (Annexure-III D, 1.2.133): the days of the steps as the letter of 26 October had them
for _key, _days in (("hei_reg", ("2026-11-10T00:00", None)), ("hei_select", ("2026-11-11T00:00", "2026-11-15T00:00")),
                    ("assess", ("2026-11-20T00:00", None)), ("live", ("2026-12-10T00:00", None)),
                    ("internship", ("2026-12-12T00:00", None)), ("research", ("2026-12-12T00:00", "2027-01-11T00:00")),
                    ("papers", ("2027-01-11T00:00", None))):
    RETIRED_EVENT_DAYS.setdefault(_key, []).append(_days)

# the registration of institutions up to 18 November 2026, not 15 (CICT, 10 November 2026, 1.2.171); the steps after it stay
RETIRED_EVENT_DAYS["hei_reg"].append(("2026-11-15T00:00", None))

# the Ministry's revision of 10 November 2026 (1.2.172): the selection on 19 November, the assessment by 23, the nomination on 24;
# CICT's consolidation and verification of the nominations from 25 November to 5 December
for _key, _days in (("hei_select", ("2026-11-16T00:00", "2026-11-17T00:00")), ("assess", ("2026-11-19T00:00", None)),
                    ("selection", ("2026-11-21T00:00", "2026-12-05T00:00"))):
    RETIRED_EVENT_DAYS.setdefault(_key, []).append(_days)

# the registration of institutions up to 21 November 2026 and their selection on 22 November (CICT, 18 November 2026, 1.2.203):
# the days of the two steps up to 1.2.202
RETIRED_EVENT_DAYS["hei_reg"].append(("2026-11-18T00:00", None))
RETIRED_EVENT_DAYS["hei_select"].append(("2026-11-19T00:00", None))

# the registration of institutions and the assessment up to 27 November 2026 (CICT, 22 November 2026, 1.2.209): their days up to
# 1.2.208
RETIRED_EVENT_DAYS["hei_reg"].append(("2026-11-21T00:00", None))
RETIRED_EVENT_DAYS["assess"].append(("2026-11-23T00:00", None))

# Steps of the timeline that the revised D.O. letter (26 October 2026) no longer has: (title, starts_at, ends_at) as the
# portal put them in. Each is taken off the schedule once (published = 0), where it still holds them; nothing is deleted.
RETIRED_EVENTS = [
    ("Last date for the list of participating institutions", "2026-10-15T00:00", None),
    ("Nationwide Students' Engagement Programme in the participating institutions", "2026-10-15T00:00", None),
    ("Confirmation by email and on the portal, and collection of the details for the stipend", "2026-11-01T00:00", None),
    ("Classification and forwarding of research papers", "2026-11-13T00:00", None),
    ("Commencement of evaluation by CIIL", "2026-11-14T00:00", None),
    ("Completion of evaluation by CIIL", "2026-11-18T00:00", None),
    ("Compilation, design and production of the booklet", "2026-11-19T00:00", "2026-11-22T00:00"),
    ("Last date for student presentations and knowledge dissemination", "2026-11-22T00:00", None),
    ("Printed booklet ready", "2026-11-25T00:00", None),
]


# Roles of agencies as earlier versions seeded them (data/agencies.json of that time).
# Slips of the corpus corrected since questions were generated from it (data/kurals): the generated questions
# (source 'auto') that carry the old words get the corrected ones at each start; questions written by hand are left alone.
CORPUS_SLIPS = [
    ("The sage fulfils the vitue's call.", "The sage fulfils the virtue's call."),   # couplet 30, English (1.2.68)
]

RETIRED_AGENCY_ROLES = {
    "CICT": ["Implementing institute for KTS 5.0: runs this portal, the student registration and selection, the 21-language orientation, the digital repository and all Thirukkural content.",
             # the D.O. letter of 31 October 2026: the institutions register, the Participating Institutions nominate (1.2.155)
             "Implementing institute for KTS 5.0: runs this portal, the student registration and selection, the 22-language orientation, the digital repository and all Thirukkural content."],
    "UGC": ["Circulates the call for applications to universities and colleges across India and nominates faculty mentors."],
    "AICTE": ["Outreach to technical institutions for student registration."],
    "IRCTC": ["Travel, accommodation and local tours for delegates; Thirukkural displays at railway stations with Indian Railways."],
}


# The first password of the versions before 1.1.0. It was published in the README of the portal,
# so anybody may know it. It is kept here for one purpose only: to find accounts that still use
# it. They receive a new password when the portal starts (see _first_passwords).
RETIRED_FIRST_PASSWORD = "Admin@KTS5"

# Account and first password of the first administrator, in the instance folder.
FIRST_ADMIN_FILE = "first-admin.txt"

# Key in the table settings: every active account of this database has been compared with the
# retired password. It belongs to no group of the settings page.
FIRST_PASSWORDS_CHECKED = "security.first_passwords_checked"

# for passwords made by the portal: without 0 O 1 l I, which are easily confused
PASSWORD_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789"


def utcnow():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def get_db():
    if "db" not in g:
        path = current_app.config["DATABASE"]
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path), detect_types=0, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        # Under WAL, NORMAL writes the log to the disk at each checkpoint and not at each commit: the
        # load test of 9 October 2026 found the saves of the online test waiting on the disk. A crash of
        # the portal loses nothing; a power cut of the server may lose the last commits, never the database.
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA foreign_keys=ON")
        g.db = conn
    return g.db


def close_db(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def query(sql, args=(), one=False):
    cur = get_db().execute(sql, args)
    rows = cur.fetchall()
    return (rows[0] if rows else None) if one else rows


def execute(sql, args=()):
    conn = get_db()
    cur = conn.execute(sql, args)
    conn.commit()
    return cur.lastrowid


def executemany(sql, rows):
    conn = get_db()
    conn.executemany(sql, rows)
    conn.commit()


# ---- settings ---------------------------------------------------------------

# The numbers of the pattern of the online assessment: the kind of each and the least it may be (None: more than 0). A stored value
# that is empty, no number or below the least reads as the built-in one (1.2.187). Until then a field of the Settings page left
# empty reached a student who pressed Start, or who submitted the answers, as an error, and 0 minutes started an attempt that was
# over at once (the audit of 13 November 2026); the Settings page no longer saves such a value (kts/admin.py, setting_problem).
PATTERN_NUMBERS = {"exam.questions": (int, 1), "exam.duration_min": (int, 1), "exam.marks_per_q": (float, None), "exam.negative": (float, 0)}


def _in_force(key, value):
    """The value of a setting as the portal uses it: of the numbers of PATTERN_NUMBERS the built-in one when the stored one cannot be used."""
    rule = PATTERN_NUMBERS.get(key)
    if rule is None:
        return value
    kind, least = rule
    text = str(value if value is not None else "").strip()
    try:
        number = kind(text)
    except ValueError:
        return DEFAULT_SETTINGS[key]
    if number != number or number in (float("inf"), float("-inf")) or (number <= 0 if least is None else number < least):
        return DEFAULT_SETTINGS[key]
    return text


def get_setting(key, default=""):
    row = query("SELECT value FROM settings WHERE key = ?", (key,), one=True)
    if row is None:
        return DEFAULT_SETTINGS.get(key, default)
    return _in_force(key, row["value"])


def all_settings():
    data = dict(DEFAULT_SETTINGS)
    for row in query("SELECT key, value FROM settings"):
        data[row["key"]] = row["value"]
    for key in PATTERN_NUMBERS:
        data[key] = _in_force(key, data[key])
    return data


def _people(entries):
    """The people of `entries` with a name, as dicts name/designation/email/phone, in their order."""
    settings = all_settings()
    people = []
    for prefix, _person in entries:
        person = {field: (settings.get(f"{prefix}.{field}") or "").strip() for field, _label in NODAL_FIELDS}
        if person["name"]:
            people.append(person)
    return people


def nodal_officers():
    """The nodal officers with a name, in their order."""
    return _people(NODAL_OFFICERS)


def institute_head():
    """The head of the institute when a name is set, else an empty list."""
    return _people(INSTITUTE_HEAD)


def social_links():
    """[(name, address), ...] of CICT on social media: the settings that hold a web address, in their order."""
    settings = all_settings()
    links = []
    for key, name, _address in SOCIAL_LINKS:
        address = (settings.get(key) or "").strip()
        # only a web address becomes a link, whatever was typed into the setting
        if address.lower().startswith(("https://", "http://")):
            links.append((name, address))
    return links


def set_setting(key, value):
    execute(
        "INSERT INTO settings(key, value, updated_at) VALUES(?,?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
        (key, value, utcnow()),
    )


# ---- audit ------------------------------------------------------------------

def audit(action, entity="", entity_id=None, detail="", user=None, ip=""):
    if isinstance(detail, (dict, list)):
        detail = json.dumps(detail, ensure_ascii=False)
    execute(
        "INSERT INTO audit_log(user_id, actor, action, entity, entity_id, detail, ip, created_at) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (
            user["id"] if user else None,
            user["email"] if user else "public",
            action, entity, entity_id, detail or "", ip or "", utcnow(),
        ),
    )


def audit_rows(action, entity, rows, user=None, ip=""):
    """
    The rows of the audit log for one action on many entries, rows = [(entity_id, detail), ...].
    They are written on the connection of the request and not committed here: the caller
    commits them together with the change that they describe.
    """
    now = utcnow()
    get_db().executemany(
        "INSERT INTO audit_log(user_id, actor, action, entity, entity_id, detail, ip, created_at) "
        "VALUES(?,?,?,?,?,?,?,?)",
        [(user["id"] if user else None, user["email"] if user else "public", action, entity, entity_id,
          json.dumps(detail, ensure_ascii=False) if isinstance(detail, (dict, list)) else (detail or ""),
          ip or "", now) for entity_id, detail in rows],
    )


# ---- schema / seed ----------------------------------------------------------

def _ensure_columns(conn):
    for table, column, ddl in LATER_COLUMNS:
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        if column not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def new_password(length=16):
    """A random password with a capital letter, a small letter and a digit."""
    while True:
        word = "".join(secrets.choice(PASSWORD_LETTERS) for _ in range(length))
        if any(c.isupper() for c in word) and any(c.islower() for c in word) and any(c.isdigit() for c in word):
            return word


def first_admin_file(app):
    return Path(app.config["INSTANCE_DIR"]) / FIRST_ADMIN_FILE


def _first_admin_lines(app):
    try:
        return first_admin_file(app).read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError):
        return []


def read_first_admin(app):
    """[(e-mail, password), ...] as written in instance/first-admin.txt; empty without the file."""
    accounts, email = [], None
    for line in _first_admin_lines(app):
        label, _, value = line.partition(":")
        if label.strip() == "E-mail":
            email = value.strip()
        elif label.strip() == "Password" and email:
            accounts.append((email, value.strip()))
            email = None
    return accounts


def _address_is_set(app):
    """False at a start without KTS_BASE_URL: the portal then knows the built-in address only."""
    return app.config["BASE_URL"].rstrip("/") != DEFAULT_BASE_URL


def _sign_in_page(app):
    """
    The sign-in page as instance/first-admin.txt names it. The built-in address is not written:
    for whoever reads the file on the server it names a page that does not exist.
    """
    if not _address_is_set(app):
        return "the address of the portal, followed by /console/login"
    return f"{app.config['BASE_URL'].rstrip('/')}/console/login"


def _sign_in_page_of_the_file(app):
    """What instance/first-admin.txt says after 'Sign-in page:'; None without the file or the line."""
    for line in _first_admin_lines(app):
        label, _, value = line.partition(":")
        if label.strip() == "Sign-in page":
            return value.strip()
    return None


def write_first_admin(app, accounts):
    """
    Write instance/first-admin.txt for the accounts [(e-mail, password), ...]. Without an account
    the file is removed.
    """
    path = first_admin_file(app)
    if not accounts:
        if path.exists():
            path.unlink()
        return path
    lines = ["Kashi Tamil Sangamam 5.0 portal: first sign-in of the administrator", "",
             f"Sign-in page: {_sign_in_page(app)}"]
    for email, password in accounts:
        lines += ["", f"E-mail:   {email}", f"Password: {password}"]
    lines += ["", "The portal asks for a new password at once after the first sign-in.",
              "It removes this file when the new password has been set."]
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write("\r\n".join(lines) + "\r\n")
    return path


def forget_first_admin(app, email):
    """After a change of password: the account leaves the file; the file goes with its last account."""
    accounts = read_first_admin(app)
    if any(e.lower() == email.lower() for e, _p in accounts):
        write_first_admin(app, [(e, p) for e, p in accounts if e.lower() != email.lower()])


def _has_password(pwhash, password):
    """
    check_password_hash for the start of the portal, where the accounts of the database are
    compared one after the other: a hash that cannot be compared (written by other means, with
    a method that the library does not know) is the hash of no password and stops nothing.
    """
    try:
        return check_password_hash(pwhash, password)
    except (ValueError, TypeError):
        return False


def _awaits_first_sign_in(conn, email, password):
    row = conn.execute("SELECT password_hash FROM users WHERE email = ? AND active = 1 "
                       "AND must_change_password = 1", (email.lower(),)).fetchone()
    return row is not None and _has_password(row["password_hash"], password)


def _first_passwords(app, conn, now):
    """
    Create the first administrator when there is no user, and take the published password of
    earlier versions away from accounts that still have it. A password made here is written to
    instance/first-admin.txt, never to the log. The file is written anew as well when it names
    another sign-in page than the portal has at this start.

    A file that cannot be written or removed does not stop the start, with one exception: a
    password made for the very first account has no other place.
    """
    configured = app.config.get("ADMIN_PASSWORD")
    if configured == RETIRED_FIRST_PASSWORD:
        app.logger.warning("KTS_ADMIN_PASSWORD holds the password that was published with earlier "
                           "versions of the portal. It is not used.")
        configured = None

    issued, first = [], False
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        first = True
        email = app.config["ADMIN_EMAIL"].lower()
        password = configured or new_password()
        conn.execute(
            "INSERT INTO users(email, name, password_hash, role, active, must_change_password, created_at) "
            "VALUES(?,?,?,?,?,?,?)",
            (email, "Portal Administrator", generate_password_hash(password), "superadmin", 1, 1, now),
        )
        if configured:
            app.logger.warning("Created first administrator %s with the password of KTS_ADMIN_PASSWORD. "
                               "Sign in and change it immediately.", email)
        else:
            issued.append((email, password))
    elif not configured:
        # inside the transaction of init_db: what follows can be undone by itself
        conn.execute("SAVEPOINT first_passwords")
        # The change form of earlier versions accepted the password of before, so an account may
        # have kept the published password with must_change_password = 0. Comparing costs time:
        # every active account is compared once for each database, afterwards only the accounts
        # that await their first sign-in.
        checked = conn.execute("SELECT 1 FROM settings WHERE key = ?", (FIRST_PASSWORDS_CHECKED,)).fetchone()
        rows = conn.execute("SELECT id, email, password_hash FROM users WHERE active = 1"
                            + (" AND must_change_password = 1" if checked else "")).fetchall()
        for row in rows:
            if _has_password(row["password_hash"], RETIRED_FIRST_PASSWORD):
                password = new_password()
                # never one without the other: the file keeps an account that must change its password
                conn.execute("UPDATE users SET password_hash = ?, must_change_password = 1 WHERE id = ?",
                             (generate_password_hash(password), row["id"]))
                conn.execute(
                    "INSERT INTO audit_log(user_id, actor, action, entity, entity_id, detail, ip, created_at) "
                    "VALUES(?,?,?,?,?,?,?,?)",
                    (None, "portal", "first_password_rotated", "user", row["id"], row["email"], "", now),
                )
                issued.append((row["email"], password))
        if not checked:
            # after the savepoint: a file that cannot be written takes the mark back as well
            conn.execute("INSERT INTO settings(key, value, updated_at) VALUES(?,?,?)",
                         (FIRST_PASSWORDS_CHECKED, "1", now))

    # What the file says about other accounts stays as long as it is true.
    written = read_first_admin(app)
    named = {email.lower() for email, _p in issued}
    kept = [(e, p) for e, p in written if e.lower() not in named and _awaits_first_sign_in(conn, e, p)]
    # A file of a start without KTS_BASE_URL, or of the portal under another address: a start
    # that knows the address writes it anew, with the same accounts and passwords. Never the
    # other way round: manage.py run by hand must not take the address out of the file.
    renew = bool(kept) and _address_is_set(app) and _sign_in_page_of_the_file(app) != _sign_in_page(app)
    if issued or kept != written or renew:
        try:
            path = write_first_admin(app, kept + issued)
        except OSError as exc:
            if first and issued:
                raise
            if issued:
                # a password that is written nowhere is of no use: the accounts stay as they were
                # and the next start tries again
                conn.execute("ROLLBACK TO first_passwords")
                issued = []
                app.logger.warning("%s could not be written (%s): no account received a new first password "
                                   "at this start; an account that still has the published password keeps it.",
                                   first_admin_file(app), exc)
            else:
                app.logger.warning("%s could not be brought up to date (%s).", first_admin_file(app), exc)
    for email, _p in issued:
        app.logger.warning("Account %s: the first password is in the file %s. The portal asks for a new "
                           "password at the first sign-in and then removes the file.", email, path)


NODAL_NOTICE_LINK = "/nodal-institutions"
# the days in the circular: the registration up to 21 November and the selection on 22 November 2026 since 1.2.203 (CICT,
# 18 November 2026); those of the Ministry's revision of 10 November 2026 before (1.2.172), and of the D.O. letter of 31 October
# 2026 before that, which a circular that a database holds unchanged gives up
# ... and since 1.2.209 (CICT, 22 November 2026) the registration, the assessment and the nomination up to 27 November 2026, the
# registration and the nomination up to 5:00 PM; the selection keeps its words and loses its day, 22 November, which would stand
# before the end of the registration
NODAL_DAYS = ("up to 27 November 2026, 5:00 PM. The Nodal Institution of each State/UT scrutinises them and selects the prescribed "
              "number, with a reserve list; each selected Participating Institution assesses its interested students by "
              "27 November and nominates one on merit by 27 November 2026, 5:00 PM (the timeline as revised by the Ministry of "
              "Education on 10 November 2026; the registration of institutions, the assessment and the nomination extended to "
              "27 November 2026).")
NODAL_DAYS_1208 = ("up to 21 November 2026. The Nodal Institution of each State/UT scrutinises them and selects the prescribed number "
                   "on 22 November 2026, with a reserve list; each selected Participating Institution assesses its interested students "
                   "by 23 November and nominates one on merit on 24 November 2026 (the timeline as revised by the Ministry of Education "
                   "on 10 November 2026; the registration of institutions extended to 21 November and the selection moved to "
                   "22 November 2026).")
NODAL_DAYS_1202 = ("up to 18 November 2026. The Nodal Institution of each State/UT scrutinises them and selects the prescribed number "
                   "on 19 November 2026, with a reserve list; each selected Participating Institution assesses its interested students "
                   "by 23 November and nominates one on merit on 24 November 2026 (the timeline as revised by the Ministry of Education "
                   "on 10 November 2026).")
NODAL_DAYS_1171 = ("up to 15 November 2026. The Nodal Institution of each State/UT scrutinises them and selects the prescribed "
                   "number on 16 and 17 November 2026, with a reserve list; each selected Participating Institution assesses its "
                   "interested students by 19 November and nominates one on merit by 20 November 2026.")


def nodal_notice(heis):
    """(title, body) of the circular with the State/UT-wise list of the Nodal Higher Educational Institutions."""
    # the row as the letter of 31 October 2026 names it: with the Union Territory paired with a State (1.2.135)
    lines = [f"{i}. {' and '.join([h['state'], *h.get('covers', [])])}: {h['name']} ({h['allocation']})" for i, h in enumerate(heis, 1)]
    pairs = [(c, h["state"]) for h in heis for c in h.get("covers", [])]
    pairs_text = ("Annexure-I pairs " + "; ".join(f"{c} with {s}" for c, s in pairs) + ". The institutions of these Union Territories "
                  "register with their own Union Territory and are selected by the Nodal Institution of the State, within the number "
                  "prescribed for the two together.")
    total = sum(h["allocation"] for h in heis)
    body = "\n".join([
        "As communicated by the Ministry of Education, Government of India (Annexure-I of the D.O. letter of 31 October 2026): the Nodal Higher Educational "
        "Institution of each State/UT for the Students' Engagement Programme of Kashi Tamil Sangamam 5.0 (Thirukkural "
        "Payilvom). The number in brackets is the number of Participating HEIs to be selected in that State/UT.",
        "",
        *lines,
        "",
        f"Total: {total:,} Participating HEIs.",
        "",
        "Registration is open to institutions without any State/UT-wise ceiling. The figures above indicate the final number of "
        "Participating Institutions to be selected by the respective Nodal Institution in accordance with the Standard "
        "Operating Procedure (Annexure-V). Registration does not by itself confer selection.",
        *(["", pairs_text] if pairs else []),
        "",
        "All interested higher educational institutions (Central/State/Private Universities and Colleges) register on this "
        "portal (Register › Register your institution) " + NODAL_DAYS + " "
        "The Participating Institutions selected by the Nodal Institutions are listed on the page of the Nodal Institutions.",
    ])
    return "State/UT-wise list of Nodal Higher Educational Institutions", body


def _match_words(conn, row):
    """
    What names a mail of this institution in its subject (1.2.220): its reference, and its name where no other institution's name
    holds it ("Government Degree College" is in many names: such a name is not used, its reference only).
    """
    words = []
    ref, name = (row["ref"] or "").strip(), (row["name"] or "").strip()
    if len(ref) >= 6:
        words.append(ref)
    if len(name) >= 6 and not conn.execute("SELECT 1 FROM institutions WHERE id != ? AND instr(name, ?) > 0", (row["id"], name)).fetchone():
        words.append(name)
    return words


# Other registrations of institutions that are on the list of Tamil Nadu (1.2.230): of the Kongunadu Arts and Science College
# (the same AISHE code), of the Thiagarajar College, of the Dhanalakshmi Srinivasan agricultural college (registered twice under one
# name) and the Chennai campus of the SASTRA university. Where the list step kept one of them for a submitted nomination, the
# strict step leaves it and its nomination as they are ("spared" in its mark).
TN_COPIES_1126 = ("Kongunadu Arts and Science College", "Thiyagarajar collage arts and science", "Dhanalakshmi Srinivasan agricultural College",
                  "Shanmugha Arts, Science, Technology & Reserch Academy (SASTRA CHENNAI CAMPUS)")


def _strict_kept(conn, now, list_mark, strict_mark, states, state_label, note, actor, spare=()):
    """
    Only the institutions of a list nominate (1.2.225): the institutions that the list step kept for a submitted nomination - the
    references in the mark of the list ("kept_nominated"), nothing else, and only while they are still of the State/UT of the list -
    are declined, once (strict_mark), if they are still participating; one that CICT or the Nodal Officer declined and accepted again
    in the Console after the list step stays as it is ("accepted_again"). The nominations of those declined, and of those that the
    Console declined since ("declined_before"), are withdrawn if they are neither withdrawn nor rejected, the earlier remarks kept
    after the new one. Mails waiting for them are withdrawn (by reference; by name only those to their own addresses). Each with a
    line of the audit log; no mail. Nothing is done where the list has not been applied on this database. A kept one whose name is
    in `spare` (1.2.230: another registration of an institution that is on the list) is left as it is, with its nomination, and
    named in the mark ("spared").
    """
    if conn.execute("SELECT 1 FROM settings WHERE key = ?", (strict_mark,)).fetchone():
        return
    row = conn.execute("SELECT value, updated_at FROM settings WHERE key = ?", (list_mark,)).fetchone()
    if not row:
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)",
                     (strict_mark, json.dumps({"skipped": "the list has not been applied on this database"}), now))
        return
    try:
        value = json.loads(row["value"])
    except (ValueError, TypeError):
        value = None
    refs = value.get("kept_nominated") if isinstance(value, dict) else None
    kept = [str(ref) for ref in refs] if isinstance(refs, list) else []
    since = row["updated_at"] or ""
    found = conn.execute(f"SELECT id, ref, name, state, status, application_id, decided_by, decided_at, head_email, coord_email FROM institutions "
                         f"WHERE ref IN ({','.join('?' * len(kept))}) ORDER BY id", kept).fetchall() if kept else []
    in_state = [r for r in found if r["state"] in states]
    spared_names = {" ".join(name.lower().split()) for name in spare}
    spared = [r for r in in_state if " ".join((r["name"] or "").lower().split()) in spared_names]
    in_state = [r for r in in_state if r not in spared]
    accepted_again = [r for r in in_state if r["status"] in ("accepted", "pending", "reserve")
                      and r["decided_by"] is not None and (r["decided_at"] or "") > since]
    out = [r for r in in_state if r["status"] in ("accepted", "pending", "reserve") and r not in accepted_again]
    declined_before = [r for r in in_state if r["status"] == "declined"]
    withdrawn_apps, withdrawn_mails = [], 0
    for r in out + declined_before:
        for a in conn.execute("SELECT id, app_no, status, remarks FROM applications "
                              "WHERE (institution_id = ? OR (id = ? AND (institution_id IS NULL OR institution_id = ?))) "
                              "AND COALESCE(status, '') NOT IN ('withdrawn', 'rejected')",
                              (r["id"], r["application_id"] or 0, r["id"])).fetchall():
            remark = "Withdrawn: the institution is not on the list of the Nodal Institution of " + state_label
            if (a["remarks"] or "").strip():
                remark += "\nEarlier: " + a["remarks"].strip()
            conn.execute("UPDATE applications SET status = 'withdrawn', withdrawn_at = ?, remarks = ?, updated_at = ? WHERE id = ?",
                         (now, remark, now, a["id"]))
            conn.execute("INSERT INTO audit_log(user_id, actor, action, entity, entity_id, detail, ip, created_at) VALUES(NULL,?,?,?,?,?,'',?)",
                         (actor, "application_withdrawn", "application", a["id"],
                          json.dumps({"app_no": a["app_no"], "was": a["status"], "remarks_was": a["remarks"] or "", "institution": r["ref"],
                                      "note": note}), now))
            withdrawn_apps.append(a["app_no"])
    for r in out:
        ref, name = (r["ref"] or "").strip(), (r["name"] or "").strip()
        own = [(e or "").strip().lower() for e in (r["head_email"], r["coord_email"]) if (e or "").strip()]
        terms, args = [], []
        if len(ref) >= 6:
            terms.append("instr(subject, ?) > 0")
            args.append(ref)
        if len(name) >= 6 and own:
            terms.append(f"(instr(subject, ?) > 0 AND lower(to_addr) IN ({','.join('?' * len(own))}))")
            args += [name, *own]
        if terms:
            withdrawn_mails += conn.execute(
                "UPDATE outbox SET status = 'failed', error = 'withdrawn: the institution is declined (" + actor[8:] + ")', next_try = NULL "
                "WHERE status = 'queued' AND priority >= 0 AND (" + " OR ".join(terms) + ")", args).rowcount
        conn.execute("INSERT INTO audit_log(user_id, actor, action, entity, entity_id, detail, ip, created_at) VALUES(NULL,?,?,?,?,?,'',?)",
                     (actor, "institution_declined", "institution", r["id"],
                      json.dumps({"ref": r["ref"], "was": r["status"], "note": note + "; only the institutions of the list nominate"}), now))
        conn.execute("UPDATE institutions SET status = 'declined', decision_note = ?, decided_at = ?, invite_token = NULL, updated_at = ? "
                     "WHERE id = ?", (note, now, now, r["id"]))
    conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)",
                 (strict_mark, json.dumps({"kept_before": kept, "declined": [r["ref"] for r in out],
                                           "declined_before": [r["ref"] for r in declined_before],
                                           "accepted_again": [r["ref"] for r in accepted_again],
                                           "moved_state": [r["ref"] for r in found if r["state"] not in states],
                                           "applications_withdrawn": withdrawn_apps, "mails_withdrawn": withdrawn_mails,
                                           **({"spared": [r["ref"] for r in spared]} if spare else {})}), now))


def _apply_nodal_list(conn, now, nodal_list):
    """
    The list of a Nodal Institution (1.2.220; an entry of NODAL_LISTS_1126), once (mark migrate.<key>_list_1126): its institutions,
    found by their names among those of its State/UT (each must match exactly one, or nothing is done and the mark says why), take
    the Head's e-mail, the coordinator's e-mail and the coordinator's mobile of the list where it gives them and they differ, each
    change with a line of the audit log that keeps the old value; the others registered up to the time of the list (an invited one:
    when it completed its registration) are declined - a line of the audit log, no mail; a submitted nomination (neither withdrawn
    nor rejected) keeps one; mails waiting for a declined one (its name or reference in the subject; never a sign-in mail) are
    withdrawn. CICT can accept any of them again in the Console.
    """
    mark = f"migrate.{nodal_list['key']}_list_1126"
    if conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        return
    flat = lambda s: " ".join((s or "").lower().split())  # noqa: E731
    until = nodal_list["until"]
    rows = conn.execute("SELECT id, ref, name, district, itype, aishe_code, status, application_id, winner_id, head_email, coord_email, "
                        "coord_mobile FROM institutions "
                        "WHERE state = ? AND status IN ('accepted', 'pending', 'reserve') "
                        "AND ((invited_by IS NULL AND created_at <= ?) OR (invited_by IS NOT NULL AND COALESCE(decided_at, created_at) <= ?)) "
                        "ORDER BY id", (nodal_list["state"], until, until)).fetchall()
    # a name registered more than once is told apart by fields of its registration where the entry gives them ("match": district,
    # itype, aishe_code, coord_email); with "first", where they do not tell the copies apart, the oldest registration is taken and a
    # later copy counts as not on the list (1.2.222)
    match = nodal_list.get("match") or {}

    def pick(name):
        spec = dict(match.get(name) or {})
        first = spec.pop("first", False)
        ref = spec.pop("ref", None)
        if ref:      # by its reference alone, whatever its name on the portal (1.2.224)
            by_name = [r for r in rows if (r["ref"] or "").strip() == ref]
        else:
            by_name = [r for r in rows if flat(r["name"]) == flat(name)]
        narrowed = [r for r in by_name if all(flat(r[field]) == flat(value) for field, value in spec.items())]
        if len(narrowed) == 1 or not first:
            return narrowed
        return (narrowed or by_name)[:1]

    found = {name: pick(name) for name, *_details in nodal_list["listed"]}
    if any(len(match) != 1 for match in found.values()):
        done = {"skipped": f"the list does not match the institutions of {nodal_list['state']} one to one",
                "matches": {name: [r["ref"] for r in match] for name, match in found.items() if len(match) != 1}}
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, json.dumps(done), now))
        return
    actor = nodal_list.get("release", "release 1.2.220")      # the release that brought the list (1.2.221)
    from .campus import _coordinator_numbers
    changed, readdressed = [], 0
    for name, head_email, coord_email, coord_mobile in nodal_list["listed"]:
        r = found[name][0]
        for field, new in (("head_email", head_email), ("coord_email", coord_email), ("coord_mobile", coord_mobile)):
            if not new:
                continue
            old = r[field] or ""
            if field.endswith("email"):
                same = old.strip() == new
            else:
                held = _coordinator_numbers({"coord_mobile": old})
                same = all(number in held for number in _coordinator_numbers({"coord_mobile": new}))
            if not same:
                conn.execute(f"UPDATE institutions SET {field} = ?, updated_at = ? WHERE id = ?", (new, now, r["id"]))
                if field.endswith("email") and old.strip():
                    # what waits in the queue for this institution at the old address goes to the new one (never a sign-in mail)
                    words = [w for w in _match_words(conn, r) if w]
                    if words:
                        readdressed += conn.execute(
                            "UPDATE outbox SET to_addr = ? WHERE status = 'queued' AND priority >= 0 AND lower(to_addr) = ? AND ("
                            + " OR ".join("instr(subject, ?) > 0" for _ in words) + ")", (new, old.strip().lower(), *words)).rowcount
                conn.execute("INSERT INTO audit_log(user_id, actor, action, entity, entity_id, detail, ip, created_at) VALUES(NULL,?,?,?,?,?,'',?)",
                             (actor, "institution_updated", "institution", r["id"],
                              json.dumps({"ref": r["ref"], "field": field, "was": old, "now": new,
                                          "note": f"the details of the list of the Nodal Institution of {nodal_list['state']}, 26 November 2026"}),
                              now))
                changed.append([r["ref"], field])
    listed = {match[0]["id"] for match in found.values()}
    out = [r for r in rows if r["id"] not in listed]
    kept = [r for r in out if conn.execute(
        "SELECT 1 FROM applications WHERE (id = ? OR institution_id = ?) AND COALESCE(status, '') NOT IN ('withdrawn', 'rejected')",
        (r["application_id"] or 0, r["id"])).fetchone()]
    declined = [r for r in out if r not in kept]
    with_students = [r["ref"] for r in declined if r["winner_id"] or conn.execute(
        "SELECT 1 FROM campus_students WHERE institution_id = ?", (r["id"],)).fetchone()]
    withdrawn = 0
    for r in declined:
        words = _match_words(conn, r)
        if words:
            withdrawn += conn.execute(
                "UPDATE outbox SET status = 'failed', error = 'withdrawn: the institution is declined (" + actor[8:] + ")', next_try = NULL "
                "WHERE status = 'queued' AND priority >= 0 AND (" + " OR ".join("instr(subject, ?) > 0" for _ in words) + ")",
                words).rowcount
    conn.executemany("INSERT INTO audit_log(user_id, actor, action, entity, entity_id, detail, ip, created_at) VALUES(NULL,?,?,?,?,?,'',?)",
                     [(actor, "institution_declined", "institution", r["id"],
                       json.dumps({"ref": r["ref"], "was": r["status"], "note": nodal_list["note"]}), now) for r in declined])
    conn.executemany("UPDATE institutions SET status = 'declined', decision_note = ?, decided_at = ?, invite_token = NULL, updated_at = ? "
                     "WHERE id = ?", [(nodal_list["note"], now, now, r["id"]) for r in declined])
    done = {"listed": [match[0]["ref"] for match in found.values()], "changed": changed, "declined": [r["ref"] for r in declined],
            "kept_nominated": [r["ref"] for r in kept], "declined_with_students": with_students, "mails_withdrawn": withdrawn,
            "mails_readdressed": readdressed}
    conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, json.dumps(done), now))


def init_db(app):
    """Create tables, apply additive migrations and seed reference data."""
    path = app.config["DATABASE"]
    path.parent.mkdir(parents=True, exist_ok=True)
    app.config["UPLOAD_DIR"].mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    _ensure_columns(conn)
    now = utcnow()

    for key, value in DEFAULT_SETTINGS.items():
        conn.execute(
            "INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)",
            (key, value, now),
        )
    for key, old_values in RETIRED_DEFAULTS.items():
        for old in old_values:
            conn.execute("UPDATE settings SET value = ?, updated_at = ? WHERE key = ? AND value = ?",
                         (DEFAULT_SETTINGS[key], now, key, old))
    # no ceiling on the institutions selected (1.2.178): off once; CICT may switch it on again in the Console
    if not conn.execute("SELECT 1 FROM settings WHERE key = 'migrate.cap_off_1112'").fetchone():
        conn.execute("UPDATE settings SET value = '0', updated_at = ? WHERE key = 'hei.cap_annexure'", (now,))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", ("migrate.cap_off_1112", "1", now))
    # "hide all the marks" (CICT, 16 November 2026, 1.2.191): "Marks recorded: N of M" leaves the dashboard, once; CICT may show it
    # again in the Console
    if not conn.execute("SELECT 1 FROM settings WHERE key = 'migrate.marks_off_1116'").fetchone():
        conn.execute("UPDATE settings SET value = '0', updated_at = ? WHERE key = 'dashboard.marks'", (now,))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", ("migrate.marks_off_1116", "1", now))
    # "from home to take it news" (CICT, 30 November 2026, 1.2.248): the band of the press release of 27 November 2026 leaves the home
    # page, once (the release has its card on "KTS 5.0 in the news"); CICT may show the band again in the Console
    if not conn.execute("SELECT 1 FROM settings WHERE key = 'migrate.pib_off_1130'").fetchone():
        conn.execute("UPDATE settings SET value = '0', updated_at = ? WHERE key = 'home.pib'", (now,))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", ("migrate.pib_off_1130", "1", now))
    # "remove https://kts.cict.in/files/gallery/20261130-14ef975b49f86472.jpg" (CICT, 30 November 2026, 1.2.248): that photograph of
    # the Gallery, put in through the Console the same day, is no longer published, once - it leaves the public pages and its address
    # answers "not found"; it is kept in the Console, where CICT may delete it for good or show it again
    if not conn.execute("SELECT 1 FROM settings WHERE key = 'migrate.gallery_off_1130'").fetchone():
        conn.execute("UPDATE gallery_photos SET published = 0 WHERE file_path = 'gallery/20261130-14ef975b49f86472.jpg'")
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", ("migrate.gallery_off_1130", "1", now))
    # The institutions sign in with the e-mail address and the mobile number of the coordinator, and no code is mailed (1.2.251;
    # CICT, 1 December 2026, of the ways to sign in - the mailed code, the last four digits of the number, no code at all: "E-mail +
    # coordinator's full mobile number ... build this"). The way of 1.2.216, which the Console had switched back to the mailed code:
    # inst.code_mail is switched off once; CICT may switch the mailed code on again in the Console (Settings > Mail)
    if not conn.execute("SELECT 1 FROM settings WHERE key = 'migrate.code_mail_off_1201'").fetchone():
        conn.execute("UPDATE settings SET value = '0', updated_at = ? WHERE key = 'inst.code_mail'", (now,))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", ("migrate.code_mail_off_1201", "1", now))
    # no ceiling on the institutions selected, for all the States/UTs (1.2.199; CICT, 17 November 2026: "i cannot select a new
    # institution. No higher ceiling add for all the states"): the two settings of a ceiling are switched off once more; they are
    # no longer among the Settings of the Console
    if not conn.execute("SELECT 1 FROM settings WHERE key = 'migrate.cap_off_1117'").fetchone():
        conn.execute("UPDATE settings SET value = '0', updated_at = ? WHERE key IN ('hei.cap_annexure', 'hei.max_per_state')", (now,))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", ("migrate.cap_off_1117", "1", now))
    # every institution that has registered is a Participating Institution (1.2.201; CICT, 17 November 2026: "every institute is
    # registered not selected" - asked: "All registered take part"): those that awaited the selection become Participating
    # Institutions, once, each with a line of the audit log; one that its Nodal Institution invited and that has not completed
    # its registration stays as it is. The second mark holds them for the mail that tells each of it once the portal has
    # started ("Yes, mail them": heis.mail_pending_registered)
    if not conn.execute("SELECT 1 FROM settings WHERE key = 'migrate.pending_registered_1117'").fetchone():
        moved = conn.execute("SELECT id, ref FROM institutions WHERE status = 'pending' AND (invited_by IS NULL OR head_name != '') "
                             "ORDER BY id").fetchall()
        conn.executemany(
            "INSERT INTO audit_log(user_id, actor, action, entity, entity_id, detail, ip, created_at) VALUES(NULL,?,?,?,?,?,'',?)",
            [("release 1.2.201", "institution_accepted", "institution", r["id"],
              json.dumps({"ref": r["ref"], "was": "pending",
                          "note": "every institution that has registered is a Participating Institution (CICT, 17 November 2026)"}),
              now) for r in moved])
        conn.executemany("UPDATE institutions SET status = 'accepted', decided_at = COALESCE(decided_at, ?), updated_at = ? WHERE id = ?",
                         [(now, now, r["id"]) for r in moved])
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)",
                     ("migrate.pending_registered_1117", str(len(moved)), now))
        conn.execute("INSERT OR REPLACE INTO settings(key, value, updated_at) VALUES(?,?,?)",
                     ("mail.pending_registered_1117", json.dumps([r["id"] for r in moved]), now))
    # The list of the Nodal Officer of Jammu and Kashmir (1.2.218; CICT, 26 November 2026: "Jammu and Kashmir has (67) institutions
    # registered. But the nodal officer suggests 46. so add new list" - asked what becomes of the others: "Decline them"): the
    # institutions of Jammu and Kashmir and of Ladakh registered up to JK_LIST_UNTIL (an invited one: when it completed its
    # registration) that are not on the list are declined, once, each with a line of the audit log and no mail; one whose
    # nomination is submitted already (and neither withdrawn nor rejected) stays as it is. Mails that wait in the queue for a
    # declined one (its name or reference in the subject; never a sign-in mail) are withdrawn. The mark holds the references
    # declined, those kept, those with students of their own, and the number of mails withdrawn; CICT can accept any of them again
    # in the Console. A declined one cannot register again under its name (heis.duplicate).
    mark = "migrate.jk_list_1126"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        rows = conn.execute("SELECT id, ref, name, status, application_id, winner_id FROM institutions "
                            "WHERE state IN ('Jammu and Kashmir', 'Ladakh') AND status IN ('accepted', 'pending', 'reserve') "
                            "AND ((invited_by IS NULL AND created_at <= ?) OR (invited_by IS NOT NULL AND COALESCE(decided_at, created_at) <= ?)) "
                            "ORDER BY id", (JK_LIST_UNTIL, JK_LIST_UNTIL)).fetchall()
        out = [r for r in rows if (r["ref"] or "").strip() not in JK_SELECTED_1126]
        kept = [r for r in out if conn.execute(
            "SELECT 1 FROM applications WHERE (id = ? OR institution_id = ?) AND COALESCE(status, '') NOT IN ('withdrawn', 'rejected')",
            (r["application_id"] or 0, r["id"])).fetchone()]
        declined = [r for r in out if r not in kept]
        with_students = [r["ref"] for r in declined if r["winner_id"] or conn.execute(
            "SELECT 1 FROM campus_students WHERE institution_id = ?", (r["id"],)).fetchone()]
        withdrawn = 0
        for r in declined:
            words = [w for w in ((r["ref"] or "").strip(), (r["name"] or "").strip()) if len(w) >= 6]
            if words:
                withdrawn += conn.execute(
                    "UPDATE outbox SET status = 'failed', error = 'withdrawn: the institution is declined (1.2.218)', next_try = NULL "
                    "WHERE status = 'queued' AND priority >= 0 AND (" + " OR ".join("instr(subject, ?) > 0" for _ in words) + ")",
                    words).rowcount
        conn.executemany(
            "INSERT INTO audit_log(user_id, actor, action, entity, entity_id, detail, ip, created_at) VALUES(NULL,?,?,?,?,?,'',?)",
            [("release 1.2.218", "institution_declined", "institution", r["id"],
              json.dumps({"ref": r["ref"], "was": r["status"], "note": JK_LIST_NOTE}), now) for r in declined])
        conn.executemany("UPDATE institutions SET status = 'declined', decision_note = ?, decided_at = ?, invite_token = NULL, "
                         "updated_at = ? WHERE id = ?", [(JK_LIST_NOTE, now, now, r["id"]) for r in declined])
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)",
                     (mark, json.dumps({"declined": [r["ref"] for r in declined], "kept_nominated": [r["ref"] for r in kept],
                                        "declined_with_students": with_students, "mails_withdrawn": withdrawn}), now))
    # The lists of the Nodal Institutions of Puducherry and of Andhra Pradesh (1.2.220): once for each list
    for nodal_list in NODAL_LISTS_1126:
        _apply_nodal_list(conn, now, nodal_list)
    # Puducherry: nominations only from the institutions of its list (1.2.225; CICT, 26 November 2026: "from the selected
    # institutions of Puducherry only i have to get the students registration / nomination"): the others registered up to the time
    # of the list, kept by 1.2.220 for a nomination they had submitted, are declined too and those nominations withdrawn, once
    _strict_kept(conn, now, "migrate.py_list_1126", "migrate.py_strict_1126", ("Puducherry",), "Puducherry",
                 next(entry for entry in NODAL_LISTS_1126 if entry["key"] == "py")["note"], "release 1.2.225")
    # ... and in Jammu and Kashmir and Ladakh, Chhattisgarh, Jharkhand, Madhya Pradesh and Maharashtra (1.2.226; CICT, 26 November
    # 2026, of the institutions kept there for a submitted nomination: "Yes" - declined, their nominations withdrawn, as for
    # Puducherry), each once; the lists of the other States/UTs are left as they are
    _strict_kept(conn, now, "migrate.jk_list_1126", "migrate.jk_strict_1126", ("Jammu and Kashmir", "Ladakh"), "Jammu and Kashmir and Ladakh",
                 JK_LIST_NOTE, "release 1.2.226")
    for key in ("cg", "jh", "mp", "mh"):
        entry = next(nodal_list for nodal_list in NODAL_LISTS_1126 if nodal_list["key"] == key)
        _strict_kept(conn, now, f"migrate.{key}_list_1126", f"migrate.{key}_strict_1126", (entry["state"],), entry["state"], entry["note"],
                     "release 1.2.226")
    # ... and in Sikkim and Rajasthan (1.2.227; CICT, 26 November 2026: "yes, decline Sikkim and Rajasthan too"), each once
    for key in ("sk", "rj"):
        entry = next(nodal_list for nodal_list in NODAL_LISTS_1126 if nodal_list["key"] == key)
        _strict_kept(conn, now, f"migrate.{key}_list_1126", f"migrate.{key}_strict_1126", (entry["state"],), entry["state"], entry["note"],
                     "release 1.2.227")
    # ... and in Tamil Nadu and the Andaman and Nicobar Islands (1.2.230; CICT, 26 November 2026, asked of an institution not on the
    # list that has submitted a nomination: "Decline and withdraw"), each once
    # A second registration of an institution that is on the list of Tamil Nadu (its name written otherwise, or its other campus)
    # is left as the list step left it: if the nomination of the selected institution was submitted under it, it is not withdrawn
    # by this step - CICT sees it in the Console and decides (TN_COPIES_1126).
    for key in ("tn", "an"):
        entry = next(nodal_list for nodal_list in NODAL_LISTS_1126 if nodal_list["key"] == key)
        _strict_kept(conn, now, f"migrate.{key}_list_1126", f"migrate.{key}_strict_1126", (entry["state"],), entry["state"], entry["note"],
                     "release 1.2.230", spare=TN_COPIES_1126 if key == "tn" else ())
    # the reserve list is no more (1.2.198; CICT, 17 November 2026: "remove the reserve list condition" - of the institutions on
    # it: "Selected, like the 551"): each becomes a selected Participating Institution, once, with a line of the audit log. The
    # mark holds the number of them; a second mark holds them, for the mail that tells each of it once the portal has started
    # ("for the reserve list send an email": heis.mail_reserve_selected)
    if not conn.execute("SELECT 1 FROM settings WHERE key = 'migrate.reserve_off_1117'").fetchone():
        moved = conn.execute("SELECT id, ref FROM institutions WHERE status = 'reserve' ORDER BY id").fetchall()
        conn.executemany(
            "INSERT INTO audit_log(user_id, actor, action, entity, entity_id, detail, ip, created_at) VALUES(NULL,?,?,?,?,?,'',?)",
            [("release 1.2.198", "institution_accepted", "institution", r["id"],
              json.dumps({"ref": r["ref"], "was": "reserve", "note": "the reserve list is no more (CICT, 17 November 2026)"}),
              now) for r in moved])
        conn.execute("UPDATE institutions SET status = 'accepted', updated_at = ? WHERE status = 'reserve'", (now,))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)",
                     ("migrate.reserve_off_1117", str(len(moved)), now))
        conn.execute("INSERT OR REPLACE INTO settings(key, value, updated_at) VALUES(?,?,?)",
                     ("migrate.reserve_off_1117.mail", json.dumps([r["id"] for r in moved]), now))
    if not conn.execute("SELECT 1 FROM settings WHERE key = 'migrate.revised_do'").fetchone():
        for key in REVISED_DO_DATES:
            conn.execute("UPDATE settings SET value = ?, updated_at = ? WHERE key = ?", (DEFAULT_SETTINGS[key], now, key))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", ("migrate.revised_do", "1", now))
    if not conn.execute("SELECT 1 FROM settings WHERE key = 'migrate.revised_do2'").fetchone():
        for key in REVISED_DO2_DATES:
            conn.execute("UPDATE settings SET value = ?, updated_at = ? WHERE key = ?", (DEFAULT_SETTINGS[key], now, key))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", ("migrate.revised_do2", "1", now))
    if not conn.execute("SELECT 1 FROM settings WHERE key = 'migrate.exam_days'").fetchone():
        for key in EXAM_DAYS:
            conn.execute("UPDATE settings SET value = ?, updated_at = ? WHERE key = ?", (DEFAULT_SETTINGS[key], now, key))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", ("migrate.exam_days", "1", now))

    if conn.execute("SELECT COUNT(*) FROM agencies").fetchone()[0] == 0:
        seed_path = app.config["DATA_DIR"] / "agencies.json"
        if seed_path.exists():
            agencies = json.loads(seed_path.read_text(encoding="utf-8"))
            for i, a in enumerate(agencies):
                conn.execute(
                    "INSERT INTO agencies(code, name, short_name, kind, role_desc, website, sort_order) "
                    "VALUES(?,?,?,?,?,?,?)",
                    (a["code"], a["name"], a["short"], a["kind"], a["role"], a.get("website", ""), (i + 1) * 10),
                )

    # Entries of the repository that every installation carries (data/resources.json). Each is put
    # in once for each database, so an entry that an administrator has deleted does not come back,
    # and not at all when an entry with the same address is there already.
    seed_path = app.config["DATA_DIR"] / "resources.json"
    if seed_path.exists():
        # the story of couplet 3 of PM eVidya CICT - Tamil (1.2.101) takes its place among the stories, which stand in the
        # order of the couplets: the eight after it move one place on (439-446 to 440-447), once, where they still have the
        # place they were given; before the new entries are put in, so that a new database is left as the file has it
        later = [r["url"] for r in json.loads(seed_path.read_text(encoding="utf-8"))
                 if r["category"] == "video_pmevidya" and r.get("sort_order", 100) > 439]
        if later and not conn.execute("SELECT 1 FROM settings WHERE key = 'migrate.pmevidya.couplet3'").fetchone():
            conn.execute("UPDATE resources SET sort_order = sort_order + 1 WHERE sort_order BETWEEN 439 AND 446 AND url IN (%s)"
                         % ", ".join("?" * len(later)), later)
            conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)",
                         ("migrate.pmevidya.couplet3", "1", now))
        for r in json.loads(seed_path.read_text(encoding="utf-8")):
            mark = f"seed.resource.{r['key']}"
            if conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
                continue
            if not conn.execute("SELECT 1 FROM resources WHERE url = ?", (r["url"],)).fetchone():
                conn.execute(
                    "INSERT INTO resources(title, description, category, lang, url, published, featured, sort_order, "
                    "created_at, updated_at) VALUES(?,?,?,?,?,1,?,?,?,?)",
                    (r["title"], r["description"], r["category"], r.get("lang", ""), r["url"],
                     r.get("featured", 0), r.get("sort_order", 100), now, now),
                )
            conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))
        # "Syllabus" became "Study material" (3 Nov 2026, 1.2.148): the title of the entry of the study book, once, where it is
        # still the one it came with (an entry the Console has renamed keeps its name)
        if not conn.execute("SELECT 1 FROM settings WHERE key = 'migrate.resource.study_material'").fetchone():
            conn.execute("UPDATE resources SET title = ? WHERE url = '/syllabus' AND title = ?",
                         ("Thirukkural Payilvom · Study material for the institution-level assessment", "Thirukkural Payilvom · Syllabus for the institution-level assessment"))
            conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)",
                         ("migrate.resource.study_material", "1", now))
        # Valluvar's Pond plays inside the portal (1.2.186): the entry of 1.2.184, which led to the game on the site of its makers
        # and was not featured, leads to the page of the portal and is featured; once, and only where the entry is still as it came
        # (an entry the Console has changed keeps what it was given)
        if not conn.execute("SELECT 1 FROM settings WHERE key = 'migrate.resource.pond_page'").fetchone():
            pond = next((r for r in json.loads(seed_path.read_text(encoding="utf-8")) if r["key"] == "valluvar-pond"), None)
            if pond:
                conn.execute("UPDATE resources SET url = ?, description = ?, featured = ?, sort_order = ?, updated_at = ? "
                             "WHERE url = 'https://adhavan18.github.io/valluvar-pond/' AND featured = 0 AND sort_order = 16",
                             (pond["url"], pond["description"], pond.get("featured", 0), pond.get("sort_order", 100), now))
            conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)",
                         ("migrate.resource.pond_page", "1", now))
        # the Thirukkural stories of PM eVidya CICT - Tamil, put in among the Thirukkural videos (1.2.93), have a tab of
        # their own (1.2.94): they move to it once; an entry that the Console puts back or elsewhere later stays there
        moved = [r["url"] for r in json.loads(seed_path.read_text(encoding="utf-8")) if r["category"] == "video_pmevidya"]
        if moved and not conn.execute("SELECT 1 FROM settings WHERE key = 'migrate.video_pmevidya'").fetchone():
            conn.execute("UPDATE resources SET category = 'video_pmevidya' WHERE category = 'video_kural' AND url IN (%s)"
                         % ", ".join("?" * len(moved)), moved)
            conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)",
                         ("migrate.video_pmevidya", "1", now))

    # Photographs of the gallery that every installation carries (data/gallery.json, 1.2.95): each is put in once, so that
    # one the Console deletes does not come back. The file stays in data/gallery/ and is served from there (utils.file_folder).
    seed_path = app.config["DATA_DIR"] / "gallery.json"
    if seed_path.exists():
        for p in json.loads(seed_path.read_text(encoding="utf-8")):
            mark = f"seed.gallery.{p['key']}"
            if conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
                continue
            source = app.config["DATA_DIR"] / "gallery" / p["file"]
            if source.exists() and not conn.execute("SELECT 1 FROM gallery_photos WHERE file_path = ?",
                                                    ("gallery/" + p["file"],)).fetchone():
                conn.execute("INSERT INTO gallery_photos(album, caption, taken_on, file_path, file_name, file_size, published, "
                             "sort_order, created_at) VALUES(?,?,?,?,?,?,1,?,?)",
                             (p["album"], p["caption"], p["taken_on"], "gallery/" + p["file"], p["file"], source.stat().st_size,
                              p.get("sort_order", 100), now))
            conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))
    # MyGov's picture of the quiz in 12 languages stands in the album in the place of the poster of 24 November, which names the
    # days of then, "24 November – 12 December 2026" (1.2.256; CICT, 2 December 2026: "remove old and add this" - "gallery and news
    # as well"): the poster is taken off the public Gallery once; it stays in the Console, where CICT may show it again or delete it
    mark = "migrate.gallery_mygov_quiz_1202"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        conn.execute("UPDATE gallery_photos SET published = 0 WHERE file_path = ?", ("gallery/" + MYGOV_QUIZ_POSTER_1124,))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))

    # The timeline of the programme (data/timeline.json), as events of the schedule. Each is put
    # in once for each database, as the entries of the repository are, and not at all when an
    # event with the same title is there already. The dates kept as settings (registration, the
    # test, the Sangamam itself) are not among them: the schedule takes those from the settings.
    seed_path = app.config["DATA_DIR"] / "timeline.json"
    if seed_path.exists():
        for e in json.loads(seed_path.read_text(encoding="utf-8")):
            mark = f"seed.event.{e['key']}"
            if conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
                continue
            if not conn.execute("SELECT 1 FROM events WHERE title = ?", (e["title"],)).fetchone():
                agency = conn.execute("SELECT id FROM agencies WHERE code = ?", (e.get("agency", ""),)).fetchone()
                conn.execute(
                    "INSERT INTO events(title, description, kind, starts_at, ends_at, agency_id, published, created_at, updated_at) "
                    "VALUES(?,?,?,?,?,?,1,?,?)",
                    (e["title"], e.get("description", ""), e["kind"], e["starts"] + "T00:00",
                     e["ends"] + "T00:00" if e.get("ends") else None, agency[0] if agency else None, now, now),
                )
            conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))
        seeds = {e["key"]: e for e in json.loads(seed_path.read_text(encoding="utf-8"))}
        for key, olds in RETIRED_EVENT_TITLES.items():
            e = seeds.get(key)
            if e is None:
                continue
            for old in olds:
                conn.execute("UPDATE events SET title = ?, updated_at = ? WHERE title = ?", (e["title"], now, old))
        # the days of an event that an earlier version put in, still unchanged, become those of the file
        for key, olds in RETIRED_EVENT_DAYS.items():
            e = seeds.get(key)
            if e is None:
                continue
            new = (e["starts"] + "T00:00", e["ends"] + "T00:00" if e.get("ends") else None)
            for starts, ends in olds:
                conn.execute("UPDATE events SET starts_at = ?, ends_at = ?, updated_at = ? "
                             "WHERE title = ? AND starts_at = ? AND ends_at IS ?",
                             (new[0], new[1], now, e["title"], starts, ends))
        # the steps the revised D.O. letter no longer has leave the schedule, once
        if not conn.execute("SELECT 1 FROM settings WHERE key = 'migrate.revised_do.events'").fetchone():
            for title, starts, ends in RETIRED_EVENTS:
                conn.execute("UPDATE events SET published = 0, updated_at = ? WHERE title = ? AND starts_at = ? AND ends_at IS ?",
                             (now, title, starts, ends))
            conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", ("migrate.revised_do.events", "1", now))

    # The State/UT-wise list of the Nodal Higher Educational Institutions (data/nodal_heis.json), as
    # a circular pinned among the notices (1.2.51). Put in once for each database, as the events are:
    # a notice that CICT has changed or deleted in the console stays so, and none is added when a
    # notice with the same title is there already.
    seed_path = app.config["DATA_DIR"] / "nodal_heis.json"
    # the circular as 1.2.51 put it in, with the tentative allocation, takes the numbers and the text of the revised D.O.
    # letter (26 October 2026), once
    if seed_path.exists() and not conn.execute("SELECT 1 FROM settings WHERE key = 'migrate.revised_do.notice'").fetchone():
        title, body = nodal_notice(json.loads(seed_path.read_text(encoding="utf-8")))
        conn.execute("UPDATE notices SET body = ?, updated_at = ? WHERE title = ? AND body LIKE '%allocation is tentative%'",
                     (body, now, title))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", ("migrate.revised_do.notice", "1", now))
    # the circular with the numbers and the days of 26 October takes those of the D.O. letter of 31 October 2026, once (1.2.133)
    if seed_path.exists() and not conn.execute("SELECT 1 FROM settings WHERE key = 'migrate.revised_do2.notice'").fetchone():
        title, body = nodal_notice(json.loads(seed_path.read_text(encoding="utf-8")))
        conn.execute("UPDATE notices SET body = ?, updated_at = ? WHERE title = ? AND body LIKE '%up to 10 November 2026%'",
                     (body, now, title))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", ("migrate.revised_do2.notice", "1", now))
    # the pairs of Annexure-I of 31 October 2026 (1.2.135): the circular names each row as the letter does, once; a circular
    # CICT has rewritten is left alone
    if seed_path.exists() and not conn.execute("SELECT 1 FROM settings WHERE key = 'migrate.annex1_pairs.notice'").fetchone():
        title, body = nodal_notice(json.loads(seed_path.read_text(encoding="utf-8")))
        conn.execute("UPDATE notices SET body = ?, updated_at = ? WHERE title = ? AND body LIKE '%7. Gujarat: Central University of Gujarat (50)%'",
                     (body, now, title))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", ("migrate.annex1_pairs.notice", "1", now))
    mark = "seed.notice.nodal_heis"
    if seed_path.exists() and not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        title, body = nodal_notice(json.loads(seed_path.read_text(encoding="utf-8")))
        if not conn.execute("SELECT 1 FROM notices WHERE title = ?", (title,)).fetchone():
            conn.execute("INSERT INTO notices(title, body, category, lang, pinned, published, attachment, link, created_at, updated_at) "
                         "VALUES(?,?,'circular','en',1,1,'',?,?,?)", (title, body, NODAL_NOTICE_LINK, now, now))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))

    # The D.O. letter of 31 October 2026 (1.2.133), pinned among the notices and circulars with the letter itself, which the
    # portal carries (data/notices/): put in once for each database, as the circular is; none is added when a notice with the
    # same title is there already (as when CICT put the letter in itself).
    mark = "seed.notice.do_31oct"
    if (app.config["DATA_DIR"] / DO_NOTICE_FILE).is_file() and not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        if not conn.execute("SELECT 1 FROM notices WHERE title = ?", (DO_NOTICE[0],)).fetchone():
            conn.execute("INSERT INTO notices(title, body, category, lang, pinned, published, attachment, link, created_at, updated_at) "
                         "VALUES(?,?,'circular','en',1,1,?,'/schedule',?,?)", (DO_NOTICE[0], DO_NOTICE[1], DO_NOTICE_FILE, now, now))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))
    # its number as the letter prints it (1.2.152): "16-2/2026-Skt.I (Pt.)"; the notice put in before takes it, once, where its text is
    # still the one put in
    mark = "migrate.do_31oct.number"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        conn.execute("UPDATE notices SET body = ?, updated_at = ? WHERE title = ? AND body = ?",
                     (DO_NOTICE[1], now, DO_NOTICE[0], DO_NOTICE[1].replace("16-2/2026-Skt.I (Pt.)", "16-2/2026-Skt.(Pt.)")))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))

    # The D.O. letter of 31 October 2026 (1.2.155): the notice of the letter (the video of the presentation, the Registrar's mobiles),
    # the circular of the Nodal HEIs and the launch notice take their present text where a database holds the earlier one unchanged;
    # the marks of Annexure-V recorded on the six criteria of the letter of 26 October no longer count (their total is cleared, the
    # marks stay recorded); CICT's central online test is switched off (the user, 4 November 2026). Each once.
    mark = "migrate.do_31oct.1155"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        before = DO_NOTICE[1].replace("recorded; the institution submits the video recording of the presentation to CICT.", "recorded.") \
                             .replace("registrar@cict.in, mobile 9790325518 / 9965734497.", "registrar@cict.in.")
        conn.execute("UPDATE notices SET body = ?, updated_at = ? WHERE title = ? AND body = ?", (DO_NOTICE[1], now, DO_NOTICE[0], before))
        if seed_path.exists():
            title, body = nodal_notice(json.loads(seed_path.read_text(encoding="utf-8")))
            before = body.replace("The Participating Institutions selected by the Nodal Institutions are listed",
                                  "The participating institutions accepted so far are listed")
            conn.execute("UPDATE notices SET body = ?, updated_at = ? WHERE title = ? AND body = ?", (body, now, title, before))
        conn.execute("UPDATE notices SET body = ?, updated_at = ? WHERE title = ? AND body = ?",
                     (LAUNCH_NOTICE[1], now, LAUNCH_NOTICE[0], LAUNCH_BODY_1154))
        conn.execute("UPDATE institutions SET sop_total = NULL WHERE sop_total IS NOT NULL AND sop_scores LIKE '%\"record\"%'")
        conn.execute("UPDATE settings SET value = '0', updated_at = ? WHERE key = 'exam.open' AND value != '0'", (now,))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))

    # The Ministry's revision of the timeline of 10 November 2026 (1.2.172): its notice, pinned, put in once (none when a notice
    # with its title is there); the circular of the Nodal Institutions and the launch notice take the revised days where a
    # database holds their text of the letter of 31 October unchanged
    mark = "seed.notice.ext_10nov"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        if not conn.execute("SELECT 1 FROM notices WHERE title = ?", (EXT_NOTICE[0],)).fetchone():
            conn.execute("INSERT INTO notices(title, body, category, lang, pinned, published, attachment, link, created_at, updated_at) "
                         "VALUES(?,?,'circular','en',1,1,'','/schedule',?,?)", (EXT_NOTICE[0], EXT_NOTICE[1], now, now))
        if seed_path.exists():
            title, body = nodal_notice(json.loads(seed_path.read_text(encoding="utf-8")))
            conn.execute("UPDATE notices SET body = ?, updated_at = ? WHERE title = ? AND body = ?",
                         (body, now, title, body.replace(NODAL_DAYS, NODAL_DAYS_1171)))
        conn.execute("UPDATE notices SET body = ?, updated_at = ? WHERE title = ? AND body = ?",
                     (LAUNCH_NOTICE[1], now, LAUNCH_NOTICE[0], LAUNCH_BODY_1171))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))

    # The registration of institutions up to 21 November and their selection on 22 November 2026 (1.2.203; CICT, 18 November
    # 2026): the circular of the Nodal Institutions and the notice of the launch take the two days where a database holds their
    # text of before unchanged, once
    mark = "migrate.dates_1118.notices"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        if seed_path.exists():
            title, body = nodal_notice(json.loads(seed_path.read_text(encoding="utf-8")))
            conn.execute("UPDATE notices SET body = ?, updated_at = ? WHERE title = ? AND body = ?",
                         (body, now, title, body.replace(NODAL_DAYS, NODAL_DAYS_1202)))
        conn.execute("UPDATE notices SET body = ?, updated_at = ? WHERE title = ? AND body = ?",
                     (LAUNCH_NOTICE[1], now, LAUNCH_NOTICE[0], LAUNCH_BODY_1202))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))

    # The registration of institutions, the assessment and the nomination up to 27 November 2026 (1.2.209; CICT, 22 November
    # 2026): the circular of the Nodal Institutions and the notice of the launch take the days where a database holds their text
    # of before unchanged, once
    mark = "migrate.dates_1122.notices"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        if seed_path.exists():
            title, body = nodal_notice(json.loads(seed_path.read_text(encoding="utf-8")))
            conn.execute("UPDATE notices SET body = ?, updated_at = ? WHERE title = ? AND body = ?",
                         (body, now, title, body.replace(NODAL_DAYS, NODAL_DAYS_1208)))
        conn.execute("UPDATE notices SET body = ?, updated_at = ? WHERE title = ? AND body = ?",
                     (LAUNCH_NOTICE[1], now, LAUNCH_NOTICE[0], LAUNCH_BODY_1208))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))

    # The D.O. letter of 13 November 2026 to the States/UTs, with the revised timeline (1.2.189): pinned among the notices and
    # circulars with the letter itself (data/notices/), put in once for each database; none is added when a notice with its title
    # is there already (as when CICT put the letter in itself). The notice of the letter of 31 October says that its timeline has
    # been revised since, where its text is still the one put in.
    mark = "seed.notice.do_13nov"
    if (app.config["DATA_DIR"] / DO13_NOTICE_FILE).is_file() and not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        if not conn.execute("SELECT 1 FROM notices WHERE title = ?", (DO13_NOTICE[0],)).fetchone():
            conn.execute("INSERT INTO notices(title, body, category, lang, pinned, published, attachment, link, created_at, updated_at) "
                         "VALUES(?,?,'circular','en',1,1,?,'/schedule',?,?)", (DO13_NOTICE[0], DO13_NOTICE[1], DO13_NOTICE_FILE, now, now))
        conn.execute("UPDATE notices SET body = ?, updated_at = ? WHERE title = ? AND body = ?",
                     (DO_NOTICE[1], now, DO_NOTICE[0], DO_NOTICE[1].replace(DO_TIMELINE_LINE, DO_TIMELINE_LINE_1189)))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))

    # The circular of AICTE of 13 November 2026 to the technical universities and the AICTE-approved institutions (1.2.197; CICT,
    # 17 November 2026: "pin the letter"): pinned among the notices and circulars with the circular itself (data/notices/), put in
    # once for each database; none is added when a notice with its title is there already.
    mark = "seed.notice.aicte_13nov"
    if (app.config["DATA_DIR"] / AICTE13_NOTICE_FILE).is_file() and not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        if not conn.execute("SELECT 1 FROM notices WHERE title = ?", (AICTE13_NOTICE[0],)).fetchone():
            conn.execute("INSERT INTO notices(title, body, category, lang, pinned, published, attachment, link, created_at, updated_at) "
                         "VALUES(?,?,'circular','en',1,1,?,'/schedule',?,?)", (AICTE13_NOTICE[0], AICTE13_NOTICE[1], AICTE13_NOTICE_FILE, now, now))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))

    # The registration of institutions extended to 21 November 2026 (1.2.204): its notice, pinned, put in once for each
    # database; none is added when a notice with its title is there already.
    mark = "seed.notice.ext_21nov"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        if not conn.execute("SELECT 1 FROM notices WHERE title = ?", (EXT21_NOTICE[0],)).fetchone():
            conn.execute("INSERT INTO notices(title, body, category, lang, pinned, published, attachment, link, created_at, updated_at) "
                         "VALUES(?,?,'circular','en',1,1,'','/institutions/register',?,?)", (EXT21_NOTICE[0], EXT21_NOTICE[1], now, now))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))
    # ... and its hour, 5:00 PM (1.2.208; CICT, 21 November 2026): where the notice is as 1.2.204 put it, once
    mark = "migrate.ext21_hour_1121"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        conn.execute("UPDATE notices SET body = ?, updated_at = ? WHERE title = ? AND body = ?",
                     (EXT21_NOTICE[1], now, EXT21_NOTICE[0], EXT21_BODY_1207))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))
    # ... and taken off the notices (1.2.209; CICT, 22 November 2026: the registration extended again, its last day not posted on
    # the public pages), once; CICT may publish it again in the Console
    mark = "migrate.ext21_off_1122"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        conn.execute("UPDATE notices SET published = 0, updated_at = ? WHERE title = ?", (now, EXT21_NOTICE[0]))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))

    # The registration of institutions extended to 27 November 2026, 5:00 PM (1.2.210): its notice, pinned, put in once for each
    # database; none is added when a notice with its title is there already.
    mark = "seed.notice.ext_27nov"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        if not conn.execute("SELECT 1 FROM notices WHERE title = ?", (EXT27_NOTICE[0],)).fetchone():
            conn.execute("INSERT INTO notices(title, body, category, lang, pinned, published, attachment, link, created_at, updated_at) "
                         "VALUES(?,?,'circular','en',1,1,'','/institutions/register',?,?)", (EXT27_NOTICE[0], EXT27_NOTICE[1], now, now))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))

    # The Kashi Tamil Sangamam 5.0 Quiz on Thirukkural of MyGov (1.2.213): its notice, pinned, leading to the quiz, put in once for
    # each database; none is added when a notice with its title is there already.
    mark = "seed.notice.mygov_quiz"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        if not conn.execute("SELECT 1 FROM notices WHERE title = ?", (MYGOV_QUIZ_NOTICE[0],)).fetchone():
            conn.execute("INSERT INTO notices(title, body, category, lang, pinned, published, attachment, link, created_at, updated_at) "
                         "VALUES(?,?,'general','en',1,1,'',?,?,?)", (MYGOV_QUIZ_NOTICE[0], MYGOV_QUIZ_NOTICE[1], MYGOV_QUIZ_URL, now, now))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))
    # the two quizzes and their last dates (1.2.249; CICT, 30 November 2026: "On home page:"): the notice of 24 November takes the
    # words of today once, where it still stands as it came; a notice that CICT has reworded in the Console keeps its words
    mark = "migrate.mygov_quizzes_1130"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        conn.execute("UPDATE notices SET title = ?, body = ?, updated_at = ? WHERE link = ? AND title = ? AND body = ?",
                     (MYGOV_QUIZ_NOTICE_1130[0], MYGOV_QUIZ_NOTICE_1130[1], now, MYGOV_QUIZ_URL_1124, MYGOV_QUIZ_NOTICE_1124[0],
                      MYGOV_QUIZ_NOTICE_1124[1]))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))
    # the Kashi Tamil Sangamam 5.0 quiz at its new page, in 12 languages (1.2.256; CICT, 2 December 2026, with the link: "remove old
    # and add this on the home page"), once on a database of before: the notice leads to the new page, and takes the words of today
    # where it still stands as it came on 30 November; words that CICT has rewritten in the Console stay, and only the address of the
    # page of before in them gives way to that of the new
    mark = "migrate.mygov_quiz_1202"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        conn.execute("UPDATE notices SET link = ?, updated_at = ? WHERE link = ?", (MYGOV_QUIZ_URL, now, MYGOV_QUIZ_URL_1124))
        conn.execute("UPDATE notices SET body = ?, updated_at = ? WHERE link = ? AND body = ?",
                     (MYGOV_QUIZ_NOTICE[1], now, MYGOV_QUIZ_URL, MYGOV_QUIZ_NOTICE_1130[1]))
        conn.execute("UPDATE notices SET body = REPLACE(body, ?, ?), updated_at = ? WHERE link = ? AND INSTR(body, ?) > 0",
                     (MYGOV_QUIZ_URL_1124, MYGOV_QUIZ_PAGE, now, MYGOV_QUIZ_URL, MYGOV_QUIZ_URL_1124))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))

    # The nomination open again for the institutions on the lists of the Nodal Officers (1.2.236): its notice, pinned, leading to the
    # sign-in of the institutions, put in once for each database; none is added when a notice with its title is there already.
    # No mail goes with it.
    mark = "seed.notice.listed_nomination"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        if not conn.execute("SELECT 1 FROM notices WHERE title = ?", (LISTED_NOTICE[0],)).fetchone():
            conn.execute("INSERT INTO notices(title, body, category, lang, pinned, published, attachment, link, created_at, updated_at) "
                         "VALUES(?,?,'registration','en',1,1,'',?,?,?)", (LISTED_NOTICE[0], LISTED_NOTICE[1], LISTED_NOTICE_LINK, now, now))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))
    # Extended to 5 December 2026, 5:00 PM (1.2.251; CICT, 1 December 2026: "Extend"), once on a database of before: the last moment
    # where it is still 1 December 2026, 5:00 PM, and the title and the words of the notice, each where it still stands as it came
    # on 28 November. A moment that CICT has set in the Console, and words that it has rewritten there, stay. No mail goes with it.
    mark = "migrate.listed_until_1205"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        conn.execute("UPDATE settings SET value = '2026-12-05T17:00', updated_at = ? "
                     "WHERE key = 'nominate.listed_until' AND value = '2026-12-01T17:00'", (now,))
        conn.execute("UPDATE notices SET title = ?, updated_at = ? WHERE link = ? AND title = ?",
                     (LISTED_NOTICE_1201[0], now, LISTED_NOTICE_LINK, LISTED_NOTICE_1128[0]))
        conn.execute("UPDATE notices SET body = ?, updated_at = ? WHERE link = ? AND body = ?",
                     (LISTED_NOTICE_1201[1], now, LISTED_NOTICE_LINK, LISTED_NOTICE_1128[1]))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))
    # Extended to 10 December 2026, 5:00 PM (1.2.262; CICT, 7 December 2026: "extend the date to 10 December 2026 at 5.00 pm"), once
    # on a database of before: the last moment where it is still 5 December 2026, 5:00 PM, and the title and the words of the notice,
    # each where it still stands as it came on 1 December. A moment that CICT has set in the Console, and words that it has rewritten
    # there, stay; the notice stays published or not as it is. No mail goes with it.
    mark = "migrate.listed_until_1210"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        conn.execute("UPDATE settings SET value = '2026-12-10T17:00', updated_at = ? "
                     "WHERE key = 'nominate.listed_until' AND value = '2026-12-05T17:00'", (now,))
        conn.execute("UPDATE notices SET title = ?, updated_at = ? WHERE link = ? AND title = ?",
                     (LISTED_NOTICE_1207[0], now, LISTED_NOTICE_LINK, LISTED_NOTICE_1201[0]))
        conn.execute("UPDATE notices SET body = ?, updated_at = ? WHERE link = ? AND body = ?",
                     (LISTED_NOTICE_1207[1], now, LISTED_NOTICE_LINK, LISTED_NOTICE_1201[1]))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))
    # Extended to 11 December 2026, 5:00 PM (1.2.272; CICT, 10 December 2026, after the close of 5:00 PM: "extend to 11 December 2026,
    # 5:00 PM"), once on a database of before: the last moment where it is still 10 December 2026, 5:00 PM, and the title and the
    # words of the notice, each where it still stands as it came on 7 December. A moment that CICT has set in the Console, and words
    # that it has rewritten there, stay; the notice stays published or not as it is. No mail goes with it.
    mark = "migrate.listed_until_1211"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        conn.execute("UPDATE settings SET value = '2026-12-11T17:00', updated_at = ? "
                     "WHERE key = 'nominate.listed_until' AND value = '2026-12-10T17:00'", (now,))
        conn.execute("UPDATE notices SET title = ?, updated_at = ? WHERE link = ? AND title = ?",
                     (LISTED_NOTICE_1210[0], now, LISTED_NOTICE_LINK, LISTED_NOTICE_1207[0]))
        conn.execute("UPDATE notices SET body = ?, updated_at = ? WHERE link = ? AND body = ?",
                     (LISTED_NOTICE_1210[1], now, LISTED_NOTICE_LINK, LISTED_NOTICE_1207[1]))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))
    # Extended to 15 December 2026, 5:00 PM (1.2.275; CICT, 11 December 2026: "extend the date of Nomination from the Nodal list is
    # 15 Dec 2026"), once on a database of before: the last moment where it is still 11 December 2026, 5:00 PM, and the title and the
    # words of the notice, each where it still stands as it came on 10 December. A moment that CICT has set in the Console, and words
    # that it has rewritten there, stay; the notice stays published or not as it is. No mail goes with it.
    mark = "migrate.listed_until_1215"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        conn.execute("UPDATE settings SET value = '2026-12-15T17:00', updated_at = ? "
                     "WHERE key = 'nominate.listed_until' AND value = '2026-12-11T17:00'", (now,))
        conn.execute("UPDATE notices SET title = ?, updated_at = ? WHERE link = ? AND title = ?",
                     (LISTED_NOTICE_1211[0], now, LISTED_NOTICE_LINK, LISTED_NOTICE_1210[0]))
        conn.execute("UPDATE notices SET body = ?, updated_at = ? WHERE link = ? AND body = ?",
                     (LISTED_NOTICE_1211[1], now, LISTED_NOTICE_LINK, LISTED_NOTICE_1210[1]))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))
    # Extended to 31 December 2026, 5:00 PM (1.2.285; CICT, 23 December 2026: "extend the date of Nomination from the Nodal list is
    # 31 Dec 2026"), once on a database of before: the last moment where it is still 15 December 2026, 5:00 PM, and the title and the
    # words of the notice, each where it still stands as it came on 11 December. A moment that CICT has set in the Console, and words
    # that it has rewritten there, stay; the notice stays published or not as it is. No mail goes with it.
    mark = "migrate.listed_until_1231"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        conn.execute("UPDATE settings SET value = '2026-12-31T17:00', updated_at = ? "
                     "WHERE key = 'nominate.listed_until' AND value = '2026-12-15T17:00'", (now,))
        conn.execute("UPDATE notices SET title = ?, updated_at = ? WHERE link = ? AND title = ?",
                     (LISTED_NOTICE[0], now, LISTED_NOTICE_LINK, LISTED_NOTICE_1211[0]))
        conn.execute("UPDATE notices SET body = ?, updated_at = ? WHERE link = ? AND body = ?",
                     (LISTED_NOTICE[1], now, LISTED_NOTICE_LINK, LISTED_NOTICE_1211[1]))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))

    # The nomination opened again for Hidayatullah National Law University, Raipur (KTS5-HEI-08656) alone, up to 19 December 2026,
    # 5:00 PM IST (1.2.284; CICT, 17 December 2026: "yes, reopen it for HNLU"), once: the moment that CICT sets or clears in the
    # Console (Institutions > its page) stays. No mail goes with it.
    mark = "migrate.reopen_hnlu_1217"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        conn.execute("UPDATE institutions SET reopened_until = ?, updated_at = ? WHERE ref = ? AND reopened_until = ''",
                     ("2026-12-19T17:00", now, "KTS5-HEI-08656"))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))

    # The launch of 14 October 2026, 5:00 PM was postponed (1.2.69): on a database that has announced it already (its notice
    # was put in by an earlier start), the launch, registration and the banner are switched off, once. Nothing else changes,
    # and CICT switches them on again in the Console with the new moment; a new database is left as it is.
    mark = "seed.launch.postponed"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        if conn.execute("SELECT 1 FROM settings WHERE key = 'seed.notice.launch'").fetchone():
            for key in ("launch.on", "reg.open", "site.banner_on"):
                conn.execute("INSERT INTO settings(key, value, updated_at) VALUES(?, '0', ?) "
                             "ON CONFLICT(key) DO UPDATE SET value = '0', updated_at = excluded.updated_at", (key, now))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))

    # The launch took place on 22 October 2026 (1.2.95): on a database where it was switched off when it was postponed, the
    # launch, registration and the banner are switched on again, once; CICT may switch them off in the Console afterwards.
    mark = "seed.launch.done"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        if conn.execute("SELECT 1 FROM settings WHERE key = 'seed.launch.postponed'").fetchone():
            for key in ("launch.on", "reg.open", "site.banner_on"):
                conn.execute("INSERT INTO settings(key, value, updated_at) VALUES(?, '1', ?) "
                             "ON CONFLICT(key) DO UPDATE SET value = '1', updated_at = excluded.updated_at", (key, now))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))
    # the notice of before the launch, still unchanged, says that it took place, dated the day it is changed
    for title, body in RETIRED_LAUNCH_NOTICES:
        conn.execute("UPDATE notices SET title = ?, body = ?, created_at = ?, updated_at = ? WHERE title = ? AND body = ?",
                     (LAUNCH_NOTICE[0], LAUNCH_NOTICE[1], now, now, title, body))

    # The launch of the KTS 5.0 web portal and registration (1.2.69), as a notice pinned at the top, put in once as the circular is.
    mark = "seed.notice.launch"
    if not conn.execute("SELECT 1 FROM settings WHERE key = ?", (mark,)).fetchone():
        if not conn.execute("SELECT 1 FROM notices WHERE title = ?", (LAUNCH_NOTICE[0],)).fetchone():
            conn.execute("INSERT INTO notices(title, body, category, lang, pinned, published, attachment, link, created_at, updated_at) "
                         "VALUES(?,?,'general','en',1,1,'','/',?,?)", (LAUNCH_NOTICE[0], LAUNCH_NOTICE[1], now, now))
        conn.execute("INSERT OR IGNORE INTO settings(key, value, updated_at) VALUES(?,?,?)", (mark, "1", now))

    # The role of an agency as seeded by an earlier version becomes the present wording, so that
    # the partner page keeps finding its translation; wording changed in the console is left alone.
    seed_path = app.config["DATA_DIR"] / "agencies.json"
    if seed_path.exists():
        roles = {a["code"]: a["role"] for a in json.loads(seed_path.read_text(encoding="utf-8"))}
        for code, old_roles in RETIRED_AGENCY_ROLES.items():
            for old in old_roles:
                if roles.get(code):
                    conn.execute("UPDATE agencies SET role_desc = ? WHERE code = ? AND role_desc = ?", (roles[code], code, old))

    for old, new in CORPUS_SLIPS:
        like = f"%{old}%"
        conn.execute("UPDATE questions SET text = replace(text, ?, ?), opt_a = replace(opt_a, ?, ?), opt_b = replace(opt_b, ?, ?), "
                     "opt_c = replace(opt_c, ?, ?), opt_d = replace(opt_d, ?, ?) WHERE source = 'auto' AND "
                     "(text LIKE ? OR opt_a LIKE ? OR opt_b LIKE ? OR opt_c LIKE ? OR opt_d LIKE ?)",
                     (old, new) * 5 + (like,) * 5)

    try:
        _first_passwords(app, conn, now)
        conn.commit()
    finally:
        conn.close()


# the days in the notice of the launch: the registration up to 21 November and the selection on 22 November 2026 since 1.2.203
# (CICT, 18 November 2026)
# ... and up to 27 November 2026, 5:00 PM, with the assessment and the nomination, since 1.2.209 (CICT, 22 November 2026)
LAUNCH_DAYS = (
    "27 November 2026, 5:00 PM; the Nodal Institutions select the Participating Institutions, and each selected Participating "
    "Institution assesses its interested students by 27 November and nominates one student on merit through the portal by "
    "27 November 2026, 5:00 PM (the D.O. letter of the Ministry of Education of 31 October 2026, its timeline as revised by the "
    "Ministry on 10 November 2026; the registration of institutions, the assessment and the nomination extended to "
    "27 November 2026).")
LAUNCH_NOTICE = (
    "Launch of the KTS 5.0 web portal and registration by the Hon'ble Minister of Education, 22 October 2026",
    "The Hon'ble Minister of Education, Shri Pralhad Joshi, launched the web portal of the fifth edition of Kashi Tamil "
    "Sangamam (KTS 5.0), kts.cict.in, and its registration on 22 October 2026. KTS 5.0 is scheduled to be held from "
    "28 November to 12 December 2026 under the theme “Thirukkural Payilvom – Thirukkural Abhyas Karen”. The programme "
    "seeks to celebrate the cultural and civilisational bonds between Kashi and Tamil Nadu and to promote the timeless "
    "ethical and moral values of the Thirukkural.\n\nAll interested higher educational institutions register on kts.cict.in up to "
    + LAUNCH_DAYS,
)
# its days up to 1.2.202 (the Ministry's revision of 10 November 2026) and up to 1.2.171 (the D.O. letter of 31 October 2026): a
# notice that a database holds unchanged takes the present ones
LAUNCH_BODY_1208 = LAUNCH_NOTICE[1].replace(
    LAUNCH_DAYS,
    "21 November 2026; the Nodal Institutions select the Participating Institutions on 22 November, and each selected "
    "Participating Institution assesses its interested students by 23 November and nominates one student on merit through the "
    "portal on 24 November 2026 (the D.O. letter of the Ministry of Education of 31 October 2026, its timeline as revised by the "
    "Ministry on 10 November 2026; the registration of institutions extended to 21 November and the selection moved to "
    "22 November 2026).")
LAUNCH_BODY_1202 = LAUNCH_NOTICE[1].replace(
    LAUNCH_DAYS,
    "18 November 2026; the Nodal Institutions select the Participating Institutions on 19 November, and each selected "
    "Participating Institution assesses its interested students by 23 November and nominates one student on merit through the "
    "portal on 24 November 2026 (the D.O. letter of the Ministry of Education of 31 October 2026, its timeline as revised by the "
    "Ministry on 10 November 2026).")
LAUNCH_BODY_1171 = LAUNCH_NOTICE[1].replace(
    LAUNCH_DAYS,
    "15 November 2026; the Nodal Institutions select the Participating Institutions on 16 and 17 November, and each selected "
    "Participating Institution assesses its interested students by 19 November and nominates one student on merit through the "
    "portal by 20 November 2026 (the D.O. letter of the Ministry of Education of 31 October 2026).")
# its text up to 1.2.154 (the dates of the letter of 26 October): a notice that a database holds unchanged takes the present one (1.2.155)
LAUNCH_BODY_1154 = (
    "The Hon'ble Minister of Education, Shri Pralhad Joshi, launched the web portal of the fifth edition of Kashi Tamil "
    "Sangamam (KTS 5.0), kts.cict.in, and its registration on 22 October 2026. KTS 5.0 is scheduled to be held from "
    "28 November to 12 December 2026 under the theme “Thirukkural Payilvom – Thirukkural Abhyas Karen”. The programme "
    "seeks to celebrate the cultural and civilisational bonds between Kashi and Tamil Nadu and to promote the timeless "
    "ethical and moral values of the Thirukkural.\n\nThe registration of the selected students is open on kts.cict.in. "
    "Each participating institution completes the assessment of its students by 29 October 2026, selects one student on "
    "merit and registers that student on the portal by 29 October 2026."
)

# The notice as put in before the launch took place, for 14 October 2026, 5:00 PM (1.2.69 to 1.2.94): one that a
# database still holds unchanged receives the present title and text (1.2.95).
RETIRED_LAUNCH_NOTICES = [(
    "Launch of the KTS 5.0 web portal and registration by the Hon'ble Minister of Education, 14 October 2026, 5:00 PM",
    "The Hon'ble Minister of Education, Shri Pralhad Joshi, will launch the web portal of the fifth edition of Kashi Tamil "
    "Sangamam (KTS 5.0), kts.cict.in, and its registration on 14 October 2026 (Wednesday) at 5:00 PM. KTS 5.0 is "
    "scheduled to be held from "
    "28 November to 12 December 2026 under the theme “Thirukkural Payilvom – Thirukkural Abhyas Karen”. The programme "
    "seeks to celebrate the cultural and civilisational bonds between Kashi and Tamil Nadu and to promote the timeless "
    "ethical and moral values of the Thirukkural.\n\nThe registration of the selected students opens with the launch, on "
    "kts.cict.in. Each participating institution assesses its students from 15 to 21 October 2026 and selects one student "
    "on merit; the selected student registers by 22 October 2026.",
)]


def init_app(app):
    app.teardown_appcontext(close_db)
    init_db(app)
