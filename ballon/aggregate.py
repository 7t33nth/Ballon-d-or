"""Сборка CSV из скачанных матчей.

    python -m ballon.aggregate

Пишет в data/pitchapi/<сезон>/:
    matches.csv      результаты матчей;
    players.csv      суммы по игроку и турниру;
    roles.csv        сколько раз игрок выходил в старте и сколько раз в нападении;
    appearances.csv  матчи нападающих по отдельности (пул и бутстрэп);
    shots.csv        удары нападающих из appearances.csv;
    heatmaps.csv     где они касались мяча: сетка поля 16 на 12;
    possession.csv   пасы, продвижение и потери в тех же матчах;
    defence.csv      выигранные верховые единоборства и обводки соперника;
    team_possession.csv  доля владения мячом и прессинг (PPDA) команд.

python -m ballon.aggregate --details пересобирает только два последних файла.
"""
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from . import config
from .api import ApiError, PitchAPI, QuotaExceeded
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


def position_at(x: float, y: float) -> str:
    """Позиция по месту в стартовой расстановке: CF, W, M, FB, CB или G."""
    if x < config.KEEPER_LINE_X:
        return "G"
    flank = abs(y - 0.5) >= config.FLANK_OFFSET
    if x < config.DEFENCE_LINE_X:
        return "FB" if flank else "CB"
    if not is_forward_spot(x, y):
        return "M"
    return "W" if flank else "CF"


def parse_lineups(data: dict) -> list[tuple[str, str]]:
    """(id игрока, позиция в старте) для стартовых составов."""
    starters = []
    for side in ("home", "away"):
        for player in (data.get(side) or {}).get("starters") or []:
            starters.append((player["player_id"], position_at(player["pitch_x"], player["pitch_y"])))
    return starters


def parse_depth(data: dict) -> list[tuple[str, float]]:
    """(id игрока, глубина на поле) для полевых игроков стартовых составов."""
    return [
        (player["player_id"], player["pitch_x"])
        for side in ("home", "away")
        for player in (data.get(side) or {}).get("starters") or []
        if player["pitch_x"] > config.KEEPER_LINE_X
    ]


def read_roles(api: PitchAPI, match_ids: list[str]) -> pd.DataFrame:
    starts: dict[str, Counter] = {}
    depth: dict[str, list[float]] = {}
    for match_id in match_ids:
        lineups = api.get(f"matches/{match_id}/lineups")
        for player_id, position in parse_lineups(lineups):
            starts.setdefault(player_id, Counter())[position] += 1
        for player_id, x in parse_depth(lineups):
            depth.setdefault(player_id, []).append(x)
    return pd.DataFrame([
        {"player_id": pid, "starts": sum(n.values()),
         "forward_starts": n["CF"] + n["W"], "wing_starts": n["W"],
         "midfield_starts": n["M"], "defence_starts": n["CB"] + n["FB"], "fullback_starts": n["FB"],
         "keeper_starts": n["G"],
         # где в среднем стоял на старте: 0 у своих ворот, 1 у чужих
         "start_x": round(sum(depth[pid]) / len(depth[pid]), 4) if pid in depth else None}
        for pid, n in starts.items()
    ]).sort_values("player_id", ignore_index=True)


def forward_ids(roles: pd.DataFrame) -> set[str]:
    """Нападающий - тот, кто не меньше половины стартов провёл в нападении."""
    return set(roles.loc[roles["forward_starts"] * 2 >= roles["starts"], "player_id"])


def positions(roles: pd.DataFrame) -> pd.Series:
    """Позиция каждого по стартам: нападающие как в forward_ids, остальные по большинству."""
    columns = {"M": "midfield_starts", "D": "defence_starts", "G": "keeper_starts"}
    table = roles.set_index("player_id")
    result = table[list(columns.values())].idxmax(axis=1).map({v: k for k, v in columns.items()})
    result[table.index.isin(forward_ids(roles))] = "F"
    # внутри нападения и защиты: фланг или центр, смотря где стартов больше
    lines = (("F", "wing_starts", "W", "CF"), ("D", "fullback_starts", "FB", "CB"))
    for line, column, flank, centre in lines:
        total = table["forward_starts" if line == "F" else "defence_starts"]
        wide = table[column] * 2 > total
        result[(result == line) & wide] = flank
        result[(result == line) & ~wide] = centre
    return result


