import re

from django.test import Client, TestCase
from django.urls import reverse

from core.models import ShopSettings

from . import recovery
from .models import User

PASSWORD = "pw12345!xyz"
NEW_PASSWORD = "Fresh-pass-2026!"
CODE_PATTERN = re.compile(r"[A-Z2-9]{4}(?:-[A-Z2-9]{4}){3}")


class UserManagementTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", password=PASSWORD, role=User.OWNER)
        self.cashier = User.objects.create_user("cash", password=PASSWORD, role=User.SALES)
        self.client.login(username="owner", password=PASSWORD)

    def test_only_owner_can_manage_users(self):
        other = Client()
        other.login(username="cash", password=PASSWORD)
        for name in ("user_list", "user_add"):
            self.assertEqual(other.get(reverse(f"accounts:{name}")).status_code, 403, name)
        self.assertEqual(other.get(reverse("accounts:user_edit", args=[self.owner.pk])).status_code, 403)
        self.assertEqual(other.get(reverse("accounts:user_set_password", args=[self.owner.pk])).status_code, 403)

    def test_owner_sees_user_list(self):
        response = self.client.get(reverse("accounts:user_list"))
        self.assertContains(response, "cash")

    def test_owner_adds_a_store_keeper_who_can_log_in(self):
        response = self.client.post(reverse("accounts:user_add"), {
            "username": "keeper", "first_name": "Naomi", "last_name": "Mwale", "role": User.STORE,
            "password1": "Str0ng-pass-77", "password2": "Str0ng-pass-77",
        })
        self.assertRedirects(response, reverse("accounts:user_list"))
        keeper = User.objects.get(username="keeper")
        self.assertEqual(keeper.role, User.STORE)
        self.assertFalse(keeper.is_staff)
        self.assertTrue(Client().login(username="keeper", password="Str0ng-pass-77"))

    def test_new_owner_gets_admin_access(self):
        self.client.post(reverse("accounts:user_add"), {
            "username": "boss2", "role": User.OWNER, "password1": "Str0ng-pass-88", "password2": "Str0ng-pass-88",
        })
        boss = User.objects.get(username="boss2")
        self.assertTrue(boss.is_staff and boss.is_superuser)

    def test_demoting_an_owner_removes_admin_access(self):
        second = User.objects.create_user("second", password=PASSWORD, role=User.OWNER)
        self.client.post(reverse("accounts:user_edit", args=[second.pk]), {
            "first_name": "", "last_name": "", "role": User.SALES, "is_active": "on",
        })
        second.refresh_from_db()
        self.assertEqual(second.role, User.SALES)
        self.assertFalse(second.is_staff or second.is_superuser)

    def test_owner_cannot_demote_or_switch_off_themselves(self):
        response = self.client.post(reverse("accounts:user_edit", args=[self.owner.pk]), {
            "first_name": "", "last_name": "", "role": User.SALES, "is_active": "on",
        })
        self.assertEqual(response.status_code, 200)
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.role, User.OWNER)
        response = self.client.post(reverse("accounts:user_edit", args=[self.owner.pk]), {
            "first_name": "", "last_name": "", "role": User.OWNER,
        })
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.is_active)

    def test_switched_off_account_cannot_log_in(self):
        self.client.post(reverse("accounts:user_edit", args=[self.cashier.pk]), {
            "first_name": "", "last_name": "", "role": User.SALES,  # no is_active = switched off
        })
        self.cashier.refresh_from_db()
        self.assertFalse(self.cashier.is_active)
        self.assertFalse(Client().login(username="cash", password=PASSWORD))

    def test_owner_sets_a_staff_password(self):
        response = self.client.post(reverse("accounts:user_set_password", args=[self.cashier.pk]), {
            "new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD,
        })
        self.assertRedirects(response, reverse("accounts:user_list"))
        self.assertTrue(Client().login(username="cash", password=NEW_PASSWORD))
        self.assertFalse(Client().login(username="cash", password=PASSWORD))

    def test_anyone_can_change_their_own_password(self):
        staff = Client()
        staff.login(username="cash", password=PASSWORD)
        response = staff.post(reverse("accounts:password_change"), {
            "old_password": PASSWORD, "new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD,
        })
        self.assertRedirects(response, reverse("core:dashboard"))
        self.assertTrue(Client().login(username="cash", password=NEW_PASSWORD))

    def test_password_change_needs_the_old_password(self):
        staff = Client()
        staff.login(username="cash", password=PASSWORD)
        staff.post(reverse("accounts:password_change"), {
            "old_password": "wrong", "new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD,
        })
        self.assertTrue(Client().login(username="cash", password=PASSWORD))


