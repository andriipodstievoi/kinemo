"""Серверний рендер сторінок.

Навіщо. Досі сервер віддавав порожню шкаралупу, а шапку, підвал і весь вміст
малював браузер після двох запитів до API. На повільній мережі це давало
порожню сторінку на кілька секунд, стрибок верстки (CLS 0.58 на розкладі —
виміряно) і українську заглушку тому, хто обрав латиську. Пошуковик бачив те
саме, що й людина в перші секунди: нічого.

Тепер розмітка приходить готовою. Браузер далі перемальовує її своїм кодом —
клік по дню, зміна кінотеатру, живі оновлення лишилися як були, — але вже
поверх готового вмісту тієї ж висоти, тож рухатися нема чому.

Розмітка тут навмисно повторює те, що будує JS: ті самі теги, класи й порядок.
Розійдуться — повернеться стрибок, тому пари «функція тут / функція там»
названо однаково: poster() ↔ poster(), movie_card() ↔ movieCard().
"""

from __future__ import annotations

import html
import re
from datetime import date, datetime, timedelta

from . import booking
from . import i18n

# ------------------------------------------------------------------ дрібниці

VOID = {"img", "input", "br", "hr", "meta", "link"}


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def el(tag: str, attrs: dict | None = None, children=None) -> str:
    """Те саме, що el() у common.js: 'text' екранується, 'html' — ні."""
    attrs = attrs or {}
    parts, inner = [tag], []
    for key, value in attrs.items():
        if value is None or value is False:
            continue
        if key == "text":
            inner.append(esc(value))
        elif key == "html":
            inner.append(str(value))
        elif value is True:
            parts.append(key)
        else:
            parts.append('%s="%s"' % (key, esc(value)))
    open_tag = "<%s>" % " ".join(parts)
    if tag in VOID:
        return open_tag
    for child in children or []:
        if child:
            inner.append(child)
    return "%s%s</%s>" % (open_tag, "".join(inner), tag)


def join(items) -> str:
    return "".join(item for item in items if item)


# ------------------------------------------------- статичний текст сторінки
#
# Те саме, що робить applyStatic() у i18n.js, тільки до відправки. Інакше
# заголовки й підписи в шкаралупі лишалися б українськими, доки не виконається
# JS, — саме той спалах, від якого ми й позбуваємося.

I18N_TAG = re.compile(r'(<[^>]*\sdata-i18n(?=[\s>])[^>]*>)([^<]*)')
I18N_ATTR_TAG = re.compile(r'<[^>]*\sdata-i18n-attr="([^"]*)"[^>]*>')
TITLE_TAG = re.compile(r'<title>([^<]*)</title>')


def apply_static(markup: str, lang: str) -> str:
    """Перекладає розмітку шкаралупи: data-i18n, data-i18n-attr і <title>."""
    if lang == i18n.DEFAULT:
        return markup

    def translate_text(match):
        tag, text = match.group(1), match.group(2)
        source = text.strip()
        return tag + (i18n.t(source, lang) if source else text)

    markup = I18N_TAG.sub(translate_text, markup)

    def translate_attrs(match):
        tag = match.group(0)
        for pair in match.group(1).split(","):
            attr, _, source = pair.partition("|")
            attr, source = attr.strip(), source.strip()
            if not attr or not source:
                continue
            value = esc(i18n.t(source, lang))
            existing = re.compile(r'\s%s="[^"]*"' % re.escape(attr))
            if existing.search(tag):
                tag = existing.sub(' %s="%s"' % (attr, value), tag, count=1)
            else:
                tag = tag[:-1] + ' %s="%s">' % (attr, value)
        return tag

    markup = I18N_ATTR_TAG.sub(translate_attrs, markup)

    def translate_title(match):
        whole = match.group(1)
        translated = i18n.t(whole, lang)
        if translated == whole and " — " in whole:
            head, _, rest = whole.partition(" — ")
            translated = "%s — %s" % (i18n.t(head, lang), rest)
        return "<title>%s</title>" % esc(translated)

    return TITLE_TAG.sub(translate_title, markup)


# ------------------------------------------------------------ дати й числа
#
# У браузері цим займається Intl. У Python без залежностей його немає, тому
# назви місяців і днів лежать таблицями. Дрібна розбіжність із Intl не страшна:
# браузер перемальовує ці підписи своїми, а висота рядка від цього не залежить.

