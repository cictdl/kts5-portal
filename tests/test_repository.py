"""
Entries of the repository that every installation carries (data/resources.json).

    python -m pytest tests -q
"""
import json
import re

from markupsafe import escape

from conftest import ROOT, make_app

SEEDS = json.loads((ROOT / "data" / "resources.json").read_text(encoding="utf-8"))
PLAY = "https://play.google.com/store/apps/details?id=in.cict.kural"
WEB = "https://cictdl.github.io/index.html/kural-app/"
CORPUS = "https://www.digitalarchives.cict.in/#ground-truth"
ARCHIVES = "https://www.digitalarchives.cict.in/#archives"
RUN = "https://www.digitalarchives.cict.in/kural-run.html"
CROSSWORD = "https://cictdl.github.io/index.html/kural-app/kattam/index.html"
YAPPU = "/static/yappu/app/index.html"
GUIDE = "/static/yappu/yappu-quick-guide.pdf"
BRIDGE = "https://cictdl.github.io/index.html/kural-app/bridge/"
QUIZ = "/quiz"
# the 44 parts of the Thirukkural in Indian Sign Language, on the YouTube channel of CICT (version 1.2.12)
SIGN = [s["url"] for s in SEEDS if s["category"] == "video_sign"]
# Thirukkural Isai Tamil, the musical version in six volumes on cict.in (version 1.2.13)
ISAI = [f"https://cict.in/audios/thirukural-{n}.mp3" for n in range(1, 7)]
# five Thirukkural lectures of Dr. Divya Sripada from the YouTube channel of CICT (version 1.2.14)
LECTURES = [f"https://www.youtube.com/watch?v={v}" for v in ("POU5PhXJRMU", "8k-U9tRG99E", "0VZagb_EtWA", "ZUaP1sFK-WQ", "-yZ9t9C7QA8")]
# and the other Thirukkural and Thiruvalluvar videos of the playlists of the channel (version 1.2.15)
CHANNEL = [s["url"] for s in SEEDS if s["key"].startswith("yt-") and s["url"] not in LECTURES]
POSTERS = "/posters"      # the posters and charts (1.2.67)
SYLLABUS = "/syllabus"    # the study book of the institution-level assessment (1.2.98)
DANCE = "https://cict.in/videos/Manipuri%20Dance.mp4"     # Tirukkural – Manipuri Dance: Katavul Valttu (1.2.104)
URIYADI = "/static/uriyadi/index.html"                     # Kural Uriyadi, served by the portal itself (1.2.184)
POND = "/static/valluvar-pond/index.html"                  # Valluvar's Pond, the students' game, in a frame on a page of the portal (1.2.186)
SUVADI = "https://suvadi.cict.in/search"                   # the manuscripts search of CICT's Faculty of Manuscriptology (1.2.245)
ALL = [PLAY, WEB, CORPUS, ARCHIVES, RUN, CROSSWORD, YAPPU, GUIDE, BRIDGE, QUIZ] + SIGN + ISAI + LECTURES + CHANNEL + [POSTERS, SYLLABUS, DANCE,
                                                                                                              URIYADI, POND, SUVADI]


def _restart(app):
    """The portal started again on the same database and the same folders."""
    return make_app(**{name: app.config[name] for name in ("INSTANCE_DIR", "DATABASE", "UPLOAD_DIR")})


def _rows(app):
    from kts.db import query
    with app.app_context():
        return [dict(r) for r in query("SELECT * FROM resources ORDER BY id")]


def test_the_seed_file_is_complete():
    assert [s["url"] for s in SEEDS] == ALL
    assert [s["category"] for s in SEEDS] == ["app", "app", "corpus", "corpus", "app", "app", "app", "study", "app", "app"] + ["video_sign"] * 44 + ["music"] * 6 + ["video_kural"] * 5 + \
        [s["category"] for s in SEEDS[65:]]
    assert sorted(set(s["category"] for s in SEEDS[65:])) == ["app", "corpus", "poster", "study", "video_kural", "video_pmevidya", "video_valluvar"]
    for s in SEEDS:
        assert s["key"] and s["title"] and s["description"]
    assert len({s["key"] for s in SEEDS}) == len(SEEDS)


