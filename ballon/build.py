"""Считает всё и собирает данные для сайта.

    python -m ballon.build

Таблицы ложатся в data/processed/, данные сайта - в site/data.js.
"""
import json
import math

import pandas as pd

from . import analysis, config, data, honours, model

SITE = config.ROOT / "site"

SHORT_NAMES = {
    "Harry Kane": "Кейн",
    "Kylian Mbappé": "Мбаппе",
    "Lamine Yamal": "Ямаль",
    "Khvicha Kvaratskhelia": "Кварацхелия",
    "Ousmane Dembélé": "Дембеле",
    "Erling Haaland": "Холанд",
    "Michael Olise": "Олисе",
    "Karim Benzema": "Бензема",
    "Sadio Mané": "Мане",
    "Robert Lewandowski": "Левандовски",
    "Mohamed Salah": "Салах",
    "Vinicius Júnior": "Винисиус",
    "Lionel Messi": "Месси",
    "Julián Álvarez": "Альварес",
    "Victor Osimhen": "Осимхен",
    "Lautaro Martínez": "Лаутаро Мартинес",
    "Rodri": "Родри",
    "Raphinha": "Рафинья",
}
HONOUR_TITLES = {
    "league_title": "Чемпион лиги",
    "champions_league": "Победитель Лиги чемпионов",
    "world_cup": "Чемпион мира",
    "continental_cup": "Победитель турнира сборных",
    "europa_league": "Победитель Лиги Европы",
    "domestic_cup": "Обладатель кубка страны",
    "golden_shoe": "«Золотая бутса» Европы",
    "tournament_golden_boot": "Лучший бомбардир турнира",
    "league_top_scorer": "Лучший бомбардир лиги",
    "super_cup": "Обладатель Суперкубка",
    "player_of_season": "Приз лучшему игроку сезона",
}
COMPETITION_TITLES = {
    "2025–26 Bundesliga": "Бундеслига",
    "2025–26 La Liga": "Ла Лига",
    "2025–26 DFB-Pokal": "Кубок Германии",
    "2025–26 European Golden Shoe": "по всем чемпионатам Европы",
    "2025–26 UEFA Champions League": "Лига чемпионов",
    "2026 FIFA World Cup": "чемпионат мира 2026",
    "2025 Franz Beckenbauer Supercup": "Суперкубок Германии",
}
BLOCK_TITLES = {
    "Result": ("Голы и передачи", "голы без пенальти и ассисты на 90 минут"),
    "Creation": ("Создание моментов", "xA и ключевые передачи на 90 минут"),
    "Finishing": ("Реализация", "конверсия ударов и голы сверх npxG"),
    "Volume": ("Объём ударов", "удары без пенальти на 90 минут"),
    "Defence": ("Оборона", "отборы с перехватами и подборы на 90 минут"),
    "Team": ("Трофеи и награды", "очки за титулы и бомбардирские призы"),
    "FairPlay": ("Фейр-плей", "фолы и карточки на 90 минут, чем меньше, тем выше"),
}


def clean(value):
    """Округляет числа и убирает NaN, чтобы JSON был компактным и читался браузером."""
    if isinstance(value, dict):
        return {key: clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(item) for item in value]
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float):
        return None if math.isnan(value) else round(value, 3)
    return value


def records(frame: pd.DataFrame) -> list[dict]:
    return clean(frame.to_dict(orient="records"))


def player_cards(season: str) -> list[dict]:
    """Всё про каждого кандидата текущего сезона."""
    table = data.current_players()
    blocks = analysis.evaluate(season)
    votes = data.votes(season).set_index("player")
    awards = honours.load()
    awards = awards[awards["season"] == season]
    metrics = model.metrics(table.loc[[data.find_player(table, n) for n in blocks.index]])

    cards = []
    for (name, block), (index, rates) in zip(blocks.iterrows(), metrics.iterrows(), strict=True):
        own = awards[awards["player"].map(data.normalize_name) == data.normalize_name(name)]
        cards.append({
            "name": name,
            "short": SHORT_NAMES.get(name, name),
            "subject": name in analysis.SUBJECTS,
            "votePlace": int(votes.at[name, "rank"]) if name in votes.index else None,
            "votePoints": votes.at[name, "points"] if name in votes.index else None,
            "blocks": block.to_dict(),
            "totals": table.loc[index, ["matches", *data.COUNTS]].astype(float).to_dict(),
            "rates": rates.to_dict(),
            "honours": [
                {
                    "kind": row.honour,
                    "title": HONOUR_TITLES[row.honour],
                    "competition": COMPETITION_TITLES.get(row.competition, row.competition),
                    "points": honours.WEIGHTS[row.honour],
                    "counted": row.tier == "main",
                    "source": row.source,
                }
                for row in own.itertuples()
            ],
        })
    return clean(cards)


def profiles() -> dict:
    """Кто эти двое: клуб, сборная, номера. Заполнено руками, источник в каждой строке."""
    frame = data.read_csv(config.MANUAL / "profiles.csv", [
        "player", "born", "height_cm", "position", "club", "club_number", "country", "source",
    ])
    return {row["player"]: row for row in records(frame)}