WEEKDAY_SHORT = {
    "uk": ["пн", "вт", "ср", "чт", "пт", "сб", "нд"],
    "ru": ["пн", "вт", "ср", "чт", "пт", "сб", "вс"],
    "en": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    "lv": ["pirmd.", "otrd.", "trešd.", "ceturtd.", "piektd.", "sestd.", "svētd."],
}

MONTH_SHORT = {
    "uk": ["січ.", "лют.", "бер.", "квіт.", "трав.", "черв.",
           "лип.", "серп.", "вер.", "жовт.", "лист.", "груд."],
    "ru": ["янв.", "февр.", "мар.", "апр.", "мая", "июн.",
           "июл.", "авг.", "сент.", "окт.", "нояб.", "дек."],
    "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
    "lv": ["janv.", "febr.", "martā", "apr.", "maijā", "jūn.",
           "jūl.", "aug.", "sept.", "okt.", "nov.", "dec."],
}

MONTH_LONG = {
    "uk": ["січня", "лютого", "березня", "квітня", "травня", "червня",
           "липня", "серпня", "вересня", "жовтня", "листопада", "грудня"],
    "ru": ["января", "февраля", "марта", "апреля", "мая", "июня",
           "июля", "августа", "сентября", "октября", "ноября", "декабря"],
    "en": ["January", "February", "March", "April", "May", "June",
           "July", "August", "September", "October", "November", "December"],
    "lv": ["janvārī", "februārī", "martā", "aprīlī", "maijā", "jūnijā",
           "jūlijā", "augustā", "septembrī", "oktobrī", "novembrī", "decembrī"],
}


def parse_local(value: str) -> datetime:
    """'YYYY-MM-DD HH:MM[:SS]' — локальний час сеансу, без зсувів."""
    return datetime.strptime(value[:16], "%Y-%m-%d %H:%M")


def clock(moment: datetime) -> str:
    return "%02d:%02d" % (moment.hour, moment.minute)


def day_short(moment: date, lang: str) -> str:
    weekday = WEEKDAY_SHORT.get(lang, WEEKDAY_SHORT["uk"])[moment.weekday()]
    month = MONTH_SHORT.get(lang, MONTH_SHORT["uk"])[moment.month - 1]
    if lang == "en":
        return "%s %d %s" % (weekday, moment.day, month)
    if lang == "lv":
        return "%s, %d. %s" % (weekday, moment.day, month)
    return "%s, %d %s" % (weekday, moment.day, month)


def day_month(moment: date, lang: str) -> str:
    month = MONTH_LONG.get(lang, MONTH_LONG["uk"])[moment.month - 1]
    if lang == "lv":
        return "%d. %s" % (moment.day, month)
    return "%d %s" % (moment.day, month)


def day_label(moment: datetime, lang: str, today: date | None = None) -> str:
    today = today or date.today()
    if moment.date() == today:
        return i18n.t("Сьогодні", lang)
    if moment.date() == today + timedelta(days=1):
        return i18n.t("Завтра", lang)
    return day_short(moment, lang)


def minutes(total: int, lang: str) -> str:
    hours, rest = divmod(int(total or 0), 60)
    if hours:
        return "%d %s %d %s" % (hours, i18n.t("год", lang), rest, i18n.t("хв", lang))
    return "%d %s" % (rest, i18n.t("хв", lang))


# --------------------------------------------------------------------- шапка

NAV = [
    ("afisha", "/", "Зараз у кіно"),
    ("schedule", "/schedule", "Розклад"),
    ("soon", "/soon", "Скоро у прокаті"),
    ("promos", "/promos", "Акції та знижки"),
    ("cinemas", "/cinemas", "Кінотеатри"),
    ("tickets", "/tickets", "Мої квитки"),
    ("monitor", "/monitor", "Монітор залів"),
]

LANG_ITEMS = [
    ("uk", "Укр", "Українська"),
    ("ru", "Рус", "Русский"),
    ("en", "Eng", "English"),
    ("lv", "Lat", "Latviešu"),
]

LOGO = ('<svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.2"'
        ' stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="6" width="20"'
        ' height="13" rx="2.5"/><path d="M2 11h20M8 6v5M16 6v5"/></svg>')

PIN = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"'
       ' stroke-linecap="round" stroke-linejoin="round"><path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8'
       ' 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="3"/></svg>')


