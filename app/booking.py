"""Ядро: утримання місць, гонки, прострочення, викуп, замовлення до крісла.

Правила, які тут тримаються:

* одне місце сеансу — одне активне утримання (UNIQUE у таблиці holds);
* продане місце не можна ні утримати, ні продати вдруге (UNIQUE у booking_seats);
* утримання живе 10 хвилин від першого вибраного місця; додавання ще одного
  місця дедлайн не подовжує — інакше кошик можна тримати вічно;
* перевірка «вільне?» і запис утримання відбуваються в одній транзакції
  BEGIN IMMEDIATE, тож двоє одночасних клієнтів не можуть обидва виграти.

Їжу та напої замовляють уже після покупки — у «Моїх квитках», до конкретного
крісла, і тільки якщо це крісло обслуговують.
"""

import hashlib
import secrets
from datetime import date, datetime, timedelta

from . import db, events

HOLD_TTL_SECONDS = 600          # 10 хвилин
RIVAL_TTL_SECONDS = 90          # скільки тримає місце демо-суперник
MAX_SEATS_PER_SESSION = 8
ORDER_CLOSES_BEFORE_END = 15    # за скільки хвилин до кінця сеансу кухня закривається

FOOD_CATEGORIES = ("comfort", "love", "vip")
VIP_CATEGORIES = ("vip", "love")


