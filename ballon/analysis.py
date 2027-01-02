"""Проверки модели: сценарии, веса, шум и прошлые сезоны."""
from functools import cache
from itertools import combinations

import numpy as np
import pandas as pd

from . import adjust, config, data, honours, model
from .aggregate import season_share
from .model import Options

SUBJECTS = ["Harry Kane", "Kylian Mbappé"]
PAST_SEASONS = ["2021-22", "2022-23", "2023-24", "2024-25"]
ALL_SEASONS = [*PAST_SEASONS, config.CURRENT_SEASON]
LEAGUE_ONLY = tuple(config.LEAGUES.values())
CLUB_ONLY = (*config.LEAGUES.values(), *config.EUROPE.values())


@cache
def _table(season: str, competitions: tuple[str, ...] | None) -> pd.DataFrame:
    if season not in config.SEASONS:
        return data.past_players(season)
    table = adjust.season_table(None if competitions is None else set(competitions), season)
    matches = data.read_csv(config.RAW / season / "matches.csv", ["competition", "home_id", "away_id"])
    table.attrs["share"] = season_share(matches)  # пороги по минутам растут вместе с сезоном
    return table


def nominees(season: str) -> list[str]:
    """Полевые игроки из первой десятки голосования в порядке мест.

    Вратари и игроки без данных (например, из MLS) пропускаются.
    """
    table = _table(season, None)
    result = []
    for name in data.votes(season)["player"]:
        index = data.find_player(table, name)
        if index is not None and table.at[index, "position"] in model.POSITION_WEIGHTS:
            result.append(name)
    return result


def candidates(season: str) -> list[str]:
    """Все, кого сравниваем в сезоне: номинанты, а в текущем ещё Кейн и Мбаппе."""
    names = nominees(season)
    if season == config.CURRENT_SEASON:
        names = names + [name for name in SUBJECTS if name not in names]
    return names


def position_pool(table: pd.DataFrame, position: str, min_minutes: int) -> pd.DataFrame:
    """С кем сравнивают игрока: все той же позиции, кто наиграл порог в лиге."""
    enough = table["league_minutes"] >= min_minutes * table.attrs.get("share", 1.0)
    return table[(table["position"] == position) & enough]


def positions(season: str, names: list[str]) -> pd.Series:
    """Позиция каждого по матчам всех турниров (индекс - имя)."""
    table = _table(season, None)
    return pd.Series([table.at[data.find_player(table, name), "position"] for name in names], index=names)


