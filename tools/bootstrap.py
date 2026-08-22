"""Доливає контент при старті — потрібно на хостингу.

Постери в репозиторій не потрапляють (захищені зображення), а диск у
безкоштовних хостингів часто ефемерний: після кожного деплою база й картинки
починаються з нуля. Тому перший запуск сам тягне постери та прем'єри, якщо
в середовищі є ключ TMDB.

Локально це нічого не ламає: усе, що вже завантажене, пропускається.
"""

from app import db

SOON_LIMIT = 8


def _missing_posters() -> int:
    return db.query_one(
        "SELECT COUNT(*) AS n FROM movies WHERE status = 'now' AND poster_url = ''")["n"]


def _soon_count() -> int:
    return db.query_one("SELECT COUNT(*) AS n FROM movies WHERE status = 'soon'")["n"]


def _missing_translations() -> int:
    return db.query_one(
        "SELECT COUNT(*) AS n FROM movies m WHERE m.tmdb_id IS NOT NULL"
        " AND NOT EXISTS (SELECT 1 FROM movie_i18n i WHERE i.movie_id = m.id)")["n"]


def fill_missing(verbose: bool = True) -> None:
    """Тихо доливає те, чого бракує. Помилки не мають валити сервер."""
    from tools import fetch_posters, tmdb

    try:
        tmdb.auth()
        has_key = True
    except tmdb.NoKey:
        has_key = False

    if _missing_posters():
        # Без ключа беремо з Вікіпедії — гірша якість, зате без налаштувань.
        source = "tmdb" if has_key else "wikipedia"
        found, _, missed = fetch_posters.sync(source=source, quiet=not verbose)
        if verbose:
            print(f"[bootstrap] постери: +{found}, не знайшлося {missed}")

    if has_key and not _soon_count():
        from tools import fetch_upcoming
        count = fetch_upcoming.sync(SOON_LIMIT)
        if verbose:
            print(f"[bootstrap] скоро у прокаті: {count}")

    # Без цього кроку сайт іншими мовами показував би українські назви фільмів:
    # переклади живуть у базі, а вона на хостингу починається з нуля.
    if has_key and _missing_translations():
        from tools import fetch_translations
        filled, _ = fetch_translations.sync()
        if verbose:
            print(f"[bootstrap] назви мовами: {filled}")
