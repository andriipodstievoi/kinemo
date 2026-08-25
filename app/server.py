"""HTTP-шар: статика, JSON-API і потік подій.

Стандартна бібліотека, без залежностей. ThreadingHTTPServer дає окремий потік
на запит — це і дозволяє тримати довгі SSE-зʼєднання поряд зі звичайними
запитами.
"""

import json
import os
import queue
import re
import secrets
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from . import booking, config, db, i18n, render, seed
from .events import bus, showtime_topic

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
COOKIE_NAME = "seatmap_sid"
COOKIE_MAX_AGE = 12 * 3600
MAX_BODY = 64 * 1024
SWEEP_INTERVAL = 5
KEEPALIVE_INTERVAL = 20

PAGES = {
    "/": "index.html",
    "/schedule": "schedule.html",
    "/movie": "movie.html",
    "/hall": "hall.html",
    "/tickets": "tickets.html",
    "/ticket": "tickets.html",
    "/cinemas": "cinemas.html",
    "/soon": "soon.html",
    "/promos": "promos.html",
    "/monitor": "monitor.html",
}

# Заглушки на випадок, коли рендер упав: тільки для блоків із вмістом.
SSR_FALLBACK = {
    "movies": "Завантажую розклад…",
    "movie": "Завантажую…",
    "soon": "Завантажую прем'єри…",
    "promos": "Завантажую…",
    "cinemas": "Завантажую…",
}

# Який пункт меню підсвічувати — те саме, що JS передавав у mountChrome({active}).
PAGE_KEYS = {
    "/": "afisha",
    "/movie": "afisha",
    "/schedule": "schedule",
    "/soon": "soon",
    "/promos": "promos",
    "/cinemas": "cinemas",
    "/tickets": "tickets",
    "/ticket": "tickets",
    "/monitor": "monitor",
}

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".avif": "image/avif",
    ".ico": "image/x-icon",
    ".png": "image/png",
    ".webmanifest": "application/manifest+json",
}

SAFE_PATH = re.compile(r"^[A-Za-z0-9._/-]+$")


