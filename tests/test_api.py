import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from shipsync.db import Base, get_db
from shipsync.main import create_app
from shipsync.workers import tasks as task_module


@pytest.fixture
def client(monkeypatch):
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    def eager_delay(order_id: str):
        db = TestingSession()
        try:
            from shipsync.integrations.payments import PaymentError
            from shipsync.services import DomainError, fulfill_order

            try:
                fulfill_order(db, order_id, attempt=1)
            except (PaymentError, DomainError):
                db.rollback()
        finally:
            db.close()

    monkeypatch.setattr(task_module.fulfill_order_task, "delay", eager_delay)

    app = create_app()
    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_order_fulfillment_happy_path(client):
    product = client.post(
        "/products",
        json={"sku": "SKU-1", "name": "Mug", "price": "12.50", "on_hand": 5},
    )
    assert product.status_code == 201
    assert product.json()["available"] == 5

    order = client.post(
        "/orders",
        headers={"Idempotency-Key": "ord-1"},
        json={
            "customer_email": "buyer@example.com",
            "items": [{"sku": "SKU-1", "quantity": 2}],
        },
    )
    assert order.status_code == 202
    body = order.json()
    assert body["status"] == "shipped"
    assert body["payment_ref"]
    assert body["tracking_number"]
    assert body["total_amount"] == "25.00"

    again = client.post(
        "/orders",
        headers={"Idempotency-Key": "ord-1"},
        json={
            "customer_email": "buyer@example.com",
            "items": [{"sku": "SKU-1", "quantity": 2}],
        },
    )
    assert again.json()["id"] == body["id"]

    products = client.get("/products").json()
    assert products[0]["on_hand"] == 3
    assert products[0]["reserved"] == 0


def test_payment_failure_keeps_order_reserved(client):
    client.post(
        "/products",
        json={"sku": "FAIL-PAY", "name": "Trap", "price": "9.00", "on_hand": 2},
    )
    order = client.post(
        "/orders",
        json={
            "customer_email": "buyer@example.com",
            "items": [{"sku": "FAIL-PAY", "quantity": 1}],
        },
    )
    assert order.status_code == 202
    # response is created before/while task runs; fetch current state
    detail = client.get(f"/orders/{order.json()['id']}").json()
    assert detail["status"] == "reserved"
    assert detail["last_error"]


def test_webhook_dedup(client):
    first = client.post("/webhooks/payments", json={"id": "evt_1", "type": "charge.succeeded"})
    second = client.post("/webhooks/payments", json={"id": "evt_1", "type": "charge.succeeded"})
    assert first.json()["status"] == "accepted"
    assert second.json()["status"] == "duplicate"