def season_share(matches: pd.DataFrame) -> float:
    """Какая часть полного сезона сыграна: по числу туров чемпионатов."""
    league = matches[matches["competition"].isin(config.LEAGUES.values())]
    games = pd.concat([league["home_id"], league["away_id"]]).value_counts()
    return min(1.0, float(games.median()) / config.FULL_ROUNDS) if len(games) else 0.0


def stored_ids(totals: pd.DataFrame, roles: pd.DataFrame, share: float = 1.0) -> set[str]:
    """Чьи матчи хранятся по отдельности: все полевые игроки с достаточным временем.

    Время считается по всем турнирам, иначе после травмы в чемпионате пропадает
    игрок, который много играл в еврокубках. Играть в топ-5 лигах всё равно надо.
    """
    league = totals[totals["competition"].isin(config.LEAGUES.values())]
    minutes = totals.groupby("player_id")["minutes"].sum()
    enough = set(minutes[minutes >= config.STORE_MIN_MINUTES * share].index) & set(league["player_id"])
    field = set(positions(roles).loc[lambda s: s != "G"].index)
    return (enough & field) | set(config.SUBJECTS)


def match_shots(data: dict, players: set[str]) -> list[dict]:
    """Удары нужных игроков в одном матче."""
    return [
        {
            "player_id": shot["player"]["id"],
            "minute": shot["minute"],
            "x": shot["x"],
            "y": shot["y"],
            "xg": shot["expected_goals"],
            "situation": shot["situation"],
            "goal": shot["event_type"] == "Goal",
            "body": shot["shot_type"],
        }
        for period in data["periods"]
        for shot in period["shots"]
        if shot["player"]["id"] in players
    ]


def sum_cells(data: dict, player_id: str) -> Counter:
    """Действия игрока по клеткам поля в одном матче: (вдоль, поперёк) -> число."""
    cells: Counter = Counter()
    for entry in data.get("players") or []:
        if entry["player"]["id"] == player_id:
            for x, y, count in entry["cells"]:
                cells[(x, y)] += count
    return cells


