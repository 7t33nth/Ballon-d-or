"""Данные для сравнения любых двух полевых игроков прямо в браузере.

Метрики и шкалы те же, что для кандидатов на «Золотой мяч», а пул у каждой
позиции свой. Блоки заранее посчитаны для каждого игрока из appearances.csv,
а пару, веса и проверки страница складывает сама.
"""
from dataclasses import asdict

import pandas as pd

from . import adjust, analysis, config, data, form, honours, model

# развилки расчёта, которые меняют игровые блоки; трофейные считаются из очков
CHUNKS = 64    # матчи игроков лежат в стольких файлах, страница берёт только нужные
STAT_VARIANTS = ["base", "expected", "league", "club", "pool900", "pool2000", "by_value", "per_action"]


def winners(season: str) -> pd.DataFrame:
    frame = data.read_csv(config.MANUAL / "winners.csv",
                          ["season", "honour", "competition", "team_id", "team", "source"])
    return frame[frame["season"] == season]


def team_titles(season: str) -> pd.DataFrame:
    """Командные трофеи: титул получает тот, кто выходил на поле за победителя.

    Чемпионат и кубок страны засчитываются по матчам за клуб в лиге,
    остальное по матчам в самом турнире.
    """
    totals = data.read_csv(config.RAW / season / "players.csv",
                           ["player_id", "player", "competition", "team_id"])
    frames = []
    for title in winners(season).itertuples():
        played = totals[(totals["competition"] == title.competition) & (totals["team_id"] == title.team_id)]
        frames.append(played[["player_id", "player"]].assign(
            honour=title.honour, competition=title.competition, source=title.source
        ))
    if not frames:  # сезон ещё идёт
        return pd.DataFrame(columns=["player_id", "player", "honour", "competition", "source"])
    result = pd.concat(frames, ignore_index=True).drop_duplicates(["player_id", "honour"])
    # в domestic_cup турнир записан по лиге клуба, на странице это просто кубок страны
    result.loc[result["honour"] == "domestic_cup", "competition"] = "Кубок страны"
    result.loc[result["honour"] == "continental_cup", "competition"] = "Кубок Африки (состав по ЧМ-2026)"
    return result


def awards(season: str, players: pd.DataFrame) -> pd.DataFrame:
    """Все награды игроков: личные из honours.csv, командные по матчам.

    players - таблица с индексом player_id и колонкой player.
    """
    # в other_honours.csv личные призы тех, кто не входит в кандидаты на мяч
    manual = pd.concat([honours.load(), honours.load("other_honours.csv")], ignore_index=True)
    manual = manual[manual["season"] == season]
    ids = pd.Series(players.index, index=players["player"].map(data.normalize_name))
    ids = ids[~ids.index.duplicated()]
    manual = manual.assign(player_id=manual["player"].map(data.normalize_name).map(ids))
    manual = manual.dropna(subset=["player_id"])

    titles = team_titles(season)
    titles = titles[titles["player_id"].isin(players.index)]
    known = set(zip(manual["player_id"], manual["honour"], strict=True))
    new = [(row.player_id, row.honour) not in known for row in titles.itertuples()]
    titles = titles[pd.Series(new, index=titles.index, dtype=bool)].assign(tier="main")

    columns = ["player_id", "honour", "competition", "tier", "source"]
    return pd.concat([manual[columns], titles[columns]], ignore_index=True)


def honour_points(rows: pd.DataFrame, ids: pd.Index, minor: bool, individual: bool) -> pd.Series:
    if not minor:
        rows = rows[rows["tier"] == "main"]
    if not individual:
        rows = rows[~rows["honour"].isin(list(honours.INDIVIDUAL))]
    totals = rows["honour"].map(honours.WEIGHTS).groupby(rows["player_id"]).sum()
    return totals.reindex(ids).fillna(0.0)


def stat_blocks(season: str, players: pd.DataFrame, options: model.Options) -> pd.DataFrame:
    """Игровые блоки 0-100: каждый сравнивается с игроками своей позиции."""
    return analysis.stat_scores(season, players.index, options)[model.STAT_BLOCKS + ["FairPlay"]]


def field_players(season: str) -> pd.DataFrame:
    table = analysis._table(season, None)
    stored = data.current_appearances(season)["player_id"].unique()
    return table[table.index.isin(stored) & table["position"].isin(list(model.POSITION_WEIGHTS))]


def evaluate(season: str = config.CURRENT_SEASON) -> dict:
    """Блоки по всем вариантам, очки за трофеи и список наград на каждого."""
    table = field_players(season)
    options = {code: opts for code, _, _, opts, _ in analysis.scenarios() if code in STAT_VARIANTS}
    blocks = {code: stat_blocks(season, table, options[code]) for code in STAT_VARIANTS}
    rows = awards(season, table)

    # 100 за трофеи получает лучший из кандидатов сезона, как в основном расчёте
    # пока голосования нет, трофеи ни с кем не сравниваются
    voted = season == config.CURRENT_SEASON
    candidates = [data.find_player(table, name) for name in analysis.candidates(season)] if voted else []
    points, references = {}, {}
    for code, minor, individual in (("base", False, True), ("minor", True, True), ("trophies", False, False)):
        points[code] = honour_points(rows, table.index, minor, individual)
        references[code] = float(points[code][candidates].max()) if candidates else 1.0
    return {
        "table": table,
        "blocks": blocks,
        "points": points,
        "references": references,
        "awards": rows,
        "options": {code: asdict(opts) for code, opts in options.items()},
    }