def test_a_new_installation_carries_the_app():
    app = make_app(ADMIN_PASSWORD=None)
    rows = _rows(app)
    assert [r["url"] for r in rows] == ALL
    assert all(r["published"] == 1 for r in rows)
    # seven chosen for the home page, which shows six in the order of sort_order: Kural Bridge first,
    # the Digital Archives in the repository only; the two of the prosody app and the classroom quiz
    # are in the repository only, the quiz first of them
    assert [r["featured"] for r in rows] == [1, 1, 1, 1, 1, 1, 0, 0, 1, 0] + [0] * 44 + [0] * 6 + [0] * 5 + [0] * 89 + [1, 1, 0, 1, 1, 1]      # (89: the lecture on Tolstoy, 1.2.239) ... and the two games of 1.2.184 (the second featured since 1.2.186)
    client = app.test_client()
    page = client.get("/resources").get_data(as_text=True)
    for s in SEEDS:
        # as the page writes it: a title may hold an "&"
        assert str(escape(s["title"])) in page
    home = client.get("/").get_data(as_text=True)
    assert "Tirukkural Multilingual (Android)" in home and "Kural Bridge" in home
    # the card on the home page ends at a word, not inside one
    assert "with the In<" not in home and "Institute's published translations into the 22 languages" not in home
    r = client.get(f"/resources/{rows[0]['id']}")
    assert r.status_code == 302 and r.headers["Location"] == PLAY
    r = client.get(f"/resources/{rows[1]['id']}")
    assert r.status_code == 302 and r.headers["Location"] == WEB
    for row, url in zip(rows, ALL):
        r = client.get(f"/resources/{row['id']}")
        assert r.status_code == 302 and r.headers["Location"] == url
    # the names keep their diacritics
    assert "Kathiraivēṟpiḷḷai" in page and "Yāpparuṅkalakkārikai" in page
    # the corpus has a tab of its own
    assert "Thirukkural Palm-Leaf" in client.get("/resources?cat=corpus").get_data(as_text=True)
    assert "Thirukkural Palm-Leaf" not in client.get("/resources?cat=app").get_data(as_text=True)


def test_the_app_is_listed_in_every_language():
    app = make_app(ADMIN_PASSWORD=None)
    client = app.test_client()
    for lang in ("ta", "hi", "ur", "sat"):
        page = client.get(f"/resources?lang={lang}").get_data(as_text=True)
        assert "Tirukkural Multilingual (Android)" in page, lang


def test_an_entry_is_put_in_once():
    app = make_app(ADMIN_PASSWORD=None)
    again = _restart(_restart(app))
    assert [r["url"] for r in _rows(again)] == ALL


def test_a_deleted_entry_does_not_come_back():
    from kts.db import execute
    app = make_app(ADMIN_PASSWORD=None)
    with app.app_context():
        execute("DELETE FROM resources WHERE url = ?", (PLAY,))
    again = _restart(app)
    assert [r["url"] for r in _rows(again)] == ALL[1:]


def test_an_entry_added_by_hand_is_not_doubled():
    import sqlite3
    from kts.db import utcnow
    # a database of before the seed, in which an administrator had entered the Play link himself
    app = make_app(ADMIN_PASSWORD=None)
    conn = sqlite3.connect(str(app.config["DATABASE"]))
    conn.execute("DELETE FROM resources")
    conn.execute("DELETE FROM settings WHERE key LIKE 'seed.resource.%'")
    conn.execute("INSERT INTO resources(title, category, url, created_at, updated_at) VALUES(?,?,?,?,?)",
                 ("Our app", "app", PLAY, utcnow(), utcnow()))
    conn.commit()
    conn.close()
    again = _restart(app)
    rows = _rows(again)
    assert [r["url"] for r in rows] == ALL
    assert rows[0]["title"] == "Our app"


