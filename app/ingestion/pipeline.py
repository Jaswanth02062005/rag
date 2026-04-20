import logging
from typing import Any

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.chunking.semantic import Chunk, product_to_chunks
from app.config import Settings
from app.db.models import ChunkRow, ProductRow
from app.embeddings.openai_embed import embed_batch, embedding_dimension
from app.storage.elasticsearch_client import index_chunks_bulk
from app.storage.pinecone_store import ensure_pinecone_index, pinecone_upsert_vectors

logger = logging.getLogger(__name__)

_SNIP_LEN = 800


def _pinecone_metadata(c: Chunk, index_version: int) -> dict[str, Any]:
    meta: dict[str, Any] = {
        "product_id": c.product_id,
        "chunk_type": c.chunk_type,
        "category": c.metadata.get("category") or "",
        "text_snippet": (c.text[:_SNIP_LEN] if c.text else ""),
        "index_version": index_version,
    }
    price = c.metadata.get("price")
    if price is not None:
        meta["price"] = float(price)
    tags = c.metadata.get("tags") or []
    if tags:
        meta["tags"] = [str(t) for t in tags][:32]
    return meta


async def ingest_products(
    settings: Settings,
    session: AsyncSession,
    products: list[dict[str, Any]],
) -> dict[str, Any]:
    from app.ingestion.cleaning import normalize_product

    normalized = [normalize_product(p) for p in products]
    if settings.pinecone_api_key:
        dim = await embedding_dimension(settings)
        ensure_pinecone_index(settings, dim)

    all_chunks: list[Chunk] = []
    for p in normalized:
        all_chunks.extend(product_to_chunks(p, settings))

    texts = [c.text for c in all_chunks]
    vectors = await embed_batch(settings, texts)

    es_docs: list[dict[str, Any]] = []
    pine_vectors: list[dict[str, Any]] = []
    for c, vec in zip(all_chunks, vectors, strict=True):
        es_docs.append(
            {
                "chunk_id": c.id,
                "product_id": c.product_id,
                "chunk_type": c.chunk_type,
                "text": c.text,
                "category": c.metadata.get("category") or "",
                "price": c.metadata.get("price"),
                "tags": c.metadata.get("tags") or [],
                "index_version": settings.index_version,
            }
        )
        pine_vectors.append(
            {
                "id": c.id,
                "values": vec,
                "metadata": _pinecone_metadata(c, settings.index_version),
            }
        )

    for p in normalized:
        ins = pg_insert(ProductRow).values(
            id=p["id"],
            title=p["title"],
            description=p["description"],
            features=p["features"],
            category=p["category"],
            price=p["price"],
            tags=p["tags"],
            source_uri=p.get("source_uri"),
            extra_metadata=p.get("extra_metadata") or {},
        )
        upsert = ins.on_conflict_do_update(
            index_elements=[ProductRow.id],
            set_={
                "title": ins.excluded.title,
                "description": ins.excluded.description,
                "features": ins.excluded.features,
                "category": ins.excluded.category,
                "price": ins.excluded.price,
                "tags": ins.excluded.tags,
                "source_uri": ins.excluded.source_uri,
                "extra_metadata": ins.excluded.extra_metadata,
            },
        )
        await session.execute(upsert)

    pids = [p["id"] for p in normalized]
    if pids:
        await session.execute(delete(ChunkRow).where(ChunkRow.product_id.in_(pids)))

    for c in all_chunks:
        session.add(
            ChunkRow(
                id=c.id,
                product_id=c.product_id,
                chunk_type=c.chunk_type,
                text=c.text,
                category=c.metadata.get("category") or "",
                price=c.metadata.get("price"),
                tags=c.metadata.get("tags") or [],
                pinecone_id=c.id,
                index_version=settings.index_version,
            )
        )

    await session.commit()

    await index_chunks_bulk(settings, es_docs)
    pinecone_upsert_vectors(settings, pine_vectors)

    logger.info("Ingested %s products, %s chunks", len(normalized), len(all_chunks))
    return {"products": len(normalized), "chunks": len(all_chunks)}
