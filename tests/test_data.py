"""Проверки настоящих файлов в data/: целостность и согласие источников."""
import pandas as pd
import pytest

from ballon import analysis, config, data, honours

LEAGUE_PREFIX = {
    "Premier League": "ENG-Premier League",
    "La Liga": "ESP-La Liga",
    "Bundesliga": "GER-Bundesliga",
    "Serie A": "ITA-Serie A",
    "Ligue 1": "FRA-Ligue 1",
}


@pytest.fixture(scope="module")
def season_data():
    folder = config.RAW / config.CURRENT_SEASON
    return pd.read_csv(folder / "players.csv"), pd.read_csv(folder / "matches.csv")


def test_tables_pass_validation():
    assert len(data.current_players()) > 300
    for season in analysis.PAST_SEASONS:
        assert len(data.past_players(season)) > 2000


def test_agrees_with_fbref_and_understat(season_data):
    """Голы, передачи, пенальти, удары и карточки должны совпадать точно."""
    players, _ = season_data
    reference = pd.read_csv(config.DATA / "reference" / "crosscheck.csv")
    ids = dict(zip(analysis.SUBJECTS, config.SUBJECTS, strict=True))
    exact = ["goals", "assists", "pen_goals", "shots", "yellow", "fouls", "chances_created"]
    for row in reference.to_dict(orient="records"):
        ours = players[
            (players["player_id"] == ids[row["player"]])
            & (players["competition"] == row["competition"])
        ].iloc[0]
        for column in exact:
            if pd.notna(row[column]):
                assert ours[column] == row[column], (row["source"], row["player"], column)
        assert ours["minutes"] == pytest.approx(row["minutes"], rel=0.01)


def test_every_nominee_and_honour_is_found():
    awards = honours.load()
    for season in analysis.ALL_SEASONS:
        names = analysis.candidates(season)
        assert len(names) >= 5
        known = {data.normalize_name(name) for name in names}
        extra = {
            name for name in awards.loc[awards["season"] == season, "player"]
            if data.normalize_name(name) not in known
        }
        assert not extra, f"{season}: награды у тех, кого не сравниваем: {extra}"


def test_top_scorers_match_the_data(season_data):
    """Приз бомбардира в honours.csv должен подтверждаться голами в данных."""
    players, _ = season_data
    history = pd.read_csv(config.DATA / "history" / "players.csv")
    awards = honours.load()
    scorers = awards[awards["honour"].isin(["league_top_scorer", "tournament_golden_boot"])]
    checked = 0
    for row in scorers.itertuples():
        title = row.competition.split(" ", 1)[1]
        if row.season == config.CURRENT_SEASON:
            competition = {"La Liga": "LaLiga", "UEFA Champions League": "Champions League",
                           "FIFA World Cup": "World Cup"}.get(title, title)
            table = players[players["competition"] == competition]
        elif row.honour == "league_top_scorer":
            table = history[
                (history["season"] == row.season) & (history["competition"] == LEAGUE_PREFIX[title])
            ]
        else:
            continue  # еврокубков и турниров сборных за прошлые сезоны в данных нет
        goals = table.groupby("player")["goals"].sum()
        assert data.normalize_name(row.player) in {
            data.normalize_name(name) for name in goals[goals == goals.max()].index
        }, (row.season, row.player, row.competition)
        checked += 1
    assert checked >= 10


def test_league_titles_match_the_results(season_data):
    players, matches = season_data
    awards = honours.load()
    current = awards[(awards["season"] == config.CURRENT_SEASON) & (awards["honour"] == "league_title")]
    assert len(current) > 0
    for row in current.itertuples():
        competition = row.competition.split(" ", 1)[1].replace("La Liga", "LaLiga")
        games = matches[matches["competition"] == competition]
        points = {}
        for match in games.itertuples():
            diff = match.score_home - match.score_away
            points[match.home] = points.get(match.home, 0) + (3 if diff > 0 else 1 if diff == 0 else 0)
            points[match.away] = points.get(match.away, 0) + (3 if diff < 0 else 1 if diff == 0 else 0)
        champion = max(points, key=points.get)
        teams = players[
            (players["competition"] == competition)
            & (players["player"].map(data.normalize_name) == data.normalize_name(row.player))
        ]["team"]
        assert champion in set(teams), (row.player, champion)
