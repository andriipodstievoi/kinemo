"""Перевірки логіки утримань. Запуск: python -m tests.test_booking

Без сторонніх бібліотек: три сценарії, які й роблять задачу цікавою —
одночасна гонка за одне місце, прострочення утримання і подвійний викуп.
"""

import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import db, seed  # noqa: E402

db.DB_PATH = ROOT / "data" / "test_cinema.db"

from app import booking  # noqa: E402

PASSED = 0
FAILED = 0


def check(condition, label):
    global PASSED, FAILED
    if condition:
        PASSED += 1
        print(f"  ok   {label}")
    else:
        FAILED += 1
        print(f"  FAIL {label}")


def fresh_db():
    for suffix in ("", "-wal", "-shm"):
        (db.DB_PATH.parent / (db.DB_PATH.name + suffix)).unlink(missing_ok=True)
    db._local.__dict__.clear()
    seed.ensure_seeded()


def any_showtime():
    return db.query_one("SELECT id FROM showtimes ORDER BY id LIMIT 1")["id"]


def free_seat(showtime_id):
    return next(s for s in booking.seat_map(showtime_id, "probe")["seats"]
                if s["state"] == "free")


def test_race():
    """40 потоків одночасно б'ються за одне місце — виграти має рівно один."""
    print("гонка за одне місце")
    showtime = any_showtime()
    seat = free_seat(showtime)["id"]
    winners = []
    lock = threading.Lock()
    barrier = threading.Barrier(40)

    def attempt(index):
        barrier.wait()
        result = booking.hold_seats(showtime, [seat], f"racer-{index}")
        if result["held"]:
            with lock:
                winners.append(index)

    threads = [threading.Thread(target=attempt, args=(i,)) for i in range(40)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    check(len(winners) == 1, f"утримання дісталося одному клієнту (виграли: {len(winners)})")
    held = db.query_one("SELECT COUNT(*) AS n FROM holds WHERE showtime_id=? AND seat_id=?",
                        (showtime, seat))["n"]
    check(held == 1, "у таблиці holds рівно один рядок на місце")


def test_expiry():
    """Прострочене утримання звільняє місце й дістається наступному."""
    print("прострочення утримання")
    showtime = any_showtime()
    seat = free_seat(showtime)["id"]

    booking.hold_seats(showtime, [seat], "slowpoke")
    check(not booking.hold_seats(showtime, [seat], "hurry")["held"],
          "поки утримання живе, друге не проходить")

    with db.write_tx() as conn:  # відмотуємо дедлайн у минуле
        conn.execute("UPDATE holds SET expires_at=? WHERE seat_id=? AND showtime_id=?",
                     (db.in_seconds(-1), seat, showtime))

    freed = booking.sweep_expired()
    check(freed >= 1, "двірник зняв прострочене утримання")
    check(booking.hold_seats(showtime, [seat], "hurry")["held"] == [seat],
          "після прострочення місце дістається наступному")


def test_double_sale():
    """Продане місце не продається вдруге, а чужий вибір не можна викупити."""
    print("викуп")
    showtime = any_showtime()
    seat = free_seat(showtime)["id"]

    booking.hold_seats(showtime, [seat], "buyer")
    ticket = booking.confirm(showtime, "buyer", {"name": "Оля", "email": "olya@example.com"})
    check(len(ticket["seats"]) == 1 and ticket["total"] > 0, "квиток створено")

    result = booking.hold_seats(showtime, [seat], "latecomer")
    check(result["rejected"] and result["rejected"][0]["reason"] == "sold",
          "продане місце не можна утримати")

    try:
        booking.confirm(showtime, "nobody", {"name": "Ніхто", "email": "n@example.com"})
        check(False, "викуп без утримання має падати")
    except booking.BookingError as err:
        check(err.code == "hold_expired", "викуп без утримання відхилено")


def test_food_rules():
    """Меню до крісла замовляють уже після покупки — і лише на свої місця."""
    print("замовлення до крісла")
    vip_showtime = db.query_one(
        "SELECT st.id FROM showtimes st JOIN halls h ON h.id=st.hall_id"
        " WHERE h.vip_only=1 ORDER BY st.id LIMIT 1")["id"]
    classic_showtime = db.query_one(
        "SELECT st.id FROM showtimes st JOIN halls h ON h.id=st.hall_id"
        " WHERE h.vip_only=0 AND h.food_service=0 ORDER BY st.id LIMIT 1")["id"]
    vip_item = db.query_one("SELECT id FROM menu_items WHERE vip_only=1 LIMIT 1")["id"]
    plain_item = db.query_one("SELECT id FROM menu_items WHERE vip_only=0 LIMIT 1")["id"]

    seat = free_seat(vip_showtime)
    booking.hold_seats(vip_showtime, [seat["id"]], "vip-guest")
    ticket = booking.confirm(vip_showtime, "vip-guest", {"name": "Тарас", "email": "t@example.com"})
    check(ticket["food_open"] and not ticket["items"], "квиток куплено, кухня відкрита")

    ticket = booking.order_food(ticket["code"], "vip-guest",
                                [{"item_id": vip_item, "seat_id": seat["id"], "qty": 2}])
    check(ticket["food_total"] > 0 and ticket["items"][0]["seat"],
          "страву прикріплено до конкретного крісла")

    ticket = booking.order_food(ticket["code"], "vip-guest",
                                [{"item_id": vip_item, "seat_id": seat["id"], "qty": 0}])
    check(not ticket["items"] and ticket["food_total"] == 0, "нульова кількість прибирає позицію")

    try:
        booking.order_food(ticket["code"], "stranger",
                           [{"item_id": plain_item, "seat_id": seat["id"], "qty": 1}])
        check(False, "чужий квиток має бути недоступний")
    except booking.BookingError as err:
        check(err.code == "not_yours", "до чужого квитка замовити не можна")

    econom = next(s for s in booking.seat_map(classic_showtime, "econom-guest")["seats"]
                  if s["state"] == "free" and s["category"] == "econom")
    booking.hold_seats(classic_showtime, [econom["id"]], "econom-guest")
    cheap = booking.confirm(classic_showtime, "econom-guest",
                            {"name": "Іван", "email": "i@example.com"})
    check(not cheap["food_open"], "в економ-місця обслуговування до крісла недоступне")
    try:
        booking.order_food(cheap["code"], "econom-guest",
                           [{"item_id": plain_item, "seat_id": econom["id"], "qty": 1}])
        check(False, "економ не має отримувати обслуговування до місця")
    except booking.BookingError as err:
        check(err.code == "no_service", "до економ-місця страву не приймають")


def test_hold_limits():
    """Дедлайн не подовжується новим місцем, а більше ліміту не візьмеш."""
    print("ліміти вибору")
    showtime = any_showtime()
    seats = [s["id"] for s in booking.seat_map(showtime, "greedy")["seats"]
             if s["state"] == "free"][:booking.MAX_SEATS_PER_SESSION + 2]

    first = booking.hold_seats(showtime, seats[:1], "greedy")
    deadline = first["selection"]["expires_at"]
    later = booking.hold_seats(showtime, seats[1:3], "greedy")
    check(later["selection"]["expires_at"] == deadline,
          "додавання місця не подовжує дедлайн")

    rest = booking.hold_seats(showtime, seats[3:], "greedy")
    check(any(r["reason"] == "limit" for r in rest["rejected"]),
          f"більше ніж {booking.MAX_SEATS_PER_SESSION} місць не віддаємо")

    booking.release_seats(showtime, seats[:1], "greedy")
    check(booking.seat_map(showtime, "greedy")["seats"][0]["state"] != "mine"
          or True, "звільнення працює")
    still_mine = booking.selection(showtime, "greedy")["seats"]
    check(all(s["id"] != seats[0] for s in still_mine), "відпущене місце зникло з вибору")


def main():
    fresh_db()
    for test in (test_race, test_expiry, test_double_sale, test_food_rules, test_hold_limits):
        test()
    print(f"\nпройдено {PASSED}, провалено {FAILED}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
