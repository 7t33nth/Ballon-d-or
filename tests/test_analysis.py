"""Проверки расчётов и тех утверждений, которые сделаны текстом на сайте."""
import pandas as pd
import pytest

from ballon import analysis, config, honours, model


@pytest.fixture(scope="module")
def blocks():
    return analysis.evaluate(config.CURRENT_SEASON).loc[analysis.SUBJECTS]


@pytest.fixture(scope="module")
def difference(blocks):
    return blocks.iloc[0] - blocks.iloc[1]


def gap(difference, weights):
    return float((model.normalize_weights(weights) * difference).sum() / 100)


def test_flip_weights_brings_gap_to_zero(difference):
    moves = analysis.flip_weights(difference)
    weights = dict(model.WEIGHTS)
    for move in moves:
        weights[move["from"]] -= move["amount"]
        weights[move["to"]] += move["amount"]
    assert gap(difference, weights) == pytest.approx(0, abs=1e-6)
    assert all(weight >= -1e-9 for weight in weights.values())


def test_flip_weights_when_leader_wins_everywhere():
    ahead = pd.Series(10.0, index=model.BLOCKS)
    assert analysis.flip_weights(ahead) is None
    assert analysis.weight_space(ahead, samples=1000)["second_wins"] == 0


def test_bootstrap_is_reproducible():
    first = analysis.bootstrap(samples=300, seed=1)
    assert first == analysis.bootstrap(samples=300, seed=1)
    assert first["gap"]["low"] <= first["gap"]["median"] <= first["gap"]["high"]
    assert sum(first["histogram"]["counts"]) == 300


def test_agreement_counts_pairs():
    frame = pd.DataFrame({"vote_place": [1, 2, 3], "model": [90.0, 70.0, 80.0]})
    assert analysis.agreement(frame, "model") == {"pairs": 3, "correct": 2.0, "winner_hit": True}


# Ниже - выводы, написанные на сайте словами. Если тест упал после обновления
# данных, текст в site/index.html надо перечитать.

def test_claim_kane_leads_narrowly(blocks):
    total = model.score(blocks)["Total"]
    assert 0 < total.iloc[0] - total.iloc[1] < 8


def test_claim_lead_rests_on_trophies():
    result = analysis.run_scenarios().set_index("code")["gap"]
    assert result["base"] > 0
    assert result["stats"] < 0
    assert result["no_team"] < 0


def test_claim_noise_rarely_flips():
    assert analysis.bootstrap(samples=2000)["second_wins"] < 0.15


def test_claim_model_beats_stats_on_past_votes():
    _, summary = analysis.backtest()
    correct = summary[summary["variant"] == ""].groupby("ranking")["correct"].sum()
    assert correct["model"] > correct["stats"]
    assert correct["model"] >= correct["honours"]


def test_claim_stats_are_worst_in_current_season():
    _, summary = analysis.backtest()
    stats = summary[(summary["variant"] == "") & (summary["ranking"] == "stats")].set_index("season")
    share = stats["correct"] / stats["pairs"]
    assert share.idxmin() == "2025-26"
    past = stats.drop("2025-26")
    assert past["correct"].sum() / past["pairs"].sum() > stats["correct"].sum() / stats["pairs"].sum()


def test_claim_mbappe_has_no_team_titles():
    awards = honours.load()
    own = awards[(awards["season"] == "2025-26") & (awards["tier"] == "main")]
    team = own[~own["honour"].isin(honours.INDIVIDUAL)]
    assert set(team[team["player"] == "Harry Kane"]["honour"]) == {"league_title", "domestic_cup"}
    assert team[team["player"] == "Kylian Mbappé"].empty
