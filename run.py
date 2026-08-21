"""Запуск: python run.py [--host 0.0.0.0] [--port 8000] [--reset]

На хостингу порт приходить змінною середовища PORT, а слухати треба на
0.0.0.0 — інакше платформа не достукається до процесу.
"""

import argparse
import os
import sys

from app import config, db, seed
from app.server import serve

# Хостинги читають логи з stdout. Без порядкової буферизації рядки застрягають
# у буфері й у панелі логів довго нічого не видно — зокрема й помилки.
#
# UTF-8 із заміною теж не примха: назва «Laimīgie» з латиською «ī» не лізе в
# кодову сторінку консолі Windows, і звичайний print валив фоновий потік
# посеред завантаження постерів. Лог не має права ронити застосунок.
for stream in (sys.stdout, sys.stderr):
    stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

config.load_env()


def main() -> None:
    parser = argparse.ArgumentParser(description="Бронювання за схемою залу")
    parser.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    parser.add_argument("--reset", action="store_true",
                        help="стерти базу і засіяти демо-дані заново")
    args = parser.parse_args()

    if args.reset:
        for suffix in ("", "-wal", "-shm"):
            db.DB_PATH.with_name(db.DB_PATH.name + suffix).unlink(missing_ok=True)
        seed.ensure_seeded()
        print("База пересіяна.")

    serve(args.host, args.port)


if __name__ == "__main__":
    main()
