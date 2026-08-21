PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS halls (
    id            INTEGER PRIMARY KEY,
    name          TEXT    NOT NULL,
    kind          TEXT    NOT NULL,                 -- classic | vip | imax
    tagline       TEXT    NOT NULL DEFAULT '',
    vip_only      INTEGER NOT NULL DEFAULT 0,       -- зал, де всі місця VIP
    food_service  INTEGER NOT NULL DEFAULT 0,       -- обслуговування до крісла в усьому залі
    view_w        REAL    NOT NULL DEFAULT 1080,
    view_h        REAL    NOT NULL DEFAULT 680,
    screen_curve  REAL    NOT NULL DEFAULT 46       -- прогин екрана й рядів, px
);

CREATE TABLE IF NOT EXISTS seat_categories (
    code         TEXT    PRIMARY KEY,
    title        TEXT    NOT NULL,
    multiplier   REAL    NOT NULL DEFAULT 1.0,
    capacity     INTEGER NOT NULL DEFAULT 1,        -- скільки людей вміщає (диван = 2)
    food_service INTEGER NOT NULL DEFAULT 0,        -- можна замовити їжу до місця
    note         TEXT    NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS seats (
    id        INTEGER PRIMARY KEY,
    hall_id   INTEGER NOT NULL REFERENCES halls(id) ON DELETE CASCADE,
    row_no    INTEGER NOT NULL,
    row_label TEXT    NOT NULL,
    seat_no   INTEGER NOT NULL,
    category  TEXT    NOT NULL REFERENCES seat_categories(code),
    x         REAL    NOT NULL,
    y         REAL    NOT NULL,
    w         REAL    NOT NULL,
    h         REAL    NOT NULL,
    rotation  REAL    NOT NULL DEFAULT 0,
    UNIQUE (hall_id, row_no, seat_no)
);
CREATE INDEX IF NOT EXISTS idx_seats_hall ON seats(hall_id);

CREATE TABLE IF NOT EXISTS movies (
    id           INTEGER PRIMARY KEY,
    title        TEXT    NOT NULL,
    genre        TEXT    NOT NULL,
    duration_min INTEGER NOT NULL,
    age_rating   TEXT    NOT NULL DEFAULT '12+',
    synopsis     TEXT    NOT NULL DEFAULT '',
    accent       TEXT    NOT NULL DEFAULT '#7aa2ff'
);

CREATE TABLE IF NOT EXISTS showtimes (
    id         INTEGER PRIMARY KEY,
    movie_id   INTEGER NOT NULL REFERENCES movies(id) ON DELETE CASCADE,
    hall_id    INTEGER NOT NULL REFERENCES halls(id) ON DELETE CASCADE,
    starts_at  TEXT    NOT NULL,                    -- локальний час, 'YYYY-MM-DD HH:MM'
    format     TEXT    NOT NULL DEFAULT '2D',
    language   TEXT    NOT NULL DEFAULT 'Укр. дубляж',
    base_price INTEGER NOT NULL                     -- грн, множиться на коефіцієнт категорії
);
CREATE INDEX IF NOT EXISTS idx_showtimes_start ON showtimes(starts_at);

-- Одне активне бронювання-утримання на місце сеансу. UNIQUE — останній рубіж проти гонок.
CREATE TABLE IF NOT EXISTS holds (
    id            INTEGER PRIMARY KEY,
    showtime_id   INTEGER NOT NULL REFERENCES showtimes(id) ON DELETE CASCADE,
    seat_id       INTEGER NOT NULL REFERENCES seats(id) ON DELETE CASCADE,
    session_token TEXT    NOT NULL,
    created_at    TEXT    NOT NULL,
    expires_at    TEXT    NOT NULL,                 -- UTC 'YYYY-MM-DD HH:MM:SS'
    UNIQUE (showtime_id, seat_id)
);
CREATE INDEX IF NOT EXISTS idx_holds_expiry ON holds(expires_at);
CREATE INDEX IF NOT EXISTS idx_holds_session ON holds(showtime_id, session_token);

CREATE TABLE IF NOT EXISTS bookings (
    id             INTEGER PRIMARY KEY,
    code           TEXT    NOT NULL UNIQUE,
    showtime_id    INTEGER NOT NULL REFERENCES showtimes(id) ON DELETE CASCADE,
    session_token  TEXT    NOT NULL,
    customer_name  TEXT    NOT NULL,
    customer_email TEXT    NOT NULL,
    customer_phone TEXT    NOT NULL DEFAULT '',
    seats_total    INTEGER NOT NULL DEFAULT 0,
    food_total     INTEGER NOT NULL DEFAULT 0,
    total          INTEGER NOT NULL DEFAULT 0,
    status         TEXT    NOT NULL DEFAULT 'paid',
    created_at     TEXT    NOT NULL
);

-- Продане місце. UNIQUE(showtime_id, seat_id) гарантує, що двічі продати неможливо.
CREATE TABLE IF NOT EXISTS booking_seats (
    id          INTEGER PRIMARY KEY,
    booking_id  INTEGER NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
    showtime_id INTEGER NOT NULL REFERENCES showtimes(id) ON DELETE CASCADE,
    seat_id     INTEGER NOT NULL REFERENCES seats(id) ON DELETE CASCADE,
    price       INTEGER NOT NULL,
    UNIQUE (showtime_id, seat_id)
);
CREATE INDEX IF NOT EXISTS idx_booking_seats_showtime ON booking_seats(showtime_id);

CREATE TABLE IF NOT EXISTS menu_items (
    id       INTEGER PRIMARY KEY,
    name     TEXT    NOT NULL,
    section  TEXT    NOT NULL,                      -- snacks | drinks | hot | bar
    price    INTEGER NOT NULL,
    vip_only INTEGER NOT NULL DEFAULT 0,
    note     TEXT    NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS booking_items (
    id         INTEGER PRIMARY KEY,
    booking_id INTEGER NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
    item_id    INTEGER NOT NULL REFERENCES menu_items(id),
    seat_id    INTEGER          REFERENCES seats(id), -- до якого крісла нести
    qty        INTEGER NOT NULL,
    price      INTEGER NOT NULL
);
