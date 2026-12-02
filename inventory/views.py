from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, F, Q
from django.db.models.functions import Lower
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.permissions import owner_required, role_required
from core.models import ShopSettings
from core.services import log_activity

from .forms import (AdjustStockForm, CategoryForm, ProductForm, ReceiveStockForm,
                    SupplierForm)
from .models import Category, Product, StockMovement, Supplier
from .services import StockError, adjust_stock, receive_stock

stock_staff = role_required("store")  # store keeper (and the owner)


@login_required
def product_list(request):
    shop = ShopSettings.get()
    query = request.GET.get("q", "").strip()
    flt = request.GET.get("filter", "")
    products = Product.objects.select_related("category").order_by(Lower("name"))
    if query:
        products = products.filter(Q(name__icontains=query) | Q(code__icontains=query))
    today = timezone.localdate()
    if flt == "low":
        products = products.filter(is_active=True, quantity__lte=F("reorder_level"))
    elif flt == "expiring":
        products = products.filter(
            expiry_date__isnull=False,
            expiry_date__lte=today + timedelta(days=shop.expiry_warning_days),
            quantity__gt=0,
        )
    products = list(products)
    for product in products:
        product.near_expiry = product.is_near_expiry(shop.expiry_warning_days)
    return render(request, "inventory/product_list.html", {"products": products, "q": query, "filter": flt})


@owner_required
def product_add(request):
    form = ProductForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        product = form.save()
        opening = form.cleaned_data.get("opening_stock")
        if opening and opening > 0:
            receive_stock(product, opening, request.user, reference="Opening stock")
        log_activity(request.user, "Product added", product.name)
        messages.success(request, f"{product.name} added.")
        return redirect("inventory:product_list")
    return render(request, "form_page.html", {
        "title": "Add product", "form": form, "submit_label": "Save product",
        "back_url": "inventory:product_list",
    })


@owner_required
def product_edit(request, pk):
    product = get_object_or_404(Product, pk=pk)
    form = ProductForm(request.POST or None, instance=product)
    if request.method == "POST" and form.is_valid():
        changed = ", ".join(form.changed_data)
        form.save()
        if changed:
            log_activity(request.user, "Product edited", f"{product.name}: changed {changed}")
        messages.success(request, f"{product.name} updated.")
        return redirect("inventory:product_list")
    return render(request, "form_page.html", {
        "title": f"Edit {product.name}", "form": form, "submit_label": "Save changes",
        "back_url": "inventory:product_list",
        "subtitle": f"In stock: {product.quantity} {product.unit}. Change stock with Stock in or Adjust stock.",
    })


@stock_staff
def category_list(request):
    form = CategoryForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Category added.")
        return redirect("inventory:category_list")
    categories = Category.objects.annotate(product_count=Count("products")).order_by(Lower("name"))
    return render(request, "inventory/category_list.html", {"form": form, "categories": categories})


@stock_staff
def supplier_list(request):
    form = SupplierForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Supplier added.")
        return redirect("inventory:supplier_list")
    return render(request, "inventory/supplier_list.html", {"form": form, "suppliers": Supplier.objects.order_by(Lower("name"))})


@stock_staff
def stock_receive(request):
    initial = {}
    if request.GET.get("product"):
        initial["product"] = request.GET["product"]
    form = ReceiveStockForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            receive_stock(
                data["product"], data["quantity"], request.user, supplier=data["supplier"],
                unit_cost=data["unit_cost"], expiry_date=data["expiry_date"], reference=data["reference"],
            )
        except StockError as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, f"Received {data['quantity']} x {data['product'].name}.")
            return redirect("inventory:product_list")
    return render(request, "form_page.html", {
        "title": "Stock in", "subtitle": "Record a delivery from a supplier.", "form": form,
        "submit_label": "Add to stock", "back_url": "inventory:product_list",
    })


@stock_staff
def stock_adjust(request):
    initial = {}
    if request.GET.get("product"):
        initial["product"] = request.GET["product"]
    form = AdjustStockForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            adjust_stock(data["product"], data["change"], request.user, data["reason"])
        except StockError as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, f"Stock adjusted for {data['product'].name}.")
            return redirect("inventory:product_list")
    return render(request, "form_page.html", {
        "title": "Adjust stock", "subtitle": "Record damaged, expired or lost goods, or fix a count.",
        "form": form, "submit_label": "Save adjustment", "back_url": "inventory:product_list",
    })


@stock_staff
def movement_list(request):
    movements = StockMovement.objects.select_related("product", "user", "supplier")
    product_id = request.GET.get("product", "")
    move_type = request.GET.get("type", "")
    if product_id.isdigit():
        movements = movements.filter(product_id=product_id)
    if move_type in dict(StockMovement.TYPE_CHOICES):
        movements = movements.filter(movement_type=move_type)
    return render(request, "inventory/movement_list.html", {
        "movements": movements[:200], "products": Product.objects.order_by(Lower("name")),
        "types": StockMovement.TYPE_CHOICES, "selected_product": product_id, "selected_type": move_type,
    })