class RoleVisibilityTests(TestCase):
    def test_store_keeper_dashboard_hides_sales_numbers(self):
        User.objects.create_user("keeper", password=PASSWORD, role=User.STORE)
        self.client.login(username="keeper", password=PASSWORD)
        response = self.client.get(reverse("core:dashboard"))
        self.assertNotContains(response, "Sales today")
        self.assertContains(response, "Low-stock items")

    def test_owner_can_open_the_admin_site(self):
        User.objects.create_user("owner", password=PASSWORD, role=User.OWNER)
        self.client.login(username="owner", password=PASSWORD)
        self.assertEqual(self.client.get("/admin/").status_code, 200)


class RecoveryCodeTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", password=PASSWORD, role=User.OWNER)
        self.cashier = User.objects.create_user("cash", password=PASSWORD, role=User.SALES)
        self.code = recovery.set_new_code()

    def recover(self, code, username="owner", password=NEW_PASSWORD):
        return self.client.post(reverse("accounts:recover"), {
            "username": username, "code": code, "new_password1": password, "new_password2": password,
        })

    def test_setup_page_shows_a_code_and_stores_only_a_hash(self):
        client = Client()
        User.objects.all().delete()
        response = client.post(reverse("accounts:setup"), {
            "username": "boss", "first_name": "Boss", "shop_name": "Boss Shop",
            "password1": "Str0ng-pass-99", "password2": "Str0ng-pass-99",
        })
        shown = CODE_PATTERN.search(response.content.decode())
        self.assertIsNotNone(shown)
        stored = ShopSettings.get().recovery_code_hash
        self.assertTrue(stored)
        self.assertNotIn(shown.group(0).replace("-", ""), stored)

    def test_right_code_resets_the_owner_password_and_rotates_the_code(self):
        response = self.recover(self.code)
        self.assertEqual(response.status_code, 200)
        new_code = CODE_PATTERN.search(response.content.decode()).group(0)
        self.assertNotEqual(new_code, self.code)
        self.assertTrue(Client().login(username="owner", password=NEW_PASSWORD))
        # The code that was just used is dead.
        again = self.recover(self.code, password="Another-pass-55!")
        self.assertContains(again, "not right")
        self.assertFalse(Client().login(username="owner", password="Another-pass-55!"))

    def test_code_is_accepted_without_dashes_and_in_lower_case(self):
        response = self.recover(self.code.replace("-", "").lower())
        self.assertTrue(Client().login(username="owner", password=NEW_PASSWORD))
        self.assertEqual(response.status_code, 200)

    def test_wrong_code_changes_nothing(self):
        response = self.recover("AAAA-BBBB-CCCC-DDDD")
        self.assertContains(response, "not right")
        self.assertTrue(Client().login(username="owner", password=PASSWORD))

    def test_staff_accounts_cannot_use_the_owner_code(self):
        response = self.recover(self.code, username="cash")
        self.assertContains(response, "not right")
        self.assertTrue(Client().login(username="cash", password=PASSWORD))

    def test_five_wrong_tries_lock_recovery(self):
        for _ in range(recovery.MAX_ATTEMPTS):
            self.recover("AAAA-BBBB-CCCC-DDDD")
        locked = self.recover(self.code)
        self.assertContains(locked, "Too many wrong tries")
        self.assertTrue(Client().login(username="owner", password=PASSWORD))

    def test_weak_new_password_is_refused(self):
        response = self.recover(self.code, password="12345678")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Client().login(username="owner", password=PASSWORD))

    def test_recovery_without_a_code_explains_why(self):
        shop = ShopSettings.get()
        shop.recovery_code_hash = ""
        shop.save()
        self.assertContains(self.recover("AAAA-BBBB-CCCC-DDDD"), "No recovery code")

    def test_owner_can_create_a_new_code_and_the_old_one_stops_working(self):
        self.client.login(username="owner", password=PASSWORD)
        response = self.client.post(reverse("accounts:recovery_new"))
        new_code = CODE_PATTERN.search(response.content.decode()).group(0)
        self.assertNotEqual(new_code, self.code)
        self.assertEqual(recovery.check_code(self.code), recovery.INVALID)
        self.assertEqual(recovery.check_code(new_code), recovery.OK)

    def test_staff_cannot_create_a_code(self):
        self.client.login(username="cash", password=PASSWORD)
        self.assertEqual(self.client.post(reverse("accounts:recovery_new")).status_code, 403)


class RegistrationTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", password=PASSWORD, role=User.OWNER)
        self.cashier = User.objects.create_user("cash", password=PASSWORD, role=User.SALES)

    def sign_up(self, owner_user="owner", owner_password=PASSWORD, **extra):
        data = {
            "username": "newhire", "first_name": "Ngosa", "last_name": "Banda", "role": User.SALES,
            "password1": "Str0ng-pass-55", "password2": "Str0ng-pass-55",
            "owner_username": owner_user, "owner_password": owner_password,
        }
        data.update(extra)
        return self.client.post(reverse("accounts:register"), data)

    def test_login_page_links_to_the_sign_up_page(self):
        response = self.client.get(reverse("accounts:login"))
        self.assertContains(response, reverse("accounts:register"))
        self.assertEqual(self.client.get(reverse("accounts:register")).status_code, 200)

    def test_sign_up_page_sends_a_brand_new_system_to_setup(self):
        User.objects.all().delete()
        self.assertRedirects(self.client.get(reverse("accounts:register")), reverse("accounts:setup"))

    def test_owner_approval_creates_the_account(self):
        response = self.sign_up()
        self.assertRedirects(response, reverse("accounts:login"))
        created = User.objects.get(username="newhire")
        self.assertEqual(created.role, User.SALES)
        self.assertTrue(Client().login(username="newhire", password="Str0ng-pass-55"))

    def test_wrong_owner_password_creates_nothing(self):
        response = self.sign_up(owner_password="not-it")
        self.assertContains(response, "not right")
        self.assertFalse(User.objects.filter(username="newhire").exists())

    def test_staff_login_does_not_count_as_owner_approval(self):
        response = self.sign_up(owner_user="cash", owner_password=PASSWORD)
        self.assertContains(response, "not right")
        self.assertFalse(User.objects.filter(username="newhire").exists())

    def test_switched_off_owner_cannot_approve(self):
        spare = User.objects.create_user("spare", password=PASSWORD, role=User.OWNER, is_active=False)
        response = self.sign_up(owner_user=spare.username)
        self.assertContains(response, "not right")

    def test_five_wrong_owner_passwords_lock_the_page(self):
        from . import throttle
        for _ in range(throttle.MAX_ATTEMPTS):
            self.sign_up(owner_password="wrong")
        response = self.sign_up()  # now with the correct owner password
        self.assertContains(response, "Too many wrong owner passwords")
        self.assertFalse(User.objects.filter(username="newhire").exists())

    def test_a_correct_approval_resets_the_failure_count(self):
        self.sign_up(owner_password="wrong")
        self.sign_up(username="second", password1="Str0ng-pass-66", password2="Str0ng-pass-66")
        self.assertEqual(ShopSettings.get().register_failed_attempts, 0)

    def test_bad_new_account_details_do_not_test_the_owner_password(self):
        self.sign_up(password2="different", owner_password="wrong")
        self.assertEqual(ShopSettings.get().register_failed_attempts, 0)

    def test_logged_in_users_are_sent_to_the_dashboard(self):
        self.client.login(username="cash", password=PASSWORD)
        self.assertRedirects(self.client.get(reverse("accounts:register")), reverse("core:dashboard"))