def test_entries_added_later_reach_a_database_that_has_the_first_ones():
    # the live site: its database got the first four entries with version 1.1.0, the next two come later
    import sqlite3
    app = make_app(ADMIN_PASSWORD=None)
    conn = sqlite3.connect(str(app.config["DATABASE"]))
    later = ["kural-run", "kural-crossword", "yappu-kalam", "yappu-quick-guide", "kural-bridge", "classroom-quiz"] + \
        [f"kural-sign-{n:02d}" for n in range(1, 45)] + [f"kural-isai-{n}" for n in range(1, 7)] + \
        [f"yt-{url.rsplit('=', 1)[1]}" for url in LECTURES + CHANNEL] + ["posters-charts", "syllabus-thirukkural-payilvom",
                                                                          "cict-manipuri-dance-katavul-valttu", "kural-uriyadi",
                                                                          "valluvar-pond", "suvadi-search"]
    gone = [RUN, CROSSWORD, YAPPU, GUIDE, BRIDGE, QUIZ] + SIGN + ISAI + LECTURES + CHANNEL + [POSTERS, SYLLABUS, DANCE, URIYADI, POND, SUVADI]
    conn.execute("DELETE FROM resources WHERE url IN (%s)" % ", ".join("?" * len(gone)), gone)
    conn.execute("DELETE FROM settings WHERE key IN (%s)" % ", ".join("?" * len(later)), ["seed.resource." + k for k in later])
    conn.commit()
    conn.close()
    assert [r["url"] for r in _rows(app)] == ALL[:4]
    again = _restart(app)
    rows = _rows(again)
    assert [r["url"] for r in rows] == ALL
    assert [r["title"] for r in rows[4:6]] == ["குறள் ஓட்டம் · Kural Run", "குறள் குறுக்கெழுத்து · Kural Crossword"]
    # shown with the featured entries first, each group in the order of sort_order
    page = again.test_client().get("/resources?lang=en").get_data(as_text=True)
    # (at the heading of each card: "Digital Archives" is also a word of the description of the palm-leaf corpus, 1.2.245)
    order = [page.find("<bdi>" + str(escape(s["title"])) + "</bdi>") for s in sorted(SEEDS, key=lambda s: (-s["featured"], s["sort_order"]))]
    assert all(o > 0 for o in order) and order == sorted(order)


def test_the_prosody_app_is_served_by_the_portal_itself():
    app = make_app(ADMIN_PASSWORD=None)
    client = app.test_client()
    rows = {r["url"]: r for r in _rows(app)}
    r = client.get(f"/resources/{rows[YAPPU]['id']}")
    assert r.status_code == 302 and r.headers["Location"] == YAPPU
    page = client.get(YAPPU)
    assert page.status_code == 200 and page.mimetype == "text/html"
    html = page.get_data(as_text=True)
    assert "யாப்புக் கலம்" in html
    # nothing is loaded from another host, and the policy of the portal stands on the page
    assert "script-src 'self'" in page.headers["Content-Security-Policy"]
    for host in ("googleapis", "gstatic", "jsdelivr", "http://", "https://"):
        assert host not in html, host
    import re
    scripts = re.findall(r'<script src="([^"]+)"></script>', html)
    assert scripts == ["yappu.js", "lessons.js", "faq.js", "checks.js", "app.js", "game.js"]
    assert "<script>" not in html and not re.search(r"\son[a-z]+=", html)
    for name in scripts:
        r = client.get("/static/yappu/app/" + name)
        assert r.status_code == 200 and len(r.data) > 1000, name
        r.close()
    r = client.get(GUIDE)
    assert r.status_code == 200 and r.mimetype == "application/pdf" and r.data[:5] == b"%PDF-"
    assert "Content-Security-Policy" not in r.headers
    r.close()
    sheet = client.get("/static/yappu/reference/sheet.html").get_data(as_text=True)
    assert "googleapis" not in sheet and "<script" not in sheet


def test_an_address_of_the_portal_keeps_its_prefix():
    app = make_app(ADMIN_PASSWORD=None, URL_PREFIX="/kts5")
    rid = {r["url"]: r["id"] for r in _rows(app)}[GUIDE]
    r = app.test_client().get(f"/kts5/resources/{rid}")
    assert r.status_code == 302 and r.headers["Location"] == "/kts5" + GUIDE


