import csv

from django.http import HttpResponse
from django.shortcuts import render

from accounts.permissions import owner_required
from sales.models import Sale

from .services import build_credit_report, build_sales_report, build_stock_report, resolve_period


def _period(request):
    return resolve_period(
        request.GET.get("period", "today"), request.GET.get("start", ""), request.GET.get("end", "")
    )


@owner_required
def sales_report(request):
    period, start, end, label = _period(request)
    return render(request, "reports/sales.html", {
        "period": period, "start": start, "end": end, "label": label,
        "r": build_sales_report(start, end),
    })


@owner_required
def stock_report(request):
    return render(request, "reports/stock.html", {"r": build_stock_report()})


@owner_required
def credit_report(request):
    return render(request, "reports/credit.html", {"r": build_credit_report()})


def _csv_response(filename):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.write("\ufeff")  # lets Excel read the file as UTF-8
    return response, csv.writer(response)


@owner_required
def sales_csv(request):
    _, start, end, _ = _period(request)
    response, writer = _csv_response(f"sales-{start}-to-{end}.csv")
    writer.writerow(["Receipt", "Date", "Cashier", "Customer", "Payment", "Subtotal", "Discount",
                     "Total", "Paid", "Status"])
    sales = Sale.objects.select_related("cashier", "customer").filter(
        created_at__date__gte=start, created_at__date__lte=end
    ).order_by("created_at")
    for s in sales:
        writer.writerow([
            s.receipt_no, f"{s.created_at:%Y-%m-%d %H:%M}", s.cashier or "", s.customer or "Walk-in",
            s.get_payment_method_display(), s.subtotal, s.discount, s.total, s.amount_paid,
            s.get_status_display(),
        ])
    return response


@owner_required
def stock_csv(request):
    response, writer = _csv_response("stock.csv")
    writer.writerow(["Product", "Code", "Category", "Unit", "In stock", "Reorder level",
                     "Buying price", "Selling price", "Stock value (cost)", "Expiry date"])
    for p in build_stock_report()["products"]:
        writer.writerow([
            p.name, p.code or "", p.category or "", p.unit, p.quantity, p.reorder_level,
            p.buying_price, p.selling_price, p.quantity * p.buying_price, p.expiry_date or "",
        ])
    return response
