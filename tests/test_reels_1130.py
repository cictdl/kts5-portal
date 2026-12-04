"""
Four reels of CICT more on the programme page (1.2.247, 30 November 2026). CICT: "https://www.youtube.com/hashtag/cict_reels/shorts
update KTS5.0 and Thirukkural related". Of the shorts of CICT's channel that the portal did not carry, four are given to the
Thirukkural by their own descriptions: two of the sixteen that the page of the hashtag lists (the evaluation meeting of the
translations, 24 August 2026; the Thirukkural in Russian presented to the President of Russia, 11 September 2026) and the two reels
of 29 and 30 November 2026. They stand among CICT's reels in Tamil in the order of their days.

    python -m pytest tests/test_reels_1130.py -q
"""
import json
import re

from conftest import ROOT, make_app

REELS = json.loads((ROOT / "data" / "reels.json").read_text(encoding="utf-8"))
TAMIL = [r for r in REELS if r["lang"] == "Tamil"]
NEW = [
    ("Tm5ut-vzRak", "திருக்குறள் மொழிபெயர்ப்பு மதிப்பீட்டுக் கூட்டம்: பத்து இந்திய மொழிகள்",
     "Evaluation meeting of the Thirukkural translations into ten Indian languages"),
    ("t2xRQGEFExQ", "மாண்புமிகு பிரதமர் ரஷ்ய அதிபருக்கு வழங்கிய ரஷ்ய மொழித் திருக்குறள்",
     "The Hon'ble Prime Minister presents the Thirukkural in Russian to the President of Russia"),
    ("qWINvG93Mno", "அன்பு குறித்த திருவள்ளுவரின் கூற்று", "Thiruvalluvar's views on love"),
    ("hIDBiinyB-8", "இன்பமுடன் வாழ்வது குறித்து திருக்குறள் என்ன கூறுகிறது?", "What does the Thirukkural say about living a happy life?"),
]


def test_the_four_reels_in_the_file():
    assert len(REELS) == 111 and len({r["id"] for r in REELS}) == 111 and len(TAMIL) == 62 and REELS[-62:] == TAMIL      # one more since 1.2.255, 1.2.259
    by_id = {r["id"]: r for r in REELS}
    for vid, topic, topic_en in NEW:
        assert by_id[vid] == {"id": vid, "lang": "Tamil", "native": "தமிழ்", "presenter": "CICT", "topic": topic, "topic_en": topic_en}
        assert re.search("திருக்குற|திருவள்ளுவ", topic) and re.search("Thirukkural|Thiruvalluvar", topic_en)
        assert len(topic) <= 72 and len(topic_en) <= 90 and topic[-1] != "." and topic_en[-1] != "."
    ids = [r["id"] for r in TAMIL]
    # in the order of their days: the two of August and September 2026 between the reels that stand next to them on the channel
    assert ids[44:48] == ["wbsMUI4Ht0s", "Tm5ut-vzRak", "t2xRQGEFExQ", "JHEHNq387oU"]
    # ... and the two of 29 and 30 November 2026 the last
    assert ids[-6:-2] == ["AnvLzmBGpBg", "qWINvG93Mno", "hIDBiinyB-8", "FTPWvSySCgs"]      # (and that of 2 December, 1.2.255; of 3 December, 1.2.259)
    # the file as the releases before left it: CRLF, one reel a line
    raw = (ROOT / "data" / "reels.json").read_bytes()
    assert raw.count(b"\n") == raw.count(b"\r\n") == 113 and raw.endswith(b'as described by Thiruvalluvar"}\r\n]\r\n')      # (1.2.259)


def test_on_the_programme_page():
    client = make_app(ADMIN_PASSWORD=None).test_client()
    page = client.get("/programme?lang=en").get_data(as_text=True)
    assert "111 short videos in 29 languages" in page
    card = page.split("<bdi>தமிழ்</bdi>")[1].split("</ul>")[0]
    assert card.count("youtube.com/shorts/") == 62
    at = []
    for vid, topic, topic_en in NEW:
        assert card.count(f'href="https://www.youtube.com/shorts/{vid}"') == 1, vid
        assert f'<bdi lang="ta">{topic}</bdi> <span class="muted small" lang="en" dir="ltr">· {topic_en.replace(chr(39), "&#39;")}</span>' in card, vid
        at.append(card.index(vid))
    assert at == sorted(at) and card.index("wbsMUI4Ht0s") < at[0] < at[1] < card.index("JHEHNq387oU") < card.index("AnvLzmBGpBg") < at[2]
    # in Tamil the page gives the topic in Tamil
    tamil = client.get("/programme?lang=ta").get_data(as_text=True)
    for vid, topic, _topic_en in NEW:
        assert f'href="https://www.youtube.com/shorts/{vid}"' in tamil and topic in tamil, vid
    # the figure of the reels on the banner of the numbers
    home = client.get("/?lang=en").get_data(as_text=True)
    assert re.search(r'href="/programme#reels"[^>]*>.*?108', home, flags=re.S)
