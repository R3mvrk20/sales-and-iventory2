from django.urls import path

from . import views

app_name = "sales"

urlpatterns = [
    path("pos/", views.pos, name="pos"),
    path("pos/search/", views.pos_search, name="pos_search"),
    path("pos/checkout/", views.pos_checkout, name="pos_checkout"),
    path("", views.sale_list, name="sale_list"),
    path("<int:pk>/", views.sale_detail, name="sale_detail"),
    path("<int:pk>/receipt/", views.receipt, name="receipt"),
    path("<int:pk>/void/", views.sale_void, name="sale_void"),
    path("<int:pk>/return/<int:item_pk>/", views.sale_return, name="sale_return"),
    path("expenses/", views.expense_list, name="expense_list"),
    path("expenses/<int:pk>/delete/", views.expense_delete, name="expense_delete"),
    path("customers/", views.customer_list, name="customer_list"),
    path("customers/add/", views.customer_add, name="customer_add"),
    path("customers/<int:pk>/", views.customer_detail, name="customer_detail"),
]