def header(lang: str, active: str, cinemas: list, cinema_id: int) -> str:
    picked = next((c for c in cinemas if c["id"] == cinema_id), None)

    langs = el("div", {"class": "langs", "role": "group",
                       "aria-label": i18n.t("Мова", lang)},
               [el("button", {
                   "class": "langs__item langs__item--on" if code == lang else "langs__item",
                   "type": "button", "lang": code, "title": name,
                   "aria-pressed": "true" if code == lang else "false", "text": label,
               }) for code, label, name in LANG_ITEMS])

    options = [el("option", {"value": "0", "text": i18n.t("Усі кінотеатри", lang),
                             "selected": cinema_id == 0})]
    options += [el("option", {"value": str(c["id"]), "text": c["name"],
                              "selected": c["id"] == cinema_id}) for c in cinemas]

    picker = el("div", {"class": "picker"}, [
        el("span", {"html": PIN}),
        el("div", {"class": "picker__text"}, [
            el("div", {"class": "picker__city",
                       "text": i18n.t(cinemas[0]["city"] if cinemas else "Рига", lang)}),
            el("div", {"class": "picker__name",
                       "text": picked["name"] if picked else i18n.t("Усі кінотеатри", lang)}),
        ]),
        el("select", {"aria-label": i18n.t("Кінотеатр", lang)}, options),
    ])

    return el("header", {"class": "topbar"}, [
        el("div", {"class": "topbar__inner"}, [
            el("a", {"class": "brand", "href": "/"}, [
                el("span", {"class": "brand__mark", "aria-hidden": "true", "html": LOGO}),
                "Кінемо",
            ]),
            el("nav", {"class": "nav"}, [
                el("a", {"href": href, "text": i18n.t(label, lang),
                         "aria-current": "page" if key == active else None})
                for key, href, label in NAV
            ]),
            el("div", {"class": "topbar__right"}, [
                langs, picker,
                el("a", {"class": "btn btn--primary btn--sm", "href": "/tickets",
                         "text": i18n.t("Мої квитки", lang)}),
            ]),
        ]),
    ])


FOOTER_NOTE = ("Демонстраційний проєкт. Фільми в афіші — справжні, ті, що йдуть у прокаті "
               "зараз; сеанси, ціни, зали й наявність місць вигадані. Оплата не проводиться. "
               "Постери — з бази The Movie Database (TMDB); TMDB не схвалює цей проєкт.")


def footer(lang: str) -> str:
    links = [("/", "Зараз у кіно"), ("/schedule", "Розклад"), ("/soon", "Скоро у прокаті"),
             ("/promos", "Акції та знижки"), ("/cinemas", "Кінотеатри"), ("/tickets", "Мої квитки")]
    return el("footer", {"class": "footer"}, [
        el("div", {"class": "footer__inner"}, [
            el("div", {}, [el("h4", {"text": "Кінемо"})] + [
                el("div", {}, [el("a", {"href": href, "text": i18n.t(label, lang)})])
                for href, label in links
            ]),
            el("div", {}, [
                el("h4", {"text": "Кінемо Origo"}),
                el("div", {"text": "Satekles iela 2b, Rīga"}),
                el("div", {"class": "tiny",
                           "text": i18n.t("Центральний вокзал — 2 хвилини пішки", lang)}),
            ]),
            el("div", {}, [
                el("h4", {"text": "Кінемо Alfa"}),
                el("div", {"text": "Brīvības gatve 372, Rīga"}),
                el("div", {"class": "tiny", "text": i18n.t("ТРЦ Alfa — тролейбус 11, 18", lang)}),
            ]),
            el("div", {}, [
                el("h4", {"text": i18n.t("Каса", lang)}),
                el("div", {"text": i18n.t("Щодня 10:00 — 23:30", lang)}),
                el("div", {"class": "tiny",
                           "text": i18n.t("Повернення квитка — не пізніше ніж за 30 хв до сеансу", lang)}),
            ]),
            el("div", {"class": "footer__note", "text": i18n.t(FOOTER_NOTE, lang)}),
        ]),
    ])


# -------------------------------------------------------------- спільні куски