class Handler(BaseHTTPRequestHandler):
    server_version = "SeatMap"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    # ------------------------------------------------------------- утиліти

    def log_message(self, fmt, *args):  # тихіший лог
        if self.path.startswith("/api/") and "stream" not in self.path:
            return
        super().log_message(fmt, *args)

    def _session_token(self) -> str:
        if getattr(self, "_token", None):
            return self._token
        raw = self.headers.get("Cookie")
        token = ""
        if raw:
            try:
                token = SimpleCookie(raw).get(COOKIE_NAME).value  # type: ignore[union-attr]
            except Exception:  # будь-який зіпсований cookie
                token = ""
        if not re.fullmatch(r"[a-f0-9]{32}", token or ""):
            token = secrets.token_hex(16)
            self._new_cookie = True
        self._token = token
        return token

    def _base_headers(self, content_type: str, length: int, cache: str) -> None:
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        if getattr(self, "_new_cookie", False):
            self.send_header("Set-Cookie", self._cookie())

    def _cookie(self) -> str:
        # За проксі хостингу зʼєднання до нас іде по HTTP, а до людини — по
        # HTTPS. Прапорець Secure ставимо саме за заголовком проксі.
        secure = " Secure;" if self.headers.get("X-Forwarded-Proto") == "https" else ""
        return (f"{COOKIE_NAME}={self._token}; Max-Age={COOKIE_MAX_AGE}; Path=/;"
                f"{secure} HttpOnly; SameSite=Lax")

    def send_json(self, payload, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self._base_headers("application/json; charset=utf-8", len(body), "no-store")
        self.end_headers()
        self._write_body(body)

    def _write_body(self, body: bytes) -> None:
        """HEAD отримує ті самі заголовки, але без тіла — так вимагає HTTP."""
        if not getattr(self, "_head_only", False):
            self.wfile.write(body)

    def send_error_json(self, code: str, message: str, status: int = 400, extra=None) -> None:
        payload = {"error": code, "message": message}
        if extra:
            payload.update(extra)
        self.send_json(payload, status)

    def read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        if length > MAX_BODY:
            raise booking.BookingError("too_large", "Забагато даних у запиті")
        try:
            return json.loads(self.rfile.read(length).decode("utf-8")) or {}
        except (ValueError, UnicodeDecodeError):
            raise booking.BookingError("bad_json", "Некоректний JSON")

    @staticmethod
    def _seat_ids(payload: dict) -> list[int]:
        raw = payload.get("seats") or payload.get("seat_ids") or []
        if isinstance(raw, (int, str)):
            raw = [raw]
        if not isinstance(raw, list) or len(raw) > 20:
            raise booking.BookingError("bad_seats", "Некоректний список місць")
        result = []
        for value in raw:
            try:
                result.append(int(value))
            except (TypeError, ValueError):
                raise booking.BookingError("bad_seats", "Некоректний номер місця")
        return result

    # -------------------------------------------------------------- маршрути

    def do_GET(self):
        path = urlparse(self.path).path
        try:
            if path.startswith("/api/"):
                return self.api_get(path)
            return self.serve_static(path)
        except booking.BookingError as err:
            self.send_error_json(err.code, err.message,
                                 404 if err.code == "not_found" else 400, err.extra)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_HEAD(self):
        # HEAD — це GET без тіла. Раніше BaseHTTPRequestHandler відповідав на
        # нього 501, і будь-який монітор доступності вважав би сервіс мертвим.
        self._head_only = True
        try:
            self.do_GET()
        finally:
            self._head_only = False

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            if not path.startswith("/api/"):
                return self.send_error_json("not_found", "Немає такого ресурсу", 404)
            return self.api_post(path)
        except booking.BookingError as err:
            status = {"not_found": 404, "hold_expired": 409, "seat_taken": 409,
                      "started": 409, "order_closed": 409, "not_yours": 403}.get(err.code, 400)
            self.send_error_json(err.code, err.message, status, err.extra)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def api_get(self, path: str):
        token = self._session_token()
        query = parse_qs(urlparse(self.path).query)
        cinema = query.get("cinema", [None])[0]
        cinema_id = int(cinema) if cinema and cinema.isdigit() else None
        wanted = query.get("lang", [None])[0]
        lang = wanted if wanted in booking.LANGS else None

        if path == "/api/afisha":
            return self.send_json(booking.afisha(cinema_id, lang))
        if path == "/api/cinemas":
            return self.send_json({"cinemas": booking.cinemas(),
                                   "halls": {c["id"]: booking.halls_of(c["id"])
                                             for c in booking.cinemas()}})
        if path == "/api/health":
            return self.send_json({"ok": True, "showtimes": len(booking.list_upcoming_ids())})
        if path == "/api/soon":
            return self.send_json({"movies": booking.soon(lang)})
        if path == "/api/promos":
            return self.send_json({"promos": booking.promos()})
        if path == "/api/menu":
            return self.send_json({"menu": booking.menu_items()})
        if path == "/api/tickets":
            return self.send_json(booking.my_tickets(token, lang))

        match = re.fullmatch(r"/api/movies/(\d+)", path)
        if match:
            return self.send_json(booking.movie_page(int(match.group(1)), cinema_id, lang))

        match = re.fullmatch(r"/api/showtimes/(\d+)/(seatmap|selection|stats|stream)", path)
        if match:
            showtime_id, action = int(match.group(1)), match.group(2)
            if action == "seatmap":
                return self.send_json(booking.seat_map(showtime_id, token, lang))
            if action == "selection":
                return self.send_json(booking.selection(showtime_id, token))
            if action == "stats":
                return self.send_json(booking.stats(showtime_id))
            return self.stream(showtime_id)

        match = re.fullmatch(r"/api/bookings/([A-Za-z0-9-]{4,24})", path)
        if match:
            return self.send_json(booking.ticket(match.group(1).upper(), lang))

        return self.send_error_json("not_found", "Немає такого ресурсу", 404)

    def api_post(self, path: str):
        token = self._session_token()
        wanted = parse_qs(urlparse(self.path).query).get("lang", [None])[0]
        lang = wanted if wanted in booking.LANGS else None

        match = re.fullmatch(r"/api/bookings/([A-Za-z0-9-]{4,24})/items", path)
        if match:
            payload = self.read_json()
            items = payload.get("items") or []
            if not isinstance(items, list) or len(items) > 60:
                raise booking.BookingError("bad_payload", "Некоректне замовлення")
            return self.send_json(booking.order_food(match.group(1).upper(), token, items, lang))

        if path == "/api/demo/bots":
            payload = self.read_json()
            try:
                count = int(payload.get("count") or 5)
            except (TypeError, ValueError):
                raise booking.BookingError("bad_payload", "Некоректна кількість")
            cinema = payload.get("cinema")
            # Стелі немає: скільки ботів попросили, стільки й запускаємо.
            # Природна межа — вільні місця, і симуляція сама спиняється,
            # коли їх не лишилося.
            return self.send_json(booking.simulate_buyers(
                max(1, count),
                int(cinema) if cinema else None))

        match = re.fullmatch(r"/api/showtimes/(\d+)/(hold|release|extend|confirm|rival)", path)
        if not match:
            return self.send_error_json("not_found", "Немає такого ресурсу", 404)
        showtime_id, action = int(match.group(1)), match.group(2)
        payload = self.read_json()

        if action == "hold":
            return self.send_json(booking.hold_seats(showtime_id, self._seat_ids(payload), token))
        if action == "release":
            return self.send_json(booking.release_seats(showtime_id, self._seat_ids(payload), token))
        if action == "extend":
            return self.send_json(booking.extend_hold(showtime_id, token))
        if action == "rival":
            return self.send_json(booking.rival_hold(showtime_id, token,
                                                     int(payload.get("count") or 1)))
        customer = payload.get("customer") or {}
        if not isinstance(customer, dict):
            raise booking.BookingError("bad_payload", "Некоректні дані покупця")
        return self.send_json(booking.confirm(showtime_id, token, customer), 201)

    # ------------------------------------------------------------------- SSE

    def stream(self, showtime_id: int):
        booking.stats(showtime_id)  # 404, якщо сеансу немає
        if getattr(self, "_head_only", False):
            # Тримати нескінченний потік у відповідь на HEAD немає сенсу.
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            return
        topic = showtime_topic(showtime_id)
        channel = bus.subscribe(topic)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        if getattr(self, "_new_cookie", False):
            self.send_header("Set-Cookie", self._cookie())
        self.end_headers()
        self.close_connection = True  # після завершення потоку зʼєднання не переюзаємо
        try:
            self.wfile.write(b": connected\n\n")
            self.wfile.flush()
            while True:
                try:
                    message = channel.get(timeout=KEEPALIVE_INTERVAL)
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                else:
                    self.wfile.write(f"data: {message}\n\n".encode("utf-8"))
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError, ValueError):
            pass
        finally:
            bus.unsubscribe(topic, channel)

    # ---------------------------------------------------------------- статика

    def _read_cookie(self, name: str) -> str | None:
        """Читає cookie запиту. Не плутати з _cookie() — той збирає Set-Cookie."""
        raw = self.headers.get("Cookie")
        if not raw:
            return None
        try:
            found = SimpleCookie(raw).get(name)
        except Exception:                       # зіпсований cookie — не наша біда
            return None
        return found.value if found else None

    def _page_lang(self) -> str:
        return i18n.pick(self._read_cookie("kinemo.lang"),
                         self.headers.get("Accept-Language"))

    def _page_cinema(self) -> int:
        value = self._read_cookie("kinemo.cinema") or ""
        return int(value) if value.isdigit() else 0

    def render_page(self, path: str, markup: str) -> bytes:
        """Домальовує сторінку до відправки: шапка, підвал, вміст, словник.

        Раніше все це робив браузер після двох запитів до API — звідси й був
        спалах порожньої сторінки зі стрибком верстки. Якщо рендер упаде,
        віддаємо шкаралупу як раніше: сторінка збереться в браузері.
        """
        lang = self._page_lang()
        cinema = self._page_cinema()
        query = parse_qs(urlparse(self.path).query)
        pieces: dict[str, str] = {}
        preload: dict[str, object] = {}

        suffix = "?cinema=%d" % cinema if cinema else ""
        cinemas: list = []
        try:
            cinemas = booking.cinemas()
            cinemas_payload = {"cinemas": cinemas,
                               "halls": {c["id"]: booking.halls_of(c["id"]) for c in cinemas}}
            preload["/api/cinemas?lang=%s" % lang] = cinemas_payload

            if path == "/":
                pieces.update(render.page_index(lang, cinema))
                preload["/api/afisha%s%slang=%s"
                        % (suffix, "&" if suffix else "?", lang)] = booking.afisha(
                            cinema or None, lang)
            elif path == "/schedule":
                pieces.update(render.page_schedule(lang, cinema))
                preload["/api/afisha%s%slang=%s"
                        % (suffix, "&" if suffix else "?", lang)] = booking.afisha(
                            cinema or None, lang)
            elif path == "/soon":
                pieces.update(render.page_soon(lang))
                preload["/api/soon?lang=%s" % lang] = {"movies": booking.soon(lang)}
            elif path == "/promos":
                pieces.update(render.page_promos(lang))
                preload["/api/promos?lang=%s" % lang] = {"promos": booking.promos()}
            elif path == "/cinemas":
                pieces.update(render.page_cinemas(lang))
            elif path == "/movie":
                wanted = query.get("id", [""])[0]
                if wanted.isdigit():
                    pieces.update(render.page_movie(lang, int(wanted), cinema))
                    preload["/api/movies/%s%s%slang=%s"
                            % (wanted, suffix, "&" if suffix else "?", lang)] = (
                                booking.movie_page(int(wanted), cinema or None, lang))
        except Exception:                       # рендер не має права ронити сторінку
            import traceback
            traceback.print_exc()
            pieces, preload = {}, {}

        markup = render.apply_static(markup, lang)
        markup = markup.replace('<html lang="uk">', '<html lang="%s">' % lang)

        if pieces.get("title"):
            markup = re.sub(r"<title>[^<]*</title>",
                            "<title>%s</title>" % render.esc(pieces["title"]), markup, count=1)
        if pieces.get("description"):
            markup = re.sub(r'(<meta name="description" content=")[^"]*"',
                            lambda m: m.group(1) + render.esc(pieces["description"]) + '"',
                            markup, count=1)
        if pieces.get("reel"):
            markup = markup.replace('id="reel" hidden', 'id="reel"')

        for name, value in pieces.items():
            if isinstance(value, str):
                markup = markup.replace("<!--ssr:%s-->" % name, value)

        # Якщо рендер не вдався, лишається заглушка — але вже мовою сторінки,
        # а не українською, як було досі.
        def placeholder(match):
            text = SSR_FALLBACK.get(match.group(1))
            return ('<p class="muted">%s</p>' % render.esc(i18n.t(text, lang))) if text else ""

        markup = re.sub(r"<!--ssr:([a-z]+)-->", placeholder, markup)

        payload = i18n.raw()
        head = "".join([
            self._json_script("__i18n", {"lang": lang,
                                         "dict": payload["dict"].get(lang, {}),
                                         "forms": payload["forms"]}),
            self._json_script("__preload", preload) if preload else "",
        ])
        markup = markup.replace("</head>", head + "</head>", 1)
        markup = markup.replace("<body>", "<body>" + render.header(
            lang, PAGE_KEYS.get(path, ""), cinemas, cinema), 1)
        markup = markup.replace("</body>", render.footer(lang) + "</body>", 1)
        return markup.encode("utf-8")

    @staticmethod
    def _json_script(node_id: str, value) -> str:
        # </script> усередині JSON закрив би тег і висипав дані в розмітку.
        body = json.dumps(value, ensure_ascii=False).replace("</", r"<\/")
        return '<script type="application/json" id="%s">%s</script>' % (node_id, body)

    def serve_static(self, path: str):
        rel = PAGES.get(path)
        if rel is None:
            rel = unquote(path).lstrip("/")
            if not rel or not SAFE_PATH.fullmatch(rel) or ".." in rel:
                return self.send_error_json("not_found", "Немає такої сторінки", 404)
        target = (STATIC_DIR / rel).resolve()
        if not target.is_file() or STATIC_DIR.resolve() not in target.parents:
            return self.send_error_json("not_found", "Немає такої сторінки", 404)

        if path in PAGES and target.suffix.lower() == ".html":
            try:
                body = self.render_page(path, target.read_text(encoding="utf-8"))
            except Exception:
                # Рендер не має права ронити сторінку: віддаємо шкаралупу, і
                # браузер збере її сам, як робив до цього.
                import traceback
                traceback.print_exc()
                body = target.read_bytes()
        else:
            body = target.read_bytes()
        suffix = target.suffix.lower()
        cache = ("public, max-age=604800" if rel.startswith("posters/")
                 else "no-cache")  # демо: несвіжий JS плутає більше, ніж економить
        self.send_response(200)
        self._base_headers(CONTENT_TYPES.get(suffix, "application/octet-stream"),
                           len(body), cache)
        self.end_headers()
        self._write_body(body)