@cache
def reliability() -> pd.DataFrame:
    """Сколько минут «среднего» подмешивать к метрике (k в model.shrink), по позициям.

    Считается по законченному сезону: насколько метрика игрока в первой его
    половине совпадает с метрикой во второй.
    """
    season = config.CURRENT_SEASON
    matches = adjust.appearances(season)
    dates = data.read_csv(config.RAW / season / "matches.csv", ["match_id", "date"]).set_index("match_id")
    date = matches["match_id"].map(dates["date"])
    middle = date.sort_values().iloc[len(date) // 2]
    masks = (date < middle, date >= middle)
    halves = [matches[mask].groupby("player_id")[data.SCORING].sum() for mask in masks]
    position = data.current_players(None, season)["position"]
    first, second = (model.metrics(half) for half in halves)
    regular = [half.index[half["minutes"] >= 450] for half in halves]
    played = regular[0].intersection(regular[1])
    result = {}
    for code in model.CURRENT_POSITIONS:
        ids = played[position.reindex(played) == code]
        typical = float(np.median(np.r_[halves[0].loc[ids, "minutes"], halves[1].loc[ids, "minutes"]]))
        agreement = pd.Series({m: first.loc[ids, m].corr(second.loc[ids, m]) for m in model.METRICS})
        agreement = agreement.fillna(0.05).clip(0.05, 0.98)
        result[code] = typical * (1 - agreement) / agreement
    result = pd.DataFrame(result)
    # в прошлых сезонах позиция грубее: F, M, D
    return result.assign(F=result["CF"], D=result["CB"])


@cache
def midfield_roles(season: str) -> pd.Series:
    """DM, CM или AM для полузащитников: по месту в расстановке и по тому, где они касаются мяча.

    Границы - трети тех полузащитников, кто наиграл достаточно.
    """
    table = _table(season, None)
    folder = config.RAW / season
    cells = data.read_csv(folder / "heatmaps.csv", ["player_id", "x", "actions"])
    cells = cells.assign(sum=cells["x"] * cells["actions"]).groupby("player_id")[["sum", "actions"]].sum()
    start = pd.read_csv(folder / "roles.csv").set_index("player_id")["start_x"]
    own = table[table["position"] == "M"]
    depth = pd.DataFrame({
        "start": start.reindex(own.index),
        "touches": (cells["sum"] / cells["actions"]).reindex(own.index),
    }).dropna(subset=["touches"])
    enough = own.loc[depth.index, "league_minutes"] >= config.STORE_MIN_MINUTES * table.attrs["share"]
    base = depth[enough].fillna(depth[enough].mean())
    z = (depth.fillna(depth[enough].mean()) - base.mean()) / base.std()
    low, high = np.quantile(((base - base.mean()) / base.std()).sum(axis=1), [1 / 3, 2 / 3])
    total = z.sum(axis=1)
    return pd.Series(np.select([total <= low, total >= high], ["DM", "AM"], "CM"), index=depth.index)


def roles(season: str) -> pd.Series:
    """С кем сравнивают каждого: позиция, а у полузащитников ещё и роль в центре поля."""
    result = _table(season, None)["position"].copy()
    if season in config.SEASONS:
        midfield = midfield_roles(season)
        result.loc[result == "M"] = midfield.reindex(result.index[result == "M"]).fillna("CM")
    return result


def role_position(role: str) -> str:
    return "M" if role in ("DM", "CM", "AM") else role


def role_pool(table: pd.DataFrame, groups: pd.Series, role: str, min_minutes: int) -> pd.DataFrame:
    enough = table["league_minutes"] >= min_minutes * table.attrs.get("share", 1.0)
    return table[(groups.reindex(table.index) == role) & enough]


def stat_scores(season: str, index: pd.Index, options: Options) -> pd.DataFrame:
    """Игровые блоки 0-100: каждый сравнивается с игроками своей роли."""
    table = _table(season, options.competitions)
    groups = roles(season)
    k = reliability()
    frames = []
    for role, players in table.loc[index].groupby(groups.reindex(index)):
        pool = role_pool(table, groups, role, options.min_minutes)
        position = role_position(role)
        frames.append(model.rate(
            model.metrics(pool, options), model.metrics(players, options),
            (pool["minutes"], players["minutes"]), position, k[position], options.by_value,
        ))
    return pd.concat(frames).loc[index]


# форма: балл по последним матчам. По пяти он скачет так же сильно, как различаются сами игроки.
# Пока матчей меньше, считается по всем сыгранным: поправка на малое время (та же, что у сезонного балла)
# держит такой балл ближе к середине
FORM_MATCHES = 10


def form_scores(season: str, ids, window: int = FORM_MATCHES) -> dict[str, dict[str, float]]:
    """Балл игрока в своей роли по последним матчам: игрок -> матч -> балл.

    С window больше числа матчей это балл сезона на день каждого матча.

    Считается как балл сравнения (веса модели, без трофеев), пул - сезонный.
    """
    table = _table(season, None)
    groups = roles(season)
    k = reliability()
    dates = data.read_csv(config.RAW / season / "matches.csv", ["match_id", "date"]).set_index("match_id")
    matches = adjust.appearances(season)
    matches = matches[matches["player_id"].isin(ids) & (matches["minutes"] > 0)]
    matches = matches.assign(date=matches["match_id"].map(dates["date"])).sort_values(["date", "match_id"])
    result: dict[str, dict[str, float]] = {}
    for role, own in matches.groupby(matches["player_id"].map(groups)):
        position = role_position(role)
        pool = role_pool(table, groups, role, Options().min_minutes)
        sums = own.groupby("player_id")[data.SCORING].rolling(window, min_periods=1).sum().droplevel(0)
        last = own.loc[sums.index]
        blocks = model.rate(
            model.metrics(pool), model.metrics(sums), (pool["minutes"], sums["minutes"]),
            position, k[position],
        )
        weights = {block: model.POSITION_WEIGHTS[position][block] for block in model.STAT_BLOCKS}
        share = model.COMPARE_FAIRPLAY[role]
        weights["FairPlay"] = sum(weights.values()) * share / (100 - share)
        score = sum(blocks[block] * value for block, value in weights.items()) / sum(weights.values())
        for player_id, match_id, value in zip(last["player_id"], last["match_id"], score, strict=True):
            result.setdefault(player_id, {})[match_id] = round(float(value), 1)
    return result


def evaluate(season: str, options: Options = Options()) -> pd.DataFrame:
    """Блоки 0-100 для всех кандидатов сезона (индекс - имя)."""
    table = _table(season, options.competitions)
    names = candidates(season)
    index = [data.find_player(table, name) for name in names]
    missing = [name for name, found in zip(names, index, strict=True) if found is None]
    if missing:
        raise data.DataError(f"{season}: нет матчей у {missing}")

    players = table.loc[index]
    scores = stat_scores(season, players.index, options)

    points = honours.points(
        honours.load(), season, players["player"],
        include_minor=options.minor_honours, individual=options.individual_honours,
    )
    reference = points
    if options.team_share:
        reference = points[[data.find_player(table, name) for name in SUBJECTS]]
    team = model.team_scores(points, reference, share=options.team_share)

    blocks = model.block_scores(scores, team)
    blocks.index = names
    return blocks


def scenarios() -> list[tuple[str, str, str, Options, dict]]:
    """(код, группа, название, развилки расчёта, веса)."""
    base, major = model.WEIGHTS, model.major_weights
    return [
        ("base", "base", "Основной расчёт", Options(), base),
        ("expected", "data", "npxG вместо голов, xA вместо передач", Options(expected_goals=True), base),
        ("league", "data", "Только чемпионат", Options(competitions=LEAGUE_ONLY), base),
        ("club", "data", "Без чемпионата мира", Options(competitions=CLUB_ONLY), base),
        ("pool900", "data", "Пул от 900 минут", Options(min_minutes=900), base),
        ("pool2000", "data", "Пул от 2000 минут", Options(min_minutes=2000), base),
        ("by_value", "rules", "Шкала только по величине", Options(by_value=True), base),
        ("per_action", "rules", "Фолы на оборонительное действие", Options(discipline_per_action=True), base),
        ("team_share", "rules", "Трофеи как доля от суммы двух", Options(team_share=True), base),
        ("minor", "rules", "С Суперкубком и призом лучшему игроку", Options(minor_honours=True), base),
        ("trophies", "rules", "Без личных наград", Options(individual_honours=False), base),
        ("stats", "weights", "Только статистика", Options(), major(100, 0, 0)),
        ("team", "weights", "Только трофеи и награды", Options(), major(0, 100, 0)),
        ("fairplay", "weights", "Только фейр-плей", Options(), major(0, 0, 100)),
        ("equal", "weights", "Три критерия поровну", Options(), major(1, 1, 1)),
        ("no_fairplay", "weights", "Без фейр-плея (65/35/0)", Options(), major(65, 35, 0)),
        ("no_team", "weights", "Без трофеев (80/0/20)", Options(), major(80, 0, 20)),
    ]


def _totals(blocks: pd.DataFrame, weights: dict) -> tuple[float, float]:
    total = model.score(blocks, weights)["Total"]
    return float(total[SUBJECTS[0]]), float(total[SUBJECTS[1]])


def run_scenarios() -> pd.DataFrame:
    rows = []
    for code, group, title, options, weights in scenarios():
        kane, mbappe = _totals(evaluate(config.CURRENT_SEASON, options), weights)
        rows.append({
            "code": code, "group": group, "scenario": title,
            "kane": kane, "mbappe": mbappe, "gap": kane - mbappe,
        })
    return pd.DataFrame(rows)


def grid_major(blocks: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for fairplay in np.arange(0, 20.1, 2.5):
        for team in np.arange(20, 40.1, 2.5):
            stats = 100 - team - fairplay
            kane, mbappe = _totals(blocks, model.major_weights(stats, team, fairplay))
            rows.append({
                "stats_w": stats, "team_w": team, "fairplay_w": fairplay,
                "kane": kane, "mbappe": mbappe, "gap": kane - mbappe,
            })
    return pd.DataFrame(rows)


def grid_stats(blocks: pd.DataFrame) -> pd.DataFrame:
    """Веса внутри статистики: Result и Creation меняются, защита берёт остаток."""
    base = model.WEIGHTS
    stats_total = sum(base[block] for block in model.STAT_BLOCKS)
    rows = []
    for result in np.arange(15, 40.1, 2.5):
        for creation in np.arange(5, 30.1, 2.5):
            rest = base["Volume"] + base["Possession"]
            defence = stats_total - result - creation - rest
            if not 0 <= defence <= base["Defence"] + 10:
                continue
            weights = {**base, "Result": result, "Creation": creation, "Defence": defence}
            kane, mbappe = _totals(blocks, weights)
            rows.append({
                "result_w": result, "creation_w": creation, "defence_w": defence,
                "kane": kane, "mbappe": mbappe, "gap": kane - mbappe,
            })
    return pd.DataFrame(rows)


def flip_weights(difference: pd.Series, weights: dict = model.WEIGHTS) -> list[dict] | None:
    """Какое наименьшее перераспределение весов отдаёт победу второму игроку.

    difference - блоки первого минус блоки второго. Возвращает переносы веса
    [{from, to, amount}] или None, если второй не выигрывает ни при каких весах.
    """
    weights = model.normalize_weights(weights)
    target = difference.idxmin()
    if difference[target] >= 0:
        return None
    gap = float((weights * difference).sum() / 100)
    moves = []
    for source in difference.sort_values(ascending=False).index:
        if gap <= 1e-9:
            break
        step = (difference[source] - difference[target]) / 100
        if source == target or step <= 0:
            continue
        amount = min(float(weights[source]), gap / step)
        if amount > 0:
            moves.append({"from": source, "to": target, "amount": amount})
            gap -= amount * step
    return moves if gap <= 1e-9 else None


def weight_space(difference: pd.Series, samples: int = 200_000, seed: int = 2026) -> dict:
    """Доля всех возможных весов, при которых впереди второй игрок.

    ordered - только веса в порядке критериев France Football:
    статистика не меньше трофеев, трофеи не меньше фейр-плея.
    """
    rng = np.random.default_rng(seed)
    weights = rng.dirichlet(np.ones(len(model.BLOCKS)), size=samples)
    gaps = weights @ difference[model.BLOCKS].to_numpy()
    stats = weights[:, [model.BLOCKS.index(b) for b in model.STAT_BLOCKS]].sum(axis=1)
    team = weights[:, model.BLOCKS.index("Team")]
    fairplay = weights[:, model.BLOCKS.index("FairPlay")]
    ordered = (stats >= team) & (team >= fairplay)
    return {
        "samples": samples,
        "second_wins": float((gaps < 0).mean()),
        "ordered_samples": int(ordered.sum()),
        "second_wins_ordered": float((gaps[ordered] < 0).mean()) if ordered.any() else 0.0,
    }


def bootstrap(samples: int = 5000, seed: int = 2026, weights: dict = model.WEIGHTS) -> dict:
    """Шум: пересобираем сезон каждого из двух игроков из случайных матчей с повторами.

    Пул и трофеи не меняются.
    """
    options = Options()
    season = config.CURRENT_SEASON
    table = _table(season, None)
    groups = roles(season)
    team = evaluate(season, options)["Team"]
    matches = adjust.appearances(season)
    rng = np.random.default_rng(seed)

    totals = {}
    for name in SUBJECTS:
        player = data.find_player(table, name)
        pool = role_pool(table, groups, groups[player], options.min_minutes)
        position = role_position(groups[player])
        rows = matches.loc[matches["player_id"] == player, data.SCORING]
        values = rows.to_numpy(dtype=float)
        picks = rng.integers(0, len(values), size=(samples, len(values)))
        resampled = pd.DataFrame(values[picks].sum(axis=1), columns=data.SCORING)
        scores = model.rate(model.metrics(pool, options), model.metrics(resampled, options),
                            (pool["minutes"], resampled["minutes"]), position, reliability()[position])
        blocks = model.block_scores(scores, pd.Series(team[name], index=resampled.index))
        totals[name] = model.score(blocks, weights)["Total"].to_numpy()

    first, second = (totals[name] for name in SUBJECTS)
    gap = first - second
    # чётные границы: ноль попадает на границу, и столбик не делится между игроками
    counts, edges = np.histogram(gap, bins=np.arange(2 * np.floor(gap.min() / 2), np.ceil(gap.max()) + 2, 2))

    def interval(values):
        low, median, high = np.percentile(values, [5, 50, 95])
        return {"low": float(low), "median": float(median), "high": float(high)}

    return {
        "samples": samples,
        "second_wins": float((gap < 0).mean()),
        "gap": interval(gap),
        "kane": interval(first),
        "mbappe": interval(second),
        "histogram": {"edges": edges.tolist(), "counts": counts.tolist()},
    }


# --- прошлые сезоны ---------------------------------------------------------

RANKINGS = {
    "model": "Модель",
    "stats": "Только статистика",
    "honours": "Только трофеи и награды",
    "goals_assists": "Голы плюс передачи",
}


def backtest_season(season: str, options: Options = Options()) -> pd.DataFrame:
    """Номинанты сезона: место в голосовании и оценки разными способами."""
    names = nominees(season)
    table = _table(season, options.competitions)
    players = table.loc[[data.find_player(table, name) for name in names]]
    blocks = evaluate(season, options).loc[names]
    own = positions(season, names)
    goals_assists = (players["goals"] + players["assists"]).to_numpy()
    return pd.DataFrame({
        "season": season,
        "player": names,
        "vote_place": [
            int(data.votes(season).set_index("player").at[name, "rank"]) for name in names
        ],
        "model": model.score_by_position(blocks, own).to_numpy(),
        "stats": model.score_by_position(blocks, own, model.major_weights(100, 0, 0)).to_numpy(),
        "honours": blocks["Team"].to_numpy(),
        "goals_assists": goals_assists,
    })


def agreement(frame: pd.DataFrame, column: str) -> dict:
    """Насколько порядок по column совпал с голосованием в одном сезоне."""
    pairs = correct = 0.0
    for (place_a, value_a), (place_b, value_b) in combinations(
        zip(frame["vote_place"], frame[column], strict=True), 2
    ):
        pairs += 1
        if np.isclose(value_a, value_b):
            correct += 0.5
        elif (value_a > value_b) == (place_a < place_b):
            correct += 1
    winner = frame.loc[frame["vote_place"].idxmin()]
    return {
        "pairs": int(pairs),
        "correct": correct,
        "winner_hit": bool(np.isclose(winner[column], frame[column].max())),
    }


def backtest() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Строки по игрокам и сводка по сезонам и способам ранжирования."""
    players, summary = [], []
    runs = [(season, "", Options()) for season in ALL_SEASONS]
    # текущий сезон ещё раз на тех же данных, что и прошлые: только чемпионат
    runs.append((config.CURRENT_SEASON, "league", Options(competitions=LEAGUE_ONLY)))
    for season, variant, options in runs:
        frame = backtest_season(season, options)
        players.append(frame.assign(variant=variant))
        for column, title in RANKINGS.items():
            summary.append({
                "season": season, "variant": variant, "ranking": column, "title": title,
                **agreement(frame, column),
            })
    return pd.concat(players, ignore_index=True), pd.DataFrame(summary)
