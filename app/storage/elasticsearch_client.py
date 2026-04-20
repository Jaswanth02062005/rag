import logging
from typing import Any

from elasticsearch import AsyncElasticsearch
from elasticsearch.helpers import async_bulk

from app.config import Settings

logger = logging.getLogger(__name__)

_client: AsyncElasticsearch | None = None


def es_mapping() -> dict[str, Any]:
    return {
        "settings": {"number_of_shards": 1, "number_of_replicas": 0},
        "mappings": {
            "properties": {
                "chunk_id": {"type": "keyword"},
                "product_id": {"type": "keyword"},
                "chunk_type": {"type": "keyword"},
                "text": {"type": "text"},
                "category": {"type": "keyword"},
                "price": {"type": "float"},
                "tags": {"type": "keyword"},
                "index_version": {"type": "integer"},
            }
        },
    }


def get_es_client(settings: Settings) -> AsyncElasticsearch:
    global _client
    if _client is None:
        _client = AsyncElasticsearch(hosts=[settings.elasticsearch_url])
    return _client


async def close_es_client() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None


async def ensure_elasticsearch_index(settings: Settings) -> None:
    client = get_es_client(settings)
    name = settings.es_index_name
    exists = await client.indices.exists(index=name)
    if not exists:
        m = es_mapping()
        await client.indices.create(index=name, mappings=m["mappings"], settings=m["settings"])
        logger.info("Created Elasticsearch index %s", name)


async def index_chunks_bulk(
    settings: Settings,
    docs: list[dict[str, Any]],
) -> None:
    if not docs:
        return
    client = get_es_client(settings)
    actions = [
        {
            "_index": settings.es_index_name,
            "_id": d["chunk_id"],
            "_source": d,
        }
        for d in docs
    ]
    await async_bulk(client, actions)


async def search_keyword_filtered(
    settings: Settings,
    query_text: str,
    filters: dict[str, Any],
    size: int = 50,
) -> list[dict[str, Any]]:
    client = get_es_client(settings)
    must: list[dict[str, Any]] = []
    if query_text.strip():
        must.append({"match": {"text": {"query": query_text}}})
    filter_clauses: list[dict[str, Any]] = []
    if filters.get("category"):
        filter_clauses.append({"term": {"category": filters["category"]}})
    if filters.get("price_max") is not None:
        filter_clauses.append({"range": {"price": {"lte": filters["price_max"]}}})
    if filters.get("price_min") is not None:
        filter_clauses.append({"range": {"price": {"gte": filters["price_min"]}}})

    root_query: dict[str, Any] = {
        "bool": {
            "must": must if must else [{"match_all": {}}],
            "filter": filter_clauses,
        }
    }
    resp = await client.search(index=settings.es_index_name, query=root_query, size=size)
    hits = resp.get("hits", {}).get("hits", [])
    out: list[dict[str, Any]] = []
    for h in hits:
        src = h.get("_source") or {}
        src["_score"] = h.get("_score", 0.0)
        src["_id"] = h.get("_id")
        out.append(src)
    return out
