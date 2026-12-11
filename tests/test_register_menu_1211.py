"""
The menu Register (1.2.274; CICT, 11 December 2026: "https://kts.cict.in/candidate/login https://kts.cict.in/status. you place the
two url under Register"): "Candidate login" and "Application status" at the end of its list, on every page and in every interface
language, whether the students' own registration is shown (reg.public) or not. Elsewhere on the public pages the application
status stays hidden with the students' registration (1.2.147).

    python -m pytest tests/test_register_menu_1211.py -q
"""
import json
import re

from conftest import ROOT
from test_students_hidden import _app, _get


def _register_menu(page):
    return page.split('id="primary-menu"')[1].split('class="has-sub"')[1].split("</ul></li>")[0]


def test_the_two_links_end_the_menu_register():
    for shown in ("0", "1"):
        client = _app(shown).test_client()
        for path in ("/?lang=en", "/about?lang=en", "/institutions?lang=en", "/contact?lang=en"):
            menu = _register_menu(_get(client, path))
            items = re.findall(r'<li><a href="([^"]+)">([^<]+)</a></li>', menu)
            assert items[-2:] == [("/candidate/login", "Candidate login"), ("/status", "Application status")], (shown, path)
            assert menu.count('href="/candidate/login"') == 1 and menu.count('href="/status"') == 1, (shown, path)
        for path in ("/candidate/login?lang=en", "/status?lang=en"):
            assert client.get(path).status_code == 200, path


def test_in_every_interface_language():
    client = _app().test_client()
    for f in sorted((ROOT / "data" / "i18n").glob("*.json")):
        words = json.loads(f.read_text(encoding="utf-8"))
        lang = f.stem
        menu = _register_menu(_get(client, f"/?lang={lang}"))
        for href, key in (("/candidate/login", "nav.candidate"), ("/status", "nav.status")):
            label = words[key].replace("&", "&amp;").replace("'", "&#39;").replace('"', "&#34;")
            assert f'<a href="{href}">{label}</a>' in menu, (lang, key)


def test_elsewhere_the_status_stays_hidden():
    client = _app().test_client()
    home = _get(client, "/?lang=en")
    nav = home.index('<nav class="nav"')
    rest = home[:nav] + home[home.index("</nav>", nav):]
    assert 'href="/status"' not in rest and 'href="/register"' not in rest and "Check application status" not in rest
