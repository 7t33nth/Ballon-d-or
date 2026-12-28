"""Сборка CSV из скачанных матчей.

    python -m ballon.aggregate

Пишет в data/pitchapi/<сезон>/:
    matches.csv      результаты матчей;
    players.csv      суммы по игроку и турниру;
    roles.csv        сколько раз игрок выходил в старте и сколько раз в нападении;
    appearances.csv  матчи нападающих по отдельности (пул и бутстрэп);
    shots.csv        удары Кейна и Мбаппе;
    heatmaps.csv     где они касались мяча: сетка поля 16 на 12.
"""
from collections import Counter

import pandas as pd

from . import config
from .api import ApiError, PitchAPI
from .fetch import season_matches

# ключ PitchAPI -> колонка
STATS = {
    "minutes_played": "minutes",
    "goals": "goals",
    "assists": "assists",
    "total_shots": "shots",
    "ShotsOnTarget": "shots_on_target",
    "expected_goals": "xg",
    "expected_goals_non_penalty": "npxg",
    "expected_assists": "xa",
    "chances_created": "chances_created",
    "matchstats.headers.tackles": "tackles",
    "interceptions": "interceptions",
    "recoveries": "recoveries",
    "clearances": "clearances",
    "shot_blocks": "blocks",
    "fouls": "fouls",
    "was_fouled": "was_fouled",
    "touches_opp_box": "touches_box",
}
EVENT_COUNTS = ["pen_goals", "yellow", "red"]
SUMMED = [*STATS.values(), "pens_taken", *EVENT_COUNTS]
PENALTY_XG = 0.79  # столько модель xG даёт одному пенальти


def parse_players(data: list[dict]) -> list[dict]:
    """Статистика сыгравших в матче: одна строка на игрока."""
    rows = []
    for entry in data:
        values = {}
        for group in entry["stats"]:
            for item in group["stats"].values():
                values[item["key"]] = item["stat"].get("value", 0)
        if not values.get("minutes_played"):
            continue
        row = {
            "player_id": entry["player"]["id"],
            "player": entry["player"]["name"],
            "team_id": entry["team_id"],
        }
        # PitchAPI опускает поле, когда считать нечего (нет ударов - нет xG)
        row.update({column: values.get(key) or 0 for key, column in STATS.items()})
        row["pens_taken"] = min(row["shots"], round(max(row["xg"] - row["npxg"], 0) / PENALTY_XG))
        rows.append(row)
    return rows


def parse_events(data: dict) -> dict[str, Counter]:
    """Голы с пенальти и карточки по игрокам."""
    counts: dict[str, Counter] = {}
    for event in data["events"]:
        player = event.get("player") or {}
        kind = event["event_type"]
        if kind == "goal" and event.get("is_penalty") and not event.get("is_own_goal"):
            column = "pen_goals"
        elif kind == "yellowcard":
            column = "yellow"
        elif kind == "redcard":
            column = "red"
        else:
            continue
        counts.setdefault(player.get("id"), Counter())[column] += 1
    return counts


