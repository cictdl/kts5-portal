"""
The institutions sign in without a mailed code again (1.2.251). CICT, 1 December 2026, of the ways to sign in - the mailed code, the
last four digits of the coordinator's number, no code at all: "E-mail + coordinator's full mobile number ... build this". It is the
sign-in of 1.2.216 (tests/test_signin_no_code_1126.py), which the Console of the live portal had switched back to the mailed code:
the setting inst.code_mail is switched off once at the update; the Console (Settings > Mail) brings the mailed code back.

    python -m pytest tests/test_code_mail_off_1201.py -q
"""
from conftest import make_app
from test_timeline import _sql, _start

MARK = "migrate.code_mail_off_1201"


def _value(app, key):
    rows = _sql(app, "SELECT value FROM settings WHERE key = ?", (key,))
    return rows[0][0] if rows else None


def test_the_live_database_is_switched_off_once():
    from kts.db import DEFAULT_SETTINGS
    assert DEFAULT_SETTINGS["inst.code_mail"] == "0"
    # the live database of before: the Console had the mailed code on (the start of the tests switches it on too), no mark of this
    # release
    app = make_app(ADMIN_PASSWORD=None)
    _sql(app, "DELETE FROM settings WHERE key = ?", (MARK,))
    assert _value(app, "inst.code_mail") == "1"
    page = app.test_client().get("/institution/login?lang=en").get_data(as_text=True)
    assert "Send me the code" in page and 'name="mobile"' not in page
    mails = _sql(app, "SELECT COUNT(*) FROM outbox")
    # the update: the portal started again on that database
    again = _start(app)
    assert _value(again, "inst.code_mail") == "0" and _value(again, MARK) == "1"
    page = again.test_client().get("/institution/login?lang=en").get_data(as_text=True)
    assert 'type="email" id="email" name="email"' in page and 'type="tel" id="mobile" name="mobile"' in page
    assert "No code is mailed and no password is needed." in page and "Send me the code" not in page and "six-digit" not in page
    assert "You stay signed in on this device for 30 days." in page
    assert _sql(again, "SELECT COUNT(*) FROM outbox") == mails                         # no mail with it
    # in the other languages of the page too
    for code in ("ta", "hi"):
        other = again.test_client().get(f"/institution/login?lang={code}").get_data(as_text=True)
        assert 'name="mobile"' in other, code


def test_the_console_brings_the_mailed_code_back_and_it_stays():
    app = make_app(ADMIN_PASSWORD=None)
    _sql(app, "DELETE FROM settings WHERE key = ?", (MARK,))
    again = _start(app)
    assert _value(again, "inst.code_mail") == "0"
    # CICT switches the mailed code on again (Console > Settings > Mail): the next start leaves it on
    _sql(again, "UPDATE settings SET value = '1' WHERE key = 'inst.code_mail'")
    third = _start(again)
    assert _value(third, "inst.code_mail") == "1"
    assert "Send me the code" in third.test_client().get("/institution/login?lang=en").get_data(as_text=True)


def test_a_new_portal_has_no_mailed_code():
    from config import Config
    from kts import create_app
    app = make_app(ADMIN_PASSWORD=None)
    values = {name: app.config[name] for name in ("INSTANCE_DIR", "DATABASE", "UPLOAD_DIR")}
    values["ADMIN_PASSWORD"] = None
    _sql(app, "DELETE FROM settings WHERE key IN ('inst.code_mail', ?)", (MARK,))
    fresh = create_app(type("Fresh", (Config,), values))
    assert _value(fresh, "inst.code_mail") == "0" and _value(fresh, MARK) == "1"
