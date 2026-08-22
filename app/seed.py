"""Демо-дані: два кінотеатри в Ризі, зали, афіша, меню.

Фільми — справжні, ті, що йдуть у прокаті просто зараз (звірено з афішами
Forum Cinemas Rīga і Multiplex на 21.08.2026). Сеанси, ціни, зали й наявність
місць — вигадані: це демо бронювання, а не реальна каса.

Координати крісел рахуються тут, а не в браузері: SVG-схема на фронтенді —
це просто рендер того, що лежить у таблиці seats.
"""

from datetime import date, datetime, timedelta

from . import db

ROW_LABELS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

CATEGORIES = [
    # code, title, multiplier, capacity, food_service, note
    ("econom", "Економ", 0.75, 1, 0, "Перші ряди, найближче до екрана"),
    ("standard", "Стандарт", 1.00, 1, 0, "Класичне крісло в центрі залу"),
    ("comfort", "Комфорт", 1.35, 1, 1, "Ширше крісло, столик і обслуговування до місця"),
    ("love", "Диван Love", 2.60, 2, 1, "Двомісний диван без підлокітника, меню до місця"),
    ("vip", "VIP", 2.10, 1, 1, "Крісло-реклайнер, плед, повне меню до крісла"),
    ("accessible", "Місце для візка", 0.75, 1, 0, "Розширений прохід, без сходинок"),
]

MENU = [
    # name, section, price (євроценти), vip_only, note
    ("Попкорн солоний, M", "snacks", 450, 0, ""),
    ("Попкорн карамельний, L", "snacks", 620, 0, ""),
    ("Начос із сирним соусом", "snacks", 690, 0, ""),
    ("Крендель із сіллю", "snacks", 380, 0, ""),
    ("Кола 0,5 л", "drinks", 320, 0, ""),
    ("Домашній лимонад", "drinks", 420, 0, "Мʼята й лайм"),
    ("Кава лате", "drinks", 350, 0, ""),
    ("Вода без газу 0,5 л", "drinks", 200, 0, ""),
    ("Брускета з лососем", "hot", 1090, 1, "Подають за 15 хв до сеансу"),
    ("Паста карбонара", "hot", 1450, 1, "Гаряче, у термобоксі"),
    ("Сирна тарілка", "hot", 1320, 1, "На двох"),
    ("Бургер з яловичиною", "hot", 1180, 1, ""),
    ("Просекко 0,2 л", "bar", 950, 1, "18+"),
    ("Крафтове пиво 0,33 л", "bar", 690, 1, "18+"),
    ("Келих вина 0,15 л", "bar", 780, 1, "18+"),
    ("Гарячий шоколад", "bar", 480, 1, ""),
]

