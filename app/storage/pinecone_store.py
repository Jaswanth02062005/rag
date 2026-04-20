import logging
from typing import Any

from pinecone import Pinecone, ServerlessSpec

from app.config import Settings

logger = logging.getLogger(__name__)

_pc: Pinecone | None = None
_index_cache: dict[str, Any] = {}


def _get_pc(settings: Settings) -> Pinecone:
    global _pc
    if not settings.pinecone_api_key:
        raise RuntimeError("PINECONE_API_KEY is not set")
    if _pc is None:
        _pc = Pinecone(api_key=settings.pinecone_api_key)
    return _pc


def ensure_pinecone_index(settings: Settings, dimension: int) -> None:
    pc = _get_pc(settings)
    name = settings.pinecone_index_name
    existing: set[str] = set()
    try:
        li = pc.list_indexes()
        for item in getattr(li, "indexes", li) or []:
            if isinstance(item, dict):
                existing.add(item.get("name", ""))
            else:
                existing.add(getattr(item, "name", str(item)))
    except Exception:
        existing = set()
    if name in existing:
        return
    try:
        pc.create_index(
            name=name,
            dimension=dimension,
            metric="cosine",
            spec=ServerlessSpec(cloud=settings.pinecone_cloud, region=settings.pinecone_region),
        )
        logger.info("Created Pinecone index %s dim=%s", name, dimension)
    except Exception as e:
        logger.warning("Pinecone create_index skipped or failed: %s", e)


def get_pinecone_index(settings: Settings):
    key = settings.pinecone_index_name
    if key not in _index_cache:
        pc = _get_pc(settings)
        _index_cache[key] = pc.Index(settings.pinecone_index_name)
    return _index_cache[key]


def pinecone_upsert_vectors(
    settings: Settings,
    vectors: list[dict[str, Any]],
    namespace: str | None = None,
) -> None:
    if not vectors:
        return
    index = get_pinecone_index(settings)
    ns = namespace if namespace is not None else (settings.pinecone_namespace or None)
    batch_size = 100
    for i in range(0, len(vectors), batch_size):
        batch = vectors[i : i + batch_size]
        if ns:
            index.upsert(vectors=batch, namespace=ns)
        else:
            index.upsert(vectors=batch)


def pinecone_query(
    settings: Settings,
    vector: list[float],
    top_k: int,
    metadata_filter: dict[str, Any] | None = None,
    namespace: str | None = None,
) -> list[dict[str, Any]]:
    index = get_pinecone_index(settings)
    ns = namespace if namespace is not None else (settings.pinecone_namespace or None)
    kwargs: dict[str, Any] = {
        "vector": vector,
        "top_k": top_k,
        "include_metadata": True,
    }
    if metadata_filter:
        kwargs["filter"] = metadata_filter
    if ns:
        res = index.query(namespace=ns, **kwargs)
    else:
        res = index.query(**kwargs)
    matches = getattr(res, "matches", None) or res.get("matches", [])
    out: list[dict[str, Any]] = []
    for m in matches:
        mid = getattr(m, "id", None) or m.get("id")
        score = getattr(m, "score", None)
        if score is None:
            score = m.get("score", 0.0)
        meta = getattr(m, "metadata", None) or m.get("metadata") or {}
        out.append({"id": mid, "score": float(score), "metadata": dict(meta)})
    return out


def _filter_clauses(flt: dict[str, Any] | None) -> list[dict[str, Any]]:
    if flt is None:
        return []
    if isinstance(flt, dict) and "$and" in flt:
        return list(flt["$and"])
    return [flt]


def pinecone_multi_query_fuse(
    settings: Settings,
    vector: list[float],
    top_k: int,
    chunk_types: list[str],
    metadata_filter: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Query per chunk_type and fuse by max score per chunk_id."""
    scores: dict[str, float] = {}
    meta_by_id: dict[str, dict[str, Any]] = {}
    base_clauses = _filter_clauses(metadata_filter)
    for ct in chunk_types:
        flt: dict[str, Any] = {"$and": [{"chunk_type": {"$eq": ct}}, *base_clauses]}
        rows = pinecone_query(settings, vector, top_k=top_k, metadata_filter=flt)
        for r in rows:
            rid = str(r["id"])
            s = float(r["score"])
            if rid not in scores or s > scores[rid]:
                scores[rid] = s
                meta_by_id[rid] = dict(r.get("metadata") or {})
    fused = sorted(scores.items(), key=lambda x: -x[1])
    return [{"id": i, "score": s, "metadata": meta_by_id.get(i, {})} for i, s in fused[: top_k * 2]]
