"""Stock rules live here so every screen changes stock the same, safe way."""
from decimal import Decimal, InvalidOperation

from django.db import transaction

from core.services import log_activity

from .models import Product, StockMovement


class StockError(Exception):
    """Raised when a stock change is not allowed (e.g. not enough stock)."""


def _to_decimal(value, label="Quantity"):
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise StockError(f"{label} must be a number.")


@transaction.atomic
def change_stock(product, delta, movement_type, user=None, reason="", supplier=None,
                 unit_cost=None, reference=""):
    """Add (positive) or remove (negative) stock and record the movement."""
    delta = _to_decimal(delta)
    product = Product.objects.select_for_update().get(pk=getattr(product, "pk", product))
    new_quantity = product.quantity + delta
    if new_quantity < 0:
        raise StockError(f"Not enough stock for {product.name} (available: {product.quantity}).")
    product.quantity = new_quantity
    product.save(update_fields=["quantity"])
    return StockMovement.objects.create(
        product=product,
        movement_type=movement_type,
        quantity=delta,
        balance_after=new_quantity,
        supplier=supplier,
        unit_cost=unit_cost,
        reason=reason,
        reference=reference,
        user=user,
    )


@transaction.atomic
def receive_stock(product, quantity, user, supplier=None, unit_cost=None, expiry_date=None, reference=""):
    quantity = _to_decimal(quantity)
    if quantity <= 0:
        raise StockError("Quantity received must be more than zero.")
    movement = change_stock(
        product, quantity, StockMovement.IN, user=user, supplier=supplier,
        unit_cost=unit_cost, reference=reference,
    )
    updates = {}
    if unit_cost is not None:
        updates["buying_price"] = unit_cost
    if expiry_date is not None:
        updates["expiry_date"] = expiry_date
    if updates:
        Product.objects.filter(pk=movement.product_id).update(**updates)
    log_activity(user, "Stock received", f"{quantity} x {movement.product.name}")
    return movement


@transaction.atomic
def adjust_stock(product, delta, user, reason):
    """Record damaged, expired or lost goods (negative) or a count correction."""
    delta = _to_decimal(delta)
    if delta == 0:
        raise StockError("Adjustment cannot be zero.")
    if not reason or not reason.strip():
        raise StockError("A reason is required for a stock adjustment.")
    movement = change_stock(product, delta, StockMovement.ADJUST, user=user, reason=reason.strip())
    log_activity(user, "Stock adjusted", f"{delta} x {movement.product.name}: {reason.strip()}")
    return movement
