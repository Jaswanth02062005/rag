import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.models import ChunkRow, ProductRow
from app.embeddings.openai_embed import embed_query
from app.llm.answers import generate_answer, validate_answer
from app.retrieval.context_builder import build_context
from app.retrieval.pg_filters import filter_product_ids
from app.retrieval.query_parser import (
    es_filters_from_parsed,
    parse_query_llm,
    pinecone_filter_from_parsed,
)
from app.retrieval.rerank import rerank_chunks
from app.retrieval.rrf import reciprocal_rank_fusion
from app.schemas.query import QueryResponse
from app.storage.elasticsearch_client import search_keyword_filtered
from app.storage.pinecone_store import pinecone_multi_query_fuse, pinecone_query
from app.storage.redis_cache import cache_get_json, cache_key_query, cache_set_json

logger = logging.getLogger(__name__)


async def _fetch_chunks(session: AsyncSession, ids: list[str]) -> dict[str, dict[str, Any]]:
    if not ids:
        return {}
    stmt = (
        select(ChunkRow, ProductRow)
        .join(ProductRow, ChunkRow.product_id == ProductRow.id)
        .where(ChunkRow.id.in_(ids))
    )
    rows = (await session.execute(stmt)).all()
    out: dict[str, dict[str, Any]] = {}
    for chunk, prod in rows:
        out[chunk.id] = {
            "chunk_id": chunk.id,
            "product_id": chunk.product_id,
            "text": chunk.text,
            "title": prod.title,
            "description": prod.description,
            "features": prod.features,
            "category": chunk.category or prod.category,
            "price": chunk.price if chunk.price is not None else prod.price,
            "tags": chunk.tags or prod.tags,
        }
    return out


async def handle_query(
    settings: Settings,
    session: AsyncSession,
    user_query: str,
) -> QueryResponse:
    cache_key = cache_key_query(user_query, settings.index_version)
    cached = await cache_get_json(settings, cache_key)
    if cached and isinstance(cached.get("answer"), str):
        return QueryResponse(answer=cached["answer"], debug={"cached": True} if settings.debug else None)

    structured = await parse_query_llm(settings, user_query)
    pg_ids = await filter_product_ids(session, structured)
    if pg_ids is not None and len(pg_ids) == 0:
        msg = "No items matched the structured filters in the catalog."
        return QueryResponse(answer=msg, debug={"structured": structured.model_dump()} if settings.debug else None)

    es_filters = es_filters_from_parsed(structured)
    es_hits = await search_keyword_filtered(settings, user_query, es_filters, size=50)
    if pg_ids is not None:
        allowed = set(pg_ids)
        es_hits = [h for h in es_hits if h.get("product_id") in allowed]

    es_ranked = [str(h.get("chunk_id") or h.get("_id")) for h in es_hits if h.get("chunk_id") or h.get("_id")]

    qvec = await embed_query(settings, user_query)
    pc_filter = pinecone_filter_from_parsed(structured, settings.index_version)
    if pg_ids is not None and len(pg_ids) <= 200:
        pc_filter = _merge_product_filter(pc_filter, pg_ids)

    pine_hits: list[dict[str, Any]] = []
    try:
        pine_hits = pinecone_multi_query_fuse(
            settings,
            qvec,
            top_k=40,
            chunk_types=["title", "description", "feature"],
            metadata_filter=None if pc_filter is None else pc_filter,
        )
    except Exception as e:
        logger.warning("Pinecone query failed, ES-only merge: %s", e)
        try:
            pine_hits = pinecone_query(settings, qvec, top_k=40, metadata_filter=pc_filter)
        except Exception as e2:
            logger.warning("Pinecone fallback failed: %s", e2)

    if pg_ids is not None and len(pg_ids) > 200:
        allowed = set(pg_ids)
        pine_hits = [h for h in pine_hits if (h.get("metadata") or {}).get("product_id") in allowed]

    pc_ranked = [str(h["id"]) for h in pine_hits]

    fused = reciprocal_rank_fusion([es_ranked, pc_ranked], k=60, top_n=40)
    fused_ids = [fid for fid, _ in fused]

    by_id = await _fetch_chunks(session, fused_ids)
    ordered_items = [by_id[i] for i in fused_ids if i in by_id]

    reranked = rerank_chunks(settings, user_query, ordered_items, top_k=15)
    context = build_context(reranked, settings)

    answer = await generate_answer(settings, user_query, context)
    final = await validate_answer(settings, user_query, context, answer)

    payload = {"answer": final}
    await cache_set_json(settings, cache_key, payload, settings.cache_ttl_seconds)

    debug: dict[str, Any] | None = None
    if settings.debug:
        debug = {
            "structured": structured.model_dump(),
            "es_top": es_ranked[:10],
            "pc_top": pc_ranked[:10],
            "fused_top": fused_ids[:10],
        }
    return QueryResponse(answer=final, debug=debug)


def _merge_product_filter(
    base: dict[str, Any] | None,
    product_ids: list[str],
) -> dict[str, Any]:
    pid_clause = {"product_id": {"$in": product_ids[:200]}}
    if base is None:
        return pid_clause
    return {"$and": [base, pid_clause]}