def poster(movie: dict, lang: str, extra_class: str = "") -> str:
    """Постер — той самий, що будує poster() у layout.js."""
    foot = " · ".join(str(part) for part in
                      [i18n.genre(movie.get("genre"), lang), movie.get("year"),
                       movie.get("age_rating")] if part)
    art = el("div", {"class": "poster__art"}, [
        el("span", {"class": "poster__type", "text": movie["title"]}),
        el("span", {"class": "poster__orig", "text": movie.get("original_title")})
        if movie.get("original_title") and movie["original_title"] != movie["title"] else None,
        el("span", {"class": "poster__rule"}),
        el("span", {"class": "poster__foot", "text": foot}),
    ])
    children = [art]
    if movie.get("poster_url"):
        children.append(el("img", {
            "class": "poster__img", "src": movie["poster_url"], "decoding": "async",
            "alt": i18n.t("Постер фільму «{title}»", lang, title=movie["title"]),
        }))
    if movie.get("badge"):
        children.append(el("span", {"class": "poster__badge",
                                    "text": i18n.t(movie["badge"], lang)}))
    return el("div", {
        "class": ("poster %s" % extra_class).strip(),
        "style": "--p1:%s; --p2:%s" % (movie.get("accent"), movie.get("accent_2")),
    }, children)


def group_by(rows, key):
    groups: dict = {}
    for row in rows:
        groups.setdefault(key(row), []).append(row)
    return groups


def day_key(show: dict) -> str:
    return show["starts_at"][:10]


# ------------------------------------------------------------------ головна

def page_index(lang: str, cinema_id: int) -> dict:
    data = booking.afisha(cinema_id or None, lang)
    shows = data["showtimes"]
    if not shows:
        return {"reel": ""}          # порожній слайдер сервер лишає прихованим

    first_day = shows[0]["starts_at"][:10]
    today_shows = [s for s in shows if s["starts_at"][:10] == first_day]
    by_movie = group_by(today_shows, lambda s: s["movie_id"])

    tiles = []
    featured = next((p for p in data.get("promos", []) if p.get("featured")), None)
    if featured:
        # Мальована ілюстрація акції лишається за браузером (promo-art.js):
        # це декорація, а висота плитки задана в CSS, тож без неї нічого не їде.
        tiles.append(el("a", {
            "class": "reel__tile reel__tile--flat reel__tile--art", "href": "/promos",
            "style": "--p1:%s; --p2:%s" % (featured.get("accent"), featured.get("accent_2")),
        }, [
            el("span", {"class": "reel__badge", "text": i18n.t(featured["badge"], lang)})
            if featured.get("badge") else None,
            el("strong", {"text": i18n.t(featured["title"], lang)}),
            el("span", {"text": i18n.t(featured["subtitle"], lang)}),
            el("span", {"class": "btn btn--sm", "style": "margin-top:8px",
                        "text": i18n.t("Усі акції", lang)}),
        ]))

    for movie in data["movies"]:
        movie_shows = by_movie.get(movie["id"])
        if not movie_shows:
            continue
        movie_shows = sorted(movie_shows, key=lambda s: s["starts_at"])
        many = len({s["cinema_id"] for s in movie_shows}) > 1
        style = ('background-image:url("%s")' % movie["poster_url"] if movie.get("poster_url")
                 else "background-image:linear-gradient(158deg, %s, %s)"
                      % (movie.get("accent"), movie.get("accent_2")))
        times = [el("a", {
            "class": "reel__time", "href": "/hall?showtime=%d" % show["id"],
            "title": "%s · %s" % (show["cinema_name"], i18n.t(show["hall_name"], lang)),
        }, [
            clock(parse_local(show["starts_at"])),
            el("small", {"text": show["cinema_name"].replace("Кінемо ", "")
                         if many else show["format"]}),
        ]) for show in movie_shows[:8]]

        tiles.append(el("div", {"class": "reel__tile", "style": style}, [
            el("span", {"class": "reel__badge", "text": i18n.t(movie["badge"], lang)})
            if movie.get("badge") else None,
            el("div", {"class": "reel__caption", "text": movie["title"]}),
            el("div", {"class": "reel__over"}, [
                el("div", {"class": "reel__actions"}, [
                    el("a", {"class": "reel__action", "href": "/movie?id=%d" % movie["id"]}, [
                        el("i", {"text": "i"}),
                        el("span", {"html": i18n.t("Детальніше<br>про фільм", lang)}),
                    ]),
                    el("button", {"class": "reel__action", "type": "button"}, [
                        el("i", {"text": "▶"}),
                        el("span", {"html": i18n.t("Дивитись<br>Трейлер", lang)}),
                    ]) if movie.get("trailer_url") else None,
                ]),
                el("div", {"class": "reel__cinema",
                           "text": i18n.t("Обидва кінотеатри", lang) if many
                           else movie_shows[0]["cinema_name"]}),
                el("div", {"class": "reel__day",
                           "text": day_label(parse_local(movie_shows[0]["starts_at"]), lang)}),
                el("div", {"class": "reel__label", "text": i18n.t("Розклад сеансів", lang)}),
                el("div", {"class": "reel__times"}, times),
                el("div", {"class": "reel__more",
                           "text": i18n.t("ще {n}", lang, n=len(movie_shows) - 8)})
                if len(movie_shows) > 8 else None,
            ]),
        ]))

    tiles.append(el("a", {
        "class": "reel__tile reel__tile--flat", "href": "/schedule",
        "style": "--p1:#2f2f3a; --p2:#0c0c10",
    }, [
        el("strong", {"text": i18n.t("Повний розклад", lang)}),
        el("span", {"text": i18n.t("{n} на найближчі дні", lang,
                                   n=i18n.count("shows", len(shows), lang))}),
        el("span", {"class": "btn btn--sm", "style": "margin-top:8px",
                    "text": i18n.t("Дивитись розклад", lang)}),
    ]))

    return {"reel": join(tiles)}