class BookingError(Exception):
    def __init__(self, code: str, message: str, extra: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.extra = extra or {}


def session_hash(token: str) -> str:
    """Публічний, необоротний ідентифікатор сеансу для трансляції подій."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:12]


def price_of(base_price: int, multiplier: float) -> int:
    """Ціна в євроцентах, округлена до 50 центів — як у справжній касі."""
    return int(round(base_price * multiplier / 50.0)) * 50


def _local_now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


# ---------------------------------------------------------------- прострочення

def _purge_expired(conn, now: str):
    """Знімає прострочені утримання. Викликати лише всередині write_tx."""
    rows = conn.execute(
        "SELECT showtime_id, seat_id, session_token FROM holds WHERE expires_at <= ?",
        (now,),
    ).fetchall()
    if rows:
        conn.execute("DELETE FROM holds WHERE expires_at <= ?", (now,))
    return rows


def _announce_freed(rows) -> None:
    by_showtime: dict[int, list[dict]] = {}
    for row in rows:
        by_showtime.setdefault(row["showtime_id"], []).append(
            {"seat": row["seat_id"], "state": "free",
             "by": session_hash(row["session_token"]), "reason": "expired"})
    for showtime_id, changes in by_showtime.items():
        events.publish_seats(showtime_id, changes)


def sweep_expired() -> int:
    """Фоновий двірник. Повертає, скільки місць звільнив."""
    with db.write_tx() as conn:
        freed = _purge_expired(conn, db.now_ts())
    _announce_freed(freed)
    return len(freed)


# --------------------------------------------------------------------- афіша

SHOWTIME_COLUMNS = (
    "SELECT st.id, st.starts_at, st.format, st.language, st.base_price,"
    "       st.movie_id, st.hall_id,"
    "       h.name AS hall_name, h.kind AS hall_kind, h.vip_only, h.food_service,"
    "       h.cinema_id, c.name AS cinema_name, c.city,"
    "       (SELECT COUNT(*) FROM seats s WHERE s.hall_id = h.id) AS seats_total,"
    "       (SELECT COUNT(*) FROM booking_seats b WHERE b.showtime_id = st.id) AS seats_sold,"
    "       (SELECT COUNT(*) FROM holds hd WHERE hd.showtime_id = st.id"
    "        AND hd.expires_at > ?) AS seats_held"
    " FROM showtimes st"
    " JOIN halls h ON h.id = st.hall_id"
    " JOIN cinemas c ON c.id = h.cinema_id"
)


def cinemas() -> list[dict]:
    return [dict(row) for row in db.query(
        "SELECT c.*, (SELECT COUNT(*) FROM halls h WHERE h.cinema_id = c.id) AS halls,"
        "       (SELECT COUNT(*) FROM seats s JOIN halls h ON h.id = s.hall_id"
        "        WHERE h.cinema_id = c.id) AS seats"
        " FROM cinemas c ORDER BY c.sort, c.id")]


def halls_of(cinema_id: int) -> list[dict]:
    return [dict(row) for row in db.query(
        "SELECT h.id, h.name, h.kind, h.tagline, h.vip_only, h.food_service,"
        "       (SELECT COUNT(*) FROM seats s WHERE s.hall_id = h.id) AS seats"
        " FROM halls h WHERE h.cinema_id = ? ORDER BY h.id", (cinema_id,))]


LANGS = ("uk", "ru", "en", "lv")


def _titles(lang: str | None) -> dict[int, dict]:
    """Назви й описи фільмів обраною мовою. Українська — це вже база."""
    if not lang or lang == "uk" or lang not in LANGS:
        return {}
    return {row["movie_id"]: row for row in db.query(
        "SELECT movie_id, title, synopsis FROM movie_i18n WHERE lang = ?", (lang,))}


def _localise(items: list[dict], lang: str | None, key: str = "id") -> list[dict]:
    table = _titles(lang)
    if not table:
        return items
    for item in items:
        row = table.get(item.get(key))
        if not row:
            continue
        if row["title"]:
            item["title"] = row["title"]
        elif lang == "en" and item.get("original_title"):
            # TMDB не дублює англійську назву в перекладах — вона й є оригінальною.
            item["title"] = item["original_title"]
        if row["synopsis"]:
            item["synopsis"] = row["synopsis"]
    return items


def movies() -> list[dict]:
    return [dict(row) for row in db.query(
        "SELECT * FROM movies WHERE status = 'now' ORDER BY sort, id")]


def soon(lang: str | None = None) -> list[dict]:
    """Прем'єри, яких ще немає в розкладі."""
    return _localise([dict(row) for row in db.query(
        "SELECT * FROM movies WHERE status = 'soon' AND release_date >= ?"
        " ORDER BY release_date, sort", (date.today().isoformat(),))], lang)


def list_upcoming_ids() -> list[int]:
    """Скільки сеансів попереду — найдешевша перевірка, що база жива."""
    return [row["id"] for row in db.query(
        "SELECT id FROM showtimes WHERE starts_at >= ?", (_local_now(),))]


def promos() -> list[dict]:
    return [dict(row) for row in db.query("SELECT * FROM promos ORDER BY sort, id")]


def promo(slug: str) -> dict:
    row = db.query_one("SELECT * FROM promos WHERE slug = ?", (slug,))
    if row is None:
        raise BookingError("not_found", "Такої акції немає")
    return dict(row)


def afisha(cinema_id: int | None = None, lang: str | None = None) -> dict:
    params: list = [db.now_ts(), _local_now()]
    sql = SHOWTIME_COLUMNS + " WHERE st.starts_at >= ?"
    if cinema_id:
        sql += " AND h.cinema_id = ?"
        params.append(cinema_id)
    sql += " ORDER BY st.starts_at, h.cinema_id, h.id"

    shows = [dict(row) for row in db.query(sql, tuple(params))]
    shown = {show["movie_id"] for show in shows}
    return {
        "cinemas": cinemas(),
        "movies": _localise(
            [movie for movie in movies() if movie["id"] in shown], lang),
        "showtimes": shows,
        "categories": categories(),
        "soon": _localise(soon()[:6], lang),
        "promos": promos(),
    }


def movie_page(movie_id: int, cinema_id: int | None = None,
               lang: str | None = None) -> dict:
    movie = db.query_one("SELECT * FROM movies WHERE id = ?", (movie_id,))
    if movie is None:
        raise BookingError("not_found", "Такого фільму немає в афіші")
    params: list = [db.now_ts(), _local_now(), movie_id]
    sql = SHOWTIME_COLUMNS + " WHERE st.starts_at >= ? AND st.movie_id = ?"
    if cinema_id:
        sql += " AND h.cinema_id = ?"
        params.append(cinema_id)
    sql += " ORDER BY st.starts_at"
    return {
        "movie": _localise([dict(movie)], lang)[0],
        "showtimes": [dict(row) for row in db.query(sql, tuple(params))],
        "cinemas": cinemas(),
    }


def _showtime_row(showtime_id: int):
    row = db.query_one(
        "SELECT st.*, m.title, m.original_title, m.genre, m.duration_min, m.age_rating,"
        "       m.synopsis, m.accent, m.accent_2, m.director, m.year,"
        "       h.name AS hall_name, h.kind AS hall_kind, h.tagline, h.vip_only,"
        "       h.food_service AS hall_food_service, h.view_w, h.view_h, h.screen_curve,"
        "       h.cinema_id, c.name AS cinema_name, c.address, c.city"
        " FROM showtimes st"
        " JOIN movies m ON m.id = st.movie_id"
        " JOIN halls h ON h.id = st.hall_id"
        " JOIN cinemas c ON c.id = h.cinema_id"
        " WHERE st.id = ?",
        (showtime_id,),
    )
    if row is None:
        raise BookingError("not_found", "Такого сеансу немає")
    return row


def _one_title(movie_id: int, fallback: str, lang: str | None,
               original: str = "") -> str:
    row = _titles(lang).get(movie_id)
    if row and row["title"]:
        return row["title"]
    if row and lang == "en" and original:
        return original
    return fallback


def categories() -> list[dict]:
    return [dict(row) for row in db.query(
        "SELECT code, title, multiplier, capacity, food_service, note FROM seat_categories")]


def menu_items() -> list[dict]:
    return [dict(row) for row in db.query(
        "SELECT id, name, section, price, vip_only, note FROM menu_items ORDER BY sort, id")]


def seat_map(showtime_id: int, token: str, lang: str | None = None) -> dict:
    show = _showtime_row(showtime_id)
    now = db.now_ts()

    sold = {row["seat_id"] for row in db.query(
        "SELECT seat_id FROM booking_seats WHERE showtime_id = ?", (showtime_id,))}
    held = {
        row["seat_id"]: (row["session_token"], row["expires_at"])
        for row in db.query(
            "SELECT seat_id, session_token, expires_at FROM holds"
            " WHERE showtime_id = ? AND expires_at > ?", (showtime_id, now))
    }

    seats = []
    mine = []
    for row in db.query(
        "SELECT s.id, s.row_no, s.row_label, s.seat_no, s.category, s.x, s.y, s.w, s.h,"
        "       c.multiplier, c.capacity, c.food_service"
        " FROM seats s JOIN seat_categories c ON c.code = s.category"
        " WHERE s.hall_id = ? ORDER BY s.row_no, s.seat_no",
        (show["hall_id"],),
    ):
        seat_id = row["id"]
        if seat_id in sold:
            state = "sold"
        elif seat_id in held:
            state = "mine" if held[seat_id][0] == token else "held"
        else:
            state = "free"
        if state == "mine":
            mine.append(seat_id)
        seats.append({
            "id": seat_id,
            "row": row["row_no"],
            "row_label": row["row_label"],
            "seat_no": row["seat_no"],
            "category": row["category"],
            "capacity": row["capacity"],
            "food": bool(row["food_service"] or show["hall_food_service"]),
            "x": row["x"], "y": row["y"], "w": row["w"], "h": row["h"],
            "price": price_of(show["base_price"], row["multiplier"]),
            "state": state,
        })

    return {
        "showtime": {
            "id": show["id"],
            "starts_at": show["starts_at"],
            "format": show["format"],
            "language": show["language"],
            "base_price": show["base_price"],
            "movie_id": show["movie_id"],
            "title": _one_title(show["movie_id"], show["title"], lang,
                                show["original_title"]),
            "original_title": show["original_title"],
            "genre": show["genre"],
            "duration_min": show["duration_min"],
            "age_rating": show["age_rating"],
            "synopsis": show["synopsis"],
            "accent": show["accent"],
            "accent_2": show["accent_2"],
        },
        "hall": {
            "id": show["hall_id"],
            "name": show["hall_name"],
            "kind": show["hall_kind"],
            "tagline": show["tagline"],
            "vip_only": bool(show["vip_only"]),
            "food_service": bool(show["hall_food_service"]),
            "view_w": show["view_w"],
            "view_h": show["view_h"],
            "screen_curve": show["screen_curve"],
        },
        "cinema": {
            "id": show["cinema_id"],
            "name": show["cinema_name"],
            "address": show["address"],
            "city": show["city"],
        },
        "seats": seats,
        "categories": categories(),
        "selection": {"seats": mine},
        "session": session_hash(token),
        "server_time": now,
        "hold_ttl": HOLD_TTL_SECONDS,
        "max_seats": MAX_SEATS_PER_SESSION,
    }


# ------------------------------------------------------------------ утримання

def hold_seats(showtime_id: int, seat_ids: list[int], token: str) -> dict:
    show = _showtime_row(showtime_id)
    if show["starts_at"] <= _local_now():
        raise BookingError("started", "Сеанс уже почався")

    taken: list[int] = []
    rejected: list[dict] = []

    with db.write_tx() as conn:
        now = db.now_ts()
        freed = _purge_expired(conn, now)

        current = conn.execute(
            "SELECT COUNT(*) AS n, MIN(expires_at) AS deadline FROM holds"
            " WHERE showtime_id = ? AND session_token = ?",
            (showtime_id, token),
        ).fetchone()
        held_count = current["n"]
        # Дедлайн ставиться один раз на весь вибір і не подовжується.
        deadline = current["deadline"] or db.in_seconds(HOLD_TTL_SECONDS)

        for seat_id in seat_ids:
            seat = conn.execute(
                "SELECT s.id FROM seats s WHERE s.id = ? AND s.hall_id = ?",
                (seat_id, show["hall_id"])).fetchone()
            if seat is None:
                rejected.append({"seat": seat_id, "reason": "unknown"})
                continue

            owner = conn.execute(
                "SELECT session_token FROM holds WHERE showtime_id = ? AND seat_id = ?",
                (showtime_id, seat_id)).fetchone()
            if owner is not None:
                if owner["session_token"] != token:
                    rejected.append({"seat": seat_id, "reason": "held"})
                continue  # своє утримання просто лишаємо як є

            if conn.execute(
                "SELECT 1 FROM booking_seats WHERE showtime_id = ? AND seat_id = ?",
                (showtime_id, seat_id)).fetchone():
                rejected.append({"seat": seat_id, "reason": "sold"})
                continue

            if held_count >= MAX_SEATS_PER_SESSION:
                rejected.append({"seat": seat_id, "reason": "limit"})
                continue

            conn.execute(
                "INSERT INTO holds (showtime_id, seat_id, session_token, created_at, expires_at)"
                " VALUES (?,?,?,?,?)",
                (showtime_id, seat_id, token, now, deadline))
            held_count += 1
            taken.append(seat_id)

    _announce_freed(freed)
    if taken:
        events.publish_seats(showtime_id, [
            {"seat": seat_id, "state": "held", "by": session_hash(token)} for seat_id in taken])

    return {
        "held": taken,
        "rejected": rejected,
        "selection": _selection(showtime_id, token),
        "server_time": db.now_ts(),
    }


def release_seats(showtime_id: int, seat_ids: list[int], token: str) -> dict:
    released: list[int] = []
    with db.write_tx() as conn:
        freed = _purge_expired(conn, db.now_ts())
        for seat_id in seat_ids:
            changed = conn.execute(
                "DELETE FROM holds WHERE showtime_id = ? AND seat_id = ? AND session_token = ?",
                (showtime_id, seat_id, token)).rowcount
            if changed:
                released.append(seat_id)

    _announce_freed(freed)
    if released:
        events.publish_seats(showtime_id, [
            {"seat": seat_id, "state": "free", "by": session_hash(token), "reason": "released"}
            for seat_id in released])

    return {
        "released": released,
        "selection": _selection(showtime_id, token),
        "server_time": db.now_ts(),
    }


def _selection(showtime_id: int, token: str) -> dict:
    rows = db.query(
        "SELECT h.seat_id, h.expires_at, s.row_label, s.seat_no, s.category, c.multiplier,"
        "       c.capacity, c.food_service"
        " FROM holds h"
        " JOIN seats s ON s.id = h.seat_id"
        " JOIN seat_categories c ON c.code = s.category"
        " WHERE h.showtime_id = ? AND h.session_token = ? AND h.expires_at > ?"
        " ORDER BY s.row_no, s.seat_no",
        (showtime_id, token, db.now_ts()))
    if not rows:
        return {"seats": [], "expires_at": None, "total": 0}
    show = _showtime_row(showtime_id)
    seats = [{
        "id": row["seat_id"],
        "label": f"{row['row_label']}{row['seat_no']}",
        "category": row["category"],
        "capacity": row["capacity"],
        "food": bool(row["food_service"] or show["hall_food_service"]),
        "price": price_of(show["base_price"], row["multiplier"]),
    } for row in rows]
    return {
        "seats": seats,
        "expires_at": min(row["expires_at"] for row in rows),
        "total": sum(seat["price"] for seat in seats),
    }


def selection(showtime_id: int, token: str) -> dict:
    data = _selection(showtime_id, token)
    data["server_time"] = db.now_ts()
    return data


def extend_hold(showtime_id: int, token: str) -> dict:
    """Одноразове продовження на повний строк — коли людина справді ще тут."""
    with db.write_tx() as conn:
        freed = _purge_expired(conn, db.now_ts())
        if not conn.execute(
            "SELECT COUNT(*) AS n FROM holds WHERE showtime_id = ? AND session_token = ?",
            (showtime_id, token)).fetchone()["n"]:
            raise BookingError("hold_expired", "Час вибору вичерпано, оберіть місця знову")
        conn.execute(
            "UPDATE holds SET expires_at = ? WHERE showtime_id = ? AND session_token = ?",
            (db.in_seconds(HOLD_TTL_SECONDS), showtime_id, token))
    _announce_freed(freed)
    return selection(showtime_id, token)


# ---------------------------------------------------------------------- викуп

def _new_code(conn) -> str:
    while True:
        code = "KN-" + secrets.token_hex(3).upper()
        if not conn.execute("SELECT 1 FROM bookings WHERE code = ?", (code,)).fetchone():
            return code


def confirm(showtime_id: int, token: str, customer: dict) -> dict:
    name = (customer.get("name") or "").strip()
    email = (customer.get("email") or "").strip()
    phone = (customer.get("phone") or "").strip()
    if len(name) < 2:
        raise BookingError("bad_name", "Вкажіть імʼя")
    if "@" not in email or "." not in email.split("@")[-1]:
        raise BookingError("bad_email", "Вкажіть коректну пошту")

    show = _showtime_row(showtime_id)

    with db.write_tx() as conn:
        now = db.now_ts()
        freed = _purge_expired(conn, now)

        holds = conn.execute(
            "SELECT h.seat_id, c.multiplier FROM holds h"
            " JOIN seats s ON s.id = h.seat_id"
            " JOIN seat_categories c ON c.code = s.category"
            " WHERE h.showtime_id = ? AND h.session_token = ?"
            " ORDER BY s.row_no, s.seat_no",
            (showtime_id, token)).fetchall()
        if not holds:
            raise BookingError("hold_expired",
                               "Час утримання вийшов — місця повернулися в зал")

        seat_prices = {row["seat_id"]: price_of(show["base_price"], row["multiplier"])
                       for row in holds}
        code = _new_code(conn)
        booking_id = conn.execute(
            "INSERT INTO bookings (code, showtime_id, session_token, customer_name,"
            " customer_email, customer_phone, seats_total, status, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (code, showtime_id, token, name, email, phone, sum(seat_prices.values()),
             "paid", now)).lastrowid

        try:
            conn.executemany(
                "INSERT INTO booking_seats (booking_id, showtime_id, seat_id, price)"
                " VALUES (?,?,?,?)",
                [(booking_id, showtime_id, seat_id, price)
                 for seat_id, price in seat_prices.items()])
        except db.sqlite3.IntegrityError:
            # Місце встигли продати між нашим утриманням і викупом — такого
            # статися не мало б, але UNIQUE тут саме для цього.
            raise BookingError("seat_taken", "Одне з місць щойно викупили. Оберіть інше")

        conn.execute("DELETE FROM holds WHERE showtime_id = ? AND session_token = ?",
                     (showtime_id, token))

    _announce_freed(freed)
    events.publish_seats(showtime_id, [
        {"seat": seat_id, "state": "sold", "by": session_hash(token)} for seat_id in seat_prices])

    return ticket(code)


