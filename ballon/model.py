"""Расчёт: метрики на 90 минут, оценки против игроков своей позиции, семь блоков и итог из 100."""
from dataclasses import dataclass

import numpy as np
import pandas as pd

WEIGHTS = {
    "Result": 30,
    "Creation": 16,
    "Volume": 3,
    "Defence": 6,
    "Possession": 5,
    "Team": 30,
    "FairPlay": 10,
}
STAT_BLOCKS = ["Result", "Creation", "Volume", "Defence", "Possession"]
# у всех позиций те же три критерия 60/30/10, но статистика поделена по-своему
_STATS = {
    "CF": (30, 16, 3, 6, 5),
    "W": (23, 20, 5, 5, 7),
    "M": (12, 16, 1, 17, 14),
    "FB": (7, 14, 2, 27, 10),
    "CB": (5, 8, 1, 36, 10),
}
CURRENT_POSITIONS = list(_STATS)
POSITION_WEIGHTS = {
    position: {**WEIGHTS, **dict(zip(STAT_BLOCKS, values, strict=True))}
    for position, values in _STATS.items()
}
# в данных прошлых сезонов нет фланга и центра: там только нападающие, полузащитники и защитники
POSITION_WEIGHTS |= {"F": POSITION_WEIGHTS["CF"], "D": POSITION_WEIGHTS["CB"]}
BLOCKS = list(WEIGHTS)
# обычное сравнение идёт без трофеев: доля фейр-плея в балле по ролям, в процентах; у пары из разных
# ролей берётся среднее. Разбор с трофеями («Золотой мяч») остаётся с весами WEIGHTS
COMPARE_FAIRPLAY = {"CB": 8, "FB": 8, "DM": 8, "CM": 6, "AM": 4, "W": 4, "CF": 4}

# из каких метрик складывается блок (Team считается по трофеям)
BLOCK_METRICS = {
    "Result": ["npga_p90"],
    "Creation": ["xa_p90", "chances_p90"],
    "Volume": ["shots_p90"],
    "Defence": ["tackles_int_p90", "recoveries_p90", "block_clear_p90", "aerials_won_p90"],
    "Possession": ["progression_p90", "passes_p90", "retention", "dribbles_p90", "fouled_p90"],
    "FairPlay": ["discipline_p90"],
}
METRICS = [metric for names in BLOCK_METRICS.values() for metric in names]
LOWER_IS_BETTER = {"discipline_p90"}
# метрики, которые на позиции весят меньше остальных в своём блоке: объём отборов и
# подборов у центрального защитника говорит о стиле команды не меньше, чем о нём самом
METRIC_WEIGHTS = {"CB": {"tackles_int_p90": 0.5, "recoveries_p90": 0.5}}
METRIC_WEIGHTS["D"] = METRIC_WEIGHTS["CB"]
YELLOW_AS_FOULS = 3
RED_AS_FOULS = 9


@dataclass(frozen=True)
class Options:
    """Развилки расчёта, которые проверяются в сценариях."""

    competitions: tuple[str, ...] | None = None  # None - все турниры
    min_minutes: int = 1500                      # порог пула по минутам в лиге
    expected_goals: bool = False                 # npxG вместо голов, xA вместо передач
    discipline_per_action: bool = False          # фолы на оборонительное действие
    team_share: bool = False                     # доля от суммы вместо доли от лучшего
    minor_honours: bool = False
    individual_honours: bool = True
    by_value: bool = False                       # только по величине, без учёта места в пуле