# ------------------------------------------------------------------ розклад

def _slot(show: dict, lang: str) -> str:
    total = show["seats_total"] or 0
    busy = (show["seats_sold"] + show["seats_held"]) / total if total else 0
    left = total - show["seats_sold"] - show["seats_held"]
    classes = ["slot"]
    if busy > 0.75:
        classes.append("slot--tight")
    if left <= 0:
        classes.append("slot--full")
    if left <= 0:
        info = i18n.t("усе продано", lang)
    elif busy > 0.75:
        info = i18n.t("лишилось {n}", lang, n=left)
    else:
        price = round(show["base_price"] * 0.75 / 50) * 50
        info = i18n.t("від {price}", lang, price=i18n.money(price, lang))
    return el("a", {
        "class": " ".join(classes), "href": "/hall?showtime=%d" % show["id"],
        "title": "%s · %s · %s" % (show["cinema_name"], show["hall_name"], show["format"]),
    }, [
        el("span", {"class": "slot__time", "text": clock(parse_local(show["starts_at"]))}),
        el("span", {"class": "slot__info", "text": info}),
    ])


def _hall_line(shows: list, lang: str) -> str:
    first = shows[0]
    return el("div", {"class": "hall-line"}, [
        el("div", {"class": "hall-line__name"}, [
            esc(i18n.t(first["hall_name"], lang)),
            el("small", {"text": "%s · %s" % (first["format"], i18n.t(first["language"], lang))}),
        ]),
        el("div", {"class": "hall-line__times"}, [_slot(show, lang) for show in shows]),
    ])


def _movie_card(movie: dict, shows: list, lang: str) -> str:
    by_cinema = group_by(shows, lambda s: s["cinema_id"])
    blocks = []
    many = len(by_cinema) > 1
    for cinema_shows in by_cinema.values():
        if many:
            blocks.append(el("div", {"class": "cinema-group"},
                             [el("h4", {"text": cinema_shows[0]["cinema_name"]})]))
        for hall_shows in group_by(cinema_shows, lambda s: s["hall_id"]).values():
            blocks.append(_hall_line(sorted(hall_shows, key=lambda s: s["starts_at"]), lang))

    nxt = sorted(shows, key=lambda s: s["starts_at"])[0]
    action = el("div", {"class": "movie__action"}, [
        el("div", {"class": "tiny muted", "text": i18n.t("Найближчий сеанс", lang)}),
        el("div", {"class": "movie__next mono", "text": clock(parse_local(nxt["starts_at"]))}),
        el("div", {"class": "tiny muted", "text": i18n.t(nxt["hall_name"], lang)}),
        el("div", {"class": "tiny muted", "style": "margin-bottom:10px",
                   "text": nxt["cinema_name"]}),
        el("a", {"class": "btn btn--primary btn--wide", "href": "/hall?showtime=%d" % nxt["id"],
                 "text": i18n.t("Купити квиток", lang)}),
        el("a", {"class": "btn btn--ghost btn--wide btn--sm", "style": "margin-top:6px",
                 "href": "/movie?id=%d" % movie["id"], "text": i18n.t("Детальніше", lang)}),
    ])

    formats = []
    for show in shows:
        if show["format"] not in formats:
            formats.append(show["format"])

    return el("article", {"class": "movie"}, [
        el("a", {"href": "/movie?id=%d" % movie["id"], "aria-label": movie["title"]},
           [poster(movie, lang)]),
        el("div", {"style": "min-width:0"}, [
            el("div", {"class": "movie__head"}, [
                el("h2", {}, [
                    el("a", {"href": "/movie?id=%d" % movie["id"], "text": movie["title"]}),
                    el("span", {"class": "movie__orig", "text": " " + movie["original_title"]})
                    if movie.get("original_title") and movie["original_title"] != movie["title"]
                    else None,
                ]),
                el("span", {"class": "pill", "text": movie["age_rating"]}),
            ]),
            el("div", {"class": "movie__meta"}, [
                el("span", {"class": "pill", "text": i18n.genre(movie.get("genre"), lang)}),
                el("span", {"class": "pill", "text": minutes(movie["duration_min"], lang)}),
                el("span", {"class": "pill pill--gold", "text": str(movie["year"])})
                if movie["year"] < 2026 else None,
                el("span", {"class": "pill", "text": movie["director"]})
                if movie.get("director") and movie["director"] != "—" else None,
            ] + [el("span", {"class": "pill pill--accent", "text": fmt}) for fmt in formats]),
            el("p", {"class": "movie__synopsis", "text": movie.get("synopsis")}),
            el("div", {}, blocks),
        ]),
        action,
    ])