# --------------------------------------------------------------------- квитки

def _booking_row(code: str):
    booking = db.query_one(
        "SELECT b.*, st.starts_at, st.format, st.language, st.movie_id,"
        "       m.title, m.original_title, m.genre, m.duration_min, m.age_rating,"
        "       m.accent, m.accent_2, m.poster_url, m.year,"
        "       h.id AS hall_id, h.name AS hall_name, h.kind AS hall_kind, h.vip_only,"
        "       h.food_service AS hall_food_service,"
        "       c.id AS cinema_id, c.name AS cinema_name, c.address, c.city"
        " FROM bookings b"
        " JOIN showtimes st ON st.id = b.showtime_id"
        " JOIN movies m ON m.id = st.movie_id"
        " JOIN halls h ON h.id = st.hall_id"
        " JOIN cinemas c ON c.id = h.cinema_id"
        " WHERE b.code = ?", (code,))
    if booking is None:
        raise BookingError("not_found", "Бронювання не знайдено")
    return booking


def _order_deadline(booking) -> datetime:
    """Кухня приймає замовлення майже до кінця сеансу, але не після нього."""
    starts = datetime.strptime(booking["starts_at"], "%Y-%m-%d %H:%M")
    return starts + timedelta(minutes=booking["duration_min"] - ORDER_CLOSES_BEFORE_END)


