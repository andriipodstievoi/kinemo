"""Наповнює розділ «Скоро у прокаті» справжніми прем'єрами з TMDB.

Беремо ті, що виходять у латвійський прокат — регіон LV, українською мовою.
Дати, назви, хронометраж, вікові рейтинги й описи — з TMDB; наші тільки
кольори картки. Сеансів у цих фільмів немає: вони ще не в афіші.

    python -m tools.fetch_upcoming            # оновити список
    python -m tools.fetch_upcoming --limit 6  # скільки фільмів лишити

Потрібен ключ у .env (TMDB_API_KEY). Без нього розділ просто лишається
порожнім, а решта сайту працює.
"""

import argparse
import sys
import urllib.error
import urllib.parse
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import db, seed  # noqa: E402
from tools import tmdb  # noqa: E402

POSTER_DIR = ROOT / "static" / "posters"

# Кольори карток наші — TMDB їх не знає.
PALETTE = [
    ("#e0142c", "#1a0b13"), ("#3f8f7a", "#0b1714"), ("#8c6cc4", "#140e1c"),
    ("#d8a13a", "#1b1408"), ("#4aa3c9", "#0a151c"), ("#c9558b", "#1c0d16"),
    ("#7a9d5a", "#0f150a"), ("#d98d3c", "#1a1108"),
]


def _download_poster(movie_id: int, path: str | None) -> str:
    url = tmdb.poster_url(path)
    if not url:
        return ""
    POSTER_DIR.mkdir(parents=True, exist_ok=True)
    target = POSTER_DIR / f"soon-{movie_id}.jpg"
    try:
        target.write_bytes(tmdb.get_bytes(url))
    except urllib.error.HTTPError:
        return ""
    return f"/posters/{target.name}?v={int(target.stat().st_mtime)}"


def sync(limit: int) -> int:
    today = date.today().isoformat()
    candidates = [
        item for item in tmdb.upcoming()
        if item.get("poster_path") and (item.get("release_date") or "") > today
    ]
    candidates.sort(key=lambda item: (item["release_date"], -(item.get("popularity") or 0)))
    chosen = candidates[:limit]
    if not chosen:
        print("TMDB не повернув майбутніх прем'єр для Латвії.")
        return 0

    keep: list[int] = []
    for index, item in enumerate(chosen):
        detail = tmdb.details(item["id"])
        accent, accent_2 = PALETTE[index % len(PALETTE)]
        poster = _download_poster(item["id"], item.get("poster_path"))
        premiere = item["release_date"]

        row = db.query_one("SELECT id FROM movies WHERE tmdb_id = ?", (item["id"],))
        values = dict(
            title=item.get("title") or item.get("original_title"),
            original_title=item.get("original_title") or "",
            genre=tmdb.genres_of(detail),
            duration_min=detail.get("runtime") or 0,
            age_rating=tmdb.age_rating(detail),
            country=", ".join(c["iso_3166_1"] for c in detail.get("production_countries", [])[:2]),
            director="",
            year=int(premiere[:4]),
            synopsis=(detail.get("overview") or "").strip(),
            poster_url=poster,
            release_date=premiere,
            accent=accent,
            accent_2=accent_2,
            status="soon",
            badge="Скоро",
            sort=100 + index,
            tmdb_id=item["id"],
            trailer_url=tmdb.trailer_of(item["id"]),
        )

        with db.write_tx() as conn:
            if row:
                conn.execute(
                    "UPDATE movies SET title=:title, original_title=:original_title,"
                    " genre=:genre, duration_min=:duration_min, age_rating=:age_rating,"
                    " country=:country, year=:year, synopsis=:synopsis,"
                    " poster_url=:poster_url, release_date=:release_date, accent=:accent,"
                    " trailer_url=:trailer_url,"
                    " accent_2=:accent_2, status=:status, badge=:badge, sort=:sort"
                    " WHERE id=:id", {**values, "id": row["id"]})
                keep.append(row["id"])
            else:
                new_id = conn.execute(
                    "INSERT INTO movies (title, original_title, genre, duration_min,"
                    " age_rating, country, director, year, synopsis, poster_url,"
                    " release_date, tmdb_id, trailer_url, accent, accent_2, status, badge, sort)"
                    " VALUES (:title, :original_title, :genre, :duration_min, :age_rating,"
                    " :country, :director, :year, :synopsis, :poster_url, :release_date,"
                    " :tmdb_id, :trailer_url, :accent, :accent_2, :status, :badge, :sort)",
                    values).lastrowid
                keep.append(new_id)
        print(f"  + {premiere}  {values['title']}")

    # Прем'єри, що вже відбулися або випали зі списку, прибираємо — квитків
    # на них немає за визначенням, тож видалення нікому не зашкодить.
    placeholders = ",".join("?" * len(keep)) or "0"
    with db.write_tx() as conn:
        stale = conn.execute(
            f"DELETE FROM movies WHERE status = 'soon' AND id NOT IN ({placeholders})",
            keep).rowcount
    if stale:
        print(f"  − прибрано застарілих: {stale}")
    return len(keep)


def main() -> int:
    parser = argparse.ArgumentParser(description="Скоро у прокаті — з TMDB")
    parser.add_argument("--limit", type=int, default=8)
    args = parser.parse_args()

    seed.ensure_seeded()
    try:
        count = sync(max(1, min(args.limit, 20)))
    except tmdb.NoKey as err:
        print(err)
        return 1
    except urllib.error.URLError as err:
        print(f"Мережа: {err.reason}")
        return 1
    print(f"\nУ розділі «Скоро у прокаті» — {count} фільмів.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
