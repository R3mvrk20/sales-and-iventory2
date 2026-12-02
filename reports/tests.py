from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from inventory.models import Product
from inventory.services import receive_stock
from sales.models import Customer, Expense, Sale
from sales.services import create_sale, record_return, void_sale

from .services import build_credit_report, build_sales_report, build_stock_report, resolve_period

PASSWORD = "pw12345!xyz"


class ReportMathTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", password=PASSWORD, role=User.OWNER)
        self.product = Product.objects.create(
            name="Bread", code="B1", buying_price=Decimal("8.00"), selling_price=Decimal("12.00"),
            reorder_level=Decimal("5"),
        )
        receive_stock(self.product, 30, self.owner)
        self.product.refresh_from_db()
        self.today = timezone.localdate()

    def test_profit_figures(self):
        sale_a = create_sale(self.owner, [{"product": self.product, "quantity": 5}])        # 60, cost 40
        create_sale(self.owner, [{"product": self.product, "quantity": 2}], discount=4)      # 20, cost 16
        record_return(sale_a.items.first(), 1, self.owner, "Stale")                          # refund 12, cost back 8
        gone = create_sale(self.owner, [{"product": self.product, "quantity": 4}])
        void_sale(gone, self.owner, "Mistake")                                               # must be ignored
        Expense.objects.create(description="Transport", amount=Decimal("10"), date=self.today, user=self.owner)

        r = build_sales_report(self.today, self.today)
        self.assertEqual(r["sales_count"], 2)
        self.assertEqual(r["net_sales"], Decimal("80.00"))
        self.assertEqual(r["refunds"], Decimal("12.00"))
        self.assertEqual(r["revenue"], Decimal("68.00"))
        self.assertEqual(r["cost"], Decimal("48.00"))
        self.assertEqual(r["gross_profit"], Decimal("20.00"))
        self.assertEqual(r["expenses"], Decimal("10.00"))
        self.assertEqual(r["net_profit"], Decimal("10.00"))
        self.assertEqual(r["top"][0]["qty"], Decimal("7.00"))
        self.assertEqual(r["by_payment"][0]["method"], "Cash")

    def test_empty_period_is_all_zero(self):
        r = build_sales_report(self.today - timedelta(days=10), self.today - timedelta(days=9))
        self.assertEqual(r["sales_count"], 0)
        self.assertEqual(r["net_profit"], Decimal("0.00"))

    def test_slow_movers_lists_unsold_stock(self):
        r = build_sales_report(self.today, self.today)
        self.assertEqual(r["slow"][0].name, "Bread")
        self.assertEqual(r["slow"][0].sold, Decimal("0.00"))

    def test_stock_report_values_and_alerts(self):
        Product.objects.create(name="Empty", buying_price=Decimal("1"), selling_price=Decimal("2"))
        low = Product.objects.create(name="Low", buying_price=Decimal("1"), selling_price=Decimal("2"),
                                     quantity=Decimal("2"), reorder_level=Decimal("5"))
        r = build_stock_report()
        self.assertEqual(r["cost_value"], Decimal("242.00"))     # 30 x 8 + 2 x 1
        self.assertEqual(r["retail_value"], Decimal("364.00"))   # 30 x 12 + 2 x 2
        self.assertEqual([p.name for p in r["out_of_stock"]], ["Empty"])
        self.assertEqual(r["low_stock"], [low])

    def test_credit_report_lists_only_people_who_owe(self):
        Customer.objects.create(name="Owes", balance=Decimal("40"))
        Customer.objects.create(name="Clear", balance=Decimal("0"))
        r = build_credit_report()
        self.assertEqual([c.name for c in r["customers"]], ["Owes"])
        self.assertEqual(r["total"], Decimal("40.00"))

    def test_period_choices(self):
        _, start, end, _ = resolve_period("week")
        self.assertEqual(start.weekday(), 0)
        self.assertEqual(end, self.today)
        _, start, end, _ = resolve_period("custom", "2026-11-10", "2026-11-01")
        self.assertLess(start, end)  # reversed dates are put in order
        period, start, end, _ = resolve_period("custom", "garbage", "")
        self.assertEqual((start, end), (self.today, self.today))
        self.assertEqual(resolve_period("nonsense")[0], "today")


class ReportScreenTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", password=PASSWORD, role=User.OWNER)
        self.cashier = User.objects.create_user("cash", password=PASSWORD, role=User.SALES)
        self.product = Product.objects.create(name="Bread", buying_price=Decimal("8"), selling_price=Decimal("12"))
        receive_stock(self.product, 10, self.owner)
        self.sale = create_sale(self.cashier, [{"product": self.product, "quantity": 1}])

    def test_reports_are_owner_only(self):
        self.client.login(username="cash", password=PASSWORD)
        for name in ("sales", "stock", "credit", "sales_csv", "stock_csv"):
            self.assertEqual(self.client.get(reverse(f"reports:{name}")).status_code, 403, name)

    def test_owner_can_open_every_report(self):
        self.client.login(username="owner", password=PASSWORD)
        for name in ("sales", "stock", "credit"):
            self.assertEqual(self.client.get(reverse(f"reports:{name}")).status_code, 200, name)
        self.assertEqual(self.client.get(reverse("reports:sales"), {"period": "month"}).status_code, 200)

    def test_csv_exports(self):
        self.client.login(username="owner", password=PASSWORD)
        sales = self.client.get(reverse("reports:sales_csv"), {"period": "today"})
        self.assertEqual(sales["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn(self.sale.receipt_no, sales.content.decode("utf-8"))
        stock = self.client.get(reverse("reports:stock_csv"))
        self.assertIn("Bread", stock.content.decode("utf-8"))
