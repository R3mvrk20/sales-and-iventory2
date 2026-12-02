import json
from datetime import date
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Q, Sum
from django.db.models.functions import Lower
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.permissions import role_required
from core.services import log_activity
from inventory.models import Product

from .forms import CustomerForm, ExpenseForm, RepaymentForm, ReturnForm, VoidForm
from .models import Customer, Expense, Sale, SaleItem
from .services import SaleError, create_sale, record_repayment, record_return, void_sale

sales_staff = role_required("sales")  # sales staff (and the owner)
owner_only = role_required()


def _can_view(user, sale):
    return user.is_owner or sale.cashier_id == user.pk


# ---------------- point of sale ----------------
@sales_staff
def pos(request):
    return render(request, "sales/pos.html", {
        "customers": Customer.objects.order_by(Lower("name")),
        "payment_choices": Sale.PAYMENT_CHOICES,
    })


@sales_staff
def pos_search(request):
    query = request.GET.get("q", "").strip()
    if not query:
        return JsonResponse({"results": []})
    products = Product.objects.filter(is_active=True)
    exact = products.filter(code=query)
    found = exact if exact.exists() else products.filter(
        Q(name__icontains=query) | Q(code__icontains=query)
    )[:20]
    return JsonResponse({"results": [
        {"id": p.pk, "name": p.name, "code": p.code or "", "price": str(p.selling_price),
         "stock": str(p.quantity), "unit": p.unit}
        for p in found
    ]})


@sales_staff
@require_POST
def pos_checkout(request):
    """Receives the cart as JSON. Prices always come from the database, never the browser."""
    try:
        data = json.loads(request.body)
        items = [
            {"product": int(row["product"]), "quantity": Decimal(str(row["quantity"]))}
            for row in data.get("items", [])
        ]
        customer = Customer.objects.get(pk=int(data["customer"])) if data.get("customer") else None
        amount_paid = data.get("amount_paid")
        sale = create_sale(
            request.user, items, customer=customer, discount=data.get("discount") or 0,
            payment_method=data.get("payment_method", Sale.CASH),
            amount_paid=None if amount_paid in (None, "") else amount_paid,
        )
    except SaleError as error:
        return JsonResponse({"ok": False, "error": str(error)}, status=400)
    except (ValueError, KeyError, TypeError, InvalidOperation, Product.DoesNotExist, Customer.DoesNotExist):
        return JsonResponse(
            {"ok": False, "error": "Something was wrong with the sale. Please check it and try again."},
            status=400,
        )
    return JsonResponse({"ok": True, "receipt_url": reverse("sales:receipt", args=[sale.pk])})


# ---------------- sales history ----------------
@sales_staff
def sale_list(request):
    sales = Sale.objects.select_related("cashier", "customer")
    if not request.user.is_owner:
        sales = sales.filter(cashier=request.user)
    day = request.GET.get("date", "")
    if day:
        try:
            sales = sales.filter(created_at__date=date.fromisoformat(day))
        except ValueError:
            day = ""
    total = sales.filter(status=Sale.COMPLETED).aggregate(t=Sum("total"))["t"] or Decimal("0.00")
    return render(request, "sales/sale_list.html", {"sales": sales[:200], "total": total, "date": day})


@sales_staff
def sale_detail(request, pk):
    sale = get_object_or_404(Sale.objects.select_related("customer", "cashier", "voided_by"), pk=pk)
    if not _can_view(request.user, sale):
        raise PermissionDenied
    items = list(sale.items.select_related("product"))
    for item in items:
        item.returned = item.returned_quantity
        item.returnable = item.quantity - item.returned
    return render(request, "sales/sale_detail.html", {
        "sale": sale, "items": items, "void_form": VoidForm(), "return_form": ReturnForm(),
    })


@sales_staff
def receipt(request, pk):
    sale = get_object_or_404(Sale.objects.select_related("customer", "cashier"), pk=pk)
    if not _can_view(request.user, sale):
        raise PermissionDenied
    return render(request, "sales/receipt.html", {"sale": sale, "items": sale.items.select_related("product")})


