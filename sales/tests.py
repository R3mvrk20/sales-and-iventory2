from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from inventory.models import Product
from inventory.services import StockError, adjust_stock, receive_stock

from .models import Customer, Sale
from .services import SaleError, create_sale, record_repayment, record_return, void_sale


class StockAndSalesTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", password="pass12345!", role=User.OWNER)
        self.product = Product.objects.create(
            name="Sugar 1kg", code="111", buying_price=Decimal("20.00"), selling_price=Decimal("30.00"),
            reorder_level=Decimal("5"),
        )
        receive_stock(self.product, 10, self.owner, unit_cost=Decimal("21.00"))
        self.product.refresh_from_db()

    def test_receiving_stock_increases_quantity_and_updates_cost(self):
        self.assertEqual(self.product.quantity, Decimal("10.00"))
        self.assertEqual(self.product.buying_price, Decimal("21.00"))

    def test_sale_reduces_stock_and_computes_totals(self):
        sale = create_sale(self.owner, [{"product": self.product, "quantity": 3}], discount=Decimal("5"))
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, Decimal("7.00"))
        self.assertEqual(sale.subtotal, Decimal("90.00"))
        self.assertEqual(sale.total, Decimal("85.00"))
        self.assertEqual(sale.amount_paid, Decimal("85.00"))
        self.assertEqual(sale.profit, Decimal("22.00"))  # 85 - 3*21

    def test_not_enough_stock_blocks_sale_and_changes_nothing(self):
        with self.assertRaises(SaleError):
            create_sale(self.owner, [{"product": self.product, "quantity": 11}])
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, Decimal("10.00"))
        self.assertEqual(Sale.objects.count(), 0)

    def test_void_restores_stock(self):
        sale = create_sale(self.owner, [{"product": self.product, "quantity": 4}])
        void_sale(sale, self.owner, "Entered by mistake")
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, Decimal("10.00"))
        sale.refresh_from_db()
        self.assertEqual(sale.status, Sale.VOIDED)
        with self.assertRaises(SaleError):
            void_sale(sale, self.owner, "again")

    def test_void_needs_reason(self):
        sale = create_sale(self.owner, [{"product": self.product, "quantity": 1}])
        with self.assertRaises(SaleError):
            void_sale(sale, self.owner, "  ")

    def test_credit_sale_and_repayment(self):
        customer = Customer.objects.create(name="Mrs Banda")
        create_sale(
            self.owner, [{"product": self.product, "quantity": 2}], customer=customer,
            payment_method=Sale.CREDIT, amount_paid=Decimal("20"),
        )
        customer.refresh_from_db()
        self.assertEqual(customer.balance, Decimal("40.00"))  # 60 total - 20 paid
        record_repayment(customer, Decimal("15"), self.owner)
        customer.refresh_from_db()
        self.assertEqual(customer.balance, Decimal("25.00"))
        with self.assertRaises(SaleError):
            record_repayment(customer, Decimal("100"), self.owner)

    def test_credit_sale_needs_customer(self):
        with self.assertRaises(SaleError):
            create_sale(self.owner, [{"product": self.product, "quantity": 1}], payment_method=Sale.CREDIT)

    def test_return_restores_stock_and_limits_quantity(self):
        sale = create_sale(self.owner, [{"product": self.product, "quantity": 4}])
        item = sale.items.first()
        ret = record_return(item, 1, self.owner, "Damaged packaging")
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, Decimal("7.00"))  # 10 - 4 + 1
        self.assertEqual(ret.refund_amount, Decimal("30.00"))
        with self.assertRaises(SaleError):
            record_return(item, 4, self.owner, "Too many")

    def test_adjustment_needs_reason_and_cannot_go_below_zero(self):
        with self.assertRaises(StockError):
            adjust_stock(self.product, -1, self.owner, "")
        with self.assertRaises(StockError):
            adjust_stock(self.product, -50, self.owner, "Lost")
        adjust_stock(self.product, -2, self.owner, "Expired")
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, Decimal("8.00"))

    def test_low_stock_and_expiry_helpers(self):
        self.product.quantity = Decimal("5")
        self.assertTrue(self.product.is_low_stock)
        self.product.expiry_date = timezone.localdate() + timedelta(days=10)
        self.assertTrue(self.product.is_near_expiry(30))
        self.assertFalse(self.product.is_expired)


class FirstRunAndAccessTests(TestCase):
    def test_login_redirects_to_setup_when_no_users(self):
        response = self.client.get(reverse("accounts:login"))
        self.assertRedirects(response, reverse("accounts:setup"))

    def test_setup_creates_owner_and_names_shop(self):
        response = self.client.post(reverse("accounts:setup"), {
            "username": "boss", "first_name": "Boss", "shop_name": "Boss Groceries",
            "password1": "Str0ng-pass-99", "password2": "Str0ng-pass-99",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "recovery code")  # the one-time recovery code page
        user = User.objects.get(username="boss")
        self.assertEqual(user.role, User.OWNER)
        self.assertTrue(user.is_staff and user.is_superuser)
        self.assertEqual(self.client.get(reverse("core:dashboard")).status_code, 200)

    def test_setup_is_blocked_once_an_account_exists(self):
        User.objects.create_user("owner", password="pass12345!", role=User.OWNER)
        response = self.client.get(reverse("accounts:setup"))
        self.assertRedirects(response, reverse("accounts:login"))

    def test_dashboard_requires_login(self):
        User.objects.create_user("owner", password="pass12345!", role=User.OWNER)
        response = self.client.get(reverse("core:dashboard"))
        self.assertEqual(response.status_code, 302)
