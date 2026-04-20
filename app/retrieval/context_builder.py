from typing import Any

import tiktoken

from app.config import Settings


def _encoding():
    try:
        return tiktoken.get_encoding("cl100k_base")
    except Exception:
        return None


def build_context(chunks: list[dict[str, Any]], settings: Settings, max_tokens: int = 3500) -> str:
    enc = _encoding()
    parts: list[str] = []
    used = 0
    for i, c in enumerate(chunks[:10], start=1):
        title = c.get("title") or c.get("product_id") or f"Item{i}"
        body = c.get("text") or c.get("text_snippet") or ""
        price = c.get("price")
        feat = c.get("features") or ""
        block = f"[{title} | price={price}]\n{body}\nFeatures: {feat}\n"
        add_tokens = len(enc.encode(block)) if enc else len(block) // 4
        if used + add_tokens > max_tokens:
            break
        parts.append(block)
        used += add_tokens
    return "\n".join(parts).strip()