def export(season: str = config.CURRENT_SEASON) -> dict:
    """Всё, что нужно странице для любой пары. Пишется отдельным файлом site/pool.js."""
    result = evaluate(season)
    table, rows = result["table"], result["awards"]
    totals = data.read_csv(config.RAW / season / "players.csv",
                           ["player_id", "competition", "team", "minutes"])
    league = totals[totals["competition"].isin(config.LEAGUES.values())]
    clubs = league.sort_values("minutes").drop_duplicates("player_id", keep="last").set_index("player_id")
    nations = totals[totals["competition"] == "World Cup"].drop_duplicates("player_id").set_index("player_id")

    folder = config.RAW / season
    # для проверки случайности нужны матчи с поправками, для сумм на странице - настоящие цифры
    matches = adjust.appearances(season)
    matches = matches[matches["player_id"].isin(table.index)]
    raw = data.current_players(None, season)
    shots = data.read_csv(folder / "shots.csv", ["player_id", "x", "y", "xg", "situation", "goal", "body"])
    cells = data.read_csv(folder / "heatmaps.csv", ["player_id", "x", "y", "actions", "matches"])
    by_match = {pid: frame[data.SCORING].round(2).to_numpy().tolist()
                for pid, frame in matches.groupby("player_id")}
    by_shot = {pid: frame for pid, frame in shots.groupby("player_id")}
    by_cell = {pid: frame for pid, frame in cells.groupby("player_id")}

    by_date = form.rows(season, table.index, analysis.form_scores(season, table.index),
                     analysis.form_scores(season, table.index, window=1000))
    reasons = form.reasons(season)
    groups = analysis.roles(season)
    players, chunks = [], [{} for _ in range(CHUNKS)]
    order = table.sort_values("minutes", ascending=False).index
    for number, player_id in enumerate(order):
        own = rows[rows["player_id"] == player_id]
        heat = by_cell.get(player_id)
        players.append({
            "id": player_id,
            "name": table.at[player_id, "player"],
            "position": table.at[player_id, "position"],
            "role": groups[player_id],
            "team": clubs.at[player_id, "team"],
            "league": clubs.at[player_id, "competition"],
            "country": nations.at[player_id, "team"] if player_id in nations.index else None,
            "leagueMinutes": int(table.at[player_id, "league_minutes"]),
            "points": [float(result["points"][code][player_id]) for code in result["references"]],
            "blocks": [result["blocks"][code].loc[player_id].round(3).tolist() for code in STAT_VARIANTS],
            "totals": raw.loc[player_id, ["matches", *data.SCORING]].astype(float).round(3).tolist(),
            "honours": own[["honour", "competition", "tier", "source"]].to_numpy().tolist(),
            "chunk": number % CHUNKS,
        })
        chunks[number % CHUNKS][player_id] = {
            "matches": by_match[player_id],
            "form": by_date[player_id],
            "reasons": reasons.get(table.at[player_id, "player"], []),
            "shots": [
                [round(s.x, 1), round(s.y, 1), round(s.xg, 2), int(s.goal), int(s.situation == "Penalty"),
                 s.body]
                for s in by_shot[player_id].itertuples()
            ] if player_id in by_shot else [],
            "heat": None if heat is None else {
                "matches": int(heat["matches"].max()),
                "cells": heat[["x", "y", "actions"]].to_numpy().tolist(),
            },
        }

    options = model.Options()
    season_table = analysis._table(season, None)
    pools, pool_names, shown = {}, {}, {}
    k = analysis.reliability()
    for role in sorted(set(groups[table.index])):
        position = analysis.role_position(role)
        members = analysis.role_pool(season_table, groups, role, options.min_minutes)
        pool = model.metrics(members)
        mean = pool.mean()
        pool = model.shrink(pool, members["minutes"], mean, k[position])
        reference = model.metric_blocks(model.metric_scores(pool, pool), position)
        pools[role] = {
            "metrics": {name: sorted(pool[name].round(3).tolist()) for name in model.METRICS},
            "mean": mean[model.METRICS].round(6).tolist(),
            "k": k[position][model.METRICS].round(3).tolist(),
            "weights": model.METRIC_WEIGHTS.get(position, {}),
            "blocks": {block: sorted(reference[block].round(6).tolist()) for block in reference},
        }
    for position in model.CURRENT_POSITIONS:
        # под точкой на странице видно, кто это; точки - настоящие цифры, без поправок
        raw.attrs["share"] = season_table.attrs["share"]
        own = model.metrics(analysis.position_pool(raw, position, options.min_minutes))
        ordered = own["npga_p90"].round(3).sort_values(kind="stable")
        shown[position] = ordered.tolist()
        pool_names[position] = raw.loc[ordered.index, "player"].tolist()
    return {
        "variants": STAT_VARIANTS,
        "statBlocks": model.STAT_BLOCKS + ["FairPlay"],
        "fairplay": model.COMPARE_FAIRPLAY,
        "weights": {position: model.POSITION_WEIGHTS[position] for position in model.CURRENT_POSITIONS},
        "references": list(result["references"].values()),
        "honourPoints": honours.WEIGHTS,
        "individual": sorted(honours.INDIVIDUAL),
        "counts": data.SCORING,
        "metrics": model.METRICS,
        "shown": shown,
        "pool": pools,
        "poolNames": pool_names,
        "players": players,
        "chunks": chunks,
    }
