import json
import logging
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.session import get_session
from app.deps import ApiKeyDep, SettingsDep
from app.ingestion.cleaning import normalize_product
from app.ingestion.loaders.pdf_loader import pdf_to_text
from app.ingestion.pipeline import ingest_products
from app.workers.kafka_producer import send_ingest_event

logger = logging.getLogger(__name__)

router = APIRouter()


class ProductPayload(BaseModel):
    id: str
    title: str
    description: str = ""
    features: str = ""
    category: str = ""
    price: float | None = None
    tags: list[str] = Field(default_factory=list)
    source_uri: str | None = None


class IngestProductsBody(BaseModel):
    products: list[ProductPayload]
    async_kafka: bool = False


@router.post("/ingest/products")
async def ingest_products_route(
    body: IngestProductsBody,
    settings: SettingsDep,
    _: ApiKeyDep,
    session: AsyncSession = Depends(get_session),
):
    if not settings.openai_api_key:
        raise HTTPException(status_code=503, detail="OPENAI_API_KEY is not configured")
    if body.async_kafka:
        payload = {"type": "products", "products": [p.model_dump() for p in body.products]}
        await send_ingest_event(settings, payload)
        return {"status": "queued", "count": len(body.products)}
    raw = [p.model_dump() for p in body.products]
    stats = await ingest_products(settings, session, raw)
    return {"status": "indexed", **stats}


@router.post("/ingest/pdf")
async def ingest_pdf_route(
    settings: SettingsDep,
    _: ApiKeyDep,
    session: AsyncSession = Depends(get_session),
    file: UploadFile = File(...),
    product_id: str = "pdf-doc",
    category: str = "",
):
    if not settings.openai_api_key:
        raise HTTPException(status_code=503, detail="OPENAI_API_KEY is not configured")
    data = await file.read()
    text = pdf_to_text(data)
    product: dict[str, Any] = normalize_product(
        {
            "id": product_id,
            "title": file.filename or product_id,
            "description": text,
            "features": "",
            "category": category,
            "price": None,
            "tags": ["pdf"],
            "source_uri": file.filename,
        }
    )
    stats = await ingest_products(settings, session, [product])
    return {"status": "indexed", **stats}
