"""Business rules for sales, voids, returns and credit repayments."""
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from core.services import log_activity
from inventory.models import Product, StockMovement
from inventory.services import StockError, change_stock

from .models import CreditPayment, Customer, Sale, SaleItem, SaleReturn

TWO_PLACES = Decimal("0.01")


class SaleError(Exception):
    """Raised when a sale operation is not allowed."""


def money(value):
    return Decimal(str(value)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _dec(value, label):
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise SaleError(f"{label} must be a number.")


def _next_receipt_no():
    prefix = f"{timezone.localdate():%Y%m%d}"
    number = Sale.objects.filter(receipt_no__startswith=prefix).count() + 1
    while Sale.objects.filter(receipt_no=f"{prefix}-{number:04d}").exists():
        number += 1
    return f"{prefix}-{number:04d}"


@transaction.atomic
def create_sale(user, items, customer=None, discount=0, payment_method=Sale.CASH, amount_paid=None):
    """Record a sale and reduce stock for every item, all or nothing.

    `items` is a list of dicts: {"product": Product or id, "quantity": n,
    optional "unit_price": price, optional "discount": line discount}.
    """
    if not items:
        raise SaleError("Add at least one product to the sale.")
    if payment_method not in dict(Sale.PAYMENT_CHOICES):
        raise SaleError("Unknown payment method.")
    if payment_method == Sale.CREDIT and customer is None:
        raise SaleError("Choose a customer for a credit sale.")
    discount = money(_dec(discount, "Discount"))
    if discount < 0:
        raise SaleError("Discount cannot be negative.")

    receipt_no = _next_receipt_no()
    sale = Sale.objects.create(
        receipt_no=receipt_no, customer=customer, cashier=user, payment_method=payment_method
    )

    subtotal = Decimal("0.00")
    for row in items:
        product = row["product"]
        if not isinstance(product, Product):
            product = Product.objects.get(pk=product)
        if not product.is_active:
            raise SaleError(f"{product.name} is not available for sale.")
        quantity = _dec(row["quantity"], "Quantity")
        if quantity <= 0:
            raise SaleError("Quantity must be more than zero.")
        price = money(row["unit_price"]) if row.get("unit_price") is not None else product.selling_price
        line_discount = money(row.get("discount") or 0)
        line_total = money(quantity * price) - line_discount
        if line_discount < 0 or line_total < 0:
            raise SaleError(f"Invalid discount for {product.name}.")
        try:
            change_stock(product, -quantity, StockMovement.SALE, user=user, reference=receipt_no)
        except StockError as error:
            raise SaleError(str(error))
        SaleItem.objects.create(
            sale=sale,
            product=product,
            quantity=quantity,
            unit_price=price,
            buying_price=product.buying_price,
            discount=line_discount,
            line_total=line_total,
        )
        subtotal += line_total

    if discount > subtotal:
        raise SaleError("Discount cannot be more than the sale total.")
    total = subtotal - discount

    if payment_method == Sale.CREDIT:
        paid = money(_dec(amount_paid if amount_paid is not None else 0, "Amount paid"))
        if paid < 0 or paid > total:
            raise SaleError("Amount paid must be between 0 and the sale total.")
        owed = total - paid
        if owed > 0:
            Customer.objects.filter(pk=customer.pk).update(balance=F("balance") + owed)
    else:
        paid = total

    sale.subtotal = subtotal
    sale.discount = discount
    sale.total = total
    sale.amount_paid = paid
    sale.save()
    log_activity(user, "Sale", f"Receipt {receipt_no}, total {total}, {payment_method}")
    return sale


@transaction.atomic
def void_sale(sale, user, reason):
    """Cancel a sale, put its stock back and cancel any unpaid credit."""
    sale = Sale.objects.select_for_update().get(pk=sale.pk)
    if sale.status == Sale.VOIDED:
        raise SaleError("This sale is already voided.")
    if not reason or not reason.strip():
        raise SaleError("A reason is required to void a sale.")
    if SaleReturn.objects.filter(sale_item__sale=sale).exists():
        raise SaleError("This sale has returns recorded and cannot be voided.")

    for item in sale.items.select_related("product"):
        change_stock(item.product, item.quantity, StockMovement.VOID, user=user,
                     reason=reason.strip(), reference=sale.receipt_no)

    due = sale.balance_due
    if sale.customer_id and due > 0:
        customer = Customer.objects.select_for_update().get(pk=sale.customer_id)
        customer.balance = max(Decimal("0.00"), customer.balance - due)
        customer.save(update_fields=["balance"])

    sale.status = Sale.VOIDED
    sale.void_reason = reason.strip()
    sale.voided_by = user
    sale.voided_at = timezone.now()
    sale.save()
    log_activity(user, "Sale voided", f"Receipt {sale.receipt_no}: {reason.strip()}")
    return sale


@transaction.atomic
def record_return(sale_item, quantity, user, reason):
    """Take back part or all of one sold item and refund its share of the line total."""
    item = SaleItem.objects.select_related("sale", "product").get(pk=sale_item.pk)
    sale = item.sale
    if sale.status != Sale.COMPLETED:
        raise SaleError("Returns can only be made on completed sales.")
    quantity = _dec(quantity, "Quantity")
    if quantity <= 0:
        raise SaleError("Quantity must be more than zero.")
    if not reason or not reason.strip():
        raise SaleError("A reason is required for a return.")
    remaining = item.quantity - item.returned_quantity
    if quantity > remaining:
        raise SaleError(f"Only {remaining} can still be returned for {item.product.name}.")

    refund = money(item.line_total * quantity / item.quantity)
    change_stock(item.product, quantity, StockMovement.RETURN, user=user,
                 reason=reason.strip(), reference=sale.receipt_no)
    sale_return = SaleReturn.objects.create(
        sale_item=item, quantity=quantity, refund_amount=refund, reason=reason.strip(), user=user
    )
    if sale.customer_id and sale.payment_method == Sale.CREDIT:
        customer = Customer.objects.select_for_update().get(pk=sale.customer_id)
        customer.balance -= min(refund, customer.balance)
        customer.save(update_fields=["balance"])
    log_activity(user, "Return", f"{quantity} x {item.product.name} from {sale.receipt_no}, refund {refund}")
    return sale_return


@transaction.atomic
def record_repayment(customer, amount, user, method=Sale.CASH):
    """A customer pays back some of what they owe."""
    amount = money(_dec(amount, "Amount"))
    if amount <= 0:
        raise SaleError("Amount must be more than zero.")
    if method == Sale.CREDIT:
        raise SaleError("Choose how the customer paid (cash, mobile money or card).")
    customer = Customer.objects.select_for_update().get(pk=customer.pk)
    if amount > customer.balance:
        raise SaleError(f"{customer.name} only owes {customer.balance}.")
    customer.balance -= amount
    customer.save(update_fields=["balance"])
    payment = CreditPayment.objects.create(customer=customer, amount=amount, method=method, user=user)
    log_activity(user, "Credit repayment", f"{customer.name} paid {amount}")
    return payment
