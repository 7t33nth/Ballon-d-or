"""Расчёт в браузере (site/pair.js) сходится с расчётом на Python."""
import json
import shutil
import subprocess

import pytest

from ballon import build, config

PAIR = config.ROOT / "site" / "pair.js"
SCRIPT = """
const { buildPair } = require(process.argv[1]);
const [D, POOL, ids, chunks] = JSON.parse(require("fs").readFileSync(0, "utf8"));
process.stdout.write(JSON.stringify(buildPair(D, POOL, ids, chunks)));
"""


@pytest.fixture(scope="module")
def both():
    if not shutil.which("node"):
        pytest.skip("нужен node")
    data = build.build()
    source = (config.ROOT / "site" / "pool.js").read_text(encoding="utf-8")
    pool = json.loads(source[source.index("{"):source.rindex("}") + 1])
    ids = list(config.SUBJECTS)
    chunks = {}
    for number in {p["chunk"] for p in pool["players"] if p["id"] in ids}:
        text = (config.ROOT / "site" / "players" / f"{number}.js").read_text(encoding="utf-8")
        chunks.update(json.loads(text[text.index("{"):text.rindex("}") + 1]))
    payload = json.dumps([build.clean(data), pool, ids, chunks])
    out = subprocess.run(["node", "-e", SCRIPT, str(PAIR)], input=payload, capture_output=True, text=True,
                         check=True)
    return build.clean(data), json.loads(out.stdout)


def test_blocks_and_scenarios_match(both):
    python, browser = both
    for own, other in zip(python["players"][:2], browser["players"][:2], strict=True):
        assert other["name"] == own["name"]
        assert other["blocks"] == pytest.approx(own["blocks"], abs=0.01)
    for own, other in zip(python["scenarios"], browser["scenarios"], strict=True):
        assert other["gap"] == pytest.approx(own["gap"], abs=0.01), own["code"]
    for own, other in zip(python["gridStats"], browser["gridStats"], strict=True):
        assert other["gap"] == pytest.approx(own["gap"], abs=0.01)


def test_random_checks_agree(both):
    python, browser = both
    assert browser["noise"]["gap"]["median"] == pytest.approx(python["noise"]["gap"]["median"], abs=0.5)
    assert browser["noise"]["second_wins"] == pytest.approx(python["noise"]["second_wins"], abs=0.03)
    assert browser["space"]["second_wins"] == pytest.approx(python["space"]["second_wins"], abs=0.01)
    assert [m["to"] for m in browser["flip"]] == [m["to"] for m in python["flip"]]
