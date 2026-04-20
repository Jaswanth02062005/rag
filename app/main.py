import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import health, ingest, query
from app.config import get_settings
from app.db.session import close_db, init_db
from app.storage.elasticsearch_client import close_es_client, ensure_elasticsearch_index
from app.storage.redis_cache import close_redis
from app.workers.kafka_producer import close_producer

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    await init_db()
    try:
        await ensure_elasticsearch_index(settings)
    except Exception as e:
        logger.warning("Elasticsearch index bootstrap skipped: %s", e)
    yield
    await close_producer()
    await close_redis()
    await close_es_client()
    await close_db()


app = FastAPI(title="Enterprise RAG", lifespan=lifespan)
app.include_router(health.router, tags=["health"])
app.include_router(query.router, tags=["query"])
app.include_router(ingest.router, tags=["ingest"])
