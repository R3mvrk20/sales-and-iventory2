import sqlite3
import tempfile
from pathlib import Path

from django.db import connection
from django.test import TestCase
from django.urls import reverse

from accounts.models import User

from . import backup
from .models import ActivityLog, ShopSettings

PASSWORD = "pw12345!xyz"


def build_backup_file(path, newer=False):
    """A tiny SQLite file shaped like a real backup, using this database's migrations."""
    conn = sqlite3.connect(str(path))
    for table in ("accounts_user", "core_shopsettings", "inventory_product", "sales_sale"):
        conn.execute(f"CREATE TABLE {table} (id INTEGER)")
    conn.execute("CREATE TABLE django_migrations (id INTEGER PRIMARY KEY, app TEXT, name TEXT, applied TEXT)")
    with connection.cursor() as cursor:
        cursor.execute("SELECT app, name FROM django_migrations WHERE app IN ('accounts','core','inventory','sales')")
        rows = cursor.fetchall()
    conn.executemany("INSERT INTO django_migrations (app, name, applied) VALUES (?, ?, 'x')", rows)
    if newer:
        conn.execute("INSERT INTO django_migrations (app, name, applied) VALUES ('sales', '9999_future', 'x')")
    conn.commit()
    conn.close()


class BackupValidationTests(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def test_accepts_a_proper_backup(self):
        path = self.folder / "ok.sqlite3"
        build_backup_file(path)
        backup.validate_backup(path)  # no error

    def test_rejects_a_file_that_is_not_sqlite(self):
        path = self.folder / "fake.sqlite3"
        path.write_text("hello")
        with self.assertRaises(backup.BackupError):
            backup.validate_backup(path)

    def test_rejects_a_sqlite_file_from_somewhere_else(self):
        path = self.folder / "other.sqlite3"
        conn = sqlite3.connect(str(path))
        conn.execute("CREATE TABLE notes (id INTEGER)")
        conn.commit()
        conn.close()
        with self.assertRaises(backup.BackupError):
            backup.validate_backup(path)

    def test_rejects_a_backup_from_a_newer_version(self):
        path = self.folder / "newer.sqlite3"
        build_backup_file(path, newer=True)
        with self.assertRaises(backup.BackupError):
            backup.validate_backup(path)


class OwnerScreenTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", password=PASSWORD, role=User.OWNER)
        self.cashier = User.objects.create_user("cash", password=PASSWORD, role=User.SALES)

    def test_owner_only_pages(self):
        self.client.login(username="cash", password=PASSWORD)
        for name in ("settings", "activity_log", "backup"):
            self.assertEqual(self.client.get(reverse(f"core:{name}")).status_code, 403, name)
        for name in ("backup_download", "backup_save", "backup_restore"):
            self.assertEqual(self.client.post(reverse(f"core:{name}")).status_code, 403, name)

    def test_owner_can_open_pages(self):
        self.client.login(username="owner", password=PASSWORD)
        for name in ("settings", "activity_log", "backup"):
            self.assertEqual(self.client.get(reverse(f"core:{name}")).status_code, 200, name)

    def test_settings_update_shop_name_and_currency(self):
        self.client.login(username="owner", password=PASSWORD)
        response = self.client.post(reverse("core:settings"), {
            "shop_name": "Banda Stores", "address": "", "phone": "", "currency_symbol": "ZMW",
            "receipt_footer": "Thanks!", "expiry_warning_days": "14",
        })
        self.assertRedirects(response, reverse("core:settings"))
        shop = ShopSettings.get()
        self.assertEqual((shop.shop_name, shop.currency_symbol, shop.expiry_warning_days), ("Banda Stores", "ZMW", 14))
        self.assertTrue(ActivityLog.objects.filter(action="Settings changed").exists())

    def test_restore_needs_confirmation_word(self):
        self.client.login(username="owner", password=PASSWORD)
        response = self.client.post(reverse("core:backup_restore"), {"confirm": "yes"})
        self.assertRedirects(response, reverse("core:backup"))