# Реальний прокат. Синопсиси й точні хронометражі — наші, не з афіш прокатників.
MOVIES = [
    dict(title="Одіссея", original="The Odyssey", genre="Епік · Пригоди", duration=170,
         age="16+", country="США", director="Крістофер Нолан", year=2026,
         synopsis="Десять років дороги додому, де кожен острів перевіряє, чи лишився цар "
                  "Ітаки собою. Знято на плівку IMAX від першого до останнього кадру.",
         accent="#d8a13a", accent_2="#1b1408", badge="IMAX 70mm",
         language="ENG · субтитри LV, RU"),
    dict(title="Людина-павук: Абсолютно новий день", original="Spider-Man: Brand New Day",
         genre="Бойовик · Фантастика", duration=145, age="12+", country="США",
         director="Дестін Деніел Креттон", year=2026,
         synopsis="Місто забуло, хто його рятував. Пітеру Паркеру доводиться доводити це "
                  "заново — і починати з нуля там, де раніше все знали напамʼять.",
         accent="#e0142c", accent_2="#1a0b13", badge="Хіт прокату",
         language="ENG · субтитри LV, RU"),
    dict(title="Астрал: За межами потойбіччя", original="Insidious: Out of the Further",
         genre="Жахи · Містика", duration=104, age="16+", country="США",
         director="Джейсон Блум (прод.)", year=2026,
         synopsis="Двері, які радили не чіпати, відчиняються з іншого боку. Цього разу "
                  "нікого не треба заманювати всередину.",
         accent="#6d4bd8", accent_2="#120b1e", badge="Прем'єра",
         language="ENG · субтитри LV, RU"),
    dict(title="Кінець Оук-Стріт", original="The End of Oak Street", genre="Драма", duration=118,
         age="16+", country="США", director="—", year=2026,
         synopsis="Вулицю зносять за три тижні. Сусіди, які двадцять років не віталися, "
                  "раптом мають що сказати одне одному.",
         accent="#3f8f7a", accent_2="#0b1714", badge="",
         language="ENG · субтитри LV, RU"),
    dict(title="Лише одна ніч", original="Only One Night", genre="Мелодрама", duration=101,
         age="16+", country="Велика Британія", director="—", year=2026,
         synopsis="Літак затримали до ранку. Двом незнайомцям дали вісім годин і жодного "
                  "приводу бути чесними — але вони спробували.",
         accent="#c9558b", accent_2="#1c0d16", badge="",
         language="ENG · субтитри LV, RU"),
    dict(title="Запрошення", original="The Invitation", genre="Трилер", duration=112, age="16+",
         country="США", director="—", year=2026,
         synopsis="Лист на цупкому папері, адреса за містом і жодного підпису. Відмовитися "
                  "було б простіше, ніж потім пояснювати, чому поїхав.",
         accent="#8c6cc4", accent_2="#140e1c", badge="",
         language="ENG · субтитри LV, RU"),
    dict(title="Вихідні у спа", original="Spa Weekend", genre="Комедія", duration=96, age="16+",
         country="США", director="—", year=2026,
         synopsis="Подарунковий сертифікат на двох, який дістався чотирьом. Халати одного "
                  "розміру, терпіння — різного.",
         accent="#4aa3c9", accent_2="#0a151c", badge="",
         language="ENG · субтитри LV, RU"),
    dict(title="Щасливі", original="Laimīgie", genre="Драма", duration=108, age="12+",
         country="Латвія", director="—", year=2026,
         synopsis="Родина з Курземе святкує ювілей, на якому кожен переконаний, що щасливий "
                  "саме він. Латвійське кіно, знято під Лієпаєю.",
         accent="#9d3b3b", accent_2="#180b0b", badge="Локальне кіно",
         language="LAT · субтитри ENG"),
    dict(title="Продавець морозива", original="The Ice Cream Seller", genre="Драма · Комедія",
         duration=99, age="12+", country="Італія", director="—", year=2026,
         synopsis="Фургончик із морозивом їздить тим самим маршрутом сорок років. Цього літа "
                  "маршрут доведеться змінити.",
         accent="#d98d3c", accent_2="#1a1108", badge="",
         language="ITA · субтитри LV, RU"),
    dict(title="Щенячий патруль: Динофільм", original="PAW Patrol: The Dino Movie",
         genre="Анімація · Сімейний", duration=88, age="0+", country="США", director="—",
         year=2026,
         synopsis="Команда знаходить сліди, яких у цьому місті не мало бути мільйони років.",
         accent="#39a0d8", accent_2="#08141c", badge="Для дітей",
         language="Дубляж LV / RU"),
    dict(title="KATSEYE: WILD HEARTS", original="KATSEYE: Wild Hearts", genre="Концерт",
         duration=112, age="12+", country="США", director="—", year=2026,
         synopsis="Тур гурту зняли на дванадцять камер і випустили в кіно на два тижні. "
                  "Гучність у залі — концертна.",
         accent="#e0559b", accent_2="#1c0a15", badge="Кіно + музика",
         language="ENG · субтитри ENG"),
    dict(title="Той, що біжить по лезу", original="Blade Runner", genre="Фантастика · Нуар",
         duration=117, age="16+", country="США", director="Рідлі Скотт", year=1982,
         synopsis="Лос-Анджелес 2019 року в уяві 1982-го. Показ відреставрованої копії — "
                  "у розкладі лише пізні сеанси.",
         accent="#4f7fd8", accent_2="#0a1020", badge="Ретро",
         language="ENG · субтитри LV, RU"),
    dict(title="Практична магія", original="Practical Magic", genre="Фентезі · Мелодрама",
         duration=104, age="12+", country="США", director="Гріффін Данн", year=1998,
         synopsis="Дві сестри, родинне прокляття і кухня, де все вирішується. Повернення "
                  "на великий екран через двадцять вісім років.",
         accent="#7a9d5a", accent_2="#0f150a", badge="Ретро",
         language="ENG · субтитри LV, RU"),
]


