"""Свободные фотографии игроков с Викисклада.

    python -m ballon.photos

Сами файлы не скачиваются: сайт показывает их с Викисклада, а в
data/reference/photos.csv лежат ссылка, автор и лицензия каждого кадра. Берётся
только главное фото статьи английской Википедии о футболисте. Запросы идут
пачками по 50 названий. Найденное кэшируется, прерванный запуск можно повторить.
С ключом --cached сеть не нужна: в таблицу идёт только уже скачанное.
"""
import html
import json
import re
import sys
import time

import pandas as pd
import requests

from . import config, data

API = "https://en.wikipedia.org/w/api.php"
HEADERS = {"User-Agent": "sofist-model/1.0 (student project)"}
BATCH = 50
PAUSE = 10.0
# так называются статьи, если однофамильцев несколько
SUFFIXES = ("", " (footballer)")
THUMB_WIDTH = 500
# статья с таким названием о другом футболисте, а год рождения сверить не с чем
NAMESAKES = {"p_2mZkzB"}  # Андрес Лопес из «Севильи»: в Википедии эквадорец 1993 года
CACHE = config.CACHE / "photos.json"
OUT = config.DATA / "reference" / "photos.csv"
COLUMNS = ["player_id", "player", "thumb", "page", "author", "license", "license_url"]


def ask(session: requests.Session, cache: dict, offline: bool = False, **params) -> list[dict]:
    """Запрос query со всеми продолжениями. Ответы кэшируются, на 429 ждём сколько просят."""
    key = json.dumps(params, sort_keys=True, ensure_ascii=False)
    if key in cache:
        return cache[key]
    if offline:
        return []
    answers, more = [], {}
    while True:
        for attempt in range(40):
            time.sleep(PAUSE)
            response = session.get(
                API, params={**params, **more, "action": "query", "format": "json", "formatversion": 2},
                headers=HEADERS, timeout=30,
            )
            if response.status_code == 200:
                break
            time.sleep(max(float(response.headers.get("Retry-After", 0)), min(10 * 2 ** attempt, 60)))
        else:
            raise RuntimeError(f"Википедия: HTTP {response.status_code}")
        answer = response.json()
        answers.append(answer.get("query", {}))
        more = answer.get("continue")
        if not more:
            break
    cache[key] = answers
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    return answers


def is_footballer(description: str, years: set[int] = frozenset()) -> bool:
    """Статья о футболисте, который мог играть в этом сезоне.

    years - годы рождения игрока с этим именем из прошлых сезонов: если статья
    называет другой год, она о тёзке.
    """
    text = description.lower()
    if "football" not in text or "american football" in text:
        return False
    born = re.search(r"born (\d{4})", text)
    if not born:
        return True
    year = int(born.group(1))
    return year >= 1980 and (not years or any(abs(year - own) <= 1 for own in years))


def birth_years() -> dict[str, set[int]]:
    """Имя -> годы рождения из таблицы прошлых сезонов."""
    history = pd.read_csv(config.DATA / "history" / "players.csv", usecols=["player", "born"]).dropna()
    names = history["player"].map(data.normalize_name)
    return {name: set(own.astype(int)) for name, own in history["born"].groupby(names)}


def page_images(answers: list[dict], years: dict[str, set[int]] | None = None) -> dict[str, str]:
    """Название, которое спрашивали, -> файл главного фото (если это футболист)."""
    renamed, pages = {}, {}
    for answer in answers:
        for step in ("normalized", "redirects"):
            renamed.update({item["from"]: item["to"] for item in answer.get(step, [])})
        for page in answer.get("pages", []):
            pages.setdefault(page["title"], {}).update(page)
    result = {}
    for asked in [*renamed, *pages]:
        title = asked
        for _ in range(3):
            title = renamed.get(title, title)
        page = pages.get(title, {})
        own = (years or {}).get(asked, frozenset())
        if page.get("pageimage") and is_footballer(page.get("description", ""), own):
            result[asked] = page["pageimage"]
    return result


def plain(value: str) -> str:
    """Имя автора приходит кусочком HTML."""
    text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", value)).split())
    # подпись участника вместе с датой и задвоенное «Unknown author» из шаблона
    text = re.sub(r"^-- ?| \( talk \) \d\d:\d\d, \d+ \w+ \d{4} \(UTC\)$", "", text)
    return re.sub(r"^(Unknown author) ?\1$", r"\1", text)


def licence(info: dict) -> dict | None:
    """Ссылка, автор и лицензия кадра. Без свободной лицензии кадр не берётся."""
    meta = {key: item.get("value", "") for key, item in info.get("extmetadata", {}).items()}
    name = meta.get("LicenseShortName", "")
    if not re.match(r"(?i)(cc[ -]|cc0|public domain|pd|gfdl|attribution)", name) or not info.get("thumburl"):
        return None
    return {
        "thumb": info["thumburl"],
        "page": info["descriptionurl"],
        "author": plain(meta.get("Artist", "")) or "Wikimedia Commons",
        "license": name,
        "license_url": meta.get("LicenseUrl", ""),
    }


def batches(items: list[str]):
    for start in range(0, len(items), BATCH):
        yield items[start:start + BATCH]


def main() -> None:
    from . import everyone  # расчёт нужен только здесь, чтобы взять список игроков

    players = everyone.field_players(config.CURRENT_SEASON)["player"]
    # у тёзок в самом сезоне статья по имени не говорит, о ком из двоих она
    names = players.map(data.normalize_name)
    players = players[~names.duplicated(keep=False) & ~players.index.isin(NAMESAKES)]
    known = birth_years()
    session = requests.Session()
    offline = "--cached" in sys.argv
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}

    files: dict[str, str] = {}
    for suffix in SUFFIXES:
        left = {name + suffix: pid for pid, name in players.items() if pid not in files}
        for batch in batches(sorted(left)):
            answers = ask(session, cache, offline, titles="|".join(batch), redirects=1,
                          prop="pageimages|description", piprop="name", pilicense="free", pilimit=BATCH)
            years = {t: known.get(data.normalize_name(players[pid]), frozenset()) for t, pid in left.items()}
            files.update({left[t]: name for t, name in page_images(answers, years).items() if t in left})
            print(f"фото найдено: {len(files)} из {len(players)}", flush=True)

    details: dict[str, dict] = {}
    for batch in batches(sorted({f"File:{name}" for name in files.values()})):
        answers = ask(session, cache, offline, titles="|".join(batch), prop="imageinfo",
                      iiprop="url|extmetadata", iiurlwidth=THUMB_WIDTH,
                      iiextmetadatafilter="Artist|LicenseShortName|LicenseUrl")
        for answer in answers:
            renamed = {item["to"]: item["from"] for item in answer.get("normalized", [])}
            for page in answer.get("pages", []):
                own = licence(page.get("imageinfo", [{}])[0])
                if own:
                    details[renamed.get(page["title"], page["title"])] = own
        print(f"описано кадров: {len(details)}", flush=True)

    rows = [
        {"player_id": pid, "player": players[pid], **details[f"File:{name}"]}
        for pid, name in files.items() if f"File:{name}" in details
    ]
    pd.DataFrame(rows, columns=COLUMNS).sort_values("player_id").to_csv(OUT, index=False)
    print(f"записано {len(rows)} из {len(players)} в {OUT}")


if __name__ == "__main__":
    main()
