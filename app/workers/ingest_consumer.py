import asyncio
import json
import logging

from aiokafka import AIOKafkaConsumer

from app.config import get_settings
from app.db.session import close_db, db_session
from app.ingestion.pipeline import ingest_products
from app.workers.kafka_producer import close_producer

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def run_consumer() -> None:
    settings = get_settings()
    consumer = AIOKafkaConsumer(
        settings.kafka_ingest_topic,
        bootstrap_servers=settings.kafka_bootstrap_servers.split(","),
        group_id="rag-ingest-workers",
        auto_offset_reset="earliest",
        enable_auto_commit=True,
    )
    await consumer.start()
    try:
        async for msg in consumer:
            try:
                payload = json.loads(msg.value.decode("utf-8"))
                if payload.get("type") != "products":
                    continue
                products = payload.get("products") or []
                async with db_session() as session:
                    await ingest_products(settings, session, products)
                logger.info("Processed ingest batch size=%s", len(products))
            except Exception as e:
                logger.exception("ingest consumer error (see %s for DLQ pattern): %s", settings.kafka_dlq_topic, e)
    finally:
        await consumer.stop()
        await close_db()
        await close_producer()


def main() -> None:
    asyncio.run(run_consumer())


if __name__ == "__main__":
    main()
