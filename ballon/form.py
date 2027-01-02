"""Матчи игрока по порядку для графика формы: сыгранные, на скамейке и без заявки.

Почему игрока не было в заявке, источник матчей не сообщает: это может быть и травма,
и дисквалификация, и решение тренера. Причины берутся из data/manual/absences.csv, где
у каждой есть ссылка на новость; где её нет, пропуск так и называется пропуском.
"""
import pandas as pd

from . import config, data

BENCH, ABSENT = -1, -2    # вместо минут: просидел в запасе; не попал в заявку


def team_matches(matches: pd.DataFrame) -> pd.DataFrame:
    """Каждый матч дважды: глазами хозяев и глазами гостей."""
    sides = []
    for own, other in (("home", "away"), ("away", "home")):
        sides.append(pd.DataFrame({
            "match_id": matches["match_id"], "date": matches["date"], "competition": matches["competition"],
            "team_id": matches[f"{own}_id"], "rival": matches[other],
        }))
    return pd.concat(sides, ignore_index=True).sort_values(["date", "match_id"], ignore_index=True)


def player_rows(own: pd.DataFrame, schedule: dict[str, pd.DataFrame], bench: set[str],
                scores: dict[str, float],
                totals: dict[str, float]) -> list[list]:
    """Строки [дата, турнир, соперник, минуты, голы и передачи, xG + xA, балл,
    балл сезона] одного игрока.

    Балл - форма после этого матча, балл сезона - на день матча (analysis.form_scores).

    Матчи клуба считаются с первого его выхода за этот клуб (за первый клуб сезона -
    с начала) и до выхода за следующий.
    """
    own = own.sort_values("date")
    played = own.set_index("match_id")
    clubs = own.loc[own["competition"] != "World Cup"]
    first = clubs.drop_duplicates("team_id")
    starts = [*first["date"].tolist(), "9999"]
    rows = []
    for number, team_id in enumerate(first["team_id"]):
        since = "" if number == 0 else starts[number]
        for match in schedule[team_id].itertuples():
            if not since <= match.date < starts[number + 1]:
                continue
            if match.match_id in played.index:
                game = played.loc[match.match_id]
                result = [int(game["minutes"]), int(game["goals"] + game["assists"]),
                          round(float(game["xg"] + game["xa"]), 2),
                          scores.get(match.match_id),
                          totals.get(match.match_id)]
            else:
                result = [BENCH if match.match_id in bench else ABSENT, 0, 0, None, None]
            rows.append([match.date, match.competition, match.rival, *result])
    return rows


def rows(season: str, ids, scores: dict | None = None,
         totals: dict | None = None) -> dict[str, list[list]]:
    folder = config.RAW / season
    appearances = data.read_csv(folder / "appearances.csv", [
        "match_id", "date", "competition", "player_id", "team_id", "minutes", "goals", "assists", "xg", "xa"])
    matches = data.read_csv(folder / "matches.csv", [
        "match_id", "date", "competition", "home_id", "home", "away_id", "away"])
    bench = data.read_csv(folder / "bench.csv", ["match_id", "player_id"])
    schedule = dict(iter(team_matches(matches).groupby("team_id")))
    benched = bench.groupby("player_id")["match_id"].agg(set).to_dict()
    known = set(ids)
    scores, totals = scores or {}, totals or {}
    return {pid: player_rows(own, schedule, benched.get(pid, set()), scores.get(pid, {}), totals.get(pid, {}))
            for pid, own in appearances.groupby("player_id") if pid in known}


def reasons(season: str) -> dict[str, list[dict]]:
    """Причины пропусков по имени игрока.

    Запись привязана к последнему матчу перед пропуском, поэтому сама перестаёт
    действовать, как только игрок вернулся на поле.
    """
    table = data.read_csv(config.MANUAL / "absences.csv", [
        "season", "player", "last_played", "kind", "reason", "reason_en", "source"])
    table = table[table["season"] == season].astype(object).where(lambda t: t.notna(), None)
    return {name: own.drop(columns=["season", "player"]).to_dict("records")
            for name, own in table.groupby("player")}
