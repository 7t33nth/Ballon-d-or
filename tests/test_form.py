"""График формы: пропуски отличаются от скамейки, прогноз честно попадает в свои границы."""
import json
import shutil
import subprocess

import pandas as pd
import pytest

from ballon import analysis, config, form

SCRIPT = """
const Form = require(process.argv[1]);
const [rounds, cut, players] = JSON.parse(require("fs").readFileSync(0, "utf8"));
process.stdout.write(JSON.stringify(players.map((rows) => {
  const before = rows.filter((row) => row[0] < cut);
  return { plan: Form.project(before, rounds), absence: Form.absence(before), parts: Form.trend(before) };
})));
"""


def run(players, cut="9999", rounds=config.ROUNDS):
    if not shutil.which("node"):
        pytest.skip("нужен node")
    out = subprocess.run(["node", "-e", SCRIPT, str(config.ROOT / "site" / "form.js")],
                         input=json.dumps([rounds, cut, players]), capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def game(day, minutes, goals=0, chances=0.0, score=None):
    return [f"2026-09-{day:02d}", "Premier League", "X", minutes, goals, chances, score]


def test_rows_tell_bench_from_absence_and_follow_transfer():
    matches = pd.DataFrame({
        "match_id": ["m1", "m2", "m3", "m4"], "date": ["2026-08-01", "2026-08-08", "2026-08-15", "2026-08-22"],
        "competition": "Serie A", "home_id": ["a", "a", "b", "a"], "home": ["A", "A", "B", "A"],
        "away_id": ["c", "b", "c", "c"], "away": ["C", "B", "C", "C"],
    })
    own = pd.DataFrame({
        "match_id": ["m2", "m3"], "date": ["2026-08-08", "2026-08-15"], "competition": "Serie A",
        "team_id": ["a", "b"], "minutes": [90, 45], "goals": [1, 0], "assists": [1, 0], "xg": [0.5, 0.1], "xa": [0.25, 0],
    })
    schedule = dict(iter(form.team_matches(matches).groupby("team_id")))
    rows = form.player_rows(own, schedule, {"m1"}, {"m3": 61.5}, {"m3": 58.0})
    assert [(row[0][-2:], row[2], *row[3:]) for row in rows] == [
        ("01", "C", form.BENCH, 0, 0, None, None), ("08", "B", 90, 2, 0.75, None, None), ("15", "C", 45, 0, 0.1, 61.5, 58.0)]


def test_single_miss_is_not_an_absence():
    played = [game(day, 90) for day in range(1, 7)]
    one, two, bench = run([[*played, game(8, -2)], [*played, game(8, -2), game(9, -2)], [*played, game(8, -1)]])
    assert one["absence"] is None and bench["absence"] is None
    assert two["absence"] == {"count": 2, "last": "2026-09-06"}


def test_line_breaks_after_three_misses():
    before = [game(1, 90), game(2, 90, 0, 0.5, 40.0), game(3, 90, 0, 0.5, 55.0)]
    gap = [game(day, -2) for day in (10, 11, 12)]
    [result] = run([[*before, *gap, game(15, 90, 0, 0.5, 70.0)]])
    assert [[p["value"] for p in part] for part in result["parts"]] == [[40, 55], [70]]


def test_missed_matches_do_not_lower_the_pace():
    played = [game(day, 90, 0, 0.5) for day in range(1, 7)]
    [full, injured] = run([played, [*played, game(8, -2), game(9, -2)]])
    assert full["plan"]["more"] == pytest.approx(0.5 * 32)
    assert injured["plan"]["more"] == pytest.approx(0.5 * 30)


def test_projection_range_holds_eight_of_ten():
    """Прогноз из середины сезона 2025/26 против того, что вышло к концу."""
    table = pd.read_csv(config.RAW / "2025-26" / "appearances.csv", usecols=["player_id"])
    players = [[row for row in rows if row[1] in config.ROUNDS]
               for rows in form.rows("2025-26", table["player_id"].unique()).values()]
    for cut in ("2025-11-20", "2026-01-02", "2026-02-15"):
        inside = []
        for rows, result in zip(players, run(players, cut), strict=True):
            plan = result["plan"]
            if plan and plan["more"] is not None and len({row[1] for row in rows}) == 1:
                final = sum(row[4] for row in rows)
                if plan["more"] < 4:
                    continue  # у редко забивающих любой прогноз попадает
                inside.append(plan["done"] + plan["low"] - 0.5 <= final <= plan["done"] + plan["high"] + 0.5)
        assert len(inside) > 150
        assert 0.75 <= sum(inside) / len(inside) <= 0.93


def test_known_reasons_match_real_absences():
    """Запись должна совпадать с настоящим пропуском: игрок есть, и в этот день он играл."""
    table = pd.read_csv(config.MANUAL / "absences.csv")
    assert set(table["kind"]) <= {"injury", "ban"} and table["source"].str.startswith("https://").all()
    for season, own in table.groupby("season"):
        played = pd.read_csv(config.RAW / season / "appearances.csv", usecols=["player", "date"])
        known = set(zip(played["player"], played["date"], strict=True))
        assert [row for row in zip(own["player"], own["last_played"], strict=True) if row not in known] == []


def test_known_return_date_cuts_the_projection():
    script = SCRIPT.replace("Form.project(before, rounds)", "Form.project(before, rounds, 0.5)")
    played = [game(day, 90, 0, 0.5) for day in range(1, 7)]
    out = subprocess.run(["node", "-e", script, str(config.ROOT / "site" / "form.js")],
                         input=json.dumps([config.ROUNDS, "9999", [played]]), capture_output=True, text=True, check=True)
    assert json.loads(out.stdout)[0]["plan"]["more"] == pytest.approx(0.5 * 16)



def test_form_score_is_the_model_score_within_the_role():
    season = config.LIVE_SEASON
    ids = pd.read_csv(config.RAW / season / "appearances.csv", usecols=["player_id"])["player_id"].unique()
    scores = analysis.form_scores(season, ids)
    values = [value for own in scores.values() for value in own.values()]
    assert len(scores) > 500 and min(values) >= 0 and max(values) <= 100
    played = pd.read_csv(config.RAW / season / "appearances.csv", usecols=["player_id", "minutes"])
    played = played[played["minutes"] > 0].groupby("player_id").size()
    assert all(len(own) == played[pid] for pid, own in scores.items())

def test_score_projection_holds_about_eight_of_ten():
    """Границы прогноза балла (site/form.js, outlook) на середине прошлого сезона."""
    season = config.CURRENT_SEASON
    ids = pd.read_csv(config.RAW / season / "appearances.csv", usecols=["player_id"])["player_id"].unique()
    scores = analysis.form_scores(season, ids, window=1000)
    dates = pd.read_csv(config.RAW / season / "matches.csv").set_index("match_id")["date"].str[:10]
    cut, part = "2026-01-03", 0.49   # середина сезона: прошла половина дней
    inside = []
    for own in scores.values():
        before = [value for match, value in own.items() if dates[match] < cut]
        if len(before) >= 5 and len(own) >= len(before) + 5:
            width = min(50 * ((1 - part) / len(before)) ** 0.5, 18)
            inside.append(abs(list(own.values())[-1] - before[-1]) <= width)
    assert len(inside) > 1000 and 0.75 < sum(inside) / len(inside) < 0.9
