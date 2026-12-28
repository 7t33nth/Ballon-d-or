import json
import re
from pathlib import Path

SITE = Path(__file__).resolve().parents[1] / "site"


def english():
    source = (SITE / "en.js").read_text(encoding="utf-8")
    return json.loads(source[source.index("{") : source.rindex("}") + 1])


def test_every_page_string_has_english():
    html = (SITE / "index.html").read_text(encoding="utf-8")
    keys = set(re.findall(r'data-i18n(?:-label)?="([^"]+)"', html))
    assert keys == set(english()["page"])


def test_english_strings_have_no_russian():
    strings = english()
    values = [*strings["page"].values(), *strings["data"].values()]
    assert [value for value in values if re.search("[а-яё]", value, re.I)] == []
