import json
import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db.session import get_session
from app.deps import ApiKeyDep, SettingsDep
from app.retrieval.handle_query import handle_query
from app.schemas.query import QueryRequest, QueryResponse

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/query", response_model=QueryResponse)
async def post_query(
    body: QueryRequest,
    settings: SettingsDep,
    _: ApiKeyDep,
    session: AsyncSession = Depends(get_session),
):
    if not settings.openai_api_key:
        raise HTTPException(status_code=503, detail="OPENAI_API_KEY is not configured")
    return await handle_query(settings, session, body.query)


@router.post("/query/stream")
async def post_query_stream(
    body: QueryRequest,
    settings: SettingsDep,
    _: ApiKeyDep,
    session: AsyncSession = Depends(get_session),
):
    """Server-Sent Events: stage markers, then final validated answer (non-token streaming)."""

    if not settings.openai_api_key:
        raise HTTPException(status_code=503, detail="OPENAI_API_KEY is not configured")

    async def gen():
        try:
            yield f"data: {json.dumps({'stage': 'parse_retrieve'})}\n\n"
            result = await handle_query(settings, session, body.query)
            yield f"data: {json.dumps({'stage': 'done', 'answer': result.answer})}\n\n"
        except Exception as e:
            logger.exception("stream query failed")
            yield f"data: {json.dumps({'stage': 'error', 'detail': str(e)})}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")