def page_schedule(lang: str, cinema_id: int) -> dict:
    data = booking.afisha(cinema_id or None, lang)
    shows = data["showtimes"]
    keys = sorted({day_key(show) for show in shows})
    day = keys[0] if keys else None

    days = join(el("button", {"type": "button", "aria-pressed": "true" if key == day else "false"}, [
        esc(day_label(parse_local(key + " 00:00"), lang)),
        el("small", {"text": i18n.count("shows", sum(1 for s in shows if day_key(s) == key), lang)}),
    ]) for key in keys)

    today = [show for show in shows if day_key(show) == day]
    if not today:
        movies_html = el("p", {"class": "muted", "text": i18n.t("На цей день сеансів немає.", lang)})
    else:
        by_movie = group_by(today, lambda s: s["movie_id"])
        movies_html = join(_movie_card(movie, by_movie[movie["id"]], lang)
                           for movie in data["movies"] if movie["id"] in by_movie)

    note = i18n.t("Оберіть сеанс — далі відкриється схема залу. Місця, які хтось саме зараз "
                  "обирає, підсвічуються оранжевим у вас на очах, а ваш вибір тримається "
                  "10 хвилин.", lang)
    picked = next((c for c in data["cinemas"] if c["id"] == cinema_id), None)
    if picked:
        note = "%s, %s. %s" % (picked["name"], picked["address"], note)

    return {"days": days, "movies": movies_html, "note": note}


# ------------------------------------------------------------ скоро у прокаті

def page_soon(lang: str) -> dict:
    movies = booking.soon(lang)
    if not movies:
        return {"soon": el("div", {"class": "card", "style": "text-align:center;padding:32px"}, [
            el("h2", {"text": i18n.t("Список прем’єр порожній", lang)}),
            el("p", {"class": "muted", "style": "margin:8px auto 0;max-width:56ch",
                     "text": i18n.t("Розділ наповнюється з TMDB — для цього потрібен ключ.", lang)}),
        ]), "stats": ""}

    today = date.today()
    cards = []
    for movie in movies:
        premiere = parse_local(movie["release_date"] + " 00:00")
        days = (premiere.date() - today).days
        when = day_month(premiere, lang)
        if days <= 0:
            note = i18n.t("уже сьогодні", lang)
        elif days == 1:
            note = i18n.t("завтра", lang)
        elif days <= 30:
            note = i18n.t("через {n}", lang, n=i18n.count("days", days, lang))
        else:
            note = str(premiere.year)

        cards.append(el("article", {"class": "soon-card"}, [
            poster(movie, lang),
            el("div", {"class": "soon-card__body"}, [
                el("h3", {"text": movie["title"]}),
                el("div", {"class": "movie__orig", "text": movie["original_title"]})
                if movie.get("original_title") and movie["original_title"] != movie["title"] else None,
                el("div", {"class": "soon-card__date"}, [
                    el("strong", {"text": when}),
                    el("span", {"class": "tiny muted", "text": note}),
                ]),
                el("div", {"class": "movie__meta"}, [
                    el("span", {"class": "pill", "text": i18n.genre(movie.get("genre"), lang)}),
                    el("span", {"class": "pill", "text": minutes(movie["duration_min"], lang)})
                    if movie.get("duration_min") else None,
                    el("span", {"class": "pill", "text": movie.get("age_rating")}),
                ]),
                el("p", {"class": "soon-card__text", "text": movie["synopsis"]})
                if movie.get("synopsis") else None,
            ]),
        ]))

    stats = el("span", {"class": "pill pill--accent",
                        "text": i18n.count("premieres", len(movies), lang)})
    return {"soon": join(cards), "stats": stats}


