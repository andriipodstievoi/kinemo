"""Запуск: python run.py [--port 8000] [--host 127.0.0.1] [--reset]"""

import argparse

from app import db, seed
from app.server import serve


def main() -> None:
    parser = argparse.ArgumentParser(description="Бронювання за схемою залу")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reset", action="store_true",
                        help="стерти базу і засіяти демо-дані заново")
    args = parser.parse_args()

    if args.reset:
        for suffix in ("", "-wal", "-shm"):
            path = db.DB_PATH.with_name(db.DB_PATH.name + suffix)
            path.unlink(missing_ok=True)
        seed.ensure_seeded()
        print("База пересіяна.")

    serve(args.host, args.port)


if __name__ == "__main__":
    main()
