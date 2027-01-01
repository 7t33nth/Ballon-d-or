"""Скачивание матчей в кэш.

    python -m ballon.fetch 2025-26 2024-25

Нужен ключ PitchAPI в переменной окружения PITCHAPI_KEY. Повторный запуск
берёт уже скачанное из кэша, поэтому при обрыве или конце квоты его можно
просто запустить ещё раз.
"""
import argparse
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import config
from .api import ApiError, NotFound, PitchAPI, QuotaExceeded

# всё, что источник отдаёт по матчу: часть читает ballon.aggregate, остальное копится впрок
PARTS = ("players", "events", "lineups", "shots", "heatmaps", "advanced", "advanced/players",
         "stats", "players/halves", "advanced/network/full", "momentum")


def match_list(api: PitchAPI, competition_id: str, api_season: str, refresh: bool) -> list[dict]:
    path = f"leagues/{competition_id}/matches?season={api_season}"
    return api.get(path, use_cache=not refresh)["matches"]


def season_matches(api: PitchAPI, season: str, refresh: bool = False) -> list[dict]:
    """Все сыгранные матчи сезона с названием турнира.

    refresh=True перечитывает списки матчей: пока сезон идёт, они растут.
    """
    matches = []
    for competition_id, name, api_season in config.competitions(season):
        for match in match_list(api, competition_id, api_season, refresh):
            if match["status"] == "finished":
                matches.append({**match, "competition": name})
    return matches


def fetch_season(api: PitchAPI, season: str, workers: int = 8) -> list[str]:
    """Кладёт в кэш всё по каждому матчу; уже скачанное не запрашивается. Возвращает ошибки."""
    matches = season_matches(api, season, refresh=True)
    paths = [f"matches/{m['id']}/{part}" for m in matches for part in PARTS]
    print(f"{season}: {len(matches)} матчей, {len(paths)} запросов (кэш не тратит квоту)")

    errors = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(api.get, path): path for path in paths}
        for done, future in enumerate(as_completed(futures), 1):
            try:
                future.result()
            except QuotaExceeded:
                pool.shutdown(cancel_futures=True)
                raise
            except NotFound:
                pass  # у источника этого нет, расчёт обойдётся
            except ApiError as err:
                errors.append(str(err))
            if done % 500 == 0 or done == len(paths):
                print(f"  {done}/{len(paths)}, квота: {api.quota_remaining}", flush=True)
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("seasons", nargs="*", default=[config.CURRENT_SEASON],
                        choices=[*config.SEASONS, []])
    args = parser.parse_args(argv)
    api = PitchAPI(config.CACHE)
    try:
        for season in args.seasons:
            errors = fetch_season(api, season)
            for error in errors[:10]:
                print("  ошибка:", error)
            print(f"{season}: ошибок {len(errors)}")
    except QuotaExceeded as err:
        print(f"Квота кончилась: {err}. Запусти ту же команду позже.")
        return 2
    print(f"Сделано запросов: {api.requests_made}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
