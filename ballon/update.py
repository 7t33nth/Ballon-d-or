"""Обновление идущего сезона: скачать новые матчи и пересобрать таблицы.

    python -m ballon.update [сезон]

Всё скачанное лежит в data/cache и второй раз не запрашивается. Каждый раз
заново читаются только списки матчей (по запросу на турнир). Если что-то не
скачалось, таблицы не трогаются: остаются последние целые.
"""
import sys

from . import aggregate, config
from .api import PitchAPI, QuotaExceeded
from .fetch import fetch_season


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    season = argv[0] if argv else config.LIVE_SEASON
    api = PitchAPI(config.CACHE)
    try:
        errors = fetch_season(api, season)
    except QuotaExceeded as err:
        print(f"Квота кончилась: {err}. Скачанное сохранено, следующий запуск продолжит.")
        return 2
    print(f"Сделано запросов: {api.requests_made}, ошибок: {len(errors)}")
    if errors:
        print("\n".join(errors[:10]))
        return 1
    aggregate.main(season)
    return 0


if __name__ == "__main__":
    sys.exit(main())
