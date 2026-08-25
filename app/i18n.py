"""Переклад на боці сервера.

Словник спільний із браузером — `static/i18n.json`, звідти ж його читає
`static/js/i18n.js`. Дві копії однакових рядків розійшлися б за тиждень, тому
файл один, а ця частина лише вміє ним користуватися.

Ключами, як і раніше, є українські фрази: відсутній переклад лишає українську,
а не порожнечу.
"""

import json
import threading
from pathlib import Path

I18N_FILE = Path(__file__).resolve().parent.parent / "static" / "i18n.json"

LANGS = ("uk", "ru", "en", "lv")
DEFAULT = "uk"

# Валюта: Intl.NumberFormat з narrowSymbol дає «9,50 €» скрізь, окрім en-GB,
# де символ стоїть попереду. Кома чи крапка — за локаллю.
MONEY = {
    "uk": ("{n} €", ","),
    "ru": ("{n} €", ","),
    "en": ("€{n}", "."),
    "lv": ("{n} €", ","),
}

_lock = threading.Lock()
_tables: dict | None = None


def _load() -> dict:
    """Словник із диска. Читається один раз, далі — з памʼяті."""
    global _tables
    if _tables is None:
        with _lock:
            if _tables is None:
                with I18N_FILE.open(encoding="utf-8") as handle:
                    _tables = json.load(handle)
    return _tables


def raw() -> dict:
    """Увесь файл — сервер вкладає потрібну мову в сторінку."""
    return _load()


def table(lang: str) -> dict:
    """Пари «українська фраза → переклад». Для української порожня."""
    return _load()["dict"].get(lang, {})


def t(text: str, lang: str, **params) -> str:
    """t('Місця ({n})', 'lv', n=3) — ключем є українська фраза."""
    result = table(lang).get(text, text)
    for key, value in params.items():
        result = result.replace("{%s}" % key, str(value))
    return result


def genre(value: str, lang: str) -> str:
    """Жанр приходить рядком «Драма · Комедія» — перекладаємо поштучно."""
    if not value:
        return value
    return " · ".join(t(part.strip(), lang) for part in value.split(" · "))


def plural_index(lang: str, number: int) -> int:
    """Той самий вибір форми, що й у pluralIndex() в i18n.js."""
    mod10, mod100 = number % 10, number % 100
    if lang == "en":
        return 0 if number == 1 else 1
    if lang == "lv":
        if mod10 == 0 or 11 <= mod100 <= 19:
            return 2
        if mod10 == 1 and mod100 != 11:
            return 0
        return 1
    if 11 <= mod100 <= 14:
        return 2
    if mod10 == 1:
        return 0
    if 2 <= mod10 <= 4:
        return 1
    return 2


def count(kind: str, number: int, lang: str) -> str:
    """«5 сеансів» / «5 showtimes» / «5 seansu»."""
    group = _load()["forms"].get(kind, {})
    forms = group.get(lang) or group.get("uk") or [kind]
    index = plural_index(lang, number)
    return "%d %s" % (number, forms[index] if index < len(forms) else forms[-1])


def money(cents: int, lang: str) -> str:
    """Ціни живуть у євроцентах — жодної арифметики з комою."""
    pattern, separator = MONEY.get(lang, MONEY["uk"])
    return pattern.format(n="%d%s%02d" % (cents // 100, separator, cents % 100))


def pick(cookie_value: str | None, accept_language: str | None) -> str:
    """Мова запиту: спершу вибір людини з cookie, далі — заголовок браузера.

    localStorage сервер не бачить, тому вибір мови й переїхав у cookie: без
    цього сервер малював би українську всім, і перемикач мов повертав би той
    самий спалах, заради якого все й робиться.
    """
    if cookie_value in LANGS:
        return cookie_value
    for chunk in (accept_language or "").split(","):
        code = chunk.split(";")[0].strip()[:2].lower()
        if code in LANGS:
            return code
    return DEFAULT
