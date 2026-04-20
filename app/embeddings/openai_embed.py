from openai import AsyncOpenAI

from app.config import Settings


def _client(settings: Settings) -> AsyncOpenAI:
    return AsyncOpenAI(api_key=settings.openai_api_key or None)


async def embed_batch(settings: Settings, texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    client = _client(settings)
    resp = await client.embeddings.create(model=settings.openai_embedding_model, input=texts)
    return [d.embedding for d in resp.data]


async def embed_query(settings: Settings, text: str) -> list[float]:
    vecs = await embed_batch(settings, [text])
    return vecs[0] if vecs else []


async def embedding_dimension(settings: Settings) -> int:
    v = await embed_query(settings, "dimension probe")
    return len(v)