def _ticket_body(booking, lang: str | None = None) -> dict:
    seats = [{
        "id": row["id"],
        "label": f"{row['row_label']}{row['seat_no']}",
        "category": row["category"],
        "category_title": row["title"],
        "price": row["price"],
        "food": bool(row["food_service"] or booking["hall_food_service"]),
        "vip": bool(booking["vip_only"] or row["category"] in VIP_CATEGORIES),
    } for row in db.query(
        "SELECT s.id, s.row_label, s.seat_no, s.category, c.title, c.food_service, bs.price"
        " FROM booking_seats bs JOIN seats s ON s.id = bs.seat_id"
        " JOIN seat_categories c ON c.code = s.category"
        " WHERE bs.booking_id = ? ORDER BY s.row_no, s.seat_no", (booking["id"],))]

    items = [{
        "id": row["id"],
        "item_id": row["item_id"],
        "name": row["name"],
        "section": row["section"],
        "qty": row["qty"],
        "price": row["price"],
        "seat_id": row["seat_id"],
        "seat": f"{row['row_label']}{row['seat_no']}",
    } for row in db.query(
        "SELECT bi.id, bi.item_id, bi.qty, bi.price, bi.seat_id, mi.name, mi.section,"
        "       s.row_label, s.seat_no"
        " FROM booking_items bi JOIN menu_items mi ON mi.id = bi.item_id"
        " JOIN seats s ON s.id = bi.seat_id"
        " WHERE bi.booking_id = ? ORDER BY s.row_no, s.seat_no, mi.sort", (booking["id"],))]

    food_total = sum(item["qty"] * item["price"] for item in items)
    starts = datetime.strptime(booking["starts_at"], "%Y-%m-%d %H:%M")
    ends = starts + timedelta(minutes=booking["duration_min"])
    now = datetime.now()

    return {
        "code": booking["code"],
        "status": booking["status"],
        "created_at": booking["created_at"],
        "customer": {
            "name": booking["customer_name"],
            "email": booking["customer_email"],
            "phone": booking["customer_phone"],
        },
        "showtime": {
            "id": booking["showtime_id"],
            "movie_id": booking["movie_id"],
            "starts_at": booking["starts_at"],
            "ends_at": ends.strftime("%Y-%m-%d %H:%M"),
            "format": booking["format"],
            "language": booking["language"],
            "title": _one_title(booking["movie_id"], booking["title"], lang,
                                booking["original_title"]),
            "original_title": booking["original_title"],
            "genre": booking["genre"],
            "duration_min": booking["duration_min"],
            "age_rating": booking["age_rating"],
            "accent": booking["accent"],
            "accent_2": booking["accent_2"],
            "poster_url": booking["poster_url"],
            "year": booking["year"],
            "hall_id": booking["hall_id"],
            "hall_name": booking["hall_name"],
            "hall_kind": booking["hall_kind"],
            "hall_food_service": bool(booking["hall_food_service"]),
            "cinema_id": booking["cinema_id"],
            "cinema_name": booking["cinema_name"],
            "address": booking["address"],
            "city": booking["city"],
        },
        "seats": seats,
        "items": items,
        "seats_total": booking["seats_total"],
        "food_total": food_total,
        "total": booking["seats_total"] + food_total,
        "upcoming": ends > now,
        "food_open": now <= _order_deadline(booking) and any(seat["food"] for seat in seats),
        "order_until": _order_deadline(booking).strftime("%Y-%m-%d %H:%M"),
    }