def metrics(table: pd.DataFrame, options: Options = Options()) -> pd.DataFrame:
    """Метрики по суммам за сезон. Строка на игрока."""
    minutes = table["minutes"].where(table["minutes"] > 0)
    per90 = 90 / minutes
    if options.expected_goals:
        goals, assists = table["npxg"], table["xa"]
    else:
        goals, assists = table["goals"] - table["pen_goals"], table["assists"]
    # после поправок голы дробные, поэтому без округления вверх
    shots = np.maximum(table["shots"] - table["pens_taken"], goals)
    actions = table["tackles"] + table["interceptions"]
    offences = table["fouls"] + YELLOW_AS_FOULS * table["yellow"] + RED_AS_FOULS * table["red"]

    result = pd.DataFrame(index=table.index)
    result["npga_p90"] = (goals + assists) * per90
    result["xa_p90"] = table["xa"] * per90
    result["chances_p90"] = table["chances_created"] * per90
    result["conversion"] = (100 * goals / shots.where(shots > 0)).fillna(0)
    result["overperformance"] = goals - table["npxg"]
    result["shots_p90"] = shots * per90
    result["tackles_int_p90"] = actions * per90
    result["recoveries_p90"] = table["recoveries"] * per90
    if options.discipline_per_action:
        result["discipline_p90"] = offences / actions.clip(lower=1)
    else:
        result["discipline_p90"] = offences * per90
    result["block_clear_p90"] = (table["blocks"] + table["clearances"]) * per90
    result["aerials_won_p90"] = table["aerials_won"] * per90
    result["progression_p90"] = (table["prog_passes"] + table["prog_carries"]) * per90
    result["passes_p90"] = table["passes_cmp"] * per90
    result["retention"] = 1 - table["lost"] / table["actions"].where(table["actions"] > 0)
    result = result.fillna(0)
    # обводок и фолов на игроке в прошлых сезонах нет: как и прессинг, они там в блок не входят
    for name, column in (("dribbles_p90", "dribbles"), ("fouled_p90", "was_fouled")):
        result[name] = table[column] * per90 if column in table else np.nan
        if column in table:
            result[name] = result[name].fillna(0)
    return result


def percentile(pool, values) -> np.ndarray:
    """Перцентильный ранг values внутри pool, как scipy percentileofscore(kind="rank")."""
    pool = np.sort(np.asarray(pool, dtype=float))
    values = np.asarray(values, dtype=float)
    if pool.size == 0:
        raise ValueError("пустой пул")
    left = np.searchsorted(pool, values, side="left")
    right = np.searchsorted(pool, values, side="right")
    return (left + right + (right > left)) * 50.0 / pool.size


def value_scale(pool, values) -> np.ndarray:
    """Положение values между худшим и лучшим в пуле, 0-100.

    В отличие от перцентиля сохраняет величину отрыва у лидеров.
    """
    low, high = np.min(pool), np.max(pool)
    if high <= low:
        return np.full(np.shape(values), 50.0)
    return np.clip(100 * (np.asarray(values, dtype=float) - low) / (high - low), 0, 100)


def blend_scale(pool, values) -> np.ndarray:
    """Пополам место в пуле и величина: место само по себе почти стирает отрыв лидеров."""
    return (percentile(pool, values) + value_scale(pool, values)) / 2


def metric_scores(pool: pd.DataFrame, players: pd.DataFrame, by_value: bool = False) -> pd.DataFrame:
    """Метрики игроков в шкале 0-100 относительно пула. 100 всегда значит «лучше»."""
    scale = value_scale if by_value else blend_scale
    result = pd.DataFrame(index=players.index)
    for name in METRICS:
        if pool[name].isna().all():
            result[name] = np.nan
            continue
        sign = -1 if name in LOWER_IS_BETTER else 1
        result[name] = scale(sign * pool[name], sign * players[name])
    return result


def shrink(values: pd.DataFrame, minutes: pd.Series, mean: pd.Series, k: pd.Series) -> pd.DataFrame:
    """Поправка на малое время: к метрике подмешивается k минут «среднего игрока» пула.

    Чем хуже метрика повторяется между половинами сезона, тем больше k.
    """
    result = values.copy()
    for name in k.index:
        weight = minutes / (minutes + k[name])
        result[name] = weight * values[name] + (1 - weight) * mean[name]
    return result


