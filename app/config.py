"""Локальні налаштування з .env.

Файл із ключами лежить поруч із проєктом і не потрапляє в репозиторій.
Змінна, вже задана в середовищі, має пріоритет — щоб на хостингу можна було
передати ключ через панель, не чіпаючи файлів.
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"


def load_env(path: Path = ENV_PATH) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