# Акції — вигадані, як і решта комерційних умов демо.
PROMOS = [
    dict(slug="monday", title="Понеділок — день кіно",
         subtitle="Усі квитки в класичних залах — 5,00 €",
         body="Найтихіший день тижня ми зробили найдешевшим. Ціна діє на всі "
              "сеанси в класичних залах обох кінотеатрів, без обмежень за фільмом.",
         terms="Не діє на IMAX, LUX і VIP Lounge. Місця Love — за звичайною ціною.",
         badge="Щопонеділка", accent="#e0142c", accent_2="#1a0b13", featured=1),
    dict(slug="student", title="Студентський квиток",
         subtitle="−30% зі студентським у будні до 17:00",
         body="Покажіть студентський або ISIC на касі чи контролю — і знижка ваша. "
              "Купувати можна й онлайн: знижку застосують на вході.",
         terms="Понеділок — пʼятниця, сеанси до 17:00. Один квиток на документ.",
         badge="−30%", accent="#3f8f7a", accent_2="#0b1714", featured=0),
    dict(slug="baby", title="Кіно з малюком",
         subtitle="Ранкові сеанси для батьків із немовлятами",
         body="Приглушене світло, тихіший звук і місце для візка просто в залі. "
              "Ніхто не дивиться скоса, якщо дитина плаче.",
         terms="Щосереди об 11:00 у Кінемо Alfa. Дітям до 3 років — безкоштовно.",
         badge="Щосереди", accent="#4aa3c9", accent_2="#0a151c", featured=0),
    dict(slug="birthday", title="День народження в кіно",
         subtitle="VIP-крісло імениннику — у подарунок",
         body="У день народження і три дні до та після ви дивитеся кіно з VIP-крісла "
              "безкоштовно, якщо купуєте ще хоча б один квиток на цей сеанс.",
         terms="З документом, що підтверджує дату. Один подарунок на рік.",
         badge="Подарунок", accent="#d8a13a", accent_2="#1b1408", featured=0),
    dict(slug="family", title="Родинний пакет",
         subtitle="Чотири квитки та великий попкорн — 32,00 €",
         body="Два дорослих і двоє дітей на будь-який сеанс у класичному залі, "
              "плюс великий солоний попкорн і чотири напої.",
         terms="Вихідні та свята, сеанси до 18:00. Оформлюється на касі.",
         badge="Для сімʼї", accent="#c9558b", accent_2="#1c0d16", featured=0),
    dict(slug="retro", title="Retro Tuesday",
         subtitle="Класика на великому екрані — 6,00 €",
         body="Щовівторка показуємо відреставровані копії: від «Того, що біжить по лезу» "
              "до «Практичної магії». Той самий екран, на якому вони колись і йшли.",
         terms="Тільки на сеанси з позначкою «Ретро».",
         badge="Щовівторка", accent="#4f7fd8", accent_2="#0a1020", featured=0),
    dict(slug="morning", title="Ранкова кава",
         subtitle="Лате в подарунок до сеансів до 12:00",
         body="Купуєте квиток на ранковий сеанс — забираєте каву на барі за кодом "
              "із квитка. Без додаткових умов.",
         terms="Один напій на квиток, у день сеансу.",
         badge="До 12:00", accent="#d98d3c", accent_2="#1a1108", featured=0),
]

