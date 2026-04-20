from typing import Any, Literal

from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1)
    stream: bool = False


class ParsedQuery(BaseModel):
    category: str | None = None
    price_min: float | None = None
    price_max: float | None = None
    intent: Literal["search", "compare", "recommend", "unknown"] = "search"
    attributes: list[str] = Field(default_factory=list)


class QueryResponse(BaseModel):
    answer: str
    debug: dict[str, Any] | None = None
