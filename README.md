# ShipSync

ShipSync is an order fulfillment orchestration service. It accepts orders over HTTP, reserves inventory, charges a mock payment provider, creates a mock shipping label, and records each worker step for observability. Background work runs on Celery with RabbitMQ, with retries and idempotent order state transitions.

## What was built

- Product and inventory catalog with availability checks
- Order creation with Idempotency-Key support
- Celery fulfillment pipeline: reserve → pay → label/ship
- Job run history per order step/attempt
- Payment webhook endpoint with event deduplication
- Docker Compose stack: API, worker, Postgres, Redis, RabbitMQ
- Pytest coverage for happy path, payment failure, and webhook dedup

## Technologies and why they were chosen

| Technology | Role | Why |
|---|---|---|
| FastAPI | Order/catalog API | Clear HTTP surface with OpenAPI |
| SQLAlchemy + Alembic | Persistence/migrations | Reliable transactional inventory updates |
| PostgreSQL | System of record | Row locks for reservation safety |
| Celery | Background orchestration | Retries, backoff, acks-late |
| RabbitMQ | Task broker | Production-grade queue semantics |
| Redis | Celery result backend | Lightweight task result store |
| Pydantic Settings | Configuration | Typed environment loading |
| Docker Compose | Local distributed topology | Multi-process realism |
| Pytest | Verification | Domain and API regression safety |

## What this project demonstrates

- Designing an order state machine that is safe under retries
- Separating API acknowledgment (202) from asynchronous fulfillment
- Inventory reservation with `SELECT … FOR UPDATE`
- Mock provider boundaries for payments and shipping
- Webhook idempotency

## Requirements

- Python 3.12+
- uv
- Docker / Docker Compose

## Quick start (Docker Compose)

```bash
git clone https://github.com/EduardoFernandess/shipsync.git
cd shipsync
cp .env.example .env
docker compose up --build
```

- API: http://localhost:8002/health
- Docs: http://localhost:8002/docs
- RabbitMQ UI: http://localhost:15672 (shipsync/shipsync)
- Postgres host port: `5434`
- Redis host port: `6381`

## Local run (API on the host)

```bash
git clone https://github.com/EduardoFernandess/shipsync.git
cd shipsync
cp .env.example .env
uv sync --group dev
docker compose up -d db redis rabbitmq
```

Host `.env` values:

```env
DATABASE_URL=postgresql+psycopg://shipsync:shipsync@127.0.0.1:5434/shipsync
REDIS_URL=redis://127.0.0.1:6381/0
CELERY_BROKER_URL=amqp://shipsync:shipsync@127.0.0.1:5672//
CELERY_RESULT_BACKEND=redis://127.0.0.1:6381/1
SECRET_KEY=dev-only-change-me-in-production-32chars
```

```bash
PYTHONPATH=src uv run alembic upgrade head
PYTHONPATH=src uv run uvicorn shipsync.main:app --reload --port 8002
```

Worker:

```bash
PYTHONPATH=src uv run celery -A shipsync.workers.celery_app.celery_app worker --loglevel=INFO
```

## Demo flow

```bash
curl -s -X POST http://localhost:8002/products \
  -H 'Content-Type: application/json' \
  -d '{"sku":"SKU-1","name":"Mug","price":"12.50","on_hand":5}'

curl -s -X POST http://localhost:8002/orders \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: demo-1' \
  -d '{"customer_email":"buyer@example.com","items":[{"sku":"SKU-1","quantity":1}]}'
```

Poll `GET /orders/{id}` until `status` is `shipped`.

To force a payment failure in local demos, order SKU `FAIL-PAY`.

## Tests

```bash
uv sync --group dev
uv run pytest
```

## Known limitations

- Payment and shipping providers are mocks
- No multi-warehouse inventory
- Notification/email step is omitted for scope control

## License

MIT
