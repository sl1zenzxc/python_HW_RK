import json
from urllib.parse import urlsplit
from pathlib import Path


def load_config(path):
    cfg = json.loads(Path(path).read_text(encoding="utf-8"))
    for url in cfg["urls"].values():
        if url is not None:
            p = urlsplit(url)
            if p.scheme != "http" or p.hostname not in ("localhost", "127.0.0.1", "::1") or p.username or p.password or p.query or p.fragment or p.path not in ("", "/"):
                raise ValueError("Разрешены только HTTP-адреса локального учебного стенда")
    for route in cfg["routes"].values():
        if not route.startswith("/") or route.startswith("//") or "://" in route:
            raise ValueError("Маршрут должен быть локальным путем")
    if not 5 <= cfg["parallel"] <= 10 or cfg["rounds"] < 20 or cfg["samples"] < 50 or not 0 < cfg["timeout"] <= 30 or not 0 < cfg["poll_seconds"] <= 30:
        raise ValueError("Недопустимые параметры проверок")
    return cfg
