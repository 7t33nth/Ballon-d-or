import pandas as pd
import pytest

from ballon import aggregate, config


def test_parse_players_basic():
    data = [
        {
            "player": {"id": "p1", "name": "Alice"},
            "team_id": "t1",
            "stats": [
                {"stats": {"minutes_played": {"key": "minutes_played", "stat": {"value": 90}}}},
                {"stats": {"goals": {"key": "goals", "stat": {"value": 1}}}},
                {"stats": {"expected_goals": {"key": "expected_goals", "stat": {"value": 0.6}}}},
                {"stats": {"expected_goals_non_penalty": {"key": "expected_goals_non_penalty", "stat": {"value": 0.3}}}},
                {"stats": {"total_shots": {"key": "total_shots", "stat": {"value": 3}}}},
            ],
        },
        {
            "player": {"id": "p2", "name": "Bob"},
            "team_id": "t2",
            "stats": [
                {"stats": {"minutes_played": {"key": "minutes_played", "stat": {"value": 0}}}},
            ],
        },
    ]
    rows = aggregate.parse_players(data)
    assert len(rows) == 1
    row = rows[0]
    assert row["player_id"] == "p1"
    assert row["goals"] == 1
    # xg - npxg = 0.3, это меньше половины пенальти (0.79), значит пенальти не было
    assert row["pens_taken"] == 0
    # чего API не прислал, то ноль
    assert row["assists"] == 0

def test_parse_events_counts():
    data = {
        "events": [
            {"event_type": "goal", "player": {"id": "p1"}, "is_penalty": True, "is_own_goal": False},
            {"event_type": "goal", "player": {"id": "p2"}, "is_penalty": True, "is_own_goal": True},
            {"event_type": "yellowcard", "player": {"id": "p1"}},
            {"event_type": "redcard", "player": {"id": "p3"}},
            {"event_type": "substitution", "player": {"id": "p1"}},
        ]
    }
    counts = aggregate.parse_events(data)
    assert counts["p1"]["pen_goals"] == 1
    assert counts["p1"]["yellow"] == 1
    assert "p2" not in counts  # автогол с пенальти не считается
    assert counts["p3"]["red"] == 1

def test_is_forward_spot_various():
    cfg = config
    # на острие
    assert aggregate.is_forward_spot(cfg.FRONT_LINE_X + 0.01, 0.5) is True
    # линией ниже, но на фланге
    assert aggregate.is_forward_spot(cfg.ATTACK_LINE_X, cfg.WIDE_OFFSET + 0.01) is True
    # линией ниже и по центру: это не нападающий
    assert aggregate.is_forward_spot(cfg.ATTACK_LINE_X, 0.5) is False

def test_parse_lineups_and_forward_ids():
    data = {
        "home": {
            "starters": [
                {"player_id": "p1", "pitch_x": 0.9, "pitch_y": 0.5},  # остриё
                {"player_id": "p2", "pitch_x": 0.7, "pitch_y": 0.2},  # фланг
                {"player_id": "p3", "pitch_x": 0.6, "pitch_y": 0.5},  # полузащита
            ]
        },
        "away": {
            "starters": [
                {"player_id": "p2", "pitch_x": 0.85, "pitch_y": 0.5},
                {"player_id": "p4", "pitch_x": 0.66, "pitch_y": 0.7},
            ]
        },
    }
    starters = aggregate.parse_lineups(data)
    assert ("p1", "CF") in starters
    assert ("p3", "M") in starters
    assert aggregate.position_at(0.3, 0.5) == "CB"
    assert aggregate.position_at(0.3, 0.1) == "FB"
    assert aggregate.position_at(0.9, 0.85) == "W"
    assert aggregate.position_at(0.1, 0.5) == "G"
    roles = pd.DataFrame([
        {"player_id": "p1", "starts": 1, "forward_starts": 1},
        {"player_id": "p2", "starts": 2, "forward_starts": 2},
        {"player_id": "p3", "starts": 1, "forward_starts": 0},
        {"player_id": "p4", "starts": 1, "forward_starts": 1},
    ])
    fwd = aggregate.forward_ids(roles)
    assert fwd == {"p1", "p2", "p4"}

def _full_row(base):
    """Строка со всеми колонками, которые суммирует season_totals."""
    row = dict(base)
    for col in aggregate.SUMMED:
        if col not in row:
            row[col] = 0
    return row

