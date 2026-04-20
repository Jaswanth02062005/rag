from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    openai_api_key: str = ""
    openai_chat_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"

    pinecone_api_key: str = ""
    pinecone_index_name: str = "rag-chunks"
    pinecone_cloud: str = "aws"
    pinecone_region: str = "us-east-1"

    elasticsearch_url: str = "http://localhost:9200"

    database_url: str = "postgresql+asyncpg://rag:rag@localhost:5432/rag"

    redis_url: str = "redis://localhost:6379/0"

    kafka_bootstrap_servers: str = "localhost:9094"
    kafka_ingest_topic: str = "rag-ingest"
    kafka_dlq_topic: str = "rag-ingest-dlq"

    debug: bool = False
    api_key: str = ""
    index_version: int = 1
    cache_ttl_seconds: int = 300

    spacy_model: str = "en_core_web_sm"

    cross_encoder_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    chunk_overlap_ratio: float = 0.15
    es_index_name: str = "rag_chunks"
    pinecone_namespace: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
