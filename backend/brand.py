"""Single brand source. Edit brand.json at the repo root to rename the app."""
import json
from functools import lru_cache
from pathlib import Path

_BRAND_PATH = Path(__file__).resolve().parent.parent / "brand.json"


@lru_cache(maxsize=1)
def load_brand() -> dict:
    try:
        data = json.loads(_BRAND_PATH.read_text(encoding="utf-8"))
    except Exception:
        data = {}
    name = str(data.get("name") or "Cliper AI").strip()
    return {
        "name": name,
        "nameUpper": str(data.get("nameUpper") or name.upper()),
        "slug": str(data.get("slug") or "cliper-ai"),
        "title": str(data.get("title") or name),
        "description": str(data.get("description") or name),
        "mark": str(data.get("mark") or "AI"),
        "basedOn": str(data.get("basedOn") or "Cheat Clip Pro"),
        "originalAuthor": str(data.get("originalAuthor") or "Galih Prastya Juansaputra (Johansa)"),
    }


BRAND = load_brand()
BRAND_NAME = BRAND["name"]
BRAND_SLUG = BRAND["slug"]
