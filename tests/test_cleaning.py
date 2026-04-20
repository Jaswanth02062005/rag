from app.ingestion.cleaning import normalize_product


def test_normalize_product_tags_string():
    p = normalize_product(
        {
            "id": "1",
            "title": "  A  ",
            "description": "d",
            "tags": "a, b",
            "price": "12.5",
        }
    )
    assert p["title"] == "A"
    assert p["tags"] == ["a", "b"]
    assert p["price"] == 12.5
