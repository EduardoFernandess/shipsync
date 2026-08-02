from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from shipsync.db import get_db
from shipsync.models import Inventory, Order, Product, WebhookEvent
from shipsync.schemas import OrderCreate, OrderItemOut, OrderOut, ProductCreate, ProductOut
from shipsync.services import DomainError, create_order, create_product
from shipsync.workers.tasks import fulfill_order_task

router = APIRouter()


def _product_out(product: Product, inventory: Inventory) -> ProductOut:
    return ProductOut(
        id=product.id,
        sku=product.sku,
        name=product.name,
        price=product.price,
        on_hand=inventory.on_hand,
        reserved=inventory.reserved,
        available=inventory.available,
    )


def _order_out(order: Order) -> OrderOut:
    return OrderOut(
        id=order.id,
        customer_email=order.customer_email,
        status=order.status,
        total_amount=order.total_amount,
        currency=order.currency,
        payment_ref=order.payment_ref,
        tracking_number=order.tracking_number,
        last_error=order.last_error,
        items=[
            OrderItemOut(sku=i.sku, quantity=i.quantity, unit_price=i.unit_price)
            for i in order.items
        ],
    )


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/products", response_model=ProductOut, status_code=201)
def add_product(payload: ProductCreate, db: Session = Depends(get_db)) -> ProductOut:
    try:
        product = create_product(
            db,
            sku=payload.sku,
            name=payload.name,
            price=payload.price,
            on_hand=payload.on_hand,
        )
    except DomainError as exc:
        raise HTTPException(status_code=400, detail={"code": exc.code, "message": exc.message}) from exc
    inventory = db.scalar(select(Inventory).where(Inventory.product_id == product.id))
    assert inventory is not None
    return _product_out(product, inventory)


@router.get("/products", response_model=list[ProductOut])
def list_products(db: Session = Depends(get_db)) -> list[ProductOut]:
    products = db.scalars(select(Product)).all()
    out = []
    for product in products:
        inventory = db.scalar(select(Inventory).where(Inventory.product_id == product.id))
        if inventory:
            out.append(_product_out(product, inventory))
    return out


@router.post("/orders", response_model=OrderOut, status_code=202)
def place_order(
    payload: OrderCreate,
    db: Session = Depends(get_db),
    x_idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> OrderOut:
    key = payload.idempotency_key or x_idempotency_key
    try:
        order = create_order(
            db,
            customer_email=payload.customer_email,
            items=[i.model_dump() for i in payload.items],
            idempotency_key=key,
        )
    except DomainError as exc:
        raise HTTPException(status_code=400, detail={"code": exc.code, "message": exc.message}) from exc

    if order.status == "pending":
        fulfill_order_task.delay(str(order.id))
        db.refresh(order)
    return _order_out(order)


@router.get("/orders/{order_id}", response_model=OrderOut)
def get_order(order_id: str, db: Session = Depends(get_db)) -> OrderOut:
    import uuid

    order = db.get(Order, uuid.UUID(order_id))
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return _order_out(order)


@router.post("/webhooks/payments")
def payment_webhook(payload: dict, db: Session = Depends(get_db)) -> dict[str, str]:
    event_id = str(payload.get("id") or payload.get("event_id") or "")
    if not event_id:
        raise HTTPException(status_code=400, detail="event id required")
    existing = db.scalar(select(WebhookEvent).where(WebhookEvent.event_id == event_id))
    if existing:
        return {"status": "duplicate"}
    db.add(
        WebhookEvent(
            provider="payments",
            event_id=event_id,
            payload=json.dumps(payload),
        )
    )
    db.commit()
    return {"status": "accepted"}
