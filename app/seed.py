"""Демо-дані: зали, геометрія крісел, афіша, меню.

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
    ("Попкорн солоний, M", "snacks", 85, 0, ""),
    ("Попкорн карамельний, L", "snacks", 125, 0, ""),
    ("Начос із сирним соусом", "snacks", 145, 0, ""),
    ("Кола 0,5 л", "drinks", 65, 0, ""),
    ("Домашній лимонад", "drinks", 80, 0, "Мʼята й лайм"),
    ("Вода без газу 0,5 л", "drinks", 40, 0, ""),
    ("Брускета з лососем", "hot", 210, 1, "Подають за 15 хв до сеансу"),
    ("Паста карбонара", "hot", 285, 1, "Гаряче, у термобоксі"),
    ("Сирна тарілка", "hot", 260, 1, "На двох"),
    ("Просекко 0,2 л", "bar", 220, 1, "18+"),
    ("Крафтове пиво 0,33 л", "bar", 165, 1, "18+"),
    ("Гарячий шоколад", "bar", 95, 1, ""),
]

MOVIES = [
    ("Північне сяйво", "Драма · Фентезі", 128, "12+",
     "Картографка вирушає на північ шукати брата і знаходить місто, якого немає на жодній мапі.",
     "#7aa2ff"),
    ("Квантовий сад", "Наукова фантастика", 141, "12+",
     "Ботанік вирощує рослину, яка цвіте одночасно в кількох варіантах майбутнього.",
     "#5fd4b1"),
    ("Тиша над водою", "Драма", 112, "16+",
     "Доглядач шлюзу переховує незнайомця, поки річка піднімається все вище.",
     "#e0a458"),
    ("Кава на двох", "Романтична комедія", 96, "12+",
     "Двоє власників кавʼярень на одній вулиці оголошують війну і програють її одне одному.",
     "#f28ab2"),
    ("Останній трамвай", "Трилер", 118, "16+",
     "Нічний маршрут №7 щоразу привозить на кінцеву на одного пасажира більше.",
     "#b48ef0"),
    ("Крила для Марка", "Анімація · Сімейний", 88, "0+",
     "Хлопчик будує планер із того, що знайшов на горищі, і вчить літати цілий двір.",
     "#7fd1f5"),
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


def _halls(conn):
    """Три зали з різним характером: класика, чистий VIP і великий IMAX."""
    halls = []

    # --- Зал 1: класичний, економ спереду, дивани позаду ---
    rows = (
        [{"category": "econom", "count": 14} for _ in range(2)]
        + [{"category": "standard", "count": 16} for _ in range(7)]
        + [{"category": "comfort", "count": 16} for _ in range(2)]
        + [{"category": "love", "count": 6, "seat_w": 78.0, "seat_h": 34.0,
            "gap": 22.0, "offset": 16.0}]
    )
    rows[6]["accessible"] = (1, 16)
    view_w = 1080.0
    hall_id = conn.execute(
        "INSERT INTO halls (name, kind, tagline, vip_only, food_service, view_w, view_h, screen_curve)"
        " VALUES (?,?,?,?,?,?,?,?)",
        ("Зал 1 · Класик", "classic",
         "12 рядів, дивани Love в останньому ряду", 0, 0, view_w, 700.0, 46.0),
    ).lastrowid
    bottom = _layout_hall(conn, hall_id, rows, view_w, top=190.0, curve=46.0,
                          row_gap=44.0, aisles=(4, 12))
    conn.execute("UPDATE halls SET view_h=? WHERE id=?", (round(bottom + 60, 1), hall_id))
    halls.append(hall_id)

    # --- Зал 2: тільки VIP, кухня обслуговує весь зал ---
    rows = [{"category": "vip", "count": 8, "seat_w": 52.0, "seat_h": 42.0, "gap": 22.0}
            for _ in range(4)]
    rows.append({"category": "love", "count": 4, "seat_w": 104.0, "seat_h": 46.0,
                 "gap": 30.0, "offset": 20.0})
    view_w = 900.0
    hall_id = conn.execute(
        "INSERT INTO halls (name, kind, tagline, vip_only, food_service, view_w, view_h, screen_curve)"
        " VALUES (?,?,?,?,?,?,?,?)",
        ("Зал 2 · VIP Lounge", "vip",
         "36 місць, реклайнери, кухня працює весь сеанс", 1, 1, view_w, 620.0, 30.0),
    ).lastrowid
    bottom = _layout_hall(conn, hall_id, rows, view_w, top=200.0, curve=30.0, row_gap=66.0)
    conn.execute("UPDATE halls SET view_h=? WHERE id=?", (round(bottom + 60, 1), hall_id))
    halls.append(hall_id)

    # --- Зал 3: великий IMAX з VIP-балконом останнім рядом ---
    rows = (
        [{"category": "econom", "count": 18} for _ in range(3)]
        + [{"category": "standard", "count": 20} for _ in range(7)]
        + [{"category": "comfort", "count": 20} for _ in range(3)]
        + [{"category": "vip", "count": 8, "seat_w": 52.0, "seat_h": 42.0,
            "gap": 24.0, "offset": 34.0}]
    )
    rows[5]["accessible"] = (1, 20)
    view_w = 1240.0
    hall_id = conn.execute(
        "INSERT INTO halls (name, kind, tagline, vip_only, food_service, view_w, view_h, screen_curve)"
        " VALUES (?,?,?,?,?,?,?,?)",
        ("Зал 3 · IMAX Grand", "imax",
         "262 місця і VIP-балкон останнім рядом", 0, 0, view_w, 900.0, 58.0),
    ).lastrowid
    bottom = _layout_hall(conn, hall_id, rows, view_w, top=210.0, curve=58.0,
                          row_gap=46.0, aisles=(5, 15))
    conn.execute("UPDATE halls SET view_h=? WHERE id=?", (round(bottom + 60, 1), hall_id))
    halls.append(hall_id)

    return halls


# зал, час, формат, базова ціна, фільм на кожен із чотирьох днів
SCHEDULE = [
    ("classic", "10:30", "2D", 160, [0, 3, 5, 2]),
    ("classic", "14:00", "2D", 190, [3, 5, 0, 4]),
    ("classic", "17:20", "2D", 220, [4, 0, 2, 1]),
    ("classic", "20:40", "2D", 240, [1, 4, 3, 0]),
    ("vip", "13:00", "2D", 430, [0, 1, 4, 3]),
    ("vip", "19:30", "2D", 520, [3, 0, 1, 4]),
    ("imax", "11:00", "3D", 250, [5, 2, 5, 2]),
    ("imax", "15:30", "IMAX", 300, [1, 4, 2, 5]),
    ("imax", "19:00", "IMAX", 340, [2, 1, 4, 1]),
    ("imax", "22:10", "IMAX", 300, [4, 2, 1, 3]),
]


def _showtimes(conn, movie_ids, hall_ids, days=4, skip_before=None):
    by_kind = dict(zip(("classic", "vip", "imax"), hall_ids))
    today = date.today()
    now = datetime.now()
    for day in range(days):
        current = today + timedelta(days=day)
        if skip_before and current < skip_before:
            continue
        for kind, clock, fmt, price, movie_plan in SCHEDULE:
            starts = f"{current.isoformat()} {clock}"
            if datetime.strptime(starts, "%Y-%m-%d %H:%M") <= now:
                continue  # сеанс, що вже почався, в афішу не потрапляє
            if conn.execute(
                "SELECT 1 FROM showtimes WHERE hall_id=? AND starts_at=?",
                (by_kind[kind], starts),
            ).fetchone():
                continue
            conn.execute(
                "INSERT INTO showtimes (movie_id, hall_id, starts_at, format, base_price)"
                " VALUES (?,?,?,?,?)",
                (movie_ids[movie_plan[day % len(movie_plan)]], by_kind[kind], starts, fmt, price),
            )


def ensure_seeded() -> None:
    db.init_db()
    if db.query_one("SELECT 1 FROM halls LIMIT 1"):
        refresh_schedule()
        return
    with db.write_tx() as conn:
        conn.executemany(
            "INSERT INTO seat_categories (code, title, multiplier, capacity, food_service, note)"
            " VALUES (?,?,?,?,?,?)", CATEGORIES)
        conn.executemany(
            "INSERT INTO menu_items (name, section, price, vip_only, note) VALUES (?,?,?,?,?)", MENU)
        movie_ids = [
            conn.execute(
                "INSERT INTO movies (title, genre, duration_min, age_rating, synopsis, accent)"
                " VALUES (?,?,?,?,?,?)", movie).lastrowid
            for movie in MOVIES
        ]
        _showtimes(conn, movie_ids, _halls(conn))


def refresh_schedule() -> None:
    """Демо має лишатися живим і завтра: доганяємо афішу, якщо вона застаріла."""
    movie_ids = [row["id"] for row in db.query("SELECT id FROM movies ORDER BY id")]
    hall_ids = [row["id"] for row in db.query("SELECT id FROM halls ORDER BY id")]
    if len(movie_ids) < len(MOVIES) or len(hall_ids) < 3:
        return
    with db.write_tx() as conn:
        # сеанси, що минули й нікому не продані, прибираємо
        conn.execute(
            "DELETE FROM showtimes WHERE starts_at < ?"
            " AND id NOT IN (SELECT showtime_id FROM bookings)",
            (datetime.now().strftime("%Y-%m-%d %H:%M"),))
        _showtimes(conn, movie_ids, hall_ids[:3])
