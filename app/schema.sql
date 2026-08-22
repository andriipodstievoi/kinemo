PRAGMA foreign_keys = ON;

-- Мережа: два кінотеатри в Ризі. Ціни всюди в євроцентах.
CREATE TABLE IF NOT EXISTS cinemas (
    id       INTEGER PRIMARY KEY,
    name     TEXT NOT NULL,
    city     TEXT NOT NULL DEFAULT 'Рига',
    address  TEXT NOT NULL DEFAULT '',
    transit  TEXT NOT NULL DEFAULT '',
    tagline  TEXT NOT NULL DEFAULT '',
    lat      REAL,
    lon      REAL,
    sort     INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS halls (
    id            INTEGER PRIMARY KEY,
    cinema_id     INTEGER NOT NULL REFERENCES cinemas(id) ON DELETE CASCADE,
    name          TEXT    NOT NULL,
    kind          TEXT    NOT NULL,                 -- classic | vip | imax | lux
    tagline       TEXT    NOT NULL DEFAULT '',
    vip_only      INTEGER NOT NULL DEFAULT 0,       -- зал, де всі місця преміальні
    food_service  INTEGER NOT NULL DEFAULT 0,       -- обслуговування до крісла в усьому залі
    view_w        REAL    NOT NULL DEFAULT 1080,
    view_h        REAL    NOT NULL DEFAULT 680,
    screen_curve  REAL    NOT NULL DEFAULT 46
);
CREATE INDEX IF NOT EXISTS idx_halls_cinema ON halls(cinema_id);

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
    UNIQUE (hall_id, row_no, seat_no)
);
CREATE INDEX IF NOT EXISTS idx_seats_hall ON seats(hall_id);

-- Фільми справжні — ті, що йдуть у прокаті просто зараз. Сеанси нижче вигадані.
CREATE TABLE IF NOT EXISTS movies (
    id             INTEGER PRIMARY KEY,
    title          TEXT    NOT NULL,
    original_title TEXT    NOT NULL DEFAULT '',
    genre          TEXT    NOT NULL,
    duration_min   INTEGER NOT NULL,
    age_rating     TEXT    NOT NULL DEFAULT '12+',
    country        TEXT    NOT NULL DEFAULT '',
    director       TEXT    NOT NULL DEFAULT '',
    year           INTEGER NOT NULL DEFAULT 2026,
    synopsis       TEXT    NOT NULL DEFAULT '',
    poster_url     TEXT    NOT NULL DEFAULT '',   -- локальний файл, якщо постер завантажено
    release_date   TEXT    NOT NULL DEFAULT '',   -- для 'скоро у прокаті'
    tmdb_id        INTEGER,
    trailer_url    TEXT    NOT NULL DEFAULT '',   -- вбудовуване посилання на трейлер
    accent         TEXT    NOT NULL DEFAULT '#e11d34',
    accent_2       TEXT    NOT NULL DEFAULT '#2a1620',
    status         TEXT    NOT NULL DEFAULT 'now',  -- now | soon
    badge          TEXT    NOT NULL DEFAULT '',     -- Прем'єра, Ретро, Кіно + музика…
    sort           INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS showtimes (
    id         INTEGER PRIMARY KEY,
    movie_id   INTEGER NOT NULL REFERENCES movies(id) ON DELETE CASCADE,
    hall_id    INTEGER NOT NULL REFERENCES halls(id) ON DELETE CASCADE,
    starts_at  TEXT    NOT NULL,                    -- локальний час, 'YYYY-MM-DD HH:MM'
    format     TEXT    NOT NULL DEFAULT '2D',
    language   TEXT    NOT NULL DEFAULT 'ENG · субтитри LV, RU',
    base_price INTEGER NOT NULL,                    -- євроценти
    UNIQUE (hall_id, starts_at)
);
CREATE INDEX IF NOT EXISTS idx_showtimes_start ON showtimes(starts_at);
CREATE INDEX IF NOT EXISTS idx_showtimes_movie ON showtimes(movie_id);

-- Одне активне утримання на місце сеансу. UNIQUE — останній рубіж проти гонок.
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
    status         TEXT    NOT NULL DEFAULT 'paid',
    created_at     TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_bookings_session ON bookings(session_token);

-- Продане місце. UNIQUE(showtime_id, seat_id) гарантує, що двічі продати не вийде.
CREATE TABLE IF NOT EXISTS booking_seats (
    id          INTEGER PRIMARY KEY,
    booking_id  INTEGER NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
    showtime_id INTEGER NOT NULL REFERENCES showtimes(id) ON DELETE CASCADE,
    seat_id     INTEGER NOT NULL REFERENCES seats(id) ON DELETE CASCADE,
    price       INTEGER NOT NULL,
    UNIQUE (showtime_id, seat_id)
);
CREATE INDEX IF NOT EXISTS idx_booking_seats_showtime ON booking_seats(showtime_id);
CREATE INDEX IF NOT EXISTS idx_booking_seats_booking ON booking_seats(booking_id);

CREATE TABLE IF NOT EXISTS menu_items (
    id       INTEGER PRIMARY KEY,
    name     TEXT    NOT NULL,
    section  TEXT    NOT NULL,                      -- snacks | drinks | hot | bar
    price    INTEGER NOT NULL,
    vip_only INTEGER NOT NULL DEFAULT 0,
    note     TEXT    NOT NULL DEFAULT '',
    sort     INTEGER NOT NULL DEFAULT 0
);

-- Замовлення до крісла оформлюється вже після покупки, у «Моїх квитках».
CREATE TABLE IF NOT EXISTS booking_items (
    id         INTEGER PRIMARY KEY,
    booking_id INTEGER NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
    item_id    INTEGER NOT NULL REFERENCES menu_items(id),
    seat_id    INTEGER NOT NULL REFERENCES seats(id),
    qty        INTEGER NOT NULL,
    price      INTEGER NOT NULL,
    created_at TEXT    NOT NULL DEFAULT '',
    UNIQUE (booking_id, item_id, seat_id)
);
CREATE INDEX IF NOT EXISTS idx_booking_items_booking ON booking_items(booking_id);

-- Акції та знижки. Вигадані, як і решта комерційних умов у демо.
CREATE TABLE IF NOT EXISTS promos (
    id        INTEGER PRIMARY KEY,
    slug      TEXT    NOT NULL UNIQUE,
    title     TEXT    NOT NULL,
    subtitle  TEXT    NOT NULL DEFAULT '',
    body      TEXT    NOT NULL DEFAULT '',
    terms     TEXT    NOT NULL DEFAULT '',
    badge     TEXT    NOT NULL DEFAULT '',
    accent    TEXT    NOT NULL DEFAULT '#e0142c',
    accent_2  TEXT    NOT NULL DEFAULT '#1a0b13',
    featured  INTEGER NOT NULL DEFAULT 0,   -- показувати смугою вгорі головної
    sort      INTEGER NOT NULL DEFAULT 0
);

-- Назви й описи фільмів іншими мовами. Джерело — TMDB, тому це не переклад
-- нашого тексту, а офіційні локалізовані назви прокату.
CREATE TABLE IF NOT EXISTS movie_i18n (
    movie_id INTEGER NOT NULL REFERENCES movies(id) ON DELETE CASCADE,
    lang     TEXT    NOT NULL,
    title    TEXT    NOT NULL DEFAULT '',
    synopsis TEXT    NOT NULL DEFAULT '',
    PRIMARY KEY (movie_id, lang)
);
