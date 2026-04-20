from typing import Any

import httpx


async def fetch_json_products(url: str, items_path: str | None = None) -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=60.0) as client:
        r = await client.get(url)
        r.raise_for_status()
        data = r.json()
    if items_path:
        cur: Any = data
        for part in items_path.split("."):
            cur = cur[part]
        if not isinstance(cur, list):
            raise ValueError("items_path must resolve to a list")
        return list(cur)
    if isinstance(data, list):
        return list(data)
    if isinstance(data, dict) and "items" in data:
        return list(data["items"])
    raise ValueError("Unexpected JSON shape; provide items_path")
