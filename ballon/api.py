"""Клиент PitchAPI: дисковый кэш, повторы и ограничение частоты запросов."""
import gzip
import json
import os
import re
import threading
import time
from pathlib import Path

import requests

BASE_URL = "https://api.pitchapi.dev/v1"
RETRY_STATUSES = {429, 500, 502, 503, 504}


class ApiError(RuntimeError):
    pass


class NotFound(ApiError):
    """У источника этого нет (HTTP 404)."""


# свежий матч источник может досчитывать: столько дней отсутствие перепроверяется
MISSING_RETRY_DAYS = 7


class QuotaExceeded(ApiError):
    """Дневная квота кончается. Скачанное лежит в кэше, запуск можно повторить позже."""


class PitchAPI:
    def __init__(
        self,
        cache_dir: Path,
        api_key: str | None = None,
        min_interval: float = 0.12,
        retries: int = 5,
        quota_reserve: int = 50,
        session_factory=requests.Session,
        sleep=time.sleep,
    ):
        self.cache_dir = Path(cache_dir)
        self.api_key = api_key if api_key is not None else os.environ.get("PITCHAPI_KEY")
        self.min_interval = min_interval
        self.retries = retries
        self.quota_reserve = quota_reserve
        self.requests_made = 0
        self.quota_remaining: int | None = None
        self._session_factory = session_factory
        self._sleep = sleep
        self._local = threading.local()
        self._lock = threading.Lock()
        self._next_slot = 0.0

    def cache_path(self, path: str) -> Path:
        name = re.sub(r"[^A-Za-z0-9._/-]+", "_", path.strip("/"))
        return self.cache_dir / f"{name}.json.gz"

    def get(self, path: str, use_cache: bool = True):
        """Возвращает поле data из ответа API."""
        cached = self.cache_path(path)
        if use_cache and cached.exists():
            with gzip.open(cached, "rt", encoding="utf-8") as fh:
                return json.load(fh)

        # отметка «нет в источнике» хранит время первой попытки, чтобы не спрашивать вечно
        missing = cached.with_suffix(".missing")
        first = float(missing.read_text()) if missing.exists() else None
        if use_cache and first is not None and time.time() - first > MISSING_RETRY_DAYS * 86400:
            raise NotFound(f"{path}: нет в источнике")
        try:
            data = self._request(path)
        except NotFound:
            cached.parent.mkdir(parents=True, exist_ok=True)
            if first is None:
                missing.write_text(str(time.time()))
            raise
        missing.unlink(missing_ok=True)
        cached.parent.mkdir(parents=True, exist_ok=True)
        tmp = cached.with_suffix(f".{threading.get_ident()}.tmp")
        with gzip.open(tmp, "wt", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)
        tmp.replace(cached)
        return data

    def _session(self):
        if not hasattr(self._local, "session"):
            session = self._session_factory()
            if self.api_key:
                session.headers["X-API-KEY"] = self.api_key
            self._local.session = session
        return self._local.session

    def _throttle(self) -> None:
        with self._lock:
            now = time.monotonic()
            wait = self._next_slot - now
            self._next_slot = max(now, self._next_slot) + self.min_interval
        if wait > 0:
            self._sleep(wait)

    def _request(self, path: str):
        url = f"{BASE_URL}/{path.lstrip('/')}"
        problem = ""
        for attempt in range(self.retries):
            if self.quota_remaining is not None and self.quota_remaining <= self.quota_reserve:
                raise QuotaExceeded(f"осталось {self.quota_remaining} запросов")
            self._throttle()
            delay = 2.0 ** attempt
            try:
                response = self._session().get(url, timeout=30)
            except requests.RequestException as err:
                problem = str(err)
            else:
                with self._lock:
                    self.requests_made += 1
                    remaining = response.headers.get("X-Quota-Remaining")
                    if remaining is not None:
                        self.quota_remaining = int(remaining)
                if response.status_code == 200:
                    return response.json()["data"]
                problem = f"HTTP {response.status_code}"
                if response.status_code == 404:
                    raise NotFound(f"{url}: {problem}")
                if response.status_code not in RETRY_STATUSES:
                    raise ApiError(f"{url}: {problem}")
                retry_after = response.headers.get("Retry-After")
                if retry_after and retry_after.isdigit():
                    if int(retry_after) > 300:
                        raise QuotaExceeded(f"{url}: ждать {retry_after} с")
                    delay = float(retry_after)
            if attempt + 1 < self.retries:
                self._sleep(delay)
        raise ApiError(f"{url}: {problem} после {self.retries} попыток")