def test_season_totals_aggregation():
    rows = [
        _full_row({
            "player_id": "p1",
            "player": "Alice",
            "team_id": "t1",
            "team": "TeamA",
            "competition": "CompX",
            "minutes": 90,
            "goals": 1,
            "xg": 0.5,
            "npxg": 0.3,
            "pens_taken": 0,
            "pen_goals": 0,
            "yellow": 1,
            "red": 0,
        }),
        _full_row({
            "player_id": "p1",
            "player": "Alice",
            "team_id": "t1",
            "team": "TeamA",
            "competition": "CompX",
            "minutes": 45,
            "goals": 0,
            "xg": 0.2,
            "npxg": 0.2,
            "pens_taken": 0,
            "pen_goals": 0,
            "yellow": 0,
            "red": 0,
        }),
    ]
    df = pd.DataFrame(rows)
    totals = aggregate.season_totals(df)
    row = totals.iloc[0]
    assert row["player_id"] == "p1"
    assert row["matches"] == 2
    assert row["minutes"] == 135
    assert row["goals"] == 1
    assert row["xg"] == pytest.approx(0.7, rel=1e-3)

def test_stored_ids_logic():
    totals = pd.DataFrame([
        {"player_id": "p1", "competition": "Premier League", "team_id": "t1", "minutes": 800},
        {"player_id": "p2", "competition": "Premier League", "team_id": "t1", "minutes": 950},
        {"player_id": "p3", "competition": "LaLiga", "team_id": "t2", "minutes": 1000},
    ])
    roles = pd.DataFrame([
        {"player_id": "p2", "starts": 5, "forward_starts": 3,
         "wing_starts": 0,
         "midfield_starts": 2, "defence_starts": 0, "fullback_starts": 0, "keeper_starts": 0},
        {"player_id": "p3", "starts": 4, "forward_starts": 0,
         "wing_starts": 0,
         "midfield_starts": 0, "defence_starts": 0, "fullback_starts": 0, "keeper_starts": 4},
    ])
    result = aggregate.stored_ids(totals, roles)
    # p1 не набрал минут, p2 играл достаточно, p3 вратарь, Кейн и Мбаппе нужны всегда
    expected = {"p2", config.KANE, config.MBAPPE}
    assert result == expected


def test_player_details_keeps_own_shots_and_sums_heatmaps():
    def heatmap(*cells):
        return {"players": [{"player": {"id": config.KANE}, "cells": [list(c) for c in cells]}]}

    def shot(player_id):
        return {"player": {"id": player_id}, "minute": 7, "x": 90.0, "y": 34.0, "expected_goals": 0.2,
                "situation": "RegularPlay", "event_type": "Goal", "shot_type": "RightFoot"}

    pages = {"matches/m1/heatmaps": heatmap((1, 2, 3)), "matches/m2/heatmaps": heatmap((1, 2, 4), (5, 6, 1))}

    class Api:
        def get(self, path):
            if path.endswith("shots"):
                return {"periods": [{"shots": [shot(config.KANE), shot("someone else")]}]}
            if path not in pages:
                raise aggregate.ApiError(path)
            return pages[path]

    appearances = pd.DataFrame({
        "player_id": [config.KANE] * 3, "match_id": ["m1", "m2", "m3"], "competition": ["Bundesliga"] * 3,
    })
    shots, heatmaps = aggregate.player_details(Api(), appearances)
    assert shots["player_id"].tolist() == [config.KANE] * 3
    assert heatmaps[["x", "y", "actions", "matches"]].to_numpy().tolist() == [[1, 2, 7, 2], [5, 6, 1, 2]]


def test_positions_split_flank_and_centre():
    def row(pid, forward, wing, defence, fullback):
        return {"player_id": pid, "starts": 10, "forward_starts": forward, "wing_starts": wing,
                "midfield_starts": 10 - forward - defence, "defence_starts": defence,
                "fullback_starts": fullback, "keeper_starts": 0}

    roles = pd.DataFrame([row("cf", 8, 3, 0, 0), row("w", 8, 6, 0, 0), row("cb", 0, 0, 9, 2),
                          row("fb", 0, 0, 9, 7), row("m", 2, 2, 2, 0)])
    assert aggregate.positions(roles).to_dict() == {"cf": "CF", "w": "W", "cb": "CB", "fb": "FB", "m": "M"}