def test_the_videos_in_sign_language_have_a_tab_of_their_own():
    app = make_app(ADMIN_PASSWORD=None)
    client = app.test_client()
    assert len(SIGN) == 44 and len(set(SIGN)) == 44
    assert all(re.fullmatch(r"https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{11}", url) for url in SIGN)
    page = client.get("/resources?lang=en").get_data(as_text=True)
    assert 'href="/resources?cat=video_sign&amp;l=&amp;q=" class="">Thirukkural in sign language <span class="muted">44</span></a>' in page
    # the Thirukkural lectures: five sent by Dr. Akilan (1.2.14) and sixteen more of the channel (1.2.15); the fourteen
    # Thirukkural stories of the channel PM eVidya CICT - Tamil have a tab of their own (1.2.94); the Thiruvalluvar
    # lectures: 57 (1.2.15)
    assert 'href="/resources?cat=video_kural&amp;l=&amp;q=" class="">Thirukkural videos <span class="muted">23</span></a>' in page      # 23 since 1.2.239
    assert 'href="/resources?cat=video_pmevidya&amp;l=&amp;q=" class="">PM eVidya CICT - Tamil <span class="muted">15</span></a>' in page
    assert 'href="/resources?cat=video_valluvar&amp;l=&amp;q=" class="">Thiruvalluvar videos <span class="muted">57</span></a>' in page
    lectures = client.get("/resources?cat=video_kural&lang=en").get_data(as_text=True)
    assert lectures.count('<div class="card res-card">') == 23
    valluvar = client.get("/resources?cat=video_valluvar&lang=en").get_data(as_text=True)
    assert valluvar.count('<div class="card res-card">') == 57
    # each series in the order of its parts
    assert valluvar.index("வள்ளுவத்தைச் சிந்திப்போம் - பகுதி 1 முனைவர்") < valluvar.index("வள்ளுவத்தைச் சிந்திப்போம் - பகுதி 2 முனைவர்") \
        < valluvar.index("வள்ளுவத்தைச் சிந்திப்போம் - பகுதி 49 |") < valluvar.index("Thiruvalluvar and Plato")
    assert lectures.index("Thirukural in Telugu Part 1 |") < lectures.index("Thirukural Part 03") < lectures.index("Telugu Part 12")
    # the Telugu lectures stand under Telugu in the filter of languages (with those of no language), the Tamil one not
    telugu = client.get("/resources?cat=video_kural&l=te&lang=en").get_data(as_text=True)
    assert telugu.count('<div class="card res-card">') == 22 and "Thirukural in Telugu Part 4 |" in telugu
    assert "உலகப் பொதுமறை திருக்குறள்" not in telugu and "உலகப் பொதுமறை திருக்குறள்" in lectures
    assert lectures.index("Leadership lessons from Thirukural") < lectures.index("Part 01 : Goal setting") \
        < lectures.index("Part 02 : Goal setting") < lectures.index("part 01 : Importance of the Right Communications")
    tab = client.get("/resources?cat=video_sign&lang=en").get_data(as_text=True)
    assert tab.count('<div class="card res-card">') == 44
    assert tab.index("Part 1 ") < tab.index("Part 2 ") < tab.index("Part 44")
    assert "சைகைமொழியில் திருக்குறள் — பகுதி 1 · Thirukkural in Indian Sign Language, Part 1" in tab
    rid = {r["url"]: r["id"] for r in _rows(app)}[SIGN[0]]
    r = client.get(f"/resources/{rid}")
    assert r.status_code == 302 and r.headers["Location"] == SIGN[0]
    # the tab names in the language of the page
    assert "res.cat_video_sign" not in client.get("/resources?lang=ta").get_data(as_text=True)


def test_the_musical_thirukkural_has_its_six_volumes_under_music():
    app = make_app(ADMIN_PASSWORD=None)
    client = app.test_client()
    page = client.get("/resources?lang=en").get_data(as_text=True)
    assert 'href="/resources?cat=music&amp;l=&amp;q=" class="">Music <span class="muted">6</span></a>' in page
    tab = client.get("/resources?cat=music&lang=en").get_data(as_text=True)
    assert tab.count('<div class="card res-card">') == 6
    for n in range(1, 7):
        assert f"திருக்குறள் இசைத் தமிழ் — தொகுதி {n} · Thirukkural Isai Tamil, Volume {n}" in tab
    assert tab.index("Volume 1") < tab.index("Volume 6") and "volume 1 of 6 (MP3, 41.1 MB)" in tab
    rows = {r["url"]: r for r in _rows(app)}
    assert all(rows[url]["lang"] == "ta" for url in ISAI)
    r = client.get(f"/resources/{rows[ISAI[0]]['id']}")
    assert r.status_code == 302 and r.headers["Location"] == ISAI[0]


