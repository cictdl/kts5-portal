"""
Console (1.2.268): CICT replaces a file of an application that the institution uploaded by mistake - the photograph, the ID proof
or the nomination form - with the right one; the wrong file is removed for good, nothing is mailed, the history keeps a line.
A Nodal Officer does not see the card and cannot post it.

    python -m pytest tests -q
"""
import io
from pathlib import Path

from conftest import make_app
from test_public_fixes import _staff

JPEG = b"\xff\xd8\xff\xe0" + b"right photograph" * 10
PDF = b"%PDF-1.4\n% the signed nomination form\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"an ID card" * 10


def _application(app, status="selected"):
    """A selected application of Karnataka with its three uploaded files; gives (id, number, {column: path})."""
    from kts.db import execute, utcnow
    from kts.utils import make_app_no
    folder = Path(app.config["UPLOAD_DIR"])
    files = {"photo_path": "photos/20261205-00000000000000aa.jpg", "idproof_path": "idproofs/20261205-00000000000000bb.pdf",
             "nomination_path": "nominations/20261205-00000000000000cc.png"}
    for name in files.values():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(b"the wrong file")
    with app.app_context():
        aid = execute(
            "INSERT INTO applications(full_name, gender, dob, mobile, email, state, college_name, college_state, college_key, pref_lang, "
            "photo_path, idproof_path, nomination_path, status, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("Trial Student", "F", "2004-05-06", "9876500001", "trial1@tests.example", "Karnataka", "Government College Trial",
             "Karnataka", "name:trial|karnataka", "kn", files["photo_path"], files["idproof_path"], files["nomination_path"], status,
             utcnow(), utcnow()))
        execute("UPDATE applications SET app_no = ? WHERE id = ?", (make_app_no(aid), aid))
    return aid, make_app_no(aid), files


def _replace(client, aid, kind, data, name, reason=""):
    with client.session_transaction() as s:
        token = s["_csrf"]
    return client.post(f"/console/applications/{aid}", content_type="multipart/form-data",
                       data={"_csrf": token, "action": "replace_file", "kind": kind, "reason": reason,
                             "file": (io.BytesIO(data), name)})


def _row(app, aid):
    from kts.db import query
    with app.app_context():
        return query("SELECT * FROM applications WHERE id = ?", (aid,), one=True)


def _outbox(app):
    from kts.db import query
    with app.app_context():
        return query("SELECT COUNT(*) AS n FROM outbox", one=True)["n"]


def test_the_card_names_the_three_files_with_the_types_and_limits_of_the_form():
    app = make_app(ADMIN_PASSWORD=None)
    aid, number, _files = _application(app)
    admin = _staff(app, "admin@tests.example", "admin")
    page = admin.get(f"/console/applications/{aid}").get_data(as_text=True)
    assert "Replace an uploaded file" in page and 'enctype="multipart/form-data"' in page
    assert '<option value="photo">Photograph (JPG or PNG, up to 600 KB)</option>' in page
    assert '<option value="idproof">ID proof (JPG, PDF or PNG, up to 2 MB)</option>' in page
    assert '<option value="nomination">Nomination form (JPG, PDF or PNG, up to 4 MB)</option>' in page
    assert f"Replace this file of {number}?" in page


def test_cict_replaces_a_wrong_photograph_and_the_wrong_one_is_gone():
    app = make_app(ADMIN_PASSWORD=None)
    aid, number, files = _application(app)
    admin = _staff(app, "admin@tests.example", "admin")
    mails = _outbox(app)
    r = _replace(admin, aid, "photo", JPEG, "photo.jfif", "a different photograph was uploaded")
    assert r.status_code == 302
    row = _row(app, aid)
    folder = Path(app.config["UPLOAD_DIR"])
    assert row["photo_path"] != files["photo_path"] and row["photo_path"].startswith("photos/") and row["photo_path"].endswith(".jpg")
    assert (folder / row["photo_path"]).read_bytes() == JPEG and not (folder / files["photo_path"]).exists()
    # the other files, the status and the remarks stay as they were; nothing is mailed
    assert row["idproof_path"] == files["idproof_path"] and row["nomination_path"] == files["nomination_path"]
    assert (folder / files["idproof_path"]).exists() and (folder / files["nomination_path"]).exists()
    assert row["status"] == "selected" and _outbox(app) == mails
    page = admin.get(f"/console/applications/{aid}").get_data(as_text=True)
    assert f"The photograph of {number} was replaced" in page and row["photo_path"] in page
    assert admin.get(f"/console/files/{row['photo_path']}").data == JPEG
    from kts.db import query
    with app.app_context():
        entry = query("SELECT * FROM audit_log WHERE action = 'application_file_replaced'", one=True)
    assert entry["entity_id"] == aid and entry["detail"] == "photograph replaced: a different photograph was uploaded"
    assert entry["actor"] == "admin@tests.example"


