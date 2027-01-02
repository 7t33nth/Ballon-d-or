"""Загрузка таблиц, проверка содержимого и сведение к виду «игрок за сезон»."""
import unicodedata
from pathlib import Path

import pandas as pd

from . import config
from .aggregate import forward_ids, positions

COUNTS = [
    "minutes", "goals", "assists", "pen_goals", "pens_taken", "shots", "xg", "npxg", "xa",
    "chances_created", "tackles", "interceptions", "recoveries", "fouls", "yellow", "red",
]
# пасы, продвижение и оборона: нужны расчёту, в суммах на сайте не все
EXTRA = [
    "blocks", "clearances", "passes_cmp", "prog_passes", "prog_carries", "lost", "actions",
    "aerials_won", "dribbles", "was_fouled", "ppda_minutes",
]
SCORING = [*COUNTS, *EXTRA]

FBREF_POSITIONS = {"FW": "F", "MF": "M", "DF": "D", "GK": "G"}


class DataError(ValueError):
    """Во входном файле нет нужного или лежит невозможное."""


def normalize_name(name: str) -> str:
    """Имя без диакритики и регистра: в источниках пишут по-разному."""
    plain = unicodedata.normalize("NFKD", name)
    return "".join(c for c in plain if not unicodedata.combining(c)).casefold().strip()


def read_csv(path: Path, required: list[str]) -> pd.DataFrame:
    if not Path(path).exists():
        raise DataError(f"нет файла {path}")
    frame = pd.read_csv(path)
    missing = sorted(set(required) - set(frame.columns))
    if missing:
        raise DataError(f"{path}: нет колонок {missing}")
    empty = [column for column in required if frame[column].isna().any()]
    if empty:
        raise DataError(f"{path}: пустые значения в колонках {empty}")
    return frame


def check_counts(frame: pd.DataFrame, source: str) -> pd.DataFrame:
    rules = {
        "отрицательные значения": (frame[COUNTS] < 0).any(axis=1),
        "голов с пенальти больше, чем голов": frame["pen_goals"] > frame["goals"],
        "npxG больше xG": frame["npxg"] > frame["xg"] + 0.05,
    }
    for problem, mask in rules.items():
        if mask.any():
            raise DataError(f"{source}: {problem}, строк: {int(mask.sum())}")
    return frame


def current_players(
    competitions: set[str] | None = None,
    season: str = config.CURRENT_SEASON,
) -> pd.DataFrame:
    """Нападающие текущего сезона по всем турнирам (или только по выбранным)."""
    folder = config.RAW / season
    apps = current_appearances(season)
    totals = read_csv(folder / "players.csv", ["player_id", "player", "competition", "minutes"])
    roles = read_csv(folder / "roles.csv", ["player_id", "starts", "forward_starts"])

    if competitions is not None:
        apps = apps[apps["competition"].isin(competitions)]
    table = apps.groupby("player_id")[SCORING].sum()
    table["matches"] = apps.groupby("player_id").size()

    league = totals[totals["competition"].isin(config.LEAGUES.values())]
    table["league_minutes"] = league.groupby("player_id")["minutes"].sum()
    table["league_minutes"] = table["league_minutes"].fillna(0)
    table["player"] = totals.drop_duplicates("player_id").set_index("player_id")["player"]
    table["forward"] = table.index.isin(forward_ids(roles))
    table["position"] = positions(roles).reindex(table.index)
    return table


def current_appearances(season: str = config.CURRENT_SEASON) -> pd.DataFrame:
    """Матчи нападающих по отдельности, вместе с пасами, обороной и прессингом команды."""
    folder = config.RAW / season
    path = folder / "appearances.csv"
    apps = read_csv(path, ["match_id", "player_id", "team_id", "competition", *COUNTS])
    if apps.duplicated(["match_id", "player_id"]).any():
        raise DataError(f"{path}: игрок дважды записан в одном матче")
    check_counts(apps, path.name)

    keys = ["match_id", "player_id"]
    possession = ["passes_cmp", "prog_passes", "prog_carries", "lost", "actions"]
    for name, columns in (("possession.csv", possession), ("defence.csv", ["aerials_won", "dribbles"])):
        extra = read_csv(folder / name, [*keys, *columns])
        apps = apps.merge(extra[[*keys, *columns]], on=keys, how="left")
        apps[columns] = apps[columns].fillna(0)  # пары матчей расширенной статистики в источнике нет
    teams = read_csv(folder / "team_possession.csv", ["match_id", "team_id", "possession", "ppda"])
    apps = apps.merge(teams, on=["match_id", "team_id"], how="left")
    apps["possession"] = apps["possession"].fillna(50)
    # PPDA команды, взвешенный по минутам: после суммы делится на минуты игрока
    apps["ppda_minutes"] = apps["ppda"].fillna(apps["ppda"].median()) * apps["minutes"]
    return apps


def past_players(season: str) -> pd.DataFrame:
    """Игроки топ-5 лиг в прошлом сезоне: только чемпионат."""
    path = config.DATA / "history" / "players.csv"
    raw = read_csv(path, ["season", "player", "position", *COUNTS])
    raw = raw[raw["season"] == season]
    if raw.empty:
        raise DataError(f"{path}: нет сезона {season}")
    check_counts(raw, path.name)
    keys = ["season", "player", "born"]
    extra = read_csv(config.DATA / "history" / "extra.csv", ["season", "player"])
    extra = extra[extra["season"] == season].groupby(keys, dropna=False).sum(numeric_only=True)

    # один игрок в двух клубах за сезон - две строки
    raw = raw.assign(born=raw["born"].fillna(0)).sort_values("minutes", ascending=False)
    extra = extra.reset_index().fillna({"born": 0}).drop(columns="season")
    # прессинга, обводок и фолов на игроке в наборе нет
    added = [column for column in EXTRA if column not in ("ppda_minutes", "dribbles", "was_fouled")]
    grouped = raw.groupby(["player", "born"], sort=False)
    table = grouped[COUNTS].sum()
    table["position"] = grouped["position"].first()
    table = table.reset_index()
    table = table.merge(extra, on=["player", "born"], how="left")
    table[added] = table[added].fillna(0)
    table["league_minutes"] = table["minutes"]
    table["position"] = table["position"].str.split(",").str[0].map(FBREF_POSITIONS)
    table["forward"] = table["position"] == "F"
    table.index = table["player"] + " (" + table["born"].astype(int).astype(str) + ")"
    return table.drop(columns="born")


def find_player(table: pd.DataFrame, name: str) -> str | None:
    """Индекс игрока по имени. Из тёзок берётся тот, кто больше играл."""
    matches = table[table["player"].map(normalize_name) == normalize_name(name)]
    if matches.empty:
        return None
    return matches["minutes"].idxmax()


def votes(season: str) -> pd.DataFrame:
    """Первая десятка голосования за «Золотой мяч»."""
    frame = read_csv(config.MANUAL / "ballon_dor.csv", ["season", "rank", "player", "source"])
    frame = frame[frame["season"] == season].sort_values("rank")
    if list(frame["rank"]) != list(range(1, len(frame) + 1)):
        raise DataError(f"ballon_dor.csv: в сезоне {season} места идут не подряд")
    return frame
