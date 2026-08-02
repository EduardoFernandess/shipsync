# Deployment

Run API + Celery worker + Postgres + RabbitMQ + Redis.

Key env vars: `DATABASE_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `REDIS_URL`, `SECRET_KEY`.

Suitable for Docker VPS Compose, Railway/Render (web+worker), or AWS ECS with Amazon MQ/SQS alternatives and RDS.
