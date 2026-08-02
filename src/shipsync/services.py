from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from shipsync.integrations.payments import charge_order
from shipsync.integrations.shipping import create_label
from shipsync.models import Inventory, JobRun, Order, OrderItem, Product


class DomainError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        self.message = message
        super().__init__(message)


def create_product(db: Session, *, sku: str, name: str, price: Decimal, on_hand: int) -> Product:
    if db.scalar(select(Product).where(Product.sku == sku)):
        raise DomainError("sku_taken", "SKU already exists")
    product = Product(sku=sku, name=name, price=price)
    db.add(product)
    db.flush()
    db.add(Inventory(product_id=product.id, on_hand=on_hand, reserved=0))
    db.commit()
    db.refresh(product)
    return product


def create_order(db: Session, *, customer_email: str, items: list[dict], idempotency_key: str | None) -> Order:
    if idempotency_key:
        existing = db.scalar(select(Order).where(Order.idempotency_key == idempotency_key))
        if existing:
            return existing

    order = Order(customer_email=customer_email, status="pending", idempotency_key=idempotency_key)
    total = Decimal("0.00")
    db.add(order)
    db.flush()

    for item in items:
        product = db.scalar(select(Product).where(Product.sku == item["sku"]))
        if product is None:
            raise DomainError("unknown_sku", f"Unknown SKU {item['sku']}")
        inventory = db.scalar(select(Inventory).where(Inventory.product_id == product.id))
        if inventory is None or inventory.available < item["quantity"]:
            raise DomainError("insufficient_stock", f"Insufficient stock for {item['sku']}")
        line_total = product.price * item["quantity"]
        total += line_total
        db.add(
            OrderItem(
                order_id=order.id,
                product_id=product.id,
                sku=product.sku,
                quantity=item["quantity"],
                unit_price=product.price,
            )
        )

    order.total_amount = total
    db.commit()
    db.refresh(order)
    return order


def _log_job(db: Session, order_id, step: str, attempt: int, status: str, detail: str | None = None) -> None:
    db.add(JobRun(order_id=order_id, step=step, attempt=attempt, status=status, detail=detail))
    db.commit()


def fulfill_order(db: Session, order_id, attempt: int = 1) -> Order:
    if not isinstance(order_id, uuid.UUID):
        order_id = uuid.UUID(str(order_id))
    order = db.get(Order, order_id)
    if order is None:
        raise DomainError("not_found", "Order not found")

    # Idempotent terminal states
    if order.status in {"shipped", "cancelled"}:
        return order

    # 1) Reserve inventory
    if order.status == "pending":
        _log_job(db, order.id, "reserve_inventory", attempt, "started")
        for item in order.items:
            inventory = (
                db.execute(
                    select(Inventory).where(Inventory.product_id == item.product_id).with_for_update()
                )
                .scalar_one()
            )
            if inventory.available < item.quantity:
                order.status = "failed"
                order.last_error = f"Insufficient stock for {item.sku}"
                _log_job(db, order.id, "reserve_inventory", attempt, "failed", order.last_error)
                db.commit()
                raise DomainError("insufficient_stock", order.last_error)
            inventory.reserved += item.quantity
        order.status = "reserved"
        _log_job(db, order.id, "reserve_inventory", attempt, "succeeded")
        db.commit()

    # 2) Payment
    if order.status == "reserved":
        _log_job(db, order.id, "charge_payment", attempt, "started")
        try:
            payment_ref = charge_order(order)
        except Exception as exc:  # noqa: BLE001
            order.last_error = str(exc)
            _log_job(db, order.id, "charge_payment", attempt, "failed", str(exc))
            db.commit()
            raise
        order.payment_ref = payment_ref
        order.status = "paid"
        _log_job(db, order.id, "charge_payment", attempt, "succeeded", payment_ref)
        db.commit()

    # 3) Shipping label + commit stock
    if order.status == "paid":
        _log_job(db, order.id, "create_label", attempt, "started")
        tracking = create_label(order)
        for item in order.items:
            inventory = (
                db.execute(
                    select(Inventory).where(Inventory.product_id == item.product_id).with_for_update()
                )
                .scalar_one()
            )
            inventory.reserved -= item.quantity
            inventory.on_hand -= item.quantity
        order.tracking_number = tracking
        order.status = "shipped"
        order.last_error = None
        _log_job(db, order.id, "create_label", attempt, "succeeded", tracking)
        db.commit()

    db.refresh(order)
    return order


def release_reservation(db: Session, order: Order) -> None:
    if order.status != "reserved":
        return
    for item in order.items:
        inventory = db.scalar(select(Inventory).where(Inventory.product_id == item.product_id))
        if inventory:
            inventory.reserved = max(0, inventory.reserved - item.quantity)
    order.status = "cancelled"
    db.commit()
