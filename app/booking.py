"""Ядро: утримання місць, гонки, прострочення, викуп.

Правила, які тут тримаються:

* одне місце сеансу — одне активне утримання (UNIQUE у таблиці holds);
* продане місце не можна ні утримати, ні продати вдруге (UNIQUE у booking_seats);
* утримання живе 10 хвилин від першого вибраного місця; додавання ще одного
  місця дедлайн не подовжує — інакше кошик можна тримати вічно;
* перевірка "вільне?" і запис утримання відбуваються в одній транзакції
  BEGIN IMMEDIATE, тож двоє одночасних клієнтів не можуть обидва виграти.
"""

import hashlib
import secrets
from datetime import datetime

from . import db, events

HOLD_TTL_SECONDS = 600          # 10 хвилин
RIVAL_TTL_SECONDS = 90          # скільки тримає місце демо-суперник
MAX_SEATS_PER_SESSION = 8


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
    return int(round(base_price * multiplier / 5.0)) * 5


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


# -------------------------------------------------------------------- читання

def list_showtimes() -> list[dict]:
    rows = db.query(
        "SELECT st.id, st.starts_at, st.format, st.language, st.base_price,"
        "       m.id AS movie_id, m.title, m.genre, m.duration_min, m.age_rating,"
        "       m.synopsis, m.accent,"
        "       h.id AS hall_id, h.name AS hall_name, h.kind AS hall_kind,"
        "       h.tagline, h.vip_only, h.food_service,"
        "       (SELECT COUNT(*) FROM seats s WHERE s.hall_id = h.id) AS seats_total,"
        "       (SELECT COUNT(*) FROM booking_seats b WHERE b.showtime_id = st.id) AS seats_sold,"
        "       (SELECT COUNT(*) FROM holds hd WHERE hd.showtime_id = st.id"
        "        AND hd.expires_at > ?) AS seats_held"
        " FROM showtimes st"
        " JOIN movies m ON m.id = st.movie_id"
        " JOIN halls h ON h.id = st.hall_id"
        " WHERE st.starts_at >= ?"
        " ORDER BY st.starts_at, h.id",
        (db.now_ts(), datetime.now().strftime("%Y-%m-%d %H:%M")),
    )
    return [dict(row) for row in rows]


def _showtime_row(showtime_id: int):
    row = db.query_one(
        "SELECT st.*, m.title, m.genre, m.duration_min, m.age_rating, m.synopsis, m.accent,"
        "       h.name AS hall_name, h.kind AS hall_kind, h.tagline, h.vip_only,"
        "       h.food_service AS hall_food_service, h.view_w, h.view_h, h.screen_curve"
        " FROM showtimes st"
        " JOIN movies m ON m.id = st.movie_id"
        " JOIN halls h ON h.id = st.hall_id"
        " WHERE st.id = ?",
        (showtime_id,),
    )
    if row is None:
        raise BookingError("not_found", "Такого сеансу немає")
    return row


def categories() -> list[dict]:
    return [dict(row) for row in db.query(
        "SELECT code, title, multiplier, capacity, food_service, note FROM seat_categories")]


def menu(showtime_id: int) -> list[dict]:
    show = _showtime_row(showtime_id)
    items = [dict(row) for row in db.query(
        "SELECT id, name, section, price, vip_only, note FROM menu_items ORDER BY section, price")]
    for item in items:
        item["available"] = bool(show["hall_food_service"] or show["vip_only"]) or not item["vip_only"]
    return items


def seat_map(showtime_id: int, token: str) -> dict:
    show = _showtime_row(showtime_id)
    now = db.now_ts()

    sold = {
        row["seat_id"]: row["booking_id"]
        for row in db.query(
            "SELECT seat_id, booking_id FROM booking_seats WHERE showtime_id = ?", (showtime_id,))
    }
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

    deadline = min((held[s][1] for s in mine), default=None)
    return {
        "showtime": {
            "id": show["id"],
            "starts_at": show["starts_at"],
            "format": show["format"],
            "language": show["language"],
            "base_price": show["base_price"],
            "title": show["title"],
            "genre": show["genre"],
            "duration_min": show["duration_min"],
            "age_rating": show["age_rating"],
            "synopsis": show["synopsis"],
            "accent": show["accent"],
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
        "seats": seats,
        "categories": categories(),
        "menu": menu(showtime_id),
        "selection": {"seats": mine, "expires_at": deadline},
        "session": session_hash(token),
        "server_time": now,
        "hold_ttl": HOLD_TTL_SECONDS,
        "max_seats": MAX_SEATS_PER_SESSION,
    }


# ------------------------------------------------------------------ утримання

def hold_seats(showtime_id: int, seat_ids: list[int], token: str) -> dict:
    show = _showtime_row(showtime_id)
    if datetime.strptime(show["starts_at"], "%Y-%m-%d %H:%M") <= datetime.now():
        raise BookingError("started", "Сеанс уже почався")

    taken: list[dict] = []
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
                "SELECT s.id, s.row_label, s.seat_no FROM seats s"
                " WHERE s.id = ? AND s.hall_id = ?", (seat_id, show["hall_id"])).fetchone()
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
            taken.append({"seat": seat_id})

    _announce_freed(freed)
    if taken:
        events.publish_seats(showtime_id, [
            {"seat": item["seat"], "state": "held", "by": session_hash(token)} for item in taken])

    return {
        "held": [item["seat"] for item in taken],
        "rejected": rejected,
        "selection": _selection(showtime_id, token),
        "server_time": db.now_ts(),
    }


