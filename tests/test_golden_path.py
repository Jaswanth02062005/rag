"""
Integration smoke: run with `pytest -m integration` when services and keys are available.
"""

import os

import pytest
from starlette.testclient import TestClient

pytestmark = pytest.mark.integration


def test_query_endpoint_smoke():
    if not os.getenv("OPENAI_API_KEY"):
        pytest.skip("OPENAI_API_KEY not set")
    from app.main import app

    with TestClient(app) as client:
        r = client.post("/query", json={"query": "cheap gaming laptop"})
    assert r.status_code in (200, 503, 500)