CINEMAS = [
    dict(name="Кінемо Origo", city="Рига", address="Satekles iela 2b, Rīga, LV-1050",
         transit="Центральний вокзал — 2 хвилини пішки",
         tagline="Флагман мережі: IMAX Laser, класичний зал і VIP Lounge під одним дахом",
         # Координати — з геокодера OpenStreetMap, див. tools/geocode.py.
         lat=56.947428, lon=24.122049),
    dict(name="Кінемо Alfa", city="Рига", address="Brīvības gatve 372, Rīga, LV-1006",
         transit="ТРЦ Alfa — тролейбус 11, 18, автобус 1, 14",
         tagline="Сімейний кінотеатр на Brīvības: великий класичний зал і зал LUX",
         lat=56.982654, lon=24.203565),
]


# --------------------------------------------------------------- геометрія залів

def _rows_classic():
    rows = (
        [{"category": "econom", "count": 14} for _ in range(2)]
        + [{"category": "standard", "count": 16} for _ in range(7)]
        + [{"category": "comfort", "count": 16} for _ in range(2)]
        + [{"category": "love", "count": 6, "seat_w": 78.0, "seat_h": 34.0,
            "gap": 22.0, "offset": 16.0}]
    )
    rows[6]["accessible"] = (1, 16)
    return rows


def _rows_imax():
    rows = (
        [{"category": "econom", "count": 18} for _ in range(3)]
        + [{"category": "standard", "count": 20} for _ in range(7)]
        + [{"category": "comfort", "count": 20} for _ in range(3)]
        + [{"category": "vip", "count": 8, "seat_w": 52.0, "seat_h": 42.0,
            "gap": 24.0, "offset": 34.0}]
    )
    rows[5]["accessible"] = (1, 20)
    return rows


def _rows_vip():
    rows = [{"category": "vip", "count": 8, "seat_w": 52.0, "seat_h": 42.0, "gap": 22.0}
            for _ in range(4)]
    rows.append({"category": "love", "count": 4, "seat_w": 104.0, "seat_h": 46.0,
                 "gap": 30.0, "offset": 20.0})
    return rows


def _rows_lux():
    rows = [{"category": "comfort", "count": 10, "seat_w": 46.0, "seat_h": 38.0, "gap": 18.0}
            for _ in range(3)]
    rows += [{"category": "vip", "count": 8, "seat_w": 52.0, "seat_h": 42.0, "gap": 22.0}
             for _ in range(2)]
    rows.append({"category": "love", "count": 3, "seat_w": 104.0, "seat_h": 46.0,
                 "gap": 30.0, "offset": 18.0})
    return rows


HALLS = [
    dict(cinema=0, name="Зал 1 · IMAX Laser", kind="imax",
         tagline="262 місця, лазерна проєкція і VIP-балкон останнім рядом",
         rows=_rows_imax, view_w=1240.0, top=210.0, curve=58.0, row_gap=46.0,
         aisles=(5, 15), vip_only=0, food=0, fmt="IMAX", price=1250),
    dict(cinema=0, name="Зал 2 · Класик", kind="classic",
         tagline="178 місць: економ спереду, дивани Love в останньому ряду",
         rows=_rows_classic, view_w=1080.0, top=190.0, curve=46.0, row_gap=44.0,
         aisles=(4, 12), vip_only=0, food=0, fmt="2D", price=820),
    dict(cinema=0, name="Зал 3 · VIP Lounge", kind="vip",
         tagline="36 реклайнерів, кухня обслуговує весь зал протягом сеансу",
         rows=_rows_vip, view_w=900.0, top=200.0, curve=30.0, row_gap=66.0,
         aisles=(), vip_only=1, food=1, fmt="VIP", price=1750),
    dict(cinema=1, name="Зал 1 · Класик", kind="classic",
         tagline="178 місць, найбільший екран на Brīvības",
         rows=_rows_classic, view_w=1080.0, top=190.0, curve=46.0, row_gap=44.0,
         aisles=(4, 12), vip_only=0, food=0, fmt="2D", price=760),
    dict(cinema=1, name="Зал 2 · LUX", kind="lux",
         tagline="49 місць: комфорт, реклайнери й дивани, меню до крісла в усьому залі",
         rows=_rows_lux, view_w=940.0, top=200.0, curve=34.0, row_gap=58.0,
         aisles=(), vip_only=0, food=1, fmt="LUX", price=1420),
]


