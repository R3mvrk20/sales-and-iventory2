from django.urls import path

from . import views

app_name = "reports"

urlpatterns = [
    path("sales/", views.sales_report, name="sales"),
    path("sales/export/", views.sales_csv, name="sales_csv"),
    path("stock/", views.stock_report, name="stock"),
    path("stock/export/", views.stock_csv, name="stock_csv"),
    path("credit/", views.credit_report, name="credit"),
]
