"""Тягне з TMDB офіційні назви й описи фільмів чотирма мовами.

Це не машинний переклад нашого тексту: TMDB зберігає назви, під якими фільм
виходив у кожній країні. Тому «The Odyssey» латиською — та сама «Odiseja»,
що й на афіші Forum Cinemas.

    python -m tools.fetch_translations

Потрібен ключ у .env. Чого TMDB не знає — лишається українською.
"""

import argparse
import sys
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import db, seed  # noqa: E402
from tools import tmdb  # noqa: E402

# Мова інтерфейсу -> код країни/мови в TMDB.
WANTED = {"uk": "uk", "ru": "ru", "en": "en", "lv": "lv"}


def _pick(payload: dict) -> dict[str, dict]:
    """З усього списку перекладів лишає ті мови, які показує сайт."""
    found: dict[str, dict] = {}
    for entry in payload.get("translations", []):
        code = entry.get("iso_639_1")
        if code not in WANTED.values():
            continue
        data = entry.get("data") or {}
        title = (data.get("title") or "").strip()
        overview = (data.get("overview") or "").strip()
        if not title and not overview:
            continue
        # Для англійської TMDB інколи дає кілька країн — беремо найповніший запис.
        best = found.get(code)
        if best is None or len(overview) > len(best["synopsis"]):
            found[code] = {"title": title, "synopsis": overview}
    return found


def sync(force: bool = False) -> tuple[int, int]:
    movies = db.query(
        "SELECT id, title, tmdb_id FROM movies WHERE tmdb_id IS NOT NULL ORDER BY sort, id")
    if not movies:
        print("У фільмів немає tmdb_id — спершу запустіть tools.fetch_posters --source tmdb")
        return 0, 0

    filled = skipped = 0
    for movie in movies:
        if not force and db.query_one(
                "SELECT 1 FROM movie_i18n WHERE movie_id = ? LIMIT 1", (movie["id"],)):
            skipped += 1
            continue

        payload = tmdb.call(f"/movie/{movie['tmdb_id']}/translations")
        rows = _pick(payload)
        if not rows:
            print(f"  — без перекладів: {movie['title']}")
            continue

        with db.write_tx() as conn:
            for code, data in rows.items():
                conn.execute(
                    "INSERT INTO movie_i18n (movie_id, lang, title, synopsis)"
                    " VALUES (?,?,?,?)"
                    " ON CONFLICT(movie_id, lang) DO UPDATE SET"
                    " title = excluded.title, synopsis = excluded.synopsis",
                    (movie["id"], code, data["title"], data["synopsis"]))
        print(f"  + {movie['title']}: {', '.join(sorted(rows))}")
        filled += 1

    return filled, skipped


def main() -> int:
    parser = argparse.ArgumentParser(description="Назви фільмів іншими мовами")
    parser.add_argument("--force", action="store_true", help="перезаписати наявні")
    args = parser.parse_args()

    seed.ensure_seeded()
    try:
        filled, skipped = sync(args.force)
    except tmdb.NoKey as err:
        print(err)
        return 1
    except urllib.error.URLError as err:
        print(f"Мережа: {err.reason}")
        return 1
    print(f"\nПерекладено фільмів: {filled}, уже було: {skipped}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
