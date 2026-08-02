# ShipSync Architecture

ShipSync coordinates ecommerce fulfillment as an API plus worker system.

```text
Client → FastAPI → Postgres
              └─ Celery task → RabbitMQ → Worker
                                           ├ reserve inventory
                                           ├ mock payment
                                           └ mock shipping label
```

Order statuses: `pending` → `reserved` → `paid` → `shipped` (or `failed`/`cancelled`).

Workers log `job_runs` for each step/attempt. Payment webhooks are stored once by `event_id`.
