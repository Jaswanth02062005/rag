from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ProductRow
from app.schemas.query import ParsedQuery


async def filter_product_ids(session: AsyncSession, p: ParsedQuery, limit: int = 5000) -> list[str] | None:
    if not p.category and p.price_max is None and p.price_min is None:
        return None
    stmt = select(ProductRow.id)
    if p.category:
        stmt = stmt.where(ProductRow.category == p.category)
    if p.price_max is not None:
        stmt = stmt.where(ProductRow.price.is_not(None)).where(ProductRow.price <= p.price_max)
    if p.price_min is not None:
        stmt = stmt.where(ProductRow.price.is_not(None)).where(ProductRow.price >= p.price_min)
    rows = (await session.execute(stmt.limit(limit))).scalars().all()
    return list(rows)
