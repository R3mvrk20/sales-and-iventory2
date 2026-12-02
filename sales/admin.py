from django.contrib import admin

from .models import CreditPayment, Customer, Expense, Sale, SaleItem, SaleReturn


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "balance")
    search_fields = ("name", "phone")
    readonly_fields = ("balance",)


class SaleItemInline(admin.TabularInline):
    model = SaleItem
    extra = 0
    can_delete = False
    readonly_fields = ("product", "quantity", "unit_price", "buying_price", "discount", "line_total")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Sale)
class SaleAdmin(admin.ModelAdmin):
    list_display = ("receipt_no", "created_at", "cashier", "total", "payment_method", "status")
    list_filter = ("status", "payment_method")
    search_fields = ("receipt_no",)
    inlines = [SaleItemInline]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SaleReturn)
class SaleReturnAdmin(admin.ModelAdmin):
    list_display = ("created_at", "sale_item", "quantity", "refund_amount", "user")


@admin.register(CreditPayment)
class CreditPaymentAdmin(admin.ModelAdmin):
    list_display = ("created_at", "customer", "amount", "method", "user")


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ("date", "description", "category", "amount", "user")
    list_filter = ("category",)
