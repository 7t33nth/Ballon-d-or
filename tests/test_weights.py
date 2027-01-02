"""Веса, при которых меняется победитель, и веса в ссылке (site/weights.js)."""
import json
import random
import shutil
import subprocess

import pytest

from ballon import config, model

CODES = ["Result", "Creation", "Finishing", "Volume", "Defence", "Possession", "FairPlay"]
MODEL = dict(zip(CODES, [20, 16, 10, 3, 6, 5, 6.67], strict=True))


def call(expression, **values):
    if not shutil.which("node"):
        pytest.skip("нужен node")
    script = (f"const W = require(process.argv[1]).WEIGHTS; const V = JSON.parse(process.argv[2]);"
              f"process.stdout.write(JSON.stringify({expression}) ?? 'null');")
    out = subprocess.run(["node", "-e", script, str(config.ROOT / "site" / "weights.js"), json.dumps(values)],
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def gaps(*values):
    return dict(zip(CODES, values, strict=True))


def test_best_puts_all_weight_on_the_strongest_block():
    found = call("[W.best(V.g, 1), W.best(V.g, -1)]", g=gaps(5, 30, -2, 0, -40, 1, 3))
    assert found[0]["codes"] == ["Creation"] and found[0]["weights"]["Creation"] == 100
    assert found[1]["codes"] == ["Defence"] and found[1]["weights"]["Defence"] == 100


def test_best_is_empty_when_player_is_never_ahead():
    assert call("W.best(V.g, -1)", g=gaps(5, 30, 2, 0, 40, 1, 3)) is None
    assert call("W.best(V.g, 1)", g=gaps(0, 0, 0, 0, 0, 0, 0)) is None


def test_best_splits_equal_blocks():
    assert call("W.best(V.g, 1)", g=gaps(7, 7, 2, 0, -4, 1, 3))["weights"]["Result"] == 50


def test_turn_moves_winner_by_a_visible_margin():
    own = gaps(10, 0, 0, 0, -10, 0, 0)
    total = sum(MODEL.values())
    gap = 10 * (MODEL["Result"] - MODEL["Defence"]) / total
    moves = [{"from": "Result", "to": "Defence", "amount": gap / 0.2}]
    after = call("W.gapWith(V.g, W.turn(V.g, V.m, V.moves))", g=own, m=MODEL, moves=moves)
    assert -0.12 < after < -0.1
    assert call("W.turn(V.g, V.m, null)", g=own, m=MODEL) is None


def test_link_keeps_weights():
    rng = random.Random(1)
    sets = [{code: rng.choice([0, rng.uniform(0, 50)]) for code in CODES} | {"Result": 1} for _ in range(50)]
    back = call("V.s.map((w) => W.decode(W.encode(w), V.c))", s=sets, c=CODES)
    for own, other in zip(sets, back, strict=True):
        total = sum(own.values())
        assert other == pytest.approx({code: 100 * value / total for code, value in own.items()}, abs=0.05)


@pytest.mark.parametrize("text", [None, "", "abc", "r", "r0", "r-5", "t100", "r1e", "<b>", "z50"])
def test_broken_link_is_ignored(text):
    assert call("W.decode(V.t, V.c)", t=text, c=CODES) is None


def test_old_link_moves_finishing_to_goals():
    codes = [code for code in CODES if code != "Finishing"]
    assert call("W.decode(V.t, V.c)", t="r20f10c10", c=codes)["Result"] == pytest.approx(75)
    assert call("W.decode(V.t, V.c)", t="f100", c=codes)["Result"] == 100
    assert call("W.dropped(V.t, V.c)", t="r20f10", c=codes) is True
    assert call("W.dropped(V.t, V.c)", t="r20c10", c=codes) is False


def test_every_block_has_its_letter():
    letters = call("W.LETTERS")
    assert set(model.BLOCKS) <= set(letters)
    assert len(set(letters.values())) == len(letters)


def test_fit_stays_on_the_scale():
    fitted = call("W.fit(V.w, 66.67, 50)", w=gaps(100, 0, 0, 0, 0, 0, 0))
    assert fitted["Result"] == pytest.approx(50)
    fitted = call("W.fit(V.w, 66.67, 50)", w=MODEL)
    assert fitted == pytest.approx(MODEL, rel=0.001)
