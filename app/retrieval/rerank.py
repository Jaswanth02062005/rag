import logging
from typing import Any

from app.config import Settings

logger = logging.getLogger(__name__)

_model = None


def _cross_encoder(settings: Settings):
    global _model
    if _model is False:
        return None
    if _model is not None:
        return _model
    try:
        from sentence_transformers import CrossEncoder

        _model = CrossEncoder(settings.cross_encoder_model)
    except Exception as e:
        logger.warning("CrossEncoder not loaded: %s", e)
        _model = False
    return _model if _model is not False else None


def rerank_chunks(
    settings: Settings,
    query: str,
    items: list[dict[str, Any]],
    top_k: int = 15,
) -> list[dict[str, Any]]:
    model = _cross_encoder(settings)
    if model is None or not items:
        return items[:top_k]
    pairs = [[query, it.get("text") or it.get("text_snippet") or ""] for it in items]
    scores = model.predict(pairs)
    try:
        scores_list = scores.tolist()  # type: ignore[union-attr]
    except Exception:
        scores_list = list(scores)
    for it, s in zip(items, scores_list, strict=True):
        it["rerank_score"] = float(s)
    items.sort(key=lambda x: -x["rerank_score"])
    return items[:top_k]
