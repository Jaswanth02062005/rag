from app.chunking.semantic import product_to_chunks
from app.config import Settings


def test_product_to_chunks_multi_field():
    s = Settings(chunk_overlap_ratio=0.1)
    product = {
        "id": "p1",
        "title": "Gaming Laptop",
        "description": "Fast GPU. Good display.",
        "features": "RGB keyboard",
        "category": "laptop",
        "price": 79999.0,
        "tags": ["gaming"],
    }
    chunks = product_to_chunks(product, s)
    types = {c.chunk_type for c in chunks}
    assert "title" in types
    assert all(c.product_id == "p1" for c in chunks)
