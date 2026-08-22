"""Уточнює координати кінотеатрів за їхніми адресами.

Координати в seed.py я спершу вписав приблизно — і мітки на мапі стояли не
там, де треба. Тут вони беруться з Nominatim, геокодера OpenStreetMap: без
ключів, але з обмеженням на частоту, тому між запитами є пауза.

    python -m tools.geocode          # показати, що знайшлося, і записати
    python -m tools.geocode --dry    # тільки показати
"""

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import db, seed  # noqa: E402

NOMINATIM = "https://nominatim.openstreetmap.org/search"
# Nominatim вимагає, щоб застосунок себе називав.
USER_AGENT = "Kinemo-Demo/1.0 (educational portfolio project)"
PAUSE = 1.2          # їхні правила: не частіше ніж раз на секунду


def geocode(address: str) -> tuple[float, float] | None:
    query = urllib.parse.urlencode({
        "q": address,
        "format": "jsonv2",
        "limit": "1",
        "addressdetails": "0",
    })
    request = urllib.request.Request(f"{NOMINATIM}?{query}",
                                     headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=25) as response:
        payload = json.loads(response.read())
    if not payload:
        return None
    return float(payload[0]["lat"]), float(payload[0]["lon"])


def main() -> int:
    parser = argparse.ArgumentParser(description="Координати кінотеатрів")
    parser.add_argument("--dry", action="store_true", help="не записувати в базу")
    args = parser.parse_args()

    seed.ensure_seeded()
    rows = db.query("SELECT id, name, address, lat, lon FROM cinemas ORDER BY sort, id")

    for cinema in rows:
        time.sleep(PAUSE)
        try:
            found = geocode(cinema["address"])
        except urllib.error.URLError as err:
            print(f"  ! мережа: {err.reason}")
            return 1

        if not found:
            print(f"  — не знайшов адресу: {cinema['address']}")
            continue

        lat, lon = found
        moved = _distance(cinema["lat"], cinema["lon"], lat, lon)
        print(f"  {cinema['name']}: {lat:.6f}, {lon:.6f}"
              f"  (було {cinema['lat']:.4f}, {cinema['lon']:.4f}; зсув {moved:.0f} м)")
        if not args.dry:
            with db.write_tx() as conn:
                conn.execute("UPDATE cinemas SET lat = ?, lon = ? WHERE id = ?",
                             (lat, lon, cinema["id"]))

    if args.dry:
        print("\nНічого не записано (--dry).")
    return 0


def _distance(lat1, lon1, lat2, lon2) -> float:
    """Груба відстань у метрах — щоб побачити, наскільки мітка їхала."""
    import math
    if lat1 is None or lon1 is None:
        return 0.0
    dx = (lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2)) * 111320
    dy = (lat2 - lat1) * 110540
    return math.hypot(dx, dy)


if __name__ == "__main__":
    raise SystemExit(main())