def metric_blocks(percentiles: pd.DataFrame, position: str) -> pd.DataFrame:
    """Игровые блоки: взвешенное среднее метрик. Метрики, которой в сезоне нет, не считаются."""
    own = METRIC_WEIGHTS.get(position, {})
    result = pd.DataFrame(index=percentiles.index)
    for block in [*STAT_BLOCKS, "FairPlay"]:
        values = percentiles[BLOCK_METRICS[block]]
        weights = pd.Series({name: own.get(name, 1.0) for name in values.columns})
        result[block] = values.mul(weights).sum(axis=1) / values.notna().mul(weights).sum(axis=1)
    return result


def rate(pool: pd.DataFrame, players: pd.DataFrame, minutes: tuple[pd.Series, pd.Series], position: str,
         k: pd.Series, by_value: bool = False) -> pd.DataFrame:
    """Игровые блоки игроков одной роли относительно её пула.

    pool и players - метрики, minutes - их минуты в том же порядке. Блок ещё раз
    переводится в шкалу пула: иначе блок из пяти метрик «сжат» против блока из одной.
    """
    mean = pool.mean()
    pool, players = shrink(pool, minutes[0], mean, k), shrink(players, minutes[1], mean, k)
    reference = metric_blocks(metric_scores(pool, pool, by_value), position)
    own = metric_blocks(metric_scores(pool, players, by_value), position)
    scale = value_scale if by_value else blend_scale
    return pd.DataFrame({block: scale(reference[block], own[block]) for block in own}, index=players.index)


def team_scores(points: pd.Series, reference: pd.Series | None = None, share: bool = False) -> pd.Series:
    """Очки за трофеи в шкалу 0-100.

    По умолчанию лучший из reference получает 100. share=True - доля от суммы,
    как в первой версии модели.
    """
    reference = points if reference is None else reference
    scale = reference.sum() if share else reference.max()
    if scale <= 0:
        return pd.Series(0.0, index=points.index)
    return 100 * points / scale


def block_scores(stats: pd.DataFrame, team: pd.Series) -> pd.DataFrame:
    """Все семь блоков: игровые из rate и трофеи."""
    return stats.assign(Team=team.reindex(stats.index))[BLOCKS]


def weights_for(position: str, weights: dict[str, float] = WEIGHTS) -> dict[str, float]:
    """Те же веса в пересчёте на позицию.

    Базовые веса превращаются в веса позиции, а любое их изменение переносится
    на неё в той же пропорции.
    """
    return {block: weights[block] * POSITION_WEIGHTS[position][block] / WEIGHTS[block] for block in BLOCKS}


def score_by_position(blocks: pd.DataFrame, positions: pd.Series, weights: dict = WEIGHTS) -> pd.Series:
    """Total для игроков разных позиций: у каждого свои веса."""
    totals = [
        score(blocks.loc[[name]], weights_for(positions[name], weights))["Total"] for name in blocks.index
    ]
    return pd.concat(totals)


def normalize_weights(weights: dict[str, float]) -> pd.Series:
    series = pd.Series(weights, dtype=float).reindex(BLOCKS, fill_value=0.0)
    if (series < 0).any() or series.sum() <= 0:
        raise ValueError("веса должны быть неотрицательными и не все нулевыми")
    return 100 * series / series.sum()


def score(blocks: pd.DataFrame, weights: dict[str, float] = WEIGHTS) -> pd.DataFrame:
    """Баллы по блокам и Total."""
    points = blocks[BLOCKS] * normalize_weights(weights) / 100
    points["Total"] = points.sum(axis=1)
    return points


def major_weights(stats: float, team: float, fairplay: float) -> dict[str, float]:
    """Веса трёх критериев. Статистика делится на блоки в базовой пропорции."""
    total = sum(WEIGHTS[block] for block in STAT_BLOCKS)
    weights = {block: stats * WEIGHTS[block] / total for block in STAT_BLOCKS}
    weights["Team"] = team
    weights["FairPlay"] = fairplay
    return weights