def _sweeper(stop: threading.Event) -> None:
    """Двірник: звільняє прострочені місця, навіть якщо ніхто нічого не клікає."""
    last_refresh = 0.0
    while not stop.wait(SWEEP_INTERVAL):
        try:
            booking.sweep_expired()
            if time.time() - last_refresh > 900:
                seed.refresh_schedule()
                last_refresh = time.time()
        except Exception as err:  # двірник не має права впасти
            print(f"[sweeper] {type(err).__name__}: {err}")


def _bootstrap() -> None:
    """Доливає постери та прем'єри, якщо їх немає. Помилки не валять сервер."""
    if os.environ.get("KINEMO_SYNC", "1") == "0":
        return
    try:
        from tools import bootstrap
        bootstrap.fill_missing()
    except Exception:                             # мережа, ключі, будь-що
        import traceback
        print("[bootstrap] не вдалося долити контент:")
        traceback.print_exc()


def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    config.load_env()
    seed.ensure_seeded()
    stop = threading.Event()
    threading.Thread(target=_sweeper, args=(stop,), daemon=True).start()
    threading.Thread(target=_bootstrap, daemon=True).start()

    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    shown = "localhost" if host in ("0.0.0.0", "") else host
    print(f"Кінемо:  http://{shown}:{port}/")
    print(f"Монітор: http://{shown}:{port}/monitor")
    print(f"База:    {db.DB_PATH}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nЗупиняю…")
    finally:
        stop.set()
        httpd.server_close()
