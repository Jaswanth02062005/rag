import re
from typing import Any


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def normalize_product(raw: dict[str, Any]) -> dict[str, Any]:
    tags = raw.get("tags") or []
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",") if t.strip()]
    price = raw.get("price")
    if price is not None:
        try:
            price = float(price)
        except (TypeError, ValueError):
            price = None
    return {
        "id": str(raw["id"]).strip(),
        "title": normalize_whitespace(str(raw.get("title") or "")),
        "description": normalize_whitespace(str(raw.get("description") or "")),
        "features": normalize_whitespace(str(raw.get("features") or "")),
        "category": normalize_whitespace(str(raw.get("category") or "")),
        "price": price,
        "tags": list(tags),
        "source_uri": raw.get("source_uri"),
        "extra_metadata": raw.get("extra_metadata") or {},
    }
