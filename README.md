# Enterprise RAG (`million_rag`)

Implementation of the hybrid RAG pipeline from `rag-pipeline.pdf`, aligned with the flow in `rag-architecture.pdf`: ingest → chunk → multi-store index → query understanding → filter-first retrieval → Pinecone ANN → RRF merge → cross-encoder re-rank → grounded generation → validation, with Redis caching and Kafka-backed async ingest.

## Stack

- **API**: FastAPI, `POST /query`, `POST /query/stream` (SSE: stages + final answer), `POST /ingest/products`, `POST /ingest/pdf`
- **Stores**: Elasticsearch (BM25 + filters), Pinecone (vectors + metadata), PostgreSQL (catalog + chunks)
- **LLM / embeddings**: OpenAI (`OPENAI_CHAT_MODEL`, `OPENAI_EMBEDDING_MODEL`)
- **Query understanding**: OpenAI JSON parse + optional spaCy NER (`python -m spacy download en_core_web_sm`)
- **Re-ranking**: `sentence-transformers` CrossEncoder (`cross-encoder/ms-marco-MiniLM-L-6-v2`)
- **Cache**: Redis (full answer cache keyed by query + `INDEX_VERSION`)
- **Streaming ingest**: Kafka topic `KAFKA_INGEST_TOPIC` + worker `python -m app.workers.ingest_consumer`

## Local infrastructure

Start Colima (or Docker Desktop) so the Docker daemon is running, then bring up dependencies:

```bash
colima start   # if you use Colima + Homebrew docker; skip if you use Docker Desktop
```

**Compose command:** Homebrew installs a standalone binary `docker-compose`. If `docker compose` fails or prints `unknown shorthand flag: 'd'`, your shell may be using a different `docker` (for example **conda**). Prefer one of these:

```bash
docker-compose up -d
# or force Homebrew’s CLI:
/opt/homebrew/bin/docker compose up -d
```

To make `docker compose` work with Homebrew’s plugin, ensure `~/.docker/config.json` contains:

```json
{
  "cliPluginsExtraDirs": ["/opt/homebrew/lib/docker/cli-plugins"]
}
```

(Merge this key into an existing file if you already have one.) Then run `docker compose version` to confirm.

Check what you are actually invoking:

```bash
which docker
docker --version
```

Services: Postgres (`rag`/`rag`/`rag`), Redis, Elasticsearch (`http://localhost:9200`), Kafka (bootstrap **from the host**: `localhost:9094` — see `.env.example`).

**Pinecone** is external: set `PINECONE_API_KEY`, `PINECONE_INDEX_NAME`, `PINECONE_CLOUD`, `PINECONE_REGION`. The first ingest creates the serverless index if it does not exist (embedding dimension is detected from `text-embedding-3-small`).

## Configuration

Copy `.env.example` to `.env` and fill secrets. Optional: `API_KEY` — when set, send header `X-API-Key` on `/query` and `/ingest`.

- `INDEX_VERSION`: bump to invalidate Redis cache entries logically tied to an index generation.
- `DEBUG=1`: `/query` responses include a small `debug` object (structured parse, top ids).

## Run the API

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Ingest

**Synchronous JSON products** (writes Postgres, Elasticsearch, Pinecone):

```bash
curl -s -X POST http://localhost:8000/ingest/products \
  -H "Content-Type: application/json" \
  -d '{"products":[{"id":"l1","title":"Budget Laptop","description":"Good for work","features":"8GB RAM","category":"laptop","price":45000,"tags":["office"]}]}'
```

**Async via Kafka** (producer enqueue; run worker separately):

```bash
# same body with async_kafka: true
python -m app.workers.ingest_consumer
```

**PDF upload**:

```bash
curl -s -X POST "http://localhost:8000/ingest/pdf?product_id=doc1&category=manual" \
  -F "file=@./fixtures/sample.pdf"
```

## Query

```bash
curl -s -X POST http://localhost:8000/query -H "Content-Type: application/json" \
  -d '{"query":"laptop under 50000 for office"}' | jq .
```

**SSE** (non-token streaming: parse/retrieve stage, then final validated answer):

```bash
curl -N -X POST http://localhost:8000/query/stream -H "Content-Type: application/json" \
  -d '{"query":"best gaming laptop"}'
```

## Pinecone index spec

- **Metric**: cosine  
- **Dimension**: length of `text-embedding-3-small` vectors (1536 by default)  
- **Metadata** (per vector): `product_id`, `chunk_type` (`title` | `description` | `feature`), `category`, `price`, `tags` (string list), `text_snippet`, `index_version`  
- **Multi-vector retrieval**: per-query fusion across `chunk_type` queries (`pinecone_multi_query_fuse`).

## Elasticsearch index

Index name: `ES_INDEX_NAME` (default `rag_chunks`). Mapping includes `chunk_id`, `product_id`, `chunk_type`, `text`, `category`, `price`, `tags`, `index_version`. Created on API startup when the cluster is reachable.

## Postgres schema

Tables: `products`, `chunks`, `outbox` (outbox reserved for future reliable dispatch). SQLAlchemy `create_all` on startup.

## Tests

```bash
pytest tests/test_rrf.py tests/test_cleaning.py tests/test_chunking.py -q
```

Integration smoke (optional keys):

```bash
pytest tests/test_golden_path.py -m integration
```

## Shared ID strategy

- **Chunk id**: `{product_id}:{chunk_type}:p{paragraph}:w{window}` (plus fallbacks for short content).  
- **Elasticsearch `_id`**: same as `chunk_id`.  
- **Pinecone vector id**: same as `chunk_id`.  
- **Postgres** `chunks.id` / `pinecone_id`: same string for traceability across the three systems.