def ticket(code: str, lang: str | None = None) -> dict:
    return _ticket_body(_booking_row(code), lang)


def my_tickets(token: str, lang: str | None = None) -> dict:
    codes = [row["code"] for row in db.query(
        "SELECT code FROM bookings WHERE session_token = ? ORDER BY id DESC", (token,))]
    tickets = [ticket(code, lang) for code in codes]
    tickets.sort(key=lambda t: (not t["upcoming"], t["showtime"]["starts_at"]))
    return {
        "tickets": tickets,
        "menu": menu_items(),
        "server_time": db.now_ts(),
        "local_time": _local_now(),
    }


# ------------------------------------------------------- замовлення до крісла

def _check_food_allowed(seat: dict, item, vip_hall: bool) -> None:
    if not seat["food"]:
        raise BookingError(
            "no_service",
            f"До місця {seat['label']} не подають — обслуговують Комфорт, Love і VIP")
    if item["vip_only"] and not (vip_hall or seat["vip"]):
        raise BookingError("vip_only", f"«{item['name']}» подають лише на VIP і Love")


def order_food(code: str, token: str, items: list[dict],
               lang: str | None = None) -> dict:
    """Ставить кількість позицій меню до конкретних крісел квитка.

    qty — абсолютне значення, а не приріст: нуль прибирає позицію. Так кнопки
    «+/−» у «Моїх квитках» не розʼїжджаються з сервером, якщо клік загубився.
    """
    booking = _booking_row(code)
    if booking["session_token"] != token:
        raise BookingError("not_yours", "Цей квиток куплено в іншому браузері")
    if datetime.now() > _order_deadline(booking):
        raise BookingError("order_closed", "Кухня вже не приймає замовлення на цей сеанс")
    if not isinstance(items, list) or not items:
        raise BookingError("bad_item", "Порожнє замовлення")

    body = _ticket_body(booking)
    seats = {seat["id"]: seat for seat in body["seats"]}
    vip_hall = bool(booking["vip_only"])

    with db.write_tx() as conn:
        for entry in items:
            try:
                item_id = int(entry.get("item_id"))
                seat_id = int(entry.get("seat_id"))
                qty = int(entry.get("qty"))
            except (TypeError, ValueError):
                raise BookingError("bad_item", "Некоректна позиція замовлення")
            if not 0 <= qty <= 10:
                raise BookingError("bad_item", "Кількість має бути від 0 до 10")

            seat = seats.get(seat_id)
            if seat is None:
                raise BookingError("bad_item", "Це місце не з вашого квитка")

            item = conn.execute(
                "SELECT id, name, price, vip_only FROM menu_items WHERE id = ?",
                (item_id,)).fetchone()
            if item is None:
                raise BookingError("bad_item", "Такої позиції меню немає")

            if qty == 0:
                conn.execute(
                    "DELETE FROM booking_items WHERE booking_id = ? AND item_id = ? AND seat_id = ?",
                    (booking["id"], item_id, seat_id))
                continue

            _check_food_allowed(seat, item, vip_hall)
            conn.execute(
                "INSERT INTO booking_items (booking_id, item_id, seat_id, qty, price, created_at)"
                " VALUES (?,?,?,?,?,?)"
                " ON CONFLICT(booking_id, item_id, seat_id) DO UPDATE SET qty = excluded.qty",
                (booking["id"], item_id, seat_id, qty, item["price"], db.now_ts()))

    return ticket(code, lang)


