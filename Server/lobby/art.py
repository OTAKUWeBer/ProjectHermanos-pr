from __future__ import annotations

from contextvars import ContextVar
from functools import lru_cache

from .codec import ASSET_DIR

ART_DIR = ASSET_DIR / "art"
CONTENT_TYPES = {".png": "image/png", ".jpg": "image/jpeg"}
base_url: ContextVar[str] = ContextVar("base_url", default="")


def url(name: str) -> str:
    return f"{base_url.get().rstrip('/')}/cdn/{name}"


@lru_cache(maxsize=None)
def catalogue() -> dict[str, object]:
    return {path.name: path for path in ART_DIR.iterdir() if path.suffix in CONTENT_TYPES}


@lru_cache(maxsize=None)
def load(name: str) -> tuple[bytes, str] | None:
    path = catalogue().get(name)
    return (path.read_bytes(), CONTENT_TYPES[path.suffix]) if path else None
