from openai import AsyncOpenAI

from app.config import Settings


def _client(settings: Settings) -> AsyncOpenAI:
    return AsyncOpenAI(api_key=settings.openai_api_key or None)


async def generate_answer(settings: Settings, user_query: str, context: str) -> str:
    client = _client(settings)
    system = (
        "You are a helpful assistant. Use ONLY the provided context to answer the user's question. "
        "Do not hallucinate. Do not use outside knowledge. Answer clearly and concisely."
    )
    user = f"Context:\n{context}\n\nUser Query:\n{user_query}"
    resp = await client.chat.completions.create(
        model=settings.openai_chat_model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=0.2,
    )
    return (resp.choices[0].message.content or "").strip()


async def validate_answer(settings: Settings, user_query: str, context: str, draft: str) -> str:
    client = _client(settings)
    system = (
        "Verify the answer below against the context: "
        "Is every claim grounded in the provided context? "
        "Is any important information missing? "
        "Refine the answer if needed. Return the final answer only. No explanation."
    )
    user = f"Answer:\n{draft}\n\nContext:\n{context}\n\nUser Query:\n{user_query}"
    resp = await client.chat.completions.create(
        model=settings.openai_chat_model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=0,
    )
    return (resp.choices[0].message.content or "").strip()
