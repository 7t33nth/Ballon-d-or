import numpy as np
import pandas as pd

from ballon import strength


def test_sensitivity_recovers_known_effect():
    rng = np.random.default_rng(1)
    players = np.repeat(np.arange(200), 40)
    strong = rng.normal(0, 1, players.size)
    minutes = np.full(players.size, 90.0)
    rate = rng.uniform(0.5, 2.0, 200)[players]
    values = rng.poisson(rate * np.exp(-0.25 * strong))

    assert abs(strength.sensitivity(values, minutes, strong, players) + 0.25) < 0.02


def test_league_level_comes_from_european_matches():
    rows = []
    for competition, teams in (("Premier League", ["e1", "e2"]), ("Serie A", ["i1", "i2"])):
        rows += [(competition, teams[0], teams[1], 1, 1), (competition, teams[1], teams[0], 1, 1)] * 10
    rows += [("Champions League", "e2", "i1", 3, 0), ("Champions League", "i2", "e1", 0, 3)] * 3
    matches = pd.DataFrame(rows, columns=["competition", "home_id", "away_id", "score_home", "score_away"])

    rating = strength.club_ratings(matches)

    assert rating["e1"] > rating["i1"]
    assert rating["e2"] > rating["i2"]
    assert abs(rating.mean()) < 1e-9
