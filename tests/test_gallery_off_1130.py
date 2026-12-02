"""
A photograph taken off the Gallery (1.2.248). CICT, 30 November 2026: "remove https://kts.cict.in/files/gallery/
20261130-14ef975b49f86472.jpg" - a photograph put in through the Console that day. At the next start it is no longer published,
once: the Gallery does not show it and its address answers "not found"; its entry and its file stay in the Console, where CICT may
delete it for good or show it again.

    python -m pytest tests/test_gallery_off_1130.py -q
"""
import sqlite3

from conftest import make_app

PATH = "gallery/20261130-14ef975b49f86472.jpg"
OTHER = "gallery/20261130-04bf635a5b497564.jpg"      # another photograph of the same day: it stays
ALBUM = "The second batch of delegates at Banaras Railway Station"
JPEG = bytes.fromhex("ffd8ffe000104a46494600010100000100010000ffd9")


def _restart(app):
    """The portal started again on the same database and the same folders."""
    return make_app(**{name: app.config[name] for name in ("INSTANCE_DIR", "DATABASE", "UPLOAD_DIR")})


def _before(app):
    """A database of 1.2.247 with the two photographs as the Console put them in, and their files."""
    folder = app.config["UPLOAD_DIR"] / "gallery"
    folder.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(app.config["DATABASE"]))
    for path in (PATH, OTHER):
        (app.config["UPLOAD_DIR"] / path).write_bytes(JPEG)
        conn.execute("INSERT INTO gallery_photos(album, caption, taken_on, file_path, file_name, file_size, published, sort_order, created_at) "
                     "VALUES(?,?,?,?,?,?,1,100,?)", (ALBUM, "Delegates arrive", "2026-11-29", path, path.split("/")[1], len(JPEG),
                                                    "2026-11-30T08:35:00+00:00"))
    conn.execute("DELETE FROM settings WHERE key = 'migrate.gallery_off_1130'")
    conn.commit()
    conn.close()


def _published(app):
    conn = sqlite3.connect(str(app.config["DATABASE"]))
    rows = dict(conn.execute("SELECT file_path, published FROM gallery_photos WHERE file_path IN (?, ?)", (PATH, OTHER)).fetchall())
    conn.close()
    return rows


def test_the_photograph_leaves_the_public_pages_once():
    app = make_app(ADMIN_PASSWORD=None)
    _before(app)
    client = app.test_client()
    assert PATH in client.get("/gallery?lang=en").get_data(as_text=True)
    r = client.get("/files/" + PATH)
    assert r.status_code == 200
    r.close()
    app = _restart(app)
    client = app.test_client()
    assert _published(app) == {PATH: 0, OTHER: 1}
    page = client.get("/gallery?lang=en").get_data(as_text=True)
    assert PATH not in page and OTHER in page
    assert client.get("/files/" + PATH).status_code == 404
    r = client.get("/files/" + OTHER)
    assert r.status_code == 200
    r.close()
    # nothing is deleted: the entry and the file are kept for the Console
    assert (app.config["UPLOAD_DIR"] / PATH).is_file()
    conn = sqlite3.connect(str(app.config["DATABASE"]))
    assert conn.execute("SELECT COUNT(*) FROM gallery_photos WHERE file_path = ?", (PATH,)).fetchone()[0] == 1
    # shown again in the Console, it stays shown after the next start
    conn.execute("UPDATE gallery_photos SET published = 1 WHERE file_path = ?", (PATH,))
    conn.commit()
    conn.close()
    again = _restart(app)
    assert _published(again) == {PATH: 1, OTHER: 1}
    assert PATH in again.test_client().get("/gallery?lang=en").get_data(as_text=True)


def test_a_database_without_the_photograph_starts_as_before():
    app = _restart(make_app(ADMIN_PASSWORD=None))
    conn = sqlite3.connect(str(app.config["DATABASE"]))
    assert conn.execute("SELECT value FROM settings WHERE key = 'migrate.gallery_off_1130'").fetchone() == ("1",)
    # (since 1.2.256 the poster of the MyGov quiz of 24 November is off the public Gallery, tests/test_mygov_quiz_1202.py)
    assert conn.execute("SELECT file_name FROM gallery_photos WHERE published = 0").fetchall() == [("kts5-moe-mygov-quiz-thirukkural.webp",)]
    conn.close()
    assert app.test_client().get("/gallery?lang=en").status_code == 200