# -------------------------------------------------------------------- акції

def page_promos(lang: str) -> dict:
    promos = booking.promos()
    if not promos:
        return {"promos": el("p", {"class": "muted", "text": i18n.t("Акцій зараз немає.", lang)})}

    cards = []
    for index, promo in enumerate(promos):
        # promo__art лишається порожнім: мальований SVG додає promo-art.js уже
        # в браузері, а min-height у CSS тримає висоту незалежно від нього.
        cards.append(el("article", {
            "class": "promo promo--featured" if index == 0 else "promo",
            "style": "--p1:%s; --p2:%s" % (promo.get("accent"), promo.get("accent_2")),
            "id": promo["slug"],
        }, [
            el("div", {"class": "promo__art"}, [
                el("span", {"class": "promo__badge", "text": i18n.t(promo["badge"], lang)})
                if promo.get("badge") else None,
                el("h2", {"class": "promo__title", "text": i18n.t(promo["title"], lang)}),
                el("div", {"class": "promo__subtitle", "text": i18n.t(promo["subtitle"], lang)}),
            ]),
            el("div", {"class": "promo__body"}, [
                el("p", {"style": "margin:0 0 12px", "text": i18n.t(promo["body"], lang)}),
                el("div", {"class": "promo__terms"}, [
                    el("span", {"class": "tiny muted", "text": i18n.t("Умови", lang)}),
                    el("div", {"class": "tiny", "text": i18n.t(promo["terms"], lang)}),
                ]) if promo.get("terms") else None,
                el("a", {"class": "btn btn--primary", "style": "margin-top:14px", "href": "/",
                         "text": i18n.t("Обрати сеанс", lang)}),
            ]),
        ]))
    return {"promos": join(cards)}


# --------------------------------------------------------------- кінотеатри

def page_cinemas(lang: str) -> dict:
    cinemas = booking.cinemas()
    cards = []
    for cinema in cinemas:
        halls = booking.halls_of(cinema["id"])
        rows = [el("div", {"class": "hall-row"}, [
            el("div", {"class": "hall-row__name"}, [
                esc(i18n.t(hall["name"], lang)),
                el("small", {"text": hall.get("tagline")}),
            ]),
            el("span", {"class": "pill pill--gold", "text": i18n.t("меню до крісла", lang)})
            if hall.get("food_service") else None,
            el("span", {"class": "pill mono", "text": i18n.count("seats", hall["seats"], lang)}),
        ]) for hall in halls]

        route = "https://www.openstreetmap.org/directions?to=%s%%2C%s" % (cinema["lat"], cinema["lon"])
        cards.append(el("section", {"class": "card"}, [
            el("div", {"class": "card__head"}, [
                el("h2", {"text": cinema["name"]}),
                el("span", {"class": "pill", "text": cinema["city"]}),
            ]),
            el("p", {"class": "muted", "style": "margin:0 0 4px", "text": cinema.get("tagline")}),
            el("div", {"class": "tiny muted", "text": cinema["address"]}),
            el("div", {"class": "tiny muted", "text": cinema.get("transit")}),
            el("div", {"class": "hall-list"}, rows),
            el("div", {"class": "cinema__actions"}, [
                el("a", {"class": "btn btn--primary", "href": "/schedule",
                         "text": i18n.t("Розклад", lang)}),
                el("button", {"class": "btn", "type": "button",
                              "text": i18n.t("Показати на мапі", lang)}),
                el("a", {"class": "btn btn--ghost", "href": route, "target": "_blank",
                         "rel": "noopener", "text": i18n.t("Маршрут", lang)}),
            ]),
        ]))
    return {"cinemas": join(cards)}


# ------------------------------------------------------------- сторінка фільму

