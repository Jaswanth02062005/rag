import re
from dataclasses import dataclass
from typing import Any

from app.config import Settings


@dataclass
class Chunk:
    id: str
    product_id: str
    chunk_type: str
    text: str
    metadata: dict[str, Any]


def _split_paragraphs(text: str) -> list[str]:
    parts = re.split(r"\n\s*\n+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def _windows(sentences: list[str], overlap_ratio: float) -> list[str]:
    if not sentences:
        return []
    n = max(1, int(len(sentences) * (1 - overlap_ratio)))
    if n >= len(sentences):
        return [" ".join(sentences)]
    chunks_out: list[str] = []
    step = max(1, len(sentences) - n)
    i = 0
    while i < len(sentences):
        window = sentences[i : i + n]
        chunks_out.append(" ".join(window))
        advance = max(1, int(n * (1 - overlap_ratio)))
        i += advance
    return chunks_out


def chunk_text(
    text: str,
    product_id: str,
    chunk_type: str,
    base_metadata: dict[str, Any],
    settings: Settings,
) -> list[Chunk]:
    overlap = settings.chunk_overlap_ratio
    paras = _split_paragraphs(text)
    if not paras:
        return []
    chunks: list[Chunk] = []
    for pi, para in enumerate(paras):
        sents = re.split(r"(?<=[.!?])\s+", para)
        sents = [s for s in sents if s.strip()]
        if not sents:
            continue
        for wi, window_text in enumerate(_windows(sents, overlap)):
            cid = f"{product_id}:{chunk_type}:p{pi}:w{wi}"
            chunks.append(
                Chunk(
                    id=cid,
                    product_id=product_id,
                    chunk_type=chunk_type,
                    text=window_text,
                    metadata={**base_metadata, "chunk_type": chunk_type},
                )
            )
    return chunks


def product_to_chunks(product: dict[str, Any], settings: Settings) -> list[Chunk]:
    pid = str(product["id"])
    base = {
        "product_id": pid,
        "category": product.get("category") or "",
        "price": product.get("price"),
        "tags": product.get("tags") or [],
    }
    out: list[Chunk] = []
    for field, ctype in (
        ("title", "title"),
        ("description", "description"),
        ("features", "feature"),
    ):
        raw = (product.get(field) or "").strip()
        if not raw:
            continue
        out.extend(chunk_text(raw, pid, ctype, base, settings))
    if not out and product.get("title"):
        out.append(
            Chunk(
                id=f"{pid}:title:fallback",
                product_id=pid,
                chunk_type="title",
                text=str(product["title"]),
                metadata={**base, "chunk_type": "title"},
            )
        )
    return out
