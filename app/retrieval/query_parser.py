import json
import logging
import re
from typing import Any

from openai import AsyncOpenAI

from app.config import Settings
from app.schemas.query import ParsedQuery

logger = logging.getLogger(__name__)

_nlp = None


def _load_spacy(settings: Settings):
    global _nlp
    if _nlp is False:
        return None
    if _nlp is not None:
        return _nlp
    try:
        import spacy

        _nlp = spacy.load(settings.spacy_model)
    except Exception as e:
        logger.warning("spaCy model not available (%s); NER merge skipped", e)
        _nlp = False
    return _nlp if _nlp is not False else None


def _ner_attributes(settings: Settings, text: str) -> list[str]:
    nlp = _load_spacy(settings)
    if nlp is None:
        return []
    doc = nlp(text[:5000])
    attrs: list[str] = []
    for ent in doc.ents:
        if ent.label_ in ("PRODUCT", "ORG", "MONEY", "QUANTITY", "CARDINAL"):
            attrs.append(ent.text.strip())
    return list(dict.fromkeys([a for a in attrs if a]))


async def parse_query_llm(settings: Settings, user_query: str) -> ParsedQuery:
    client = AsyncOpenAI(api_key=settings.openai_api_key or None)
    system = (
        "You are a query parser. Extract fields from the user query. "
        "Return JSON only with keys: category (string or empty), price_min (number or null), "
        "price_max (number or null), intent (search|compare|recommend|unknown), attributes (array of strings)."
    )
    user = f"Query: {user_query}"
    resp = await client.chat.completions.create(
        model=settings.openai_chat_model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        response_format={"type": "json_object"},
        temperature=0,
    )
    raw = resp.choices[0].message.content or "{}"
    data: dict[str, Any] = {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{[\s\S]*\}", raw)
        if m:
            data = json.loads(m.group(0))

    ner_attrs = _ner_attributes(settings, user_query)
    attrs = list(dict.fromkeys([*(data.get("attributes") or []), *ner_attrs]))

    intent = data.get("intent") or "search"
    if intent not in ("search", "compare", "recommend", "unknown"):
        intent = "unknown"

    return ParsedQuery(
        category=(data.get("category") or None) or None,
        price_min=_float_or_none(data.get("price_min")),
        price_max=_float_or_none(data.get("price_max")),
        intent=intent,
        attributes=attrs,
    )


def _float_or_none(v: Any) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def es_filters_from_parsed(p: ParsedQuery) -> dict[str, Any]:
    return {
        "category": p.category,
        "price_min": p.price_min,
        "price_max": p.price_max,
    }


def pinecone_filter_from_parsed(p: ParsedQuery, index_version: int) -> dict[str, Any] | None:
    clauses: list[dict[str, Any]] = [{"index_version": {"$eq": index_version}}]
    if p.category:
        clauses.append({"category": {"$eq": p.category}})
    if p.price_max is not None:
        clauses.append({"price": {"$lte": float(p.price_max)}})
    if p.price_min is not None:
        clauses.append({"price": {"$gte": float(p.price_min)}})
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}