# ----------------------------------------------------------------------- демо

def rival_hold(showtime_id: int, token: str, count: int = 1) -> dict:
    """Займає випадкові вільні місця від імені «іншого відвідувача».

    Потрібно, щоб гонку за місце було видно на одному екрані, без другої
    вкладки: утримання живе 90 секунд і саме відпускається.
    """
    _showtime_row(showtime_id)
    rival_token = "rival:" + secrets.token_hex(8)
    taken = []
    with db.write_tx() as conn:
        now = db.now_ts()
        freed = _purge_expired(conn, now)
        rows = conn.execute(
            "SELECT s.id FROM seats s"
            " JOIN showtimes st ON st.hall_id = s.hall_id AND st.id = ?"
            " WHERE s.id NOT IN (SELECT seat_id FROM holds WHERE showtime_id = ?)"
            "   AND s.id NOT IN (SELECT seat_id FROM booking_seats WHERE showtime_id = ?)"
            " ORDER BY RANDOM() LIMIT ?",
            (showtime_id, showtime_id, showtime_id, max(1, min(count, 6)))).fetchall()
        for row in rows:
            conn.execute(
                "INSERT INTO holds (showtime_id, seat_id, session_token, created_at, expires_at)"
                " VALUES (?,?,?,?,?)",
                (showtime_id, row["id"], rival_token, now, db.in_seconds(RIVAL_TTL_SECONDS)))
            taken.append(row["id"])

    _announce_freed(freed)
    if taken:
        events.publish_seats(showtime_id, [
            {"seat": seat_id, "state": "held", "by": session_hash(rival_token), "rival": True}
            for seat_id in taken])
    return {"held": taken, "ttl": RIVAL_TTL_SECONDS, "selection": _selection(showtime_id, token)}


