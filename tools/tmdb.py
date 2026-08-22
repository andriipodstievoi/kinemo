"""Тонкий клієнт The Movie Database.

Ключ береться з середовища або з локального .env. У репозиторії його немає
і бути не має: на хостингу він задається змінною середовища.
"""

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from app import config

config.load_env()

API = "https://api.themoviedb.org/3"
IMAGE = "https://image.tmdb.org/t/p/w500"
USER_AGENT = "Kinemo-Demo/1.0 (educational demo)"
TIMEOUT = 25
PAUSE = 0.25          # TMDB дозволяє щедро, але поспішати нікуди


class NoKey(RuntimeError):
    pass


def auth() -> tuple[dict, dict]:
    """v4-токен іде заголовком, v3-ключ — параметром запиту."""
    token = os.environ.get("TMDB_TOKEN", "").strip()
    if token:
        return {}, {"Authorization": f"Bearer {token}"}
    key = os.environ.get("TMDB_API_KEY", "").strip()
    if key:
        return {"api_key": key}, {}
    raise NoKey("Немає TMDB_API_KEY. Покладіть його в .env поруч із run.py")


def get_bytes(url: str, headers: dict | None = None, attempts: int = 4) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                return response.read()
        except urllib.error.HTTPError as err:
            if err.code not in (429, 503) or attempt == attempts - 1:
                raise
            wait = float(err.headers.get("Retry-After") or 0) or 2 ** (attempt + 1)
            time.sleep(min(wait, 30))
    raise RuntimeError("недосяжно")


def call(path: str, **extra) -> dict:
    params, headers = auth()
    query = urllib.parse.urlencode({"language": "uk-UA", **params, **extra})
    time.sleep(PAUSE)
    return json.loads(get_bytes(f"{API}{path}?{query}", headers))


def normalise(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (value or "").lower())


def search_movie(title: str, year: int | None = None) -> dict | None:
    payload = call("/search/movie", query=title, include_adult="false")
    results = payload.get("results") or []
    if not results:
        return None
    return max(results, key=lambda item: (
        normalise(item.get("original_title")) == normalise(title)
        or normalise(item.get("title")) == normalise(title),
        year is not None and (item.get("release_date") or "")[:4] == str(year),
        item.get("popularity") or 0,
    ))


def details(movie_id: int) -> dict:
    return call(f"/movie/{movie_id}", append_to_response="release_dates")


def upcoming(region: str = "LV", pages: int = 2) -> list[dict]:
    seen: dict[int, dict] = {}
    for page in range(1, pages + 1):
        for item in call("/movie/upcoming", region=region, page=str(page)).get("results", []):
            seen.setdefault(item["id"], item)
    return list(seen.values())


def poster_url(path: str | None) -> str | None:
    return IMAGE + path if path else None


CERTIFICATION_MAP = {
    "G": "0+", "PG": "6+", "PG-13": "12+", "R": "16+", "NC-17": "18+",
    "U": "0+", "12A": "12+", "12": "12+", "15": "16+", "18": "18+",
}


def age_rating(payload: dict, default: str = "12+") -> str:
    """Віковий рейтинг: спершу латвійський, далі американський."""
    for country in ("LV", "US", "GB"):
        for entry in payload.get("release_dates", {}).get("results", []):
            if entry.get("iso_3166_1") != country:
                continue
            for release in entry.get("release_dates", []):
                mark = (release.get("certification") or "").strip()
                if mark:
                    return CERTIFICATION_MAP.get(mark, mark if len(mark) <= 4 else default)
    return default


def genres_of(payload: dict, limit: int = 2) -> str:
    names = [g["name"] for g in payload.get("genres", [])][:limit]
    return " · ".join(name.capitalize() for name in names) or "Кіно"


def trailer_of(movie_id: int) -> str:
    """Посилання на трейлер для вбудовування. Українська доріжка, якщо є.

    Повертаємо саме youtube-nocookie: сторінка й так показує чуже відео, тож
    хоча б без рекламних кук до натискання «грати».
    """
    for language in ("uk-UA", "en-US"):
        try:
            payload = call(f"/movie/{movie_id}/videos", language=language)
        except urllib.error.HTTPError:
            continue
        videos = [v for v in payload.get("results", [])
                  if v.get("site") == "YouTube" and v.get("key")]
        if not videos:
            continue
        best = max(videos, key=lambda v: (
            v.get("type") == "Trailer",
            bool(v.get("official")),
            v.get("size") or 0,
        ))
        return f"https://www.youtube-nocookie.com/embed/{best['key']}"
    return ""
