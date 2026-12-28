"""Трофеи и бомбардирские призы из data/manual/honours.csv."""
import pandas as pd

from . import config
from .data import DataError, normalize_name, read_csv

# Основной список: то, что есть у любого чемпионата и любого сезона.
MAIN = {
    "league_title": 3,
    "champions_league": 3,
    "world_cup": 3,
    "continental_cup": 3,        # чемпионат Европы, Кубок Америки, Кубок Африки
    "europa_league": 2,
    "domestic_cup": 2,
    "golden_shoe": 3,            # «Золотая бутса» Европы
    "tournament_golden_boot": 3,  # лучший бомбардир ЛЧ или турнира сборных
    "league_top_scorer": 2,
}
# Спорные награды: считаются только в отдельном сценарии.
# player_of_season: только приз самой лиги или турнира. Национальные опросы
# («Футболист года в Германии» и подобные) не считаются ни у кого.
MINOR = {"super_cup": 1, "player_of_season": 2}
INDIVIDUAL = {"golden_shoe", "tournament_golden_boot", "league_top_scorer", "player_of_season"}
WEIGHTS = {**MAIN, **MINOR}


def load(name: str = "honours.csv") -> pd.DataFrame:
    path = config.MANUAL / name
    frame = read_csv(path, ["season", "player", "honour", "competition", "tier", "source"])
    unknown = sorted(set(frame["honour"]) - set(WEIGHTS))
    if unknown:
        raise DataError(f"{path}: неизвестные награды {unknown}")
    wrong_tier = frame[frame["honour"].isin(list(MINOR)) != (frame["tier"] == "minor")]
    if not wrong_tier.empty:
        raise DataError(f"{path}: tier не соответствует награде")
    if not frame["source"].str.startswith("https://").all():
        raise DataError(f"{path}: у каждой строки должна быть ссылка на источник")
    if frame.duplicated(["season", "player", "honour", "competition"]).any():
        raise DataError(f"{path}: повторяющиеся строки")
    return frame


def points(
    frame: pd.DataFrame,
    season: str,
    names: pd.Series,
    include_minor: bool = False,
    individual: bool = True,
) -> pd.Series:
    """Очки за сезон для игроков из names (индекс как у names)."""
    rows = frame[frame["season"] == season]
    if not include_minor:
        rows = rows[rows["tier"] == "main"]
    if not individual:
        rows = rows[~rows["honour"].isin(list(INDIVIDUAL))]
    totals = rows["honour"].map(WEIGHTS).groupby(rows["player"].map(normalize_name)).sum()
    return names.map(normalize_name).map(totals).fillna(0.0).astype(float)
