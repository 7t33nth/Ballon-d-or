"""Считает всё и собирает данные для сайта.

    python -m ballon.build

Таблицы ложатся в data/processed/, данные сайта - в site/data.js.
"""
import json
import math
import textwrap

import pandas as pd

from . import aggregate, analysis, config, data, everyone, honours, model

SITE = config.ROOT / "site"

SHORT_NAMES = {
    "Harry Kane": "Кейн",
    "Kevin De Bruyne": "Де Брёйне",
    "Luka Modric": "Модрич",
    "Bernardo Silva": "Бернарду Силва",
    "Jude Bellingham": "Беллингем",
    "Dani Carvajal": "Карвахаль",
    "Toni Kroos": "Кроос",
    "Vitinha": "Витинья",
    "Achraf Hakimi": "Хакими",
    "Cole Palmer": "Палмер",
    "Nuno Mendes": "Нуну Мендеш",
    "Fabián Ruiz": "Фабиан Руис",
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
    "Premier League": "Премьер-лига",
    "LaLiga": "Ла Лига",
    "Bundesliga": "Бундеслига",
    "Serie A": "Серия А",
    "Ligue 1": "Лига 1",
    "Champions League": "Лига чемпионов",
    "Europa League": "Лига Европы",
    "World Cup": "чемпионат мира 2026",
    "2025–26 Bundesliga": "Бундеслига",
    "2025 UEFA Super Cup": "Суперкубок УЕФА",
    "2025–26 Serie A": "Серия А",
    "2025–26 Premier League": "Премьер-лига",
    "2026 FA Cup final": "Кубок Англии",
    "2025–26 Ligue 1": "Лига 1",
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
    "Defence": ("Оборона", "отборы, подборы, блоки, верховая борьба и прессинг команды"),
    "Possession": ("Владение", "продвижение мяча, точные пасы и потери"),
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
    positions = analysis.positions(season, list(blocks.index))

    cards = []
    for (name, block), (index, rates) in zip(blocks.iterrows(), metrics.iterrows(), strict=True):
        own = awards[awards["player"].map(data.normalize_name) == data.normalize_name(name)]
        cards.append({
            "name": name,
            "short": SHORT_NAMES.get(name, name),
            "subject": name in analysis.SUBJECTS,
            "position": positions[name],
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
    """Значения метрики у всех центрфорвардов пула, чтобы показать место игрока среди них."""
    pool = analysis.position_pool(data.current_players(), "CF", config.POOL_MIN_MINUTES)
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


def to_json(value) -> str:
    return json.dumps(clean(value), ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def write_script(path, text: str) -> None:
    path.write_text(text + "\n", encoding="utf-8")


def mark_namesakes(players: list[dict]) -> None:
    """Страница различает игроков по имени, поэтому у тёзок к имени добавляется клуб.

    Имя без уточнения остаётся у того, кто стоит в списке раньше, то есть играл больше.
    """
    seen = set()
    for player in players:
        key = data.normalize_name(player["name"])
        if key in seen:
            player["short"] = f"{player['name']}, {player['team']}"
            player["name"] = f"{player['name']} ({player['team']})"
        seen.add(key)


def add_photos(players: list[dict]) -> None:
    """Ссылки на фото с Викисклада из data/reference/photos.csv (см. ballon/photos.py)."""
    path = config.DATA / "reference" / "photos.csv"
    if not path.exists():
        return
    photos = pd.read_csv(path, keep_default_na=False).set_index("player_id")
    for player in players:
        if player["id"] in photos.index:
            row = photos.loc[player["id"]]
            photo = {key: row[key] for key in ("thumb", "page", "author", "license", "license_url")}
            # в поле автора на Викискладе бывает целый абзац; полная подпись остаётся по ссылке
            photo["author"] = textwrap.shorten(photo["author"], 80, placeholder="…")
            photo["thumb"] = photo["thumb"].split("?utm_")[0]
            player["photo"] = photo


def write_ball_page() -> None:
    """Разбор «Кейн или Мбаппе» - та же разметка, что у главной, с другим data-page."""
    page = (SITE / "index.html").read_text(encoding="utf-8")
    marker = '<body data-page="compare">'
    if marker not in page:
        raise ValueError(f"в index.html нет {marker}")
    write_script(SITE / "kane-mbappe.html", page.replace(marker, '<body data-page="ball">').rstrip("\n"))


def season_label(season: str) -> str:
    return season.replace("-", "/")


def season_meta(season: str) -> dict:
    """Что идущий сезон меняет на странице сравнения."""
    matches = data.read_csv(config.RAW / season / "matches.csv",
                            ["date", "competition", "home_id", "away_id"])
    return {
        "season": season_label(season),
        "matches": len(matches),
        "firstDate": matches["date"].min(),
        "lastDate": matches["date"].max(),
        "poolMinutes": int(round(config.POOL_MIN_MINUTES * aggregate.season_share(matches), -1)),
        "live": True,
        "rounds": config.ROUNDS,
        "end": config.SEASON_END,
    }


def write_pool(season: str, root) -> None:
    """Всё для сравнения любой пары за сезон: pool.js и матчи игроков в players/."""
    pool_data = everyone.export(season)
    shorts = {data.normalize_name(name): value for name, value in SHORT_NAMES.items()}
    for player in pool_data["players"]:
        player["short"] = shorts.get(data.normalize_name(player["name"]), player["name"])
    add_photos(pool_data["players"])
    mark_namesakes(pool_data["players"])
    pool_data["honourTitles"] = HONOUR_TITLES
    pool_data["competitionTitles"] = COMPETITION_TITLES
    if season == config.LIVE_SEASON:
        pool_data["meta"] = season_meta(season)
    folder = root / "players"
    folder.mkdir(parents=True, exist_ok=True)
    for number, chunk in enumerate(pool_data.pop("chunks")):
        write_script(folder / f"{number}.js", f"Object.assign(window.CHUNKS, {to_json(chunk)});")
    write_script(root / "pool.js", f"window.POOL = {to_json(pool_data)};")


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
    pool = analysis.position_pool(table, "CF", config.POOL_MIN_MINUTES)

    live = (config.RAW / config.LIVE_SEASON / "matches.csv").exists()
    site_data = {
        "live": season_label(config.LIVE_SEASON) if live else None,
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
    write_pool(season, SITE)
    if live:
        write_pool(config.LIVE_SEASON, SITE / "live")
    write_ball_page()
    return site_data


def main() -> None:
    result = build()
    print(pd.read_csv(config.PROCESSED / "scores.csv").to_string(index=False))
    print(f"Данные сайта: {SITE / 'data.js'}, пул {result['meta']['pool']} нападающих")


if __name__ == "__main__":
    main()
