"""Пути, сезоны, турниры и веса модели."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CACHE = DATA / "cache"          # ответы API, в git не попадают
RAW = DATA / "pitchapi"         # агрегаты по матчам и игрокам
MANUAL = DATA / "manual"        # то, что заполнено руками, с источниками
PROCESSED = DATA / "processed"  # всё, что считает модель

LEAGUES = {
    "l_4WFCIZ": "Premier League",
    "l_0ErfuF": "LaLiga",
    "l_1Isor4": "Bundesliga",
    "l_0ALvwF": "Serie A",
    "l_3FJFUl": "Ligue 1",
}
EUROPE = {
    "l_0bfbkO": "Champions League",
    "l_38d9HA": "Europa League",
    "l_2WZ2tt": "Conference League",
}
WORLD_CUP_ID = "l_1XLtP0"

# Сезон «Золотого мяча»: клубный сезон плюс чемпионат мира. Бесплатный ключ
# PitchAPI отдаёт только 2025/26 и новее, прошлые сезоны берутся из history.py.
SEASONS = {
    "2025-26": {"club": "2025/2026", "world_cup": "2026"},
    "2026-27": {"club": "2026/2027", "world_cup": None},
}
# сезон разбора «Золотого мяча»: по нему есть голосование и трофеи
CURRENT_SEASON = "2025-26"
# идущий сезон: обновляется по расписанию и открывается на странице сравнения первым
LIVE_SEASON = "2026-27"
# туров в чемпионате и день, когда заканчивается последний из пяти: нужны прогнозу
ROUNDS = {"Premier League": 38, "LaLiga": 38, "Serie A": 38, "Bundesliga": 34, "Ligue 1": 34}
SEASON_END = "2027-05-30"
FULL_ROUNDS = 34            # со стольких туров сезон считается полным для порогов по минутам

KANE = "p_4SOI8C"
MBAPPE = "p_217YMB"
SUBJECTS = [KANE, MBAPPE]

# Позиция берётся из стартовых составов. pitch_x растёт от своих ворот к чужим,
# pitch_y - поперёк поля.
FRONT_LINE_X = 0.8          # линия нападения
DEFENCE_LINE_X = 0.4        # всё, что ближе к своим воротам, это защита
KEEPER_LINE_X = 0.15        # вратарь
ATTACK_LINE_X = 0.65        # линия под нападающим: засчитывается только фланг
FLANK_OFFSET = 0.25          # вингер и крайний защитник стоят не ближе этого к середине поля
WIDE_OFFSET = 0.18          # насколько далеко от середины поля начинается фланг
POOL_MIN_MINUTES = 1500     # минут в лиге, чтобы попасть в пул сравнения
STORE_MIN_MINUTES = 900     # во всех турнирах; матчи игроков с такими минутами сохраняются по отдельности


def competitions(season: str) -> list[tuple[str, str, str]]:
    """Список (id турнира, название, значение параметра season) для сезона."""
    meta = SEASONS[season]
    result = [(cid, name, meta["club"]) for cid, name in {**LEAGUES, **EUROPE}.items()]
    if meta["world_cup"]:
        result.append((WORLD_CUP_ID, "World Cup", meta["world_cup"]))
    return result
