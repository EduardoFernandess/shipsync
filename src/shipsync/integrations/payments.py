from __future__ import annotations

import secrets

from shipsync.config import get_settings
from shipsync.models import Order


class PaymentError(Exception):
    pass


def charge_order(order: Order) -> str:
    settings = get_settings()
    # Deterministic failure hook for demos/tests: SKU marker
    if any(item.sku == settings.payment_fail_sku for item in order.items):
        raise PaymentError("Mock payment provider declined the charge")
    if settings.payment_mode != "mock":
        raise PaymentError("Only mock payments are configured")
    return f"pay_{secrets.token_hex(8)}"
