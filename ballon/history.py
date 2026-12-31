"""Данные прошлых сезонов для проверки модели.

    python -m ballon.history [путь к скачанному архиву]

Берёт открытый набор статистики FBref по топ-5 лигам с Kaggle (лицензия CC0,
указана автором набора) и оставляет только нужные колонки и сезоны в
data/history/players.csv, а пасы, продвижение и оборона - в data/history/extra.csv.
Это только чемпионаты: еврокубков и сборных там нет.
"""
import io
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import pandas as pd
import requests

from . import config

DATASET = "emrey3lmaz/top-5-league-football-player-stats-2017-2025"
URL = f"https://www.kaggle.com/api/v1/datasets/download/{DATASET}"
SEASON_CODES = {2122: "2021-22", 2223: "2022-23", 2324: "2023-24", 2425: "2024-25"}

TEXT_COLUMNS = ["player", "team", "competition", "position"]
COLUMNS = {
    "player": "player",
    "born_": "born",
    "team": "team",
    "league": "competition",
    "pos_": "position",
    "Playing Time_Min": "minutes",
    "Performance_Gls": "goals",
    "Performance_Ast": "assists",
    "Performance_PK": "pen_goals",
    "Performance_PKatt": "pens_taken",
    "Standard_Sh": "shots",
    "Expected_xG": "xg",
    "Expected_npxG": "npxg",
    "Expected_xA": "xa",
    "KP_": "chances_created",
    "Performance_TklW": "tackles",
    "Performance_Int": "interceptions",
    "Performance_Recov": "recoveries",
    "Performance_Fls": "fouls",
    "Performance_CrdY": "yellow",
    "Performance_CrdR": "red",
}


POSSESSION = {
    "player": "player",
    "born_": "born",
    "Total_Att": "passes",
    "Total_Cmp": "passes_cmp",
    "PrgP_": "prog_passes",
    "Carries_PrgC": "prog_carries",
    "Carries_Mis": "miscontrols",
    "Carries_Dis": "dispossessed",
    "Touches_Touches": "actions",
    "Aerial Duels_Won": "aerials_won",
    "Blocks_Blocks": "blocks",
    "Clr_": "clearances",
    "Challenges_Lost": "dribbled_past",
}


def download(target: Path, attempts: int = 5) -> Path:
    for attempt in range(attempts):
        response = requests.get(URL, timeout=120)
        if response.status_code == 200:
            target.write_bytes(response.content)
            return target
        if response.status_code != 429 or attempt + 1 == attempts:
            response.raise_for_status()
        time.sleep(60 * (attempt + 1))
    raise RuntimeError("Kaggle не отдал архив")


def extract(archive: Path, columns: dict = COLUMNS) -> pd.DataFrame:
    with zipfile.ZipFile(archive) as zf:
        name = next(n for n in zf.namelist() if n.endswith(".csv"))
        with zf.open(name) as fh:
            raw = pd.read_csv(io.TextIOWrapper(fh, encoding="utf-8-sig"), sep=";", low_memory=False)
    missing = sorted({"season", *columns} - set(raw.columns))
    if missing:
        raise ValueError(f"в наборе нет колонок: {missing}")
    raw = raw[raw["season"].isin(SEASON_CODES)]
    frame = raw[list(columns)].rename(columns=columns)
    # xG и xA в наборе записаны с запятой вместо точки
    for column in frame.columns.difference(TEXT_COLUMNS):
        frame[column] = pd.to_numeric(
            frame[column].astype(str).str.replace(",", ".", regex=False), errors="coerce"
        )
    frame.insert(0, "season", raw["season"].map(SEASON_CODES))
    order = [c for c in ("season", "competition", "team", "player") if c in frame]
    return frame.sort_values(order).reset_index(drop=True)


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    out = config.DATA / "history"
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(argv[0]) if argv else download(Path(tmp) / "fbref.zip")
        frame = extract(archive)
        possession = extract(archive, POSSESSION)
    possession["lost"] = possession.pop("miscontrols") + possession.pop("dispossessed")
    possession.to_csv(out / "extra.csv", index=False)
    frame.to_csv(out / "players.csv", index=False)
    print(frame.groupby("season").size().to_string())


if __name__ == "__main__":
    main()