def simulate_buyers(count: int, cinema_id: int | None = None) -> dict:
    """Пускає кілька «ботів», які беруть місця на випадкових сеансах.

    Частина доводить справу до кінця й викуповує квиток, частина лишає
    утримання — так на моніторі видно обидва стани, а прострочене за десять
    хвилин саме повернеться в зал.
    """
    params: list = [_local_now()]
    sql = ("SELECT st.id FROM showtimes st JOIN halls h ON h.id = st.hall_id"
           " WHERE st.starts_at >= ?")
    if cinema_id:
        sql += " AND h.cinema_id = ?"
        params.append(cinema_id)
    # Малий запуск має тіснитися на найближчих сеансах — так демо наочніше.
    # Великий бере ширший діапазон, інакше пул сеансів стає вузьким місцем.
    sql += " ORDER BY st.starts_at LIMIT ?"
    params.append(max(40, count // 4))
    showtimes = [row["id"] for row in db.query(sql, tuple(params))]
    if not showtimes:
        raise BookingError("no_showtimes", "Немає майбутніх сеансів для симуляції")

    bought = held = seats_taken = 0
    touched: set[int] = set()
    ran = 0
    # Сеанси, де вільних місць уже немає, відкидаємо — інакше на великій
    # кількості ботів більшість спроб витрачалася б на переповнені зали.
    available = list(showtimes)

    for _ in range(count):
        if not available:
            break
        ran += 1
        showtime_id = secrets.choice(available)
        token = "bot:" + secrets.token_hex(8)
        wanted = 1 + secrets.randbelow(3)

        free = [row["id"] for row in db.query(
            "SELECT s.id FROM seats s"
            " JOIN showtimes st ON st.hall_id = s.hall_id AND st.id = ?"
            " WHERE s.id NOT IN (SELECT seat_id FROM holds WHERE showtime_id = ?)"
            "   AND s.id NOT IN (SELECT seat_id FROM booking_seats WHERE showtime_id = ?)"
            " ORDER BY RANDOM() LIMIT ?",
            (showtime_id, showtime_id, showtime_id, wanted))]
        if not free:
            available.remove(showtime_id)
            continue

        result = hold_seats(showtime_id, free, token)
        if not result["held"]:
            continue
        touched.add(showtime_id)
        seats_taken += len(result["held"])

        # Двоє з трьох доводять покупку до кінця — решта лишається «в кошику».
        if secrets.randbelow(3):
            confirm(showtime_id, token,
                    {"name": "Демо-покупець", "email": "bot@example.com"})
            bought += 1
        else:
            held += 1

    return {"bought": bought, "held": held, "seats": seats_taken,
            "showtimes": len(touched), "requested": count, "ran": ran,
            "sold_out": not available}


def stats(showtime_id: int) -> dict:
    show = _showtime_row(showtime_id)
    total = db.query_one("SELECT COUNT(*) AS n FROM seats WHERE hall_id = ?",
                         (show["hall_id"],))["n"]
    sold = db.query_one("SELECT COUNT(*) AS n FROM booking_seats WHERE showtime_id = ?",
                        (showtime_id,))["n"]
    held = db.query_one("SELECT COUNT(*) AS n FROM holds WHERE showtime_id = ? AND expires_at > ?",
                        (showtime_id, db.now_ts()))["n"]
    return {"total": total, "sold": sold, "held": held, "free": total - sold - held,
            "watchers": events.bus.listeners(events.showtime_topic(showtime_id))}
