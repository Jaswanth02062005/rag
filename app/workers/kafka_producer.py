import json
import logging

from aiokafka import AIOKafkaProducer

from app.config import Settings

logger = logging.getLogger(__name__)

_producer: AIOKafkaProducer | None = None


async def _get_producer(settings: Settings) -> AIOKafkaProducer:
    global _producer
    if _producer is None:
        _producer = AIOKafkaProducer(
            bootstrap_servers=settings.kafka_bootstrap_servers.split(","),
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        )
        await _producer.start()
    return _producer


async def send_ingest_event(settings: Settings, payload: dict) -> None:
    try:
        p = await _get_producer(settings)
        await p.send_and_wait(settings.kafka_ingest_topic, payload)
    except Exception as e:
        logger.warning("Kafka send failed (is Kafka running?): %s", e)
        raise


async def close_producer() -> None:
    global _producer
    if _producer is not None:
        await _producer.stop()
        _producer = None
