from __future__ import annotations

from celery.utils.log import get_task_logger

from shipsync.db import SessionLocal
from shipsync.services import DomainError, fulfill_order
from shipsync.workers.celery_app import celery_app

logger = get_task_logger(__name__)


@celery_app.task(
    bind=True,
    name="shipsync.fulfill_order",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_backoff_max=60,
    retry_jitter=True,
    max_retries=5,
)
def fulfill_order_task(self, order_id: str) -> dict:
    db = SessionLocal()
    try:
        order = fulfill_order(db, order_id, attempt=self.request.retries + 1)
        return {"order_id": str(order.id), "status": order.status}
    except DomainError as exc:
        # business failures should not endlessly retry stock issues
        if exc.code == "insufficient_stock":
            logger.error("fulfillment failed permanently: %s", exc.message)
            return {"order_id": order_id, "status": "failed", "error": exc.message}
        raise
    finally:
        db.close()