def _layout_hall(conn, hall_id, rows, view_w, top, curve, row_gap, aisles=()):
    """Розкладає ряди по дузі й записує крісла. Повертає нижню межу схеми."""
    max_y = top
    for index, row in enumerate(rows):
        count = row["count"]
        seat_w = row.get("seat_w", 34.0)
        seat_h = row.get("seat_h", 30.0)
        gap = row.get("gap", 10.0)
        aisle = row.get("aisle", 30.0)
        breaks = [a for a in aisles if 0 < a < count]

        width = count * seat_w + (count - 1) * gap + len(breaks) * aisle
        start_x = (view_w - width) / 2.0
        base_y = top + index * row_gap + row.get("offset", 0.0)

        x = start_x
        for seat_no in range(1, count + 1):
            if seat_no - 1 in breaks:
                x += aisle
            centre = x + seat_w / 2.0
            dx = (centre - view_w / 2.0) / (view_w / 2.0)
            y = base_y + curve * dx * dx
            category = row["category"]
            if seat_no in row.get("accessible", ()):  # крайні місця під візок
                category = "accessible"
            conn.execute(
                "INSERT INTO seats (hall_id, row_no, row_label, seat_no, category, x, y, w, h)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (hall_id, index + 1, row.get("label", ROW_LABELS[index]), seat_no,
                 category, round(x, 1), round(y, 1), seat_w, seat_h),
            )
            max_y = max(max_y, y + seat_h)
            x += seat_w + gap
    return max_y


# ------------------------------------------------------------------ розклад

# Час сеансів і націнка (у центах) для кожного залу. Пізні сеанси дорожчі.
SLOTS = {
    "imax": [("11:00", -150), ("14:30", 0), ("18:00", 120), ("21:30", 60)],
    "classic": [("10:20", -140), ("13:10", -60), ("16:00", 0), ("18:50", 80), ("21:40", 40)],
    "vip": [("13:30", -150), ("17:00", 0), ("20:30", 130)],
    "lux": [("12:40", -120), ("16:20", 0), ("19:40", 110), ("22:20", 20)],
}

# Які фільми йдуть у якому типі залу (індекси в MOVIES).
POOLS = {
    "imax": [0, 1, 10, 9, 0, 1],
    "classic": [1, 2, 3, 4, 6, 8, 9, 5, 2, 1, 7, 3],
    "vip": [0, 4, 5, 7, 3, 4],
    "lux": [0, 1, 11, 12, 4, 7, 1, 11],
}

DAYS_AHEAD = 5


def _showtimes(conn, movie_ids, halls):
    """Сеанси вигадані: рівний сітковий розклад на кілька днів уперед."""
    today = date.today()
    now = datetime.now()
    for hall_id, spec in halls:
        slots = SLOTS[spec["kind"]]
        pool = POOLS[spec["kind"]]
        for day in range(DAYS_AHEAD):
            current = today + timedelta(days=day)
            for index, (clock, delta) in enumerate(slots):
                starts = f"{current.isoformat()} {clock}"
                if datetime.strptime(starts, "%Y-%m-%d %H:%M") <= now:
                    continue  # сеанс, що вже почався, в афішу не потрапляє
                if conn.execute("SELECT 1 FROM showtimes WHERE hall_id=? AND starts_at=?",
                                (hall_id, starts)).fetchone():
                    continue
                movie = MOVIES[pool[(day * len(slots) + index) % len(pool)]]
                fmt = spec["fmt"]
                if movie["genre"].startswith("Анімація") and fmt == "2D":
                    fmt = "3D"
                conn.execute(
                    "INSERT INTO showtimes (movie_id, hall_id, starts_at, format, language,"
                    " base_price) VALUES (?,?,?,?,?,?)",
                    (movie_ids[MOVIES.index(movie)], hall_id, starts, fmt, movie["language"],
                     spec["price"] + delta),
                )


# --------------------------------------------------------------------- сівба