@owner_only
@require_POST
def sale_void(request, pk):
    sale = get_object_or_404(Sale, pk=pk)
    form = VoidForm(request.POST)
    if form.is_valid():
        try:
            void_sale(sale, request.user, form.cleaned_data["reason"])
            messages.success(request, f"Receipt {sale.receipt_no} voided and stock restored.")
        except SaleError as error:
            messages.error(request, str(error))
    else:
        messages.error(request, "Please give a reason for voiding the sale.")
    return redirect("sales:sale_detail", pk=pk)


@owner_only
@require_POST
def sale_return(request, pk, item_pk):
    item = get_object_or_404(SaleItem, pk=item_pk, sale_id=pk)
    form = ReturnForm(request.POST)
    if form.is_valid():
        try:
            result = record_return(item, form.cleaned_data["quantity"], request.user, form.cleaned_data["reason"])
            messages.success(request, f"Return recorded. Refund due: {result.refund_amount}.")
        except SaleError as error:
            messages.error(request, str(error))
    else:
        messages.error(request, "Enter a valid quantity and a reason for the return.")
    return redirect("sales:sale_detail", pk=pk)


# ---------------- customers ----------------
@sales_staff
def customer_list(request):
    query = request.GET.get("q", "").strip()
    customers = Customer.objects.order_by(Lower("name"))
    if query:
        customers = customers.filter(Q(name__icontains=query) | Q(phone__icontains=query))
    if request.GET.get("filter") == "owing":
        customers = customers.filter(balance__gt=0)
    return render(request, "sales/customer_list.html", {
        "customers": customers, "q": query, "filter": request.GET.get("filter", ""),
    })


@sales_staff
def customer_add(request):
    form = CustomerForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Customer added.")
        return redirect("sales:customer_list")
    return render(request, "form_page.html", {
        "title": "Add customer", "form": form, "submit_label": "Save customer",
        "back_url": "sales:customer_list",
    })


@sales_staff
def customer_detail(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    form = RepaymentForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            record_repayment(customer, form.cleaned_data["amount"], request.user, form.cleaned_data["method"])
        except SaleError as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, "Payment recorded.")
            return redirect("sales:customer_detail", pk=pk)
    customer.refresh_from_db()
    return render(request, "sales/customer_detail.html", {
        "customer": customer, "form": form,
        "sales": customer.sales.all()[:50], "payments": customer.payments.all()[:50],
    })


# ---------------- expenses (owner) ----------------
def _date_or(value, fallback):
    try:
        return date.fromisoformat(value)
    except ValueError:
        return fallback


@owner_only
def expense_list(request):
    today = timezone.localdate()
    start = _date_or(request.GET.get("start", ""), today.replace(day=1))
    end = _date_or(request.GET.get("end", ""), today)
    form = ExpenseForm(request.POST or None, initial={"date": today})
    if request.method == "POST" and form.is_valid():
        expense = form.save(commit=False)
        expense.user = request.user
        expense.save()
        log_activity(request.user, "Expense added", f"{expense.description}: {expense.amount}")
        messages.success(request, "Expense recorded.")
        return redirect("sales:expense_list")
    expenses = Expense.objects.select_related("user").filter(date__gte=start, date__lte=end)
    total = expenses.aggregate(t=Sum("amount"))["t"] or Decimal("0.00")
    return render(request, "sales/expense_list.html", {
        "form": form, "expenses": expenses, "total": total, "start": start, "end": end,
    })


@owner_only
@require_POST
def expense_delete(request, pk):
    expense = get_object_or_404(Expense, pk=pk)
    log_activity(request.user, "Expense deleted", f"{expense.description}: {expense.amount}")
    expense.delete()
    messages.success(request, "Expense deleted.")
    return redirect("sales:expense_list")