def page_movie(lang: str, movie_id: int, cinema_id: int) -> dict:
    try:
        data = booking.movie_page(movie_id, cinema_id or None, lang)
    except booking.BookingError:
        return {}
    movie, shows = data["movie"], data["showtimes"]

    cheapest = min((round(s["base_price"] * 0.75 / 50) * 50 for s in shows), default=None)
    by_day = group_by(shows, lambda s: s["starts_at"][:10])
    days = sorted(by_day)
    day = days[0] if days else None

    tabs = el("nav", {"class": "daybar", "aria-label": "Дні"}, [
        el("button", {"type": "button", "aria-pressed": "true" if key == day else "false"}, [
            esc(day_label(parse_local(key + " 00:00"), lang)),
            el("small", {"text": i18n.count("shows", len(by_day[key]), lang)}),
        ]) for key in days
    ])

    blocks = []
    for cinema_shows in group_by(by_day.get(day, []), lambda s: s["cinema_id"]).values():
        blocks.append(el("div", {"class": "cinema-group"}, [
            el("h4", {"text": "%s · %s" % (cinema_shows[0]["cinema_name"], cinema_shows[0]["city"])}),
        ]))
        for hall_shows in group_by(cinema_shows, lambda s: s["hall_id"]).values():
            hall_shows = sorted(hall_shows, key=lambda s: s["starts_at"])
            slots = []
            for show in hall_shows:
                left = show["seats_total"] - show["seats_sold"] - show["seats_held"]
                slots.append(el("a", {
                    "class": "slot slot--full" if left <= 0 else "slot",
                    "href": "/hall?showtime=%d" % show["id"],
                }, [
                    el("span", {"class": "slot__time",
                                "text": clock(parse_local(show["starts_at"]))}),
                    el("span", {"class": "slot__info",
                                "text": i18n.t("усе продано", lang) if left <= 0
                                else i18n.t("{n} вільних", lang, n=left)}),
                ]))
            blocks.append(el("div", {"class": "hall-line"}, [
                el("div", {"class": "hall-line__name"}, [
                    esc(hall_shows[0]["hall_name"]),
                    el("small", {"text": "%s · %s" % (hall_shows[0]["format"],
                                                      i18n.t(hall_shows[0]["language"], lang))}),
                ]),
                el("div", {"class": "hall-line__times"}, slots),
            ]))
    if not blocks:
        blocks.append(el("p", {"class": "muted", "text": i18n.t("На цей день сеансів немає.", lang)}))

    meta = [
        el("span", {"class": "pill", "text": i18n.genre(movie.get("genre"), lang)}),
        el("span", {"class": "pill", "text": minutes(movie["duration_min"], lang)}),
        el("span", {"class": "pill", "text": movie["age_rating"]}),
        el("span", {"class": "pill", "text": str(movie["year"])}),
        el("span", {"class": "pill", "text": movie["country"]}) if movie.get("country") else None,
        el("span", {"class": "pill", "text": i18n.t("реж. {name}", lang, name=movie["director"])})
        if movie.get("director") and movie["director"] != "—" else None,
        el("span", {"class": "pill pill--accent",
                    "text": i18n.t("квитки від {price}", lang, price=i18n.money(cheapest, lang))})
        if cheapest is not None else None,
    ]

    body = join([
        el("section", {"class": "hero"}, [
            el("div", {}, [
                el("h1", {"text": movie["title"]}),
                el("p", {"class": "movie__orig", "text": movie["original_title"]})
                if movie.get("original_title") and movie["original_title"] != movie["title"] else None,
            ]),
            el("div", {"class": "hero__aside"}, [
                el("button", {"class": "btn btn--primary", "type": "button",
                              "text": i18n.t("▶ Дивитись трейлер", lang)})
                if movie.get("trailer_url") else None,
                el("a", {"class": "btn btn--ghost", "href": "/",
                         "text": i18n.t("← до афіші", lang)}),
            ]),
        ]),
        el("article", {"class": "movie movie--detail"}, [
            poster(movie, lang),
            el("div", {"style": "min-width:0"}, [
                el("div", {"class": "movie__meta"}, meta),
                el("p", {"class": "movie__synopsis", "text": movie.get("synopsis")}),
                tabs,
                el("div", {}, blocks),
            ]),
        ]),
    ])
    return {"movie": body, "title": "%s — Кінемо" % movie["title"],
            "description": (movie.get("synopsis") or "")[:300]}
