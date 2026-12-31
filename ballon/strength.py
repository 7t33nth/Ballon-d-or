"""Сила клубов и лиг по результатам и поправка статистики на соперника.

Рейтинг клуба - это уровень его лиги плюс отклонение самого клуба, в мячах за матч.
Лиги связаны между собой матчами еврокубков. У сборных свой рейтинг по матчам
чемпионата мира: общих матчей с клубами у них нет.
"""
import numpy as np
import pandas as pd

from . import config

RIDGE = 10.0             # насколько клуб притянут к среднему своей лиги, выбрано по кросс-проверке
LEAGUE_MIN_MATCHES = 10  # меньше матчей в лиге (стыки) - клуб в эту лигу не входит
OTHER = "Остальные"


def club_leagues(matches: pd.DataFrame) -> pd.Series:
    """Лига каждого клуба: топ-5 или «Остальные» (гости из еврокубков)."""
    games = pd.concat([
        matches[["competition", side]].rename(columns={side: "team"}) for side in ("home_id", "away_id")
    ])
    own = games[games["competition"].isin(config.LEAGUES.values())].value_counts(["team", "competition"])
    own = own[own >= LEAGUE_MIN_MATCHES].reset_index().set_index("team")["competition"]
    return own.reindex(games["team"].unique()).fillna(OTHER)


def _solve(matches: pd.DataFrame, leagues: pd.Series, ridge: float, home: bool = True):
    """Гребневая регрессия разницы мячей. Штрафуются только отклонения клубов от лиги."""
    teams, groups = list(leagues.index), sorted(leagues.unique())
    team_at = {team: i for i, team in enumerate(teams)}
    group_at = {group: i for i, group in enumerate(groups)}
    width = 1 + len(groups) + len(teams)
    x = np.zeros((len(matches), width))
    for row, match in enumerate(matches.itertuples()):
        x[row, 0] = 1.0 if home else 0.0
        for team, sign in ((match.home_id, 1), (match.away_id, -1)):
            x[row, 1 + group_at[leagues[team]]] += sign
            x[row, 1 + len(groups) + team_at[team]] += sign
    margin = (matches["score_home"] - matches["score_away"]).to_numpy(dtype=float)
    # крошечный штраф на лиги и поле снимает вырожденность: уровень считается от нуля
    penalty = np.concatenate([np.full(1 + len(groups), 1e-6), np.full(len(teams), ridge)])
    beta = np.linalg.solve(x.T @ x + np.diag(penalty), x.T @ margin)
    return beta, groups, teams


def _rate(beta, groups, teams, leagues) -> pd.Series:
    level = dict(zip(groups, beta[1:1 + len(groups)], strict=True))
    own = beta[1 + len(groups):]
    return pd.Series([level[leagues[t]] + own[i] for i, t in enumerate(teams)], index=teams)


def club_ratings(matches: pd.DataFrame, ridge: float = RIDGE) -> pd.Series:
    """Рейтинг клубов. Средний клуб топ-5 имеет 0, +1 - на мяч за матч сильнее."""
    clubs = matches[matches["competition"] != "World Cup"]
    leagues = club_leagues(clubs)
    rating = _rate(*_solve(clubs, leagues, ridge), leagues)
    return rating - rating[leagues != OTHER].mean()


def nation_ratings(matches: pd.DataFrame, ridge: float = RIDGE) -> pd.Series:
    """Рейтинг сборных. Средняя сборная приравнена к среднему клубу топ-5: это допущение."""
    cup = matches[matches["competition"] == "World Cup"]
    if cup.empty:  # в этом сезоне чемпионата мира нет
        return pd.Series(dtype=float)
    teams = pd.unique(cup[["home_id", "away_id"]].to_numpy().ravel())
    leagues = pd.Series("Сборные", index=teams)
    rating = _rate(*_solve(cup, leagues, ridge, home=False), leagues)
    return rating - rating.mean()


def cross_validate(matches: pd.DataFrame, ridges=(1, 2, 5, 10, 20), folds: int = 10) -> pd.Series:
    """Средний квадрат ошибки разницы мячей на отложенных матчах для каждого штрафа."""
    clubs = matches[matches["competition"] != "World Cup"].reset_index(drop=True)
    leagues = club_leagues(clubs)
    fold = np.random.default_rng(2026).integers(0, folds, len(clubs))
    errors = {}
    for ridge in ridges:
        total = 0.0
        for k in range(folds):
            beta, groups, teams = _solve(clubs[fold != k], leagues, ridge)
            rating = _rate(beta, groups, teams, leagues)
            test = clubs[fold == k]
            guess = beta[0] + rating[test["home_id"]].to_numpy() - rating[test["away_id"]].to_numpy()
            total += ((test["score_home"] - test["score_away"] - guess) ** 2).sum()
        errors[ridge] = total / len(clubs)
    return pd.Series(errors)


def opponent_ratings(apps: pd.DataFrame, matches: pd.DataFrame) -> pd.Series:
    """Сила соперника в каждом матче игрока."""
    rating = pd.concat([club_ratings(matches), nation_ratings(matches)])
    game = matches.set_index("match_id").loc[apps["match_id"]]
    home = apps["team_id"].to_numpy() == game["home_id"].to_numpy()
    opponent = np.where(home, game["away_id"], game["home_id"])
    return pd.Series(rating.reindex(opponent).fillna(0).to_numpy(), index=apps.index)


def sensitivity(values, minutes, strength, players, steps: int = 30) -> float:
    """Насколько показатель падает против сильного соперника.

    Пуассоновская регрессия с постоянной каждого игрока: сравнивается только игрок
    сам с собой. Возвращает k в E[y] = minutes * a_игрока * exp(k * strength).
    """
    frame = pd.DataFrame({"y": np.asarray(values, dtype=float), "m": np.asarray(minutes, dtype=float),
                          "s": np.asarray(strength, dtype=float), "p": np.asarray(players)})
    player = frame["p"].factorize()[0]
    y, m, s = frame["y"].to_numpy(), frame["m"].to_numpy(), frame["s"].to_numpy()
    total_y = np.bincount(player, y)
    k = 0.0
    for _ in range(steps):
        w = m * np.exp(k * s)
        mu = w * (total_y / np.bincount(player, w))[player]
        first = np.bincount(player, mu * s)
        curve = np.bincount(player, mu * s * s) - np.divide(
            first ** 2, total_y, out=np.zeros_like(first), where=total_y > 0
        )
        step = ((y - mu) * s).sum() / curve.sum()
        k += step
        if abs(step) < 1e-10:
            break
    return float(k)
