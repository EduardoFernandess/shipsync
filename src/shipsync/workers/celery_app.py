from celery import Celery

from shipsync.config import get_settings

settings = get_settings()

celery_app = Celery(
    "shipsync",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["shipsync.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_default_queue="shipsync",
    task_routes={"shipsync.workers.tasks.*": {"queue": "shipsync"}},
    broker_connection_retry_on_startup=True,
)
