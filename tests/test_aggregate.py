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
    # pens_taken = min(shots, round(max(xg-npxg,0)/0.79))
    # xg-npxg = 0.3, /0.79≈0.38, round=0, so pens_taken=0
    assert row["pens_taken"] == 0
    # missing stats default to 0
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
    assert "p2" not in counts  # own goal ignored
    assert counts["p3"]["red"] == 1

def test_is_forward_spot_various():
    cfg = config
    # directly beyond front line
    assert aggregate.is_forward_spot(cfg.FRONT_LINE_X + 0.01, 0.5) is True
    # on attack line but wide enough
    assert aggregate.is_forward_spot(cfg.ATTACK_LINE_X, cfg.WIDE_OFFSET + 0.01) is True
    # on attack line but not wide enough -> not forward
    assert aggregate.is_forward_spot(cfg.ATTACK_LINE_X, 0.5) is False

def test_parse_lineups_and_forward_ids():
    data = {
        "home": {
            "starters": [
                {"player_id": "p1", "pitch_x": 0.9, "pitch_y": 0.5},  # forward
                {"player_id": "p2", "pitch_x": 0.7, "pitch_y": 0.2},  # forward flank
                {"player_id": "p3", "pitch_x": 0.6, "pitch_y": 0.5},  # not forward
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
    assert ("p1", True) in starters
    assert ("p3", False) in starters
    # Build roles DataFrame manually
    roles = pd.DataFrame([
        {"player_id": "p1", "starts": 1, "forward_starts": 1},
        {"player_id": "p2", "starts": 2, "forward_starts": 2},
        {"player_id": "p3", "starts": 1, "forward_starts": 0},
        {"player_id": "p4", "starts": 1, "forward_starts": 1},
    ])
    fwd = aggregate.forward_ids(roles)
    assert fwd == {"p1", "p2", "p4"}

def _full_row(base):
    """Return a dict containing all columns required by season_totals."""
    # Start with base values
    row = dict(base)
    # Ensure all SUMMED columns exist
    for col in aggregate.SUMMED:
        if col not in row:
            row[col] = 0
    return row

def test_season_totals_aggregation():
    # Build rows with all required columns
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
    # xg rounded to 3 decimals
    assert row["xg"] == pytest.approx(0.7, rel=1e-3)

def test_stored_ids_logic():
    # totals with two competitions, both are in config.LEAGUES values
    totals = pd.DataFrame([
        {"player_id": "p1", "competition": "Premier League", "team_id": "t1", "minutes": 800},
        {"player_id": "p2", "competition": "Premier League", "team_id": "t1", "minutes": 950},
        {"player_id": "p3", "competition": "LaLiga", "team_id": "t2", "minutes": 1000},
    ])
    roles = pd.DataFrame([
        {"player_id": "p2", "starts": 5, "forward_starts": 3},
        {"player_id": "p3", "starts": 4, "forward_starts": 2},
    ])
    result = aggregate.stored_ids(totals, roles)
    # p2 and p3 have enough minutes and are forwards; plus subjects
    expected = {"p2", "p3", config.KANE, config.MBAPPE}
    assert result == expected