def heatmaps() -> dict:
    """Касания мяча по клеткам поля за сезон и по скольким матчам они есть."""
    folder = config.RAW / config.CURRENT_SEASON
    cells = data.read_csv(folder / "heatmaps.csv", ["player_id", "x", "y", "actions", "matches"])
    played = data.current_appearances()["player_id"].value_counts()
    result = {}
    for name, player_id in zip(analysis.SUBJECTS, config.SUBJECTS, strict=True):
        own = cells[cells["player_id"] == player_id]
        result[name] = {
            "matches": int(own["matches"].max()),
            "of": int(played[player_id]),
            "cells": own[["x", "y", "actions"]].to_numpy().tolist(),
        }
    return result


def pool_values(metric: str) -> list[float]:
    """Значения метрики у всех нападающих пула, чтобы показать место игрока среди них."""
    table = data.current_players()
    pool = table[table["forward"] & (table["league_minutes"] >= config.POOL_MIN_MINUTES)]
    return clean(sorted(model.metrics(pool)[metric].tolist()))


def winners() -> dict:
    """Кто на самом деле получил мяч в каждом сезоне (не обязательно нападающий)."""
    return {
        season: SHORT_NAMES.get(name, name)
        for season in analysis.ALL_SEASONS
        for name in data.votes(season)["player"].head(1)
    }


BODY = {"RightFoot": 0, "LeftFoot": 1, "Header": 2}


def shots() -> dict:
    frame = data.read_csv(
        config.RAW / config.CURRENT_SEASON / "shots.csv",
        ["player_id", "x", "y", "xg", "situation", "goal", "body"],
    )
    ids = dict(zip(analysis.SUBJECTS, config.SUBJECTS, strict=True))
    return {
        name: [
            [round(s.x, 1), round(s.y, 1), round(s.xg, 2), int(s.goal), int(s.situation == "Penalty"),
             BODY.get(s.body, 3)]
            for s in frame[frame["player_id"] == player_id].itertuples()
        ]
        for name, player_id in ids.items()
    }


def build() -> dict:
    season = config.CURRENT_SEASON
    blocks = analysis.evaluate(season)
    subjects = blocks.loc[analysis.SUBJECTS]
    difference = subjects.iloc[0] - subjects.iloc[1]

    scenarios = analysis.run_scenarios()
    grid_major = analysis.grid_major(subjects)
    grid_stats = analysis.grid_stats(subjects)
    noise = analysis.bootstrap()
    flip = analysis.flip_weights(difference)
    space = analysis.weight_space(difference)
    backtest_players, backtest_summary = analysis.backtest()

    out = config.PROCESSED
    out.mkdir(parents=True, exist_ok=True)
    blocks.round(2).to_csv(out / "blocks.csv", index_label="player")
    model.score(blocks).round(2).to_csv(out / "scores.csv", index_label="player")
    for name, frame in {
        "scenarios": scenarios, "grid_major": grid_major, "grid_stats": grid_stats,
        "backtest_players": backtest_players, "backtest_summary": backtest_summary,
    }.items():
        frame.round(3).to_csv(out / f"{name}.csv", index=False)

    table = data.current_players()
    matches = data.read_csv(config.RAW / season / "matches.csv", ["date", "competition"])
    pool = table[table["forward"] & (table["league_minutes"] >= config.POOL_MIN_MINUTES)]

    site_data = {
        "meta": {
            "season": "2025/26",
            "matches": len(matches),
            "firstDate": matches["date"].min(),
            "lastDate": matches["date"].max(),
            "pool": len(pool),
            "poolMinutes": config.POOL_MIN_MINUTES,
        },
        "weights": model.WEIGHTS,
        "statBlocks": model.STAT_BLOCKS,
        "blocks": [
            {"code": code, "title": BLOCK_TITLES[code][0], "hint": BLOCK_TITLES[code][1]}
            for code in model.BLOCKS
        ],
        "players": player_cards(season),
        "scenarios": records(scenarios),
        "noise": clean(noise),
        "flip": clean(flip),
        "space": clean(space),
        "gridStats": records(grid_stats),
        "gridMajor": {
            "count": len(grid_major),
            "min": clean(grid_major["gap"].min()),
            "max": clean(grid_major["gap"].max()),
        },
        "backtest": {
            "players": records(backtest_players.assign(
                short=backtest_players["player"].map(lambda n: SHORT_NAMES.get(n, n))
            )),
            "summary": records(backtest_summary),
        },
        "shots": shots(),
        "profiles": profiles(),
        "heatmaps": heatmaps(),
        "poolNpga": pool_values("npga_p90"),
        "winners": winners(),
    }

    SITE.mkdir(exist_ok=True)
    payload = json.dumps(site_data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    (SITE / "data.js").write_text(f"window.DATA = {payload};\n", encoding="utf-8")
    return site_data


def main() -> None:
    result = build()
    print(pd.read_csv(config.PROCESSED / "scores.csv").to_string(index=False))
    print(f"Данные сайта: {SITE / 'data.js'}, пул {result['meta']['pool']} нападающих")


if __name__ == "__main__":
    main()
