"""Підключення до SQLite і транзакції запису.

Одне з'єднання на потік (http.server віддає кожен запит окремому потоку).
WAL дозволяє читачам не блокувати того, хто пише, а BEGIN IMMEDIATE бере
блокування запису одразу — саме це робить перевірку "вільне?" і вставку
утримання однією неподільною дією.
"""

import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "cinema.db"
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"

_local = threading.local()

TS_FMT = "%Y-%m-%d %H:%M:%S"


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def ts(moment: datetime) -> str:
    """UTC-мітка у вигляді, який коректно порівнюється рядковим '<'."""
    return moment.astimezone(timezone.utc).strftime(TS_FMT)


def parse_ts(value: str) -> datetime:
    return datetime.strptime(value, TS_FMT).replace(tzinfo=timezone.utc)


def now_ts() -> str:
    return ts(utcnow())


def in_seconds(seconds: int) -> str:
    return ts(utcnow() + timedelta(seconds=seconds))


def connect() -> sqlite3.Connection:
    conn = getattr(_local, "conn", None)
    if conn is None:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(DB_PATH, timeout=20, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=20000")
        _local.conn = conn
    return conn


@contextmanager
def write_tx():
    """Ексклюзивна транзакція запису: усередині нас ніхто не випередить."""
    conn = connect()
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def query(sql: str, params=()) -> list[sqlite3.Row]:
    return connect().execute(sql, params).fetchall()


def query_one(sql: str, params=()):
    return connect().execute(sql, params).fetchone()


def init_db() -> None:
    conn = connect()
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
