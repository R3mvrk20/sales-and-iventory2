from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from sales.models import Customer

from .forms import AdjustStockForm, ReceiveStockForm
from .models import Product, Supplier

PASSWORD = "pw12345!xyz"


class SearchableDropdownTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", password=PASSWORD, role=User.OWNER)
        self.keeper = User.objects.create_user("keeper", password=PASSWORD, role=User.STORE)
        Product.objects.create(name="banana", quantity=Decimal("5.00"))
        Product.objects.create(name="Apple", code="A1", quantity=Decimal("12.00"))
        Product.objects.create(name="cherry", quantity=Decimal("0.00"))
        Product.objects.create(name="Zebra cake", quantity=Decimal("100.00"), is_active=False)

    def test_product_choices_are_alphabetical_ignoring_case(self):
        for form in (AdjustStockForm(), ReceiveStockForm()):
            names = [p.name for p in form.fields["product"].queryset]
            self.assertEqual(names, ["Apple", "banana", "cherry"])  # inactive products are left out

    def test_choice_labels_show_barcode_and_stock(self):
        labels = [label for value, label in AdjustStockForm().fields["product"].choices if value]
        self.assertEqual(labels, [
            "Apple (A1) - 12 pcs in stock", "banana - 5 pcs in stock", "cherry - 0 pcs in stock",
        ])

    def test_large_quantities_are_not_shown_in_scientific_notation(self):
        Product.objects.create(name="Bulk rice", quantity=Decimal("1000.00"))
        labels = [label for value, label in AdjustStockForm().fields["product"].choices if value]
        self.assertIn("Bulk rice - 1000 pcs in stock", labels)

    def test_suppliers_are_alphabetical_ignoring_case(self):
        for name in ("zulu traders", "Alpha Supplies", "beta wholesale"):
            Supplier.objects.create(name=name)
        names = [s.name for s in ReceiveStockForm().fields["supplier"].queryset]
        self.assertEqual(names, ["Alpha Supplies", "beta wholesale", "zulu traders"])

    def test_stock_pages_mark_their_dropdowns_searchable(self):
        self.client.login(username="keeper", password=PASSWORD)
        for name in ("stock_receive", "stock_adjust", "movement_list"):
            self.assertContains(self.client.get(reverse(f"inventory:{name}")), "data-searchable", msg_prefix=name)

    def test_the_search_script_is_loaded_on_every_app_page(self):
        self.client.login(username="keeper", password=PASSWORD)
        self.assertContains(self.client.get(reverse("inventory:product_list")), "searchselect.js")

    def test_product_list_and_filters_are_alphabetical_ignoring_case(self):
        self.client.login(username="keeper", password=PASSWORD)
        response = self.client.get(reverse("inventory:product_list"))
        self.assertEqual([p.name for p in response.context["products"]], ["Apple", "banana", "cherry", "Zebra cake"])
        history = self.client.get(reverse("inventory:movement_list"))
        self.assertEqual([p.name for p in history.context["products"]], ["Apple", "banana", "cherry", "Zebra cake"])

    def test_prefilled_product_link_still_selects_the_product(self):
        self.client.login(username="keeper", password=PASSWORD)
        apple = Product.objects.get(name="Apple")
        response = self.client.get(reverse("inventory:stock_receive"), {"product": apple.pk})
        self.assertContains(response, f'value="{apple.pk}" selected')

    def test_sales_screen_customer_picker_is_searchable_and_alphabetical(self):
        for name in ("zed", "Amos", "bob"):
            Customer.objects.create(name=name)
        self.client.login(username="owner", password=PASSWORD)
        response = self.client.get(reverse("sales:pos"))
        self.assertContains(response, 'id="customer" class="form-select" data-searchable')
        self.assertEqual([c.name for c in response.context["customers"]], ["Amos", "bob", "zed"])