def test_the_classroom_quiz_is_in_the_resources():
    app = make_app(ADMIN_PASSWORD=None)
    client = app.test_client()
    page = client.get("/resources?lang=en").get_data(as_text=True)
    assert "வகுப்பறை வினாடி வினா · Classroom Quiz" in page
    # in the repository, first of the entries that are not on the home page; not on the home page
    assert page.find("Classroom Quiz") > page.find("Digital Archives") and page.find("Classroom Quiz") < page.find("Yappu Kalam")
    assert "Classroom Quiz" not in client.get("/?lang=en").get_data(as_text=True)
    rid = {r["url"]: r["id"] for r in _rows(app)}[QUIZ]
    r = client.get(f"/resources/{rid}")
    assert r.status_code == 302 and r.headers["Location"] == QUIZ
    assert client.get(QUIZ).status_code == 200
    # under a path prefix the address keeps it
    own = make_app(ADMIN_PASSWORD=None, URL_PREFIX="/kts5")
    rid = {r["url"]: r["id"] for r in _rows(own)}[QUIZ]
    assert own.test_client().get(f"/kts5/resources/{rid}").headers["Location"] == "/kts5" + QUIZ


def test_the_thirukkural_stories_of_pm_evidya():
    # fourteen Thirukkural stories of CICT's channel PM eVidya CICT - Tamil (1.2.93) and that of couplet 3 (1.2.101), after
    # the lectures, in the order of the couplets
    stories = [s for s in SEEDS if "PM eVidya CICT – Tamil" in s["description"]]
    assert len(stories) == 15 and all(s["category"] == "video_pmevidya" and s["lang"] == "" for s in stories)
    assert [s["sort_order"] for s in stories] == list(range(433, 448))
    assert stories[6]["url"] == "https://www.youtube.com/watch?v=IgKzfkkAaSU" and "couplet 3," in stories[6]["description"]
    assert stories[0]["url"] == "https://www.youtube.com/watch?v=IK8J5aH9Szg"
    assert stories[-1]["url"] == "https://www.youtube.com/watch?v=N_hVT03XSCw"
    for s in stories:
        assert re.fullmatch(r"https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{11}", s["url"]) and s["key"] == "yt-" + s["url"][-11:]
    app = make_app(ADMIN_PASSWORD=None)
    page = app.test_client().get("/resources?cat=video_pmevidya&lang=en").get_data(as_text=True)
    assert page.count('<div class="card res-card">') == 15
    assert page.index("Why Learn Thirukkural?") < page.index("Thirukkural 517") < page.index("Thirukkural 619")
    assert page.index("Behind Thirukkural 1<") < page.index("Meaningful Life | Thirukkural 3") \
        < page.index("Can Love Really Be Hidden?")
    assert "Thirukural in Telugu" not in page
    # the tab has the name of the channel in every language, "Tamil" in the language's own script
    from kts.i18n import CATALOG
    assert CATALOG["en"]["res.cat_video_pmevidya"] == "PM eVidya CICT - Tamil"
    for code, catalogue in CATALOG.items():
        name = catalogue["res.cat_video_pmevidya"]
        assert name.startswith("PM eVidya CICT - ") and (code == "en" or "Tamil" not in name), code
    # and the search of the portal finds them
    found = app.test_client().get("/search?lang=en&q=Thirukkural 517").get_data(as_text=True)
    assert "The Right Person for the Right Job" in found and "The Secret of Choosing the Right Person" in found


