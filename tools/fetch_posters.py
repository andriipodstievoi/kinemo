"""Завантажує справжні постери фільмів у static/posters/.

Постери — захищені зображення, тому вони не лежать у репозиторії: скрипт
кладе їх локально, а `static/posters/` у .gitignore.

Два джерела:

* **Вікіпедія** — працює без жодних ключів, тому це типове джерело:

      python -m tools.fetch_posters

* **TMDB** — точніше знаходить свіжі релізи, але потребує безкоштовного
  ключа (https://www.themoviedb.org/settings/api):

      setx TMDB_API_KEY "ваш-ключ"     # один раз, далі — новий термінал
      python -m tools.fetch_posters --source tmdb

Прапорці:
    --source auto|wikipedia|tmdb   звідки брати (auto: TMDB, якщо є ключ)
    --clear                        прибрати завантажені й повернути намальовані
    --force                        перезавантажити навіть наявні

Що не знайшлося — лишається з намальованим постером, і сайт від цього не
ламається.
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import config, db, seed  # noqa: E402

config.load_env()

POSTER_DIR = ROOT / "static" / "posters"
WIKI_API = "https://en.wikipedia.org/w/api.php"
WIKI_SUMMARY = "https://en.wikipedia.org/api/rest_v1/page/summary/"
TMDB_SEARCH = "https://api.themoviedb.org/3/search/movie"
TMDB_IMAGE = "https://image.tmdb.org/t/p/w500"
USER_AGENT = "Kinemo-Demo/1.0 (educational demo; contact: local)"
TIMEOUT = 25
PAUSE = 1.0        # пауза між фільмами, щоб не впертися в ліміт


def _get(url: str, headers: dict | None = None, attempts: int = 4) -> bytes:
    """Вікімедіа обмежує частоту запитів — на 429 чекаємо і пробуємо ще."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                return response.read()
        except urllib.error.HTTPError as err:
            if err.code not in (429, 503) or attempt == attempts - 1:
                raise
            wait = float(err.headers.get("Retry-After") or 0) or 2 ** (attempt + 1)
            print(f"    (пауза {wait:.0f} с — сервер просить не поспішати)")
            time.sleep(min(wait, 30))
    raise RuntimeError("недосяжно")


def _normalise(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (value or "").lower())


# ------------------------------------------------------------------ Вікіпедія

def _wiki_search(title: str, year: int) -> list[str]:
    query = urllib.parse.urlencode({
        "action": "query", "format": "json", "formatversion": "2",
        "list": "search", "srsearch": f"{title} film {year}", "srlimit": "6",
    })
    payload = json.loads(_get(f"{WIKI_API}?{query}"))
    return [hit["title"] for hit in payload.get("query", {}).get("search", [])]


def _wiki_image(page: str) -> str | None:
    """Головне зображення статті. Саме REST-ендпойнт: prop=pageimages для
    невільних постерів віддає порожньо, а summary — ні."""
    url = WIKI_SUMMARY + urllib.parse.quote(page.replace(" ", "_"), safe="")
    try:
        payload = json.loads(_get(url))
    except urllib.error.HTTPError:
        return None
    image = (payload.get("originalimage") or payload.get("thumbnail") or {}).get("source")
    return image.split("?")[0] if image else None   # мітку джерела відкидаємо


def find_wikipedia(title: str, year: int) -> str | None:
    """Шукає статтю про фільм і бере її головне зображення — це постер."""
    wanted = _normalise(title)
    candidates = _wiki_search(title, year)
    ranked = sorted(candidates, key=lambda name: (
        _normalise(name.split("(")[0]) != wanted,        # спершу точний збіг назви
        "film" not in name.lower() and str(year) not in name,
        candidates.index(name),
    ))
    for name in ranked[:3]:
        image = _wiki_image(name)
        if image and Path(urllib.parse.urlparse(image).path).suffix.lower() in (
                ".jpg", ".jpeg", ".png", ".webp"):
            return image
    return None


# ----------------------------------------------------------------------- TMDB

def _tmdb_auth():
    token = os.environ.get("TMDB_TOKEN", "").strip()
    key = os.environ.get("TMDB_API_KEY", "").strip()
    if token:
        return {}, {"Authorization": f"Bearer {token}"}
    if key:
        return {"api_key": key}, {}
    return None, None


def find_tmdb_movie(title: str, year: int, params: dict, headers: dict) -> dict | None:
    """Повертає знайдений фільм цілком: звідти беремо і постер, і id."""
    query = urllib.parse.urlencode({
        **params, "query": title, "include_adult": "false", "language": "en-US",
    })
    try:
        payload = json.loads(_get(f"{TMDB_SEARCH}?{query}", headers))
    except urllib.error.HTTPError as err:
        raise SystemExit(f"TMDB відповів {err.code}: перевірте ключ у TMDB_API_KEY")

    results = [item for item in payload.get("results", []) if item.get("poster_path")]
    if not results:
        return None
    return max(results, key=lambda item: (
        _normalise(item.get("original_title")) == _normalise(title)
        or _normalise(item.get("title")) == _normalise(title),
        (item.get("release_date") or "")[:4] == str(year),
        item.get("popularity") or 0,
    ))


