from decimal import Decimal

from django import forms

from core.forms import BootstrapMixin

from .models import Customer, Expense, Sale


class CustomerForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Customer
        fields = ["name", "phone", "address"]


class RepaymentForm(BootstrapMixin, forms.Form):
    amount = forms.DecimalField(min_value=Decimal("0.01"), max_digits=12, decimal_places=2)
    method = forms.ChoiceField(
        choices=[c for c in Sale.PAYMENT_CHOICES if c[0] != Sale.CREDIT], label="Paid by"
    )


class VoidForm(BootstrapMixin, forms.Form):
    reason = forms.CharField(max_length=200)


class ReturnForm(BootstrapMixin, forms.Form):
    quantity = forms.DecimalField(min_value=Decimal("0.01"), max_digits=12, decimal_places=2)
    reason = forms.CharField(max_length=200)


class ExpenseForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Expense
        fields = ["description", "category", "amount", "date"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def clean_amount(self):
        amount = self.cleaned_data["amount"]
        if amount <= 0:
            raise forms.ValidationError("Amount must be more than zero.")
        return amount