def player_details(api: PitchAPI, appearances: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Удары и тепловые карты всех, чьи матчи лежат в appearances.

    matches в heatmaps - у скольких матчей игрока в источнике есть карта.
    """
    lineups = appearances.groupby("match_id", sort=True)

    def one(group):
        match_id, rows = group
        players = set(rows["player_id"])
        competition = rows["competition"].iloc[0]
        shots = [
            {"match_id": match_id, "competition": competition, **shot}
            for shot in match_shots(api.get(f"matches/{match_id}/shots"), players)
        ]
        try:
            heat = api.get(f"matches/{match_id}/heatmaps")
        except QuotaExceeded:
            raise
        except ApiError:
            heat = {}
        return shots, {player_id: sum_cells(heat, player_id) for player_id in players}

    shots, totals, covered = [], {}, Counter()
    with ThreadPoolExecutor(max_workers=8) as pool:
        for match_shot_rows, cells in pool.map(one, lineups):
            shots += match_shot_rows
            for player_id, own in cells.items():
                totals.setdefault(player_id, Counter()).update(own)
                covered[player_id] += bool(own)

    heatmap_rows = [
        {"player_id": player_id, "x": x, "y": y, "actions": n, "matches": covered[player_id]}
        for player_id, total in sorted(totals.items())
        for (x, y), n in sorted(total.items())
    ]
    columns = ["player_id", "match_id", "competition", "minute", "x", "y", "xg",
               "situation", "goal", "body"]
    frame = pd.DataFrame(shots, columns=columns)
    return frame.sort_values(["player_id", "match_id", "minute"]), pd.DataFrame(heatmap_rows)


def match_possession(data: dict, players: set[str]) -> list[dict]:
    """Владение и продвижение нужных игроков в одном матче."""
    rows = []
    for entry in data["players"]:
        if entry["player"]["id"] not in players:
            continue
        passing, carrying = entry["passing"], entry["carrying"]
        rows.append({
            "player_id": entry["player"]["id"],
            "passes": passing["passes"],
            "passes_cmp": round(passing["passes"] * (passing["pass_accuracy"] or 0) / 100),
            "prog_passes": passing["progressive_passes"],
            "prog_carries": carrying["progressive_carries"],
            "lost": carrying["miscontrols"] + carrying["dispossessed"],
            "actions": entry["actions"],
            "vaep": round(entry["possession_value"]["vaep_total"], 4),
        })
    return rows


# ключ PitchAPI -> колонка, для defence.csv; блоки и выносы уже есть в appearances.csv
DEFENCE_STATS = {
    "aerials_won": "aerials_won",
    "dribbled_past": "dribbled_past",
    "dribbles_succeeded": "dribbles",
}


def match_defence(data: list[dict], players: set[str]) -> list[dict]:
    """Оборонительные действия нужных игроков в одном матче."""
    rows = []
    for entry in data:
        if entry["player"]["id"] not in players:
            continue
        values = {item["key"]: item["stat"].get("value", 0)
                  for group in entry["stats"] for item in group["stats"].values()}
        rows.append({"player_id": entry["player"]["id"],
                     **{column: values.get(key) or 0 for key, column in DEFENCE_STATS.items()}})
    return rows


def write_possession(api: PitchAPI, appearances: pd.DataFrame, out) -> None:
    players, teams, defence = [], [], []
    for match_id, rows in appearances.groupby("match_id", sort=True):
        own = match_defence(api.get(f"matches/{match_id}/players"), set(rows["player_id"]))
        defence += [{"match_id": match_id, **row} for row in own]
        try:
            own = match_possession(api.get(f"matches/{match_id}/advanced/players"), set(rows["player_id"]))
            players += [{"match_id": match_id, **row} for row in own]
            for side in api.get(f"matches/{match_id}/advanced")["teams"]:
                teams.append({"match_id": match_id, "team_id": side["team"]["id"],
                              "possession": side["territory"]["possession_pct"],
                              "ppda": side["defending"]["ppda"]})
        except QuotaExceeded:
            raise
        except ApiError:
            continue  # для этого матча источник расширенную статистику не считает
    pd.DataFrame(players).to_csv(out / "possession.csv", index=False)
    pd.DataFrame(teams).to_csv(out / "team_possession.csv", index=False)
    pd.DataFrame(defence).to_csv(out / "defence.csv", index=False)


def in_squad(data: dict) -> set[str]:
    """Все, кто был в протоколе: старт и запасные, даже если запасной не вышел."""
    return {player["player_id"] for side in ("home", "away")
            for group in ("starters", "subs") for player in (data.get(side) or {}).get(group) or []}


def write_bench(api: PitchAPI, appearances: pd.DataFrame, out) -> None:
    """Кто просидел матч в запасе: так пропуск отличается от скамейки."""
    known = set(appearances["player_id"])
    rows = []
    for match_id, group in appearances.groupby("match_id", sort=True):
        listed = in_squad(api.get(f"matches/{match_id}/lineups")) & known
        rows += [(match_id, pid) for pid in sorted(listed - set(group["player_id"]))]
    pd.DataFrame(rows, columns=["match_id", "player_id"]).to_csv(out / "bench.csv", index=False)


def write_details(api: PitchAPI, appearances: pd.DataFrame, out) -> None:
    write_possession(api, appearances, out)
    write_bench(api, appearances, out)
    shots, heatmaps = player_details(api, appearances)
    shots.to_csv(out / "shots.csv", index=False)
    heatmaps.to_csv(out / "heatmaps.csv", index=False)


def main(season: str = config.CURRENT_SEASON, details_only: bool = False) -> None:
    api = PitchAPI(config.CACHE)
    out = config.RAW / season
    out.mkdir(parents=True, exist_ok=True)
    if details_only:
        # удары и тепловые карты по уже собранным матчам, без повторного скачивания статистики
        write_details(api, pd.read_csv(out / "appearances.csv"), out)
        print(f"{season}: удары и тепловые карты записаны, запросов {api.requests_made}")
        return

    matches, appearances = read_season(api, season)
    totals = season_totals(appearances)
    roles = read_roles(api, list(matches["match_id"]))
    keep = appearances["player_id"].isin(stored_ids(totals, roles, season_share(matches)))

    matches.to_csv(out / "matches.csv", index=False)
    totals.to_csv(out / "players.csv", index=False)
    roles.to_csv(out / "roles.csv", index=False)
    appearances[keep].round(3).drop(columns="team").to_csv(out / "appearances.csv", index=False)
    write_details(api, appearances[keep], out)
    print(f"{season}: матчей {len(matches)}, строк {len(totals)}, нападающих {len(forward_ids(roles))}")


if __name__ == "__main__":
    main(*[a for a in sys.argv[1:] if a != "--details"], details_only="--details" in sys.argv[1:])
