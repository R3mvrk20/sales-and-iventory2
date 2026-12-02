import json
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from inventory.models import Product
from inventory.services import receive_stock

from .models import Sale
from .services import create_sale

PASSWORD = "pw12345!xyz"


class ScreenTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", password=PASSWORD, role=User.OWNER)
        self.cashier = User.objects.create_user("cash", password=PASSWORD, role=User.SALES)
        self.cashier2 = User.objects.create_user("cash2", password=PASSWORD, role=User.SALES)
        self.keeper = User.objects.create_user("keeper", password=PASSWORD, role=User.STORE)
        self.product = Product.objects.create(
            name="Bread", code="B1", buying_price=Decimal("8.00"), selling_price=Decimal("12.00"),
        )
        receive_stock(self.product, 10, self.owner)

    def login(self, user):
        self.client.login(username=user.username, password=PASSWORD)

    def checkout(self, items, **extra):
        payload = {"items": items, "discount": 0, "payment_method": "cash", "customer": None}
        payload.update(extra)
        return self.client.post(
            reverse("sales:pos_checkout"), data=json.dumps(payload), content_type="application/json"
        )

    # ---- role access ----
    def test_sales_staff_cannot_open_stock_in(self):
        self.login(self.cashier)
        self.assertEqual(self.client.get(reverse("inventory:stock_receive")).status_code, 403)

    def test_store_keeper_can_stock_in_but_not_sell(self):
        self.login(self.keeper)
        self.assertEqual(self.client.get(reverse("inventory:stock_receive")).status_code, 200)
        self.assertEqual(self.client.get(reverse("sales:pos")).status_code, 403)

    def test_only_owner_adds_products(self):
        self.login(self.keeper)
        self.assertEqual(self.client.get(reverse("inventory:product_add")).status_code, 403)

    def test_buying_price_hidden_from_sales_staff(self):
        self.login(self.cashier)
        self.assertNotContains(self.client.get(reverse("inventory:product_list")), "Buying")
        self.login(self.owner)
        self.assertContains(self.client.get(reverse("inventory:product_list")), "Buying")

    # ---- products and stock ----
    def test_owner_adds_product_with_opening_stock(self):
        self.login(self.owner)
        response = self.client.post(reverse("inventory:product_add"), {
            "name": "Milk", "code": "", "category": "", "unit": "pcs", "buying_price": "5",
            "selling_price": "9", "reorder_level": "2", "expiry_date": "", "is_active": "on",
            "opening_stock": "7",
        })
        self.assertRedirects(response, reverse("inventory:product_list"))
        milk = Product.objects.get(name="Milk")
        self.assertEqual(milk.quantity, Decimal("7.00"))
        self.assertIsNone(milk.code)

    def test_two_products_without_a_code_are_allowed(self):
        self.login(self.owner)
        for name in ("A", "B"):
            self.client.post(reverse("inventory:product_add"), {
                "name": name, "code": "", "unit": "pcs", "buying_price": "1", "selling_price": "2",
                "reorder_level": "1", "is_active": "on",
            })
        self.assertEqual(Product.objects.filter(name__in=["A", "B"]).count(), 2)

    def test_stock_in_screen_increases_stock(self):
        self.login(self.keeper)
        response = self.client.post(reverse("inventory:stock_receive"), {
            "product": self.product.pk, "quantity": "5", "unit_cost": "", "reference": "DN-1",
        })
        self.assertRedirects(response, reverse("inventory:product_list"))
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, Decimal("15.00"))

    def test_adjust_screen_rejects_missing_reason(self):
        self.login(self.keeper)
        response = self.client.post(reverse("inventory:stock_adjust"), {
            "product": self.product.pk, "change": "-1", "reason": "",
        })
        self.assertEqual(response.status_code, 200)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, Decimal("10.00"))

    # ---- sales screen ----
    def test_search_finds_by_code_and_name(self):
        self.login(self.cashier)
        by_code = self.client.get(reverse("sales:pos_search"), {"q": "B1"}).json()["results"]
        by_name = self.client.get(reverse("sales:pos_search"), {"q": "brea"}).json()["results"]
        self.assertEqual(by_code[0]["id"], self.product.pk)
        self.assertEqual(by_name[0]["name"], "Bread")

    def test_checkout_creates_sale_and_ignores_browser_prices(self):
        self.login(self.cashier)
        response = self.checkout([{"product": self.product.pk, "quantity": "2", "unit_price": "0.01"}])
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["ok"])
        sale = Sale.objects.get()
        self.assertEqual(sale.total, Decimal("24.00"))  # real price 12 x 2, not the browser's 0.01
        self.assertEqual(sale.cashier, self.cashier)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, Decimal("8.00"))

    def test_checkout_with_too_much_quantity_fails_cleanly(self):
        self.login(self.cashier)
        response = self.checkout([{"product": self.product.pk, "quantity": "99"}])
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["ok"])
        self.assertEqual(Sale.objects.count(), 0)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, Decimal("10.00"))

    def test_checkout_rejects_garbage(self):
        self.login(self.cashier)
        response = self.client.post(reverse("sales:pos_checkout"), data="not json", content_type="application/json")
        self.assertEqual(response.status_code, 400)

    # ---- viewing sales ----
    def test_cashier_sees_only_own_sales(self):
        mine = create_sale(self.cashier, [{"product": self.product, "quantity": 1}])
        theirs = create_sale(self.cashier2, [{"product": self.product, "quantity": 1}])
        self.login(self.cashier)
        listing = self.client.get(reverse("sales:sale_list"))
        self.assertContains(listing, mine.receipt_no)
        self.assertNotContains(listing, theirs.receipt_no)
        self.assertEqual(self.client.get(reverse("sales:sale_detail", args=[theirs.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("sales:receipt", args=[mine.pk])).status_code, 200)

    def test_owner_sees_every_sale(self):
        sale = create_sale(self.cashier2, [{"product": self.product, "quantity": 1}])
        self.login(self.owner)
        self.assertEqual(self.client.get(reverse("sales:sale_detail", args=[sale.pk])).status_code, 200)

    # ---- void and return ----
    def test_only_owner_can_void(self):
        sale = create_sale(self.cashier, [{"product": self.product, "quantity": 3}])
        self.login(self.cashier)
        denied = self.client.post(reverse("sales:sale_void", args=[sale.pk]), {"reason": "oops"})
        self.assertEqual(denied.status_code, 403)
        self.login(self.owner)
        self.client.post(reverse("sales:sale_void", args=[sale.pk]), {"reason": "Customer left"})
        sale.refresh_from_db()
        self.assertEqual(sale.status, Sale.VOIDED)
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, Decimal("10.00"))

    def test_owner_records_return_from_screen(self):
        sale = create_sale(self.cashier, [{"product": self.product, "quantity": 3}])
        item = sale.items.first()
        self.login(self.owner)
        self.client.post(reverse("sales:sale_return", args=[sale.pk, item.pk]), {"quantity": "1", "reason": "Stale"})
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, Decimal("8.00"))  # 10 - 3 + 1

    # ---- customers ----
    def test_customer_repayment_screen(self):
        self.login(self.cashier)
        self.client.post(reverse("sales:customer_add"), {"name": "Mr Phiri", "phone": "097", "address": ""})
        from .models import Customer
        customer = Customer.objects.get(name="Mr Phiri")
        self.checkout(
            [{"product": self.product.pk, "quantity": "2"}],
            payment_method="credit", customer=customer.pk, amount_paid="4",
        )
        customer.refresh_from_db()
        self.assertEqual(customer.balance, Decimal("20.00"))  # 24 - 4
        self.client.post(reverse("sales:customer_detail", args=[customer.pk]), {"amount": "10", "method": "cash"})
        customer.refresh_from_db()
        self.assertEqual(customer.balance, Decimal("10.00"))
