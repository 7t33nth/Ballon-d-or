"""Проверка xG источника: сходится ли сумма xG с голами.

    python -m ballon.xgcheck [папка с ответами API]

Без папки берутся удары из shots.csv (только игроки из appearances.csv),
с папкой - все удары всех скачанных матчей. Автоголов среди ударов нет.
"""
import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import config, data

BINS = [0, 0.03, 0.06, 0.1, 0.15, 0.25, 0.4, 0.6, 1.0]


def cached_shots(folder: Path) -> pd.DataFrame:
    rows = []
    for path in sorted(folder.glob("matches/*/shots.json.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            match = json.load(fh)
        for period in match["periods"]:
            rows += [
                {"xg": s["expected_goals"], "goal": s["event_type"] == "Goal", "situation": s["situation"],
                 "period": period.get("period")}
                for s in period["shots"]
            ]
    return pd.DataFrame(rows)


def calibration(shots: pd.DataFrame) -> pd.DataFrame:
    """Ударов, сумма xG, голов и отклонение в стандартных ошибках по диапазонам xG."""
    shots = shots.dropna(subset=["xg"])
    band = pd.cut(shots["xg"], BINS, include_lowest=True)
    shots = shots.assign(variance=shots["xg"] * (1 - shots["xg"]), goal=shots["goal"].astype(int))
    rows = shots.groupby(band, observed=True)[["xg", "goal", "variance"]].sum()
    rows.insert(0, "shots", shots.groupby(band, observed=True).size())
    rows.loc["всего"] = rows.sum()
    rows["ratio"] = rows["goal"] / rows["xg"]
    rows["z"] = (rows["goal"] - rows["xg"]) / np.sqrt(rows["variance"])
    return rows.drop(columns="variance")


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv:
        shots = cached_shots(Path(argv[0]))
    else:
        path = config.RAW / config.CURRENT_SEASON / "shots.csv"
        shots = data.read_csv(path, ["xg", "goal", "situation"])
    penalties = shots["situation"] == "Penalty"
    print(f"Ударов без пенальти: {(~penalties).sum()}")
    print(calibration(shots[~penalties]).round(3).to_string())
    print("\nПо видам моментов")
    groups = shots[~penalties].groupby("situation")[["xg", "goal"]].sum()
    groups["ratio"] = groups["goal"] / groups["xg"]
    print(groups.round(3).to_string())
    pen = shots[penalties]
    print(f"\nПенальти: {len(pen)}, xG {pen['xg'].sum():.0f}, забито {int(pen['goal'].sum())}")


if __name__ == "__main__":
    main()
