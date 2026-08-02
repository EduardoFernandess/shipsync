from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class ProductCreate(BaseModel):
    sku: str
    name: str
    price: Decimal
    on_hand: int = Field(ge=0)


class ProductOut(BaseModel):
    id: UUID
    sku: str
    name: str
    price: Decimal
    on_hand: int
    reserved: int
    available: int

    model_config = {"from_attributes": True}


class OrderItemIn(BaseModel):
    sku: str
    quantity: int = Field(ge=1)


class OrderCreate(BaseModel):
    customer_email: EmailStr
    items: list[OrderItemIn] = Field(min_length=1)
    idempotency_key: str | None = None


class OrderItemOut(BaseModel):
    sku: str
    quantity: int
    unit_price: Decimal


class OrderOut(BaseModel):
    id: UUID
    customer_email: EmailStr
    status: str
    total_amount: Decimal
    currency: str
    payment_ref: str | None
    tracking_number: str | None
    last_error: str | None
    items: list[OrderItemOut]

    model_config = {"from_attributes": True}
