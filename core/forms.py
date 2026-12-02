from django import forms

from .models import ShopSettings


class BootstrapMixin:
    """Give every form field the matching Bootstrap 5 class."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                css = "form-check-input"
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                css = "form-select"
            else:
                css = "form-control"
            widget.attrs["class"] = f"{widget.attrs.get('class', '')} {css}".strip()


class ShopSettingsForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = ShopSettings
        fields = ["shop_name", "address", "phone", "currency_symbol", "receipt_footer", "expiry_warning_days"]
        labels = {"expiry_warning_days": "Warn about expiry this many days ahead"}
