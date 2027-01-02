"""Поправки к статистике матча перед расчётом: сила соперника и стиль своей команды.

На сайте в суммах за сезон показаны настоящие цифры, а блоки считаются по поправленным.
"""
from functools import cache

import numpy as np
import pandas as pd

from . import config, data, strength

# что поправляется на соперника: семья -> (колонки, по каким из них измеряется поправка)
FAMILIES = {
    "attack": (["goals", "assists", "pen_goals", "pens_taken", "shots", "xg", "npxg", "xa",
                "chances_created"], ["npxg", "xa"]),
    "defence": (["tackles", "interceptions", "recoveries", "blocks", "clearances", "aerials_won"],
                ["tackles", "interceptions", "recoveries"]),
    "progression": (["prog_passes", "prog_carries", "dribbles", "was_fouled"],
                    ["prog_passes", "prog_carries"]),
    "passing": (["passes_cmp"], ["passes_cmp"]),
}
# действия, которых тем больше, чем чаще мяч у соперника
WITHOUT_BALL = ["tackles", "interceptions", "recoveries", "blocks", "clearances"]


@cache
def _with_opponents(season: str) -> pd.DataFrame:
    apps = data.current_appearances(season)
    matches = data.read_csv(config.RAW / season / "matches.csv", ["match_id", "home_id", "away_id"])
    return apps.assign(opponent=strength.opponent_ratings(apps, matches))


@cache
def sensitivities(season: str = config.CURRENT_SEASON) -> dict[str, float]:
    """Насколько каждая семья показателей меняется против соперника сильнее на мяч за матч."""
    apps = _with_opponents(season)
    apps = apps[apps["competition"] != "World Cup"]
    return {
        family: strength.sensitivity(apps[source].sum(axis=1), apps["minutes"], apps["opponent"],
                                     apps["player_id"])
        for family, (_, source) in FAMILIES.items()
    }


@cache
def appearances(season: str = config.CURRENT_SEASON) -> pd.DataFrame:
    """Матчи игроков с поправками: та же таблица, что data.current_appearances."""
    apps = _with_opponents(season).copy()
    apps[data.SCORING] = apps[data.SCORING].astype(float)
    for family, (names, _) in FAMILIES.items():
        # поправки измерены по полному сезону: по половине они слишком шумят
        factor = np.exp(-sensitivities()[family] * apps["opponent"])
        apps[names] = apps[names].mul(factor, axis=0)
    # чем меньше мяч у своей команды, тем больше поводов обороняться
    style = 50 / (100 - apps["possession"]).clip(lower=20)
    apps[WITHOUT_BALL] = apps[WITHOUT_BALL].mul(style, axis=0)
    return apps


def season_table(competitions: set[str] | None = None,
                 season: str = config.CURRENT_SEASON) -> pd.DataFrame:
    """То же, что data.current_players, но суммы с поправками."""
    table = data.current_players(competitions, season)
    apps = appearances(season)
    if competitions is not None:
        apps = apps[apps["competition"].isin(competitions)]
    sums = apps.groupby("player_id")[data.SCORING].sum()
    return table.assign(**{column: sums[column] for column in data.SCORING})
