"""Завантажує справжні постери фільмів із TMDB у static/posters/.

Постери — захищені зображення, тому вони не лежать у репозиторії: скрипт
кладе їх локально, а `static/posters/` у .gitignore. Джерело — The Movie
Database, офіційний канал для таких даних; ключ безкоштовний.

    setx TMDB_API_KEY "ваш-ключ"        # один раз, у новому терміналі
    python -m tools.fetch_posters

Прапорці:
    --clear   прибрати завантажені постери й повернути намальовані
    --force   перезавантажити навіть ті, що вже є

Якщо ключа немає або фільм не знайшовся — нічого страшного: сайт покаже
намальований постер, і виглядатиме закінченим.
"""

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import db, seed  # noqa: E402

POSTER_DIR = ROOT / "static" / "posters"
SEARCH_URL = "https://api.themoviedb.org/3/search/movie"
IMAGE_BASE = "https://image.tmdb.org/t/p/w500"
TIMEOUT = 20


def _get(url: str, headers: dict | None = None) -> bytes:
    request = urllib.request.Request(url, headers={
        "User-Agent": "Kinemo-Demo/1.0 (+local)",
        **(headers or {}),
    })
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return response.read()


def _auth():
    """TMDB приймає або v3-ключ у query, або v4-токен у заголовку."""
    key = os.environ.get("TMDB_API_KEY", "").strip()
    token = os.environ.get("TMDB_TOKEN", "").strip()
    if token:
        return {}, {"Authorization": f"Bearer {token}"}
    if key:
        return {"api_key": key}, {}
    return None, None


def _score(candidate: dict, title: str, year: int) -> tuple:
    """Точний збіг назви важливіший за рік, рік важливіший за популярність."""
    normalise = lambda value: re.sub(r"[^a-z0-9]+", "", (value or "").lower())
    exact = normalise(candidate.get("original_title")) == normalise(title) \
        or normalise(candidate.get("title")) == normalise(title)
    released = (candidate.get("release_date") or "")[:4]
    same_year = released == str(year)
    return (exact, same_year, candidate.get("popularity") or 0)


def find_poster(title: str, year: int, params: dict, headers: dict) -> str | None:
    query = urllib.parse.urlencode({
        **params, "query": title, "include_adult": "false", "language": "en-US",
    })
    try:
        payload = json.loads(_get(f"{SEARCH_URL}?{query}", headers))
    except urllib.error.HTTPError as err:
        raise SystemExit(f"TMDB відповів {err.code}: перевірте ключ у TMDB_API_KEY")
    results = [item for item in payload.get("results", []) if item.get("poster_path")]
    if not results:
        return None
    best = max(results, key=lambda item: _score(item, title, year))
    return best["poster_path"]


def clear() -> int:
    removed = 0
    for file in POSTER_DIR.glob("*.jpg"):
        file.unlink()
        removed += 1
    with db.write_tx() as conn:
        conn.execute("UPDATE movies SET poster_url = ''")
    return removed


def main() -> int:
    parser = argparse.ArgumentParser(description="Постери фільмів із TMDB")
    parser.add_argument("--clear", action="store_true", help="прибрати завантажені постери")
    parser.add_argument("--force", action="store_true", help="перезавантажити наявні")
    args = parser.parse_args()

    seed.ensure_seeded()

    if args.clear:
        print(f"Прибрано постерів: {clear()}. Сайт повернувся до намальованих.")
        return 0

    params, headers = _auth()
    if params is None:
        print(__doc__)
        print("Ключа немає — нічого не завантажую.")
        return 1

    POSTER_DIR.mkdir(parents=True, exist_ok=True)
    movies = db.query("SELECT id, title, original_title, year, poster_url FROM movies ORDER BY sort, id")

    found = skipped = missed = 0
    for movie in movies:
        target = POSTER_DIR / f"{movie['id']}.jpg"
        if movie["poster_url"] and target.exists() and not args.force:
            skipped += 1
            continue

        title = movie["original_title"] or movie["title"]
        path = find_poster(title, movie["year"], params, headers)
        if not path:
            print(f"  — не знайшов: {title} ({movie['year']})")
            missed += 1
            continue

        target.write_bytes(_get(IMAGE_BASE + path))
        with db.write_tx() as conn:
            conn.execute("UPDATE movies SET poster_url = ? WHERE id = ?",
                         (f"/posters/{movie['id']}.jpg", movie["id"]))
        print(f"  + {title} ({movie['year']})")
        found += 1

    print(f"\nЗавантажено {found}, вже було {skipped}, не знайшлося {missed}.")
    print("Постери надані The Movie Database (TMDB) — вкажіть це в інтерфейсі.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