def test_an_id_card_in_place_of_the_nomination_form_is_replaced_by_the_signed_form():
    app = make_app(ADMIN_PASSWORD=None)
    aid, number, files = _application(app, "verified")
    admin = _staff(app, "admin@tests.example", "admin")
    assert _replace(admin, aid, "nomination", PDF, "nomination.pdf").status_code == 302
    row = _row(app, aid)
    folder = Path(app.config["UPLOAD_DIR"])
    assert row["nomination_path"].startswith("nominations/") and row["nomination_path"].endswith(".pdf")
    assert (folder / row["nomination_path"]).read_bytes() == PDF and not (folder / files["nomination_path"]).exists()
    assert row["status"] == "verified" and row["photo_path"] == files["photo_path"]
    # and an ID proof
    assert _replace(admin, aid, "idproof", PNG, "card.png").status_code == 302
    row = _row(app, aid)
    assert row["idproof_path"].endswith(".png") and not (folder / files["idproof_path"]).exists()


def test_a_file_of_the_wrong_kind_or_size_replaces_nothing():
    app = make_app(ADMIN_PASSWORD=None)
    aid, number, files = _application(app)
    admin = _staff(app, "admin@tests.example", "admin")
    folder = Path(app.config["UPLOAD_DIR"])
    for kind, data, name, said in (("photo", PDF, "photo.pdf", "the photograph must be JPG or PNG"),
                                   ("photo", b"%PDF-1.4", "photo.jpg", "the photograph must be JPG or PNG"),
                                   ("photo", b"\xff\xd8\xff" + b"0" * (600 * 1024), "big.jpg", "too large (JPG or PNG, up to 600 KB)"),
                                   ("nomination", b"plain text", "form.txt", "the nomination form must be JPG, PDF or PNG.")):
        r = _replace(admin, aid, kind, data, name)
        assert r.status_code == 302
        page = admin.get(f"/console/applications/{aid}").get_data(as_text=True)
        assert "Nothing was replaced" in page and said in page, (kind, name)
    row = _row(app, aid)
    assert all(row[c] == p and (folder / p).exists() for c, p in files.items())
    # no file chosen
    with admin.session_transaction() as s:
        token = s["_csrf"]
    admin.post(f"/console/applications/{aid}", data={"_csrf": token, "action": "replace_file", "kind": "photo"})
    assert "Nothing was replaced: choose the right photograph." in admin.get(f"/console/applications/{aid}").get_data(as_text=True)
    # a kind that the card does not offer
    assert _replace(admin, aid, "photo_path", JPEG, "x.jpg").status_code == 400
    assert all(_row(app, aid)[c] == p for c, p in files.items())


def test_a_nodal_officer_neither_sees_the_card_nor_replaces_a_file():
    app = make_app(ADMIN_PASSWORD=None)
    aid, _number, files = _application(app)
    officer = _staff(app, "nodal.karnataka@tests.example", "nodal")
    from kts.db import execute
    with app.app_context():
        execute("UPDATE users SET states = ? WHERE email = ?", ("Karnataka", "nodal.karnataka@tests.example"))
    page = officer.get(f"/console/applications/{aid}")
    assert page.status_code == 200 and "Replace an uploaded file" not in page.get_data(as_text=True)
    assert _replace(officer, aid, "photo", JPEG, "photo.jpg").status_code == 403
    assert _row(app, aid)["photo_path"] == files["photo_path"]