def ensure_promos() -> None:
    """Акції можуть додатися до вже засіяної бази — доливаємо, чого бракує."""
    known = {row["slug"] for row in db.query("SELECT slug FROM promos")}
    missing = [(index, p) for index, p in enumerate(PROMOS) if p["slug"] not in known]
    if not missing:
        return
    with db.write_tx() as conn:
        conn.executemany(
            "INSERT INTO promos (slug, title, subtitle, body, terms, badge, accent,"
            " accent_2, featured, sort) VALUES (?,?,?,?,?,?,?,?,?,?)",
            [(p["slug"], p["title"], p["subtitle"], p["body"], p["terms"], p["badge"],
              p["accent"], p["accent_2"], p["featured"], index) for index, p in missing])


def ensure_seeded() -> None:
    db.init_db()
    if db.query_one("SELECT 1 FROM halls LIMIT 1"):
        ensure_promos()
        refresh_schedule()
        return

    with db.write_tx() as conn:
        conn.executemany(
            "INSERT INTO seat_categories (code, title, multiplier, capacity, food_service, note)"
            " VALUES (?,?,?,?,?,?)", CATEGORIES)
        conn.executemany(
            "INSERT INTO menu_items (name, section, price, vip_only, note, sort)"
            " VALUES (?,?,?,?,?,?)",
            [(*item, index) for index, item in enumerate(MENU)])
        conn.executemany(
            "INSERT INTO promos (slug, title, subtitle, body, terms, badge, accent,"
            " accent_2, featured, sort) VALUES (?,?,?,?,?,?,?,?,?,?)",
            [(p["slug"], p["title"], p["subtitle"], p["body"], p["terms"], p["badge"],
              p["accent"], p["accent_2"], p["featured"], index)
             for index, p in enumerate(PROMOS)])

        movie_ids = [
            conn.execute(
                "INSERT INTO movies (title, original_title, genre, duration_min, age_rating,"
                " country, director, year, synopsis, accent, accent_2, status, badge, sort)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (m["title"], m["original"], m["genre"], m["duration"], m["age"], m["country"],
                 m["director"], m["year"], m["synopsis"], m["accent"], m["accent_2"],
                 "now", m["badge"], index)).lastrowid
            for index, m in enumerate(MOVIES)
        ]

        cinema_ids = [
            conn.execute(
                "INSERT INTO cinemas (name, city, address, transit, tagline, lat, lon, sort)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (c["name"], c["city"], c["address"], c["transit"], c["tagline"],
                 c["lat"], c["lon"], index)).lastrowid
            for index, c in enumerate(CINEMAS)
        ]

        halls = []
        for spec in HALLS:
            hall_id = conn.execute(
                "INSERT INTO halls (cinema_id, name, kind, tagline, vip_only, food_service,"
                " view_w, view_h, screen_curve) VALUES (?,?,?,?,?,?,?,?,?)",
                (cinema_ids[spec["cinema"]], spec["name"], spec["kind"], spec["tagline"],
                 spec["vip_only"], spec["food"], spec["view_w"], 700.0,
                 spec["curve"])).lastrowid
            bottom = _layout_hall(conn, hall_id, spec["rows"](), spec["view_w"],
                                  spec["top"], spec["curve"], spec["row_gap"], spec["aisles"])
            conn.execute("UPDATE halls SET view_h=? WHERE id=?",
                         (round(bottom + 60, 1), hall_id))
            halls.append((hall_id, spec))

        _showtimes(conn, movie_ids, halls)


def refresh_schedule() -> None:
    """Демо має лишатися живим і завтра: доганяємо афішу, чистимо минуле."""
    movie_ids = [row["id"] for row in db.query(
        "SELECT id FROM movies WHERE status = 'now' ORDER BY sort, id")]
    hall_rows = db.query("SELECT id, kind FROM halls ORDER BY id")
    if len(movie_ids) < len(MOVIES) or len(hall_rows) < len(HALLS):
        return
    halls = [(row["id"], spec) for row, spec in zip(hall_rows, HALLS)]
    with db.write_tx() as conn:
        conn.execute(
            "DELETE FROM showtimes WHERE starts_at < ?"
            " AND id NOT IN (SELECT showtime_id FROM bookings)",
            (datetime.now().strftime("%Y-%m-%d %H:%M"),))
        _showtimes(conn, movie_ids, halls)
