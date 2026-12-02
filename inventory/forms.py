from decimal import Decimal

from django import forms
from django.db.models.functions import Lower

from core.forms import BootstrapMixin

from .models import Category, Product, Supplier


SEARCHABLE = {"data-searchable": "true"}


class ProductChoiceField(forms.ModelChoiceField):
    """Shows name, barcode and stock, so a long list is easy to search and tell apart."""

    def label_from_instance(self, product):
        code = f" ({product.code})" if product.code else ""
        return f"{product.name}{code} - {product.quantity.normalize():f} {product.unit} in stock"


class ProductForm(BootstrapMixin, forms.ModelForm):
    opening_stock = forms.DecimalField(
        required=False, min_value=Decimal("0"), max_digits=12, decimal_places=2,
        label="Opening stock",
        help_text="How many you already have on the shelf. Only used when adding a new product.",
    )

    class Meta:
        model = Product
        fields = ["name", "code", "category", "unit", "buying_price", "selling_price",
                  "reorder_level", "expiry_date", "is_active"]
        labels = {"code": "Barcode / product code"}
        widgets = {
            "expiry_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "category": forms.Select(attrs=SEARCHABLE),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.order_by(Lower("name"))
        if self.instance.pk:
            self.fields.pop("opening_stock")

    def clean_code(self):
        return (self.cleaned_data.get("code") or "").strip() or None

    def clean(self):
        cleaned = super().clean()
        for name in ("buying_price", "selling_price", "reorder_level"):
            value = cleaned.get(name)
            if value is not None and value < 0:
                self.add_error(name, "This cannot be negative.")
        return cleaned


class CategoryForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name"]


class SupplierForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Supplier
        fields = ["name", "phone", "email", "address"]


class ReceiveStockForm(BootstrapMixin, forms.Form):
    product = ProductChoiceField(
        queryset=Product.objects.none(),
        widget=forms.Select(attrs={**SEARCHABLE, "data-placeholder": "Type a product name or barcode..."}),
    )
    quantity = forms.DecimalField(min_value=Decimal("0.01"), max_digits=12, decimal_places=2)
    supplier = forms.ModelChoiceField(
        queryset=Supplier.objects.none(), required=False,
        widget=forms.Select(attrs={**SEARCHABLE, "data-placeholder": "Type to search suppliers..."}),
    )
    unit_cost = forms.DecimalField(
        required=False, min_value=Decimal("0"), max_digits=12, decimal_places=2,
        label="Buying price per unit", help_text="Leave blank to keep the current buying price.",
    )
    expiry_date = forms.DateField(
        required=False, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        help_text="Only if this delivery has a new expiry date.",
    )
    reference = forms.CharField(required=False, max_length=60, label="Delivery note / reference")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["product"].queryset = Product.objects.filter(is_active=True).order_by(Lower("name"))
        self.fields["supplier"].queryset = Supplier.objects.order_by(Lower("name"))


class AdjustStockForm(BootstrapMixin, forms.Form):
    product = ProductChoiceField(
        queryset=Product.objects.none(),
        widget=forms.Select(attrs={**SEARCHABLE, "data-placeholder": "Type a product name or barcode..."}),
    )
    change = forms.DecimalField(
        max_digits=12, decimal_places=2, label="Quantity change",
        help_text="Use a minus sign to remove stock, e.g. -3 for 3 damaged items.",
    )
    reason = forms.CharField(max_length=200, help_text="e.g. Damaged, Expired, Stock count correction")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["product"].queryset = Product.objects.filter(is_active=True).order_by(Lower("name"))
