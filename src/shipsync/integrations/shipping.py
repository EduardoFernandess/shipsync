from __future__ import annotations

import secrets

from shipsync.config import get_settings
from shipsync.models import Order


def create_label(order: Order) -> str:
    settings = get_settings()
    if settings.shipping_mode != "mock":
        raise RuntimeError("Only mock shipping is configured")
    return f"trk_{secrets.token_hex(6)}"
