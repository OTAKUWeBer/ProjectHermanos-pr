from __future__ import annotations

import json
from datetime import datetime, timezone
from functools import lru_cache

from .codec import ASSET_DIR

TABLE_DIR = ASSET_DIR / "tables"


@lru_cache(maxsize=None)
def rows(name: str) -> tuple[dict[str, object], ...]:
    raw = json.loads((TABLE_DIR / f"{name}.json").read_text(encoding="utf-8"))
    return tuple(dict(zip(raw["columns"], row)) for row in raw["rows"])


@lru_cache(maxsize=None)
def index(name: str, key: str) -> dict[object, dict[str, object]]:
    return {row[key]: row for row in rows(name)}


@lru_cache(maxsize=None)
def grouped(name: str, key: str) -> dict[object, tuple[dict[str, object], ...]]:
    out: dict[object, list[dict[str, object]]] = {}
    for row in rows(name):
        out.setdefault(row[key], []).append(row)
    return {group: tuple(items) for group, items in out.items()}


def number(value: object, default: int = 0) -> int:
    return default if value in ("", None) else int(value)


def split_numbers(value: object, separator: str = ";") -> list[int]:
    return [int(part) for part in str(value).split(separator) if part.strip()]


def timestamp(text: str) -> int:
    return int(datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp())


def format_time(moment: int) -> str:
    return datetime.fromtimestamp(moment, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def rolling_window(start_text: str, end_text: str, now: int) -> tuple[int, int]:
    start, end = timestamp(start_text), timestamp(end_text)
    length = end - start + 1
    if now > end:
        start += (now - start) // length * length
    return start, start + length - 1


def item_name(item_id: int) -> str:
    return str(index("ItemName", "Id").get(item_id, {}).get("Name", ""))
