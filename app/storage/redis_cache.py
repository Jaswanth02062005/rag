import hashlib
import json
import logging
from typing import Any

import redis.asyncio as redis

from app.config import Settings

logger = logging.getLogger(__name__)

_pool: redis.Redis | None = None


async def get_redis(settings: Settings) -> redis.Redis | None:
    global _pool
    if not settings.redis_url:
        return None
    if _pool is None:
        _pool = redis.from_url(settings.redis_url, decode_responses=True)
    return _pool


async def close_redis() -> None:
    global _pool
    if _pool is not None:
        await _pool.aclose()
        _pool = None


def cache_key_query(query: str, index_version: int) -> str:
    h = hashlib.sha256(f"{index_version}:{query.strip().lower()}".encode()).hexdigest()
    return f"rag:q:{h}"


async def cache_get_json(settings: Settings, key: str) -> Any | None:
    r = await get_redis(settings)
    if r is None:
        return None
    try:
        raw = await r.get(key)
        if raw is None:
            return None
        return json.loads(raw)
    except Exception as e:
        logger.warning("redis get failed: %s", e)
        return None


async def cache_set_json(settings: Settings, key: str, value: Any, ttl: int) -> None:
    r = await get_redis(settings)
    if r is None:
        return
    try:
        await r.setex(key, ttl, json.dumps(value))
    except Exception as e:
        logger.warning("redis set failed: %s", e)
