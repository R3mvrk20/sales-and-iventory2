from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from core.models import ActivityLog

from .models import Expense

PASSWORD = "pw12345!xyz"


class ExpenseTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", password=PASSWORD, role=User.OWNER)
        self.cashier = User.objects.create_user("cash", password=PASSWORD, role=User.SALES)

    def test_only_owner_can_open_expenses(self):
        self.client.login(username="cash", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("sales:expense_list")).status_code, 403)

    def test_owner_adds_and_deletes_expense(self):
        self.client.login(username="owner", password=PASSWORD)
        response = self.client.post(reverse("sales:expense_list"), {
            "description": "Electricity", "category": "Bills", "amount": "150",
            "date": timezone.localdate().isoformat(),
        })
        self.assertRedirects(response, reverse("sales:expense_list"))
        expense = Expense.objects.get()
        self.assertEqual(expense.amount, Decimal("150.00"))
        self.assertEqual(expense.user, self.owner)
        self.client.post(reverse("sales:expense_delete", args=[expense.pk]))
        self.assertEqual(Expense.objects.count(), 0)
        self.assertTrue(ActivityLog.objects.filter(action="Expense deleted").exists())

    def test_expense_amount_must_be_positive(self):
        self.client.login(username="owner", password=PASSWORD)
        self.client.post(reverse("sales:expense_list"), {
            "description": "Bad", "amount": "0", "date": timezone.localdate().isoformat(),
        })
        self.assertEqual(Expense.objects.count(), 0)