def test_the_stories_move_to_their_tab_once():
    # a database of 1.2.93 holds the stories among the Thirukkural videos: at the next start they move, once
    from kts.db import get_db
    stories = [s["url"] for s in SEEDS if s["category"] == "video_pmevidya"]
    app = make_app(ADMIN_PASSWORD=None)
    with app.app_context():
        conn = get_db()
        conn.execute("UPDATE resources SET category = 'video_kural' WHERE url IN (%s)" % ", ".join("?" * len(stories)), stories)
        conn.execute("DELETE FROM settings WHERE key = 'migrate.video_pmevidya'")
        conn.commit()
    app = _restart(app)
    rows = {r["url"]: r["category"] for r in _rows(app)}
    assert all(rows[u] == "video_pmevidya" for u in stories)
    # one that the Console puts back among the Thirukkural videos afterwards stays there
    with app.app_context():
        conn = get_db()
        conn.execute("UPDATE resources SET category = 'video_kural' WHERE url = ?", (stories[0],))
        conn.commit()
    rows = {r["url"]: r["category"] for r in _rows(_restart(app))}
    assert rows[stories[0]] == "video_kural" and rows[stories[1]] == "video_pmevidya"


def test_the_story_of_couplet_3_takes_its_place_once():
    # a database of 1.2.100 has the stories of couplets 71-619 at 439-446: at the next start they move one place on and the
    # story of couplet 3 goes in at 439, once; a place that the Console gives a story afterwards stays
    from kts.db import get_db
    later = [s for s in SEEDS if s["category"] == "video_pmevidya" and s["sort_order"] > 439]
    new = next(s for s in SEEDS if s["key"] == "yt-IgKzfkkAaSU")
    assert len(later) == 8 and new["sort_order"] == 439
    app = make_app(ADMIN_PASSWORD=None)
    with app.app_context():
        conn = get_db()
        for s in later:
            conn.execute("UPDATE resources SET sort_order = ? WHERE url = ?", (s["sort_order"] - 1, s["url"]))
        conn.execute("DELETE FROM resources WHERE url = ?", (new["url"],))
        conn.execute("DELETE FROM settings WHERE key IN ('migrate.pmevidya.couplet3', ?)", ("seed.resource." + new["key"],))
        conn.commit()
    app = _restart(app)
    rows = {r["url"]: r["sort_order"] for r in _rows(app)}
    assert [rows[s["url"]] for s in later] == list(range(440, 448)) and rows[new["url"]] == 439
    page = app.test_client().get("/resources?cat=video_pmevidya&lang=en").get_data(as_text=True)
    assert page.index("Behind Thirukkural 1<") < page.index("Meaningful Life | Thirukkural 3") < page.index("Thirukkural 71")
    with app.app_context():
        conn = get_db()
        conn.execute("UPDATE resources SET sort_order = 445 WHERE url = ?", (later[0]["url"],))
        conn.commit()
    rows = {r["url"]: r["sort_order"] for r in _rows(_restart(app))}
    assert rows[later[0]["url"]] == 445 and rows[later[1]["url"]] == 441


def test_the_manipuri_dance_of_the_first_chapter():
    # "Tirukkural – Manipuri Dance: Katavul Valttu" (God's Praise), the video on cict.in (1.2.104): first under the
    # Thirukkural videos, in no language of its own, so under every language of the filter; it opens from cict.in
    dance = [s for s in SEEDS if s["url"] == DANCE]
    assert len(dance) == 1 and dance[0]["category"] == "video_kural" and dance[0]["lang"] == "" and dance[0]["featured"] == 0
    assert dance[0]["sort_order"] < min(s["sort_order"] for s in SEEDS if s["category"] == "video_kural" and s["url"] != DANCE)
    assert "Manipuri dance" in dance[0]["description"] and "32 minutes, 244.2 MB" in dance[0]["description"]
    app = make_app(ADMIN_PASSWORD=None)
    client = app.test_client()
    tab = client.get("/resources?cat=video_kural&lang=en").get_data(as_text=True)
    assert tab.index("Manipuri Dance: Katavul Valttu") < tab.index("Leadership lessons from Thirukural")
    for code in ("mni", "ta", "hi"):
        assert "Manipuri Dance: Katavul Valttu" in client.get(f"/resources?cat=video_kural&l={code}&lang=en").get_data(as_text=True)
    rid = {r["url"]: r["id"] for r in _rows(app)}[DANCE]
    r = client.get(f"/resources/{rid}")
    assert r.status_code == 302 and r.headers["Location"] == DANCE
    found = client.get("/search?lang=en&q=Manipuri dance").get_data(as_text=True)
    assert f'href="/resources/{rid}"' in found and "Katavul Valttu" in found