def release_seats(showtime_id: int, seat_ids: list[int], token: str) -> dict:
    released: list[int] = []
    with db.write_tx() as conn:
        now = db.now_ts()
        freed = _purge_expired(conn, now)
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
        "row_label": row["row_label"],
        "seat_no": row["seat_no"],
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
        now = db.now_ts()
        freed = _purge_expired(conn, now)
        rows = conn.execute(
            "SELECT COUNT(*) AS n FROM holds WHERE showtime_id = ? AND session_token = ?",
            (showtime_id, token)).fetchone()
        if not rows["n"]:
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


def confirm(showtime_id: int, token: str, customer: dict, items: list[dict]) -> dict:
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
            "SELECT h.seat_id, s.row_label, s.seat_no, s.category, c.multiplier, c.food_service"
            " FROM holds h"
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
        seats_total = sum(seat_prices.values())

        # їжа: до якого крісла несуть і чи має це крісло обслуговування
        food_rows = []
        food_total = 0
        for entry in items:
            try:
                item_id = int(entry.get("item_id"))
                qty = int(entry.get("qty", 1))
            except (TypeError, ValueError):
                raise BookingError("bad_item", "Некоректна позиція меню")
            if qty <= 0:
                continue
            if qty > 10:
                raise BookingError("bad_item", "Забагато однакових позицій")
            item = conn.execute(
                "SELECT id, name, price, vip_only FROM menu_items WHERE id = ?",
                (item_id,)).fetchone()
            if item is None:
                raise BookingError("bad_item", "Такої позиції меню немає")

            seat_id = entry.get("seat_id")
            seat = None
            if seat_id is not None:
                seat_id = int(seat_id)
                seat = next((row for row in holds if row["seat_id"] == seat_id), None)
                if seat is None:
                    raise BookingError("bad_item", "Замовлення до чужого місця")
            if seat is not None:
                serviced = bool(seat["food_service"] or show["hall_food_service"])
                if not serviced:
                    raise BookingError(
                        "no_service",
                        f"До місця {seat['row_label']}{seat['seat_no']} не подають — "
                        "оберіть Комфорт, Love або VIP")
                if item["vip_only"] and not (show["vip_only"] or seat["category"] in ("vip", "love")):
                    raise BookingError("vip_only",
                                       f"«{item['name']}» подають лише на VIP і Love")
            elif item["vip_only"]:
                raise BookingError("vip_only", f"«{item['name']}» потрібно прикріпити до VIP-місця")

            food_rows.append((item_id, seat_id, qty, item["price"]))
            food_total += qty * item["price"]

        code = _new_code(conn)
        booking_id = conn.execute(
            "INSERT INTO bookings (code, showtime_id, session_token, customer_name,"
            " customer_email, customer_phone, seats_total, food_total, total, status, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (code, showtime_id, token, name, email, phone, seats_total, food_total,
             seats_total + food_total, "paid", now)).lastrowid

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

        if food_rows:
            conn.executemany(
                "INSERT INTO booking_items (booking_id, item_id, seat_id, qty, price)"
                " VALUES (?,?,?,?,?)",
                [(booking_id, *row) for row in food_rows])

        conn.execute("DELETE FROM holds WHERE showtime_id = ? AND session_token = ?",
                     (showtime_id, token))

    _announce_freed(freed)
    events.publish_seats(showtime_id, [
        {"seat": seat_id, "state": "sold", "by": session_hash(token)} for seat_id in seat_prices])

    return ticket(code)


def ticket(code: str) -> dict:
    booking = db.query_one(
        "SELECT b.*, st.starts_at, st.format, st.language, m.title, m.genre, m.duration_min,"
        "       m.age_rating, m.accent, h.name AS hall_name, h.kind AS hall_kind"
        " FROM bookings b"
        " JOIN showtimes st ON st.id = b.showtime_id"
        " JOIN movies m ON m.id = st.movie_id"
        " JOIN halls h ON h.id = st.hall_id"
        " WHERE b.code = ?", (code,))
    if booking is None:
        raise BookingError("not_found", "Бронювання не знайдено")

    seats = [{
        "label": f"{row['row_label']}{row['seat_no']}",
        "row_label": row["row_label"],
        "seat_no": row["seat_no"],
        "category": row["category"],
        "category_title": row["title"],
        "price": row["price"],
    } for row in db.query(
        "SELECT s.row_label, s.seat_no, s.category, c.title, bs.price"
        " FROM booking_seats bs JOIN seats s ON s.id = bs.seat_id"
        " JOIN seat_categories c ON c.code = s.category"
        " WHERE bs.booking_id = ? ORDER BY s.row_no, s.seat_no", (booking["id"],))]

    items = [{
        "name": row["name"],
        "qty": row["qty"],
        "price": row["price"],
        "seat": f"{row['row_label']}{row['seat_no']}" if row["row_label"] else None,
    } for row in db.query(
        "SELECT mi.name, bi.qty, bi.price, s.row_label, s.seat_no"
        " FROM booking_items bi JOIN menu_items mi ON mi.id = bi.item_id"
        " LEFT JOIN seats s ON s.id = bi.seat_id"
        " WHERE bi.booking_id = ?", (booking["id"],))]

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
            "starts_at": booking["starts_at"],
            "format": booking["format"],
            "language": booking["language"],
            "title": booking["title"],
            "genre": booking["genre"],
            "duration_min": booking["duration_min"],
            "age_rating": booking["age_rating"],
            "accent": booking["accent"],
            "hall_name": booking["hall_name"],
            "hall_kind": booking["hall_kind"],
        },
        "seats": seats,
        "items": items,
        "seats_total": booking["seats_total"],
        "food_total": booking["food_total"],
        "total": booking["total"],
    }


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