def read_season(api: PitchAPI, season: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    matches, appearances = [], []
    for match in season_matches(api, season):
        home, away = match["home_team"], match["away_team"]
        matches.append({
            "match_id": match["id"],
            "date": match["date"],
            "competition": match["competition"],
            "home_id": home["id"],
            "home": home["name"],
            "away_id": away["id"],
            "away": away["name"],
            "score_home": match["score_home"],
            "score_away": match["score_away"],
        })
        events = parse_events(api.get(f"matches/{match['id']}/events"))
        teams = {home["id"]: home["name"], away["id"]: away["name"]}
        for row in parse_players(api.get(f"matches/{match['id']}/players")):
            cards = events.get(row["player_id"], {})
            appearances.append({
                "match_id": match["id"],
                "date": match["date"],
                "competition": match["competition"],
                "team": teams.get(row["team_id"], ""),
                **row,
                **{column: cards.get(column, 0) for column in EVENT_COUNTS},
            })
    return pd.DataFrame(matches), pd.DataFrame(appearances)


def season_totals(appearances: pd.DataFrame) -> pd.DataFrame:
    keys = ["player_id", "competition", "team_id"]
    grouped = appearances.groupby(keys, sort=True)
    totals = grouped[SUMMED].sum()
    totals.insert(0, "matches", grouped.size())
    totals.insert(0, "team", grouped["team"].first())
    totals.insert(0, "player", grouped["player"].first())
    return totals.reset_index().round({"xg": 3, "npxg": 3, "xa": 3})


def is_forward_spot(x: float, y: float) -> bool:
    """Стоял ли игрок в нападении: на острие или на фланге атаки."""
    if x >= config.FRONT_LINE_X:
        return True
    return x >= config.ATTACK_LINE_X and abs(y - 0.5) >= config.WIDE_OFFSET


def parse_lineups(data: dict) -> list[tuple[str, bool]]:
    """(id игрока, начинал ли в нападении) для стартовых составов."""
    starters = []
    for side in ("home", "away"):
        for player in (data.get(side) or {}).get("starters") or []:
            starters.append((player["player_id"], is_forward_spot(player["pitch_x"], player["pitch_y"])))
    return starters


def read_roles(api: PitchAPI, match_ids: list[str]) -> pd.DataFrame:
    starts, forward_starts = Counter(), Counter()
    for match_id in match_ids:
        for player_id, forward in parse_lineups(api.get(f"matches/{match_id}/lineups")):
            starts[player_id] += 1
            forward_starts[player_id] += forward
    return pd.DataFrame(
        [{"player_id": pid, "starts": n, "forward_starts": forward_starts[pid]} for pid, n in starts.items()]
    ).sort_values("player_id", ignore_index=True)


def forward_ids(roles: pd.DataFrame) -> set[str]:
    """Нападающий - тот, кто не меньше половины стартов провёл в нападении."""
    return set(roles.loc[roles["forward_starts"] * 2 >= roles["starts"], "player_id"])


def stored_ids(totals: pd.DataFrame, roles: pd.DataFrame) -> set[str]:
    league = totals[totals["competition"].isin(config.LEAGUES.values())]
    minutes = league.groupby("player_id")["minutes"].sum()
    enough = set(minutes[minutes >= config.STORE_MIN_MINUTES].index)
    return (enough & forward_ids(roles)) | set(config.SUBJECTS)


def subject_shots(api: PitchAPI, appearances: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for player_id in (config.KANE, config.MBAPPE):
        for row in appearances[appearances["player_id"] == player_id].itertuples():
            for period in api.get(f"matches/{row.match_id}/shots")["periods"]:
                for shot in period["shots"]:
                    if shot["player"]["id"] != player_id:
                        continue
                    rows.append({
                        "player_id": player_id,
                        "match_id": row.match_id,
                        "competition": row.competition,
                        "minute": shot["minute"],
                        "x": shot["x"],
                        "y": shot["y"],
                        "xg": shot["expected_goals"],
                        "situation": shot["situation"],
                        "goal": shot["event_type"] == "Goal",
                        "body": shot["shot_type"],
                    })
    return pd.DataFrame(rows)


def sum_cells(data: dict, player_id: str) -> Counter:
    """Действия игрока по клеткам поля в одном матче: (вдоль, поперёк) -> число."""
    cells: Counter = Counter()
    for entry in data.get("players") or []:
        if entry["player"]["id"] == player_id:
            for x, y, count in entry["cells"]:
                cells[(x, y)] += count
    return cells


def subject_heatmaps(api: PitchAPI, appearances: pd.DataFrame) -> pd.DataFrame:
    """Сумма за сезон. matches - у скольких матчей в источнике есть карта."""
    rows = []
    for player_id in (config.KANE, config.MBAPPE):
        total: Counter = Counter()
        covered = 0
        for match_id in appearances.loc[appearances["player_id"] == player_id, "match_id"]:
            try:
                cells = sum_cells(api.get(f"matches/{match_id}/heatmaps"), player_id)
            except ApiError:
                continue
            total.update(cells)
            covered += bool(cells)
        rows += [
            {"player_id": player_id, "x": x, "y": y, "actions": n, "matches": covered}
            for (x, y), n in sorted(total.items())
        ]
    return pd.DataFrame(rows)


def main(season: str = config.CURRENT_SEASON) -> None:
    api = PitchAPI(config.CACHE)
    out = config.RAW / season
    out.mkdir(parents=True, exist_ok=True)

    matches, appearances = read_season(api, season)
    totals = season_totals(appearances)
    roles = read_roles(api, list(matches["match_id"]))
    keep = appearances["player_id"].isin(stored_ids(totals, roles))

    matches.to_csv(out / "matches.csv", index=False)
    totals.to_csv(out / "players.csv", index=False)
    roles.to_csv(out / "roles.csv", index=False)
    appearances[keep].round(3).drop(columns="team").to_csv(out / "appearances.csv", index=False)
    subject_shots(api, appearances).to_csv(out / "shots.csv", index=False)
    subject_heatmaps(api, appearances).to_csv(out / "heatmaps.csv", index=False)
    print(f"{season}: матчей {len(matches)}, строк {len(totals)}, нападающих {len(forward_ids(roles))}")


if __name__ == "__main__":
    main()