# ---------------------------------------------------------------------- робота

def clear() -> int:
    removed = 0
    for pattern in ("*.jpg", "*.jpeg", "*.png", "*.webp"):
        for file in POSTER_DIR.glob(pattern):
            if file.name.startswith("soon-"):
                continue          # прем'єри чистить свій скрипт
            file.unlink()
            removed += 1
    with db.write_tx() as conn:
        conn.execute("UPDATE movies SET poster_url = '' WHERE status = 'now'")
    return removed


def sync(source: str = "auto", force: bool = False, quiet: bool = False) -> tuple[int, int, int]:
    """Довантажує постери. Повертає (завантажено, пропущено, не знайдено).

    Виділено з main(), бо тим самим користується запуск на хостингу: у
    репозиторії постерів немає, тож перший старт має їх долити сам.
    """
    params, headers = _tmdb_auth()
    if source == "auto":
        source = "tmdb" if params is not None else "wikipedia"
    if source == "tmdb" and params is None:
        raise SystemExit("Немає ні TMDB_API_KEY, ні TMDB_TOKEN.")
    if not quiet:
        print(f"Джерело: {'TMDB' if source == 'tmdb' else 'Вікіпедія'}\n")

    POSTER_DIR.mkdir(parents=True, exist_ok=True)
    # «Скоро у прокаті» має власний завантажувач — тут лише поточний прокат.
    movies = db.query(
        "SELECT id, title, original_title, year, poster_url FROM movies"
        " WHERE status = 'now' ORDER BY sort, id")

    found = skipped = missed = 0
    for movie in movies:
        # у poster_url є мітка версії — для перевірки наявності вона зайва
        existing = POSTER_DIR / Path((movie["poster_url"] or "x").split("?")[0]).name
        if movie["poster_url"] and existing.exists() and not force:
            skipped += 1
            continue

        title = movie["original_title"] or movie["title"]
        time.sleep(PAUSE)   # ввічливо до чужого API
        match = None
        try:
            if source == "tmdb":
                match = find_tmdb_movie(title, movie["year"], params, headers)
                url = TMDB_IMAGE + match["poster_path"] if match else None
            else:
                url = find_wikipedia(title, movie["year"])
        except urllib.error.URLError as err:
            print(f"  ! мережа: {err.reason}")
            return found, skipped, missed

        if not url:
            if not quiet:
                print(f"  — не знайшов: {title} ({movie['year']})")
            missed += 1
            continue

        suffix = Path(urllib.parse.urlparse(url).path).suffix.lower() or ".jpg"
        if suffix not in (".jpg", ".jpeg", ".png", ".webp"):
            suffix = ".jpg"
        target = POSTER_DIR / f"{movie['id']}{suffix}"

        try:
            target.write_bytes(_get(url))
        except urllib.error.HTTPError as err:
            print(f"  — {title}: {err.code} на завантаженні")
            missed += 1
            continue

        for stale in POSTER_DIR.glob(f"{movie['id']}.*"):   # прибираємо старий формат
            if stale != target:
                stale.unlink()
        # Імена файлів сталі, тож без мітки версії браузер тиждень показував би
        # старий постер після перезавантаження. Мітка — час зміни файлу.
        version = int(target.stat().st_mtime)
        extra = {}
        if match:
            # Разом із постером забираємо id і трейлер — другого проходу не треба.
            from tools import tmdb
            extra = {"tmdb_id": match["id"], "trailer_url": tmdb.trailer_of(match["id"])}
        with db.write_tx() as conn:
            conn.execute("UPDATE movies SET poster_url = ? WHERE id = ?",
                         (f"/posters/{target.name}?v={version}", movie["id"]))
            if extra:
                conn.execute("UPDATE movies SET tmdb_id = ?, trailer_url = ? WHERE id = ?",
                             (extra["tmdb_id"], extra["trailer_url"], movie["id"]))
        if not quiet:
            print(f"  + {title} ({movie['year']})")
        found += 1

    return found, skipped, missed


def main() -> int:
    parser = argparse.ArgumentParser(description="Постери фільмів")
    parser.add_argument("--source", choices=("auto", "wikipedia", "tmdb"), default="auto")
    parser.add_argument("--clear", action="store_true", help="прибрати завантажені постери")
    parser.add_argument("--force", action="store_true", help="перезавантажити наявні")
    args = parser.parse_args()

    seed.ensure_seeded()
    if args.clear:
        print(f"Прибрано постерів: {clear()}. Сайт повернувся до намальованих.")
        return 0

    found, skipped, missed = sync(args.source, args.force)
    print(f"\nЗавантажено {found}, вже було {skipped}, не знайшлося {missed}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
