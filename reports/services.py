"""Report calculations.

Formulas (shown on the report page too):
  Revenue       = net sales (after discounts) - refunds given for returns
  Cost of goods = buying price x quantity of items sold - the same for items returned
  Gross profit  = revenue - cost of goods
  Net profit    = gross profit - expenses
"""
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, DecimalField, Q, Sum, Value
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone

from core.models import ShopSettings
from inventory.models import Product
from sales.models import Customer, Expense, Sale, SaleItem, SaleReturn

CENTS = Decimal("0.01")
ZERO = Decimal("0.00")


def q(value):
    return Decimal(value).quantize(CENTS)


def resolve_period(period, start="", end=""):
    """Turn the period picker into (period, start_date, end_date, label)."""
    today = timezone.localdate()
    if period == "yesterday":
        day = today - timedelta(days=1)
        return "yesterday", day, day, "Yesterday"
    if period == "week":
        return "week", today - timedelta(days=today.weekday()), today, "This week"
    if period == "month":
        return "month", today.replace(day=1), today, "This month"
    if period == "custom":
        try:
            first, last = date.fromisoformat(start), date.fromisoformat(end)
        except ValueError:
            first = last = today
        if first > last:
            first, last = last, first
        return "custom", first, last, f"{first:%d %b %Y} to {last:%d %b %Y}"
    return "today", today, today, "Today"


def build_sales_report(start, end):
    completed = Sale.objects.filter(
        status=Sale.COMPLETED, created_at__date__gte=start, created_at__date__lte=end
    )
    totals = completed.aggregate(
        count=Count("id"), subtotal=Sum("subtotal"), discount=Sum("discount"), net=Sum("total")
    )
    sold_items = SaleItem.objects.filter(
        sale__status=Sale.COMPLETED, sale__created_at__date__gte=start, sale__created_at__date__lte=end
    )
    returns = SaleReturn.objects.filter(
        created_at__date__gte=start, created_at__date__lte=end, sale_item__sale__status=Sale.COMPLETED
    )
    expenses = Expense.objects.filter(date__gte=start, date__lte=end)

    net_sales = totals["net"] or ZERO
    refunds = returns.aggregate(t=Sum("refund_amount"))["t"] or ZERO
    cost_sold = sum((b * qty for b, qty in sold_items.values_list("buying_price", "quantity")), ZERO)
    cost_returned = sum(
        (b * qty for b, qty in returns.values_list("sale_item__buying_price", "quantity")), ZERO
    )
    revenue = net_sales - refunds
    cost = cost_sold - cost_returned
    gross_profit = revenue - cost
    expense_total = expenses.aggregate(t=Sum("amount"))["t"] or ZERO

    by_payment = (
        completed.values("payment_method").annotate(count=Count("id"), total=Sum("total")).order_by("-total")
    )
    labels = dict(Sale.PAYMENT_CHOICES)
    by_payment = [
        {"method": labels.get(row["payment_method"], row["payment_method"]),
         "count": row["count"], "total": row["total"]}
        for row in by_payment
    ]
    daily = list(
        completed.annotate(day=TruncDate("created_at")).values("day")
        .annotate(count=Count("id"), total=Sum("total")).order_by("day")
    )
    top = list(
        sold_items.values("product__name", "product__unit")
        .annotate(qty=Sum("quantity"), revenue=Sum("line_total")).order_by("-qty", "product__name")[:10]
    )
    slow = list(
        Product.objects.filter(is_active=True, quantity__gt=0).annotate(
            sold=Coalesce(
                Sum("sale_items__quantity", filter=Q(
                    sale_items__sale__status=Sale.COMPLETED,
                    sale_items__sale__created_at__date__gte=start,
                    sale_items__sale__created_at__date__lte=end,
                )),
                Value(ZERO), output_field=DecimalField(),
            )
        ).order_by("sold", "name")[:10]
    )
    return {
        "sales_count": totals["count"] or 0,
        "subtotal": totals["subtotal"] or ZERO,
        "discount": totals["discount"] or ZERO,
        "net_sales": net_sales,
        "refunds": refunds,
        "revenue": revenue,
        "cost": q(cost),
        "gross_profit": q(gross_profit),
        "expenses": expense_total,
        "net_profit": q(gross_profit - expense_total),
        "by_payment": by_payment,
        "daily": daily,
        "top": top,
        "slow": slow,
    }


def build_stock_report():
    shop = ShopSettings.get()
    today = timezone.localdate()
    limit = today + timedelta(days=shop.expiry_warning_days)
    products = list(Product.objects.filter(is_active=True).select_related("category"))
    return {
        "products": products,
        "cost_value": q(sum((p.quantity * p.buying_price for p in products), ZERO)),
        "retail_value": q(sum((p.quantity * p.selling_price for p in products), ZERO)),
        "out_of_stock": [p for p in products if p.quantity <= 0],
        "low_stock": [p for p in products if 0 < p.quantity <= p.reorder_level],
        "expired": [p for p in products if p.expiry_date and p.expiry_date < today and p.quantity > 0],
        "expiring": [
            p for p in products
            if p.expiry_date and today <= p.expiry_date <= limit and p.quantity > 0
        ],
    }


def build_credit_report():
    customers = list(Customer.objects.filter(balance__gt=0).order_by("-balance"))
    return {"customers": customers, "total": sum((c.balance for c in customers), ZERO)}
