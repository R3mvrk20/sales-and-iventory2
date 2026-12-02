from django.test import TestCase
from django.urls import reverse

from accounts.models import User

PASSWORD = "pw12345!xyz"


class NavigationTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", password=PASSWORD, role=User.OWNER)
        self.cashier = User.objects.create_user("cash", password=PASSWORD, role=User.SALES)
        self.keeper = User.objects.create_user("keeper", password=PASSWORD, role=User.STORE)

    def sidebar(self, username, url="core:dashboard"):
        self.client.login(username=username, password=PASSWORD)
        response = self.client.get(reverse(url))
        return response, [s["label"] for s in response.context["nav_sections"]]

    def test_owner_sidebar_has_every_section(self):
        _, labels = self.sidebar("owner")
        self.assertEqual(labels, ["Dashboard", "Sales", "Stock", "Reports", "Manage"])

    def test_sales_staff_sidebar(self):
        _, labels = self.sidebar("cash")
        self.assertEqual(labels, ["Dashboard", "Sales", "Stock"])

    def test_store_keeper_sidebar(self):
        _, labels = self.sidebar("keeper")
        self.assertEqual(labels, ["Dashboard", "Stock"])

    def test_stock_tabs_are_grouped_for_the_store_keeper(self):
        response, _ = self.sidebar("keeper", "inventory:stock_receive")
        tabs = [t["label"] for t in response.context["nav_tabs"]]
        self.assertEqual(tabs, ["Products", "Stock in", "Adjust", "History", "Categories", "Suppliers"])
        active = [t["label"] for t in response.context["nav_tabs"] if t["active"]]
        self.assertEqual(active, ["Stock in"])
        self.assertEqual(response.context["nav_section"]["label"], "Stock")

    def test_sales_staff_only_see_the_products_tab_under_stock(self):
        response, _ = self.sidebar("cash", "inventory:product_list")
        self.assertEqual(response.context["nav_tabs"], [])  # one tab: no tab bar
        self.assertNotContains(response, "Stock in")

    def test_sales_tabs_group_new_sale_history_and_customers(self):
        response, _ = self.sidebar("cash", "sales:pos")
        self.assertEqual([t["label"] for t in response.context["nav_tabs"]], ["New sale", "History", "Customers"])

    def test_detail_pages_keep_their_parent_tab_active(self):
        self.client.login(username="owner", password=PASSWORD)
        response = self.client.get(reverse("accounts:user_edit", args=[self.cashier.pk]))
        active = [t["label"] for t in response.context["nav_tabs"] if t["active"]]
        self.assertEqual(active, ["Users"])
        self.assertEqual(response.context["nav_section"]["label"], "Manage")

    def test_manage_and_reports_are_not_offered_to_staff(self):
        response, _ = self.sidebar("cash")
        self.assertNotContains(response, "Backup")
        self.assertNotContains(response, "Activity")

    def test_login_page_has_no_sidebar_but_has_theme_menu(self):
        self.client.logout()
        response = self.client.get(reverse("accounts:login"))
        self.assertNotContains(response, "sidebar-nav")
        self.assertContains(response, "data-theme-choice")

    def test_theme_controls_are_on_every_app_page(self):
        self.client.login(username="owner", password=PASSWORD)
        response = self.client.get(reverse("core:dashboard"))
        for marker in ('data-theme-choice="dark"', 'data-accent-choice="blue"', "sis.js"):
            self.assertContains(response, marker)


class BackgroundAndMotionTests(TestCase):
    def setUp(self):
        User.objects.create_user("owner", password=PASSWORD, role=User.OWNER)

    def test_sign_in_pages_have_the_abstract_background(self):
        for name in ("accounts:login", "accounts:recover", "accounts:register"):
            self.assertContains(self.client.get(reverse(name)), "auth-art", msg_prefix=name)

    def test_app_pages_do_not_carry_the_sign_in_artwork(self):
        self.client.login(username="owner", password=PASSWORD)
        self.assertNotContains(self.client.get(reverse("core:dashboard")), "auth-art")

    def test_animation_switch_has_auto_on_and_off(self):
        response = self.client.get(reverse("accounts:login"))
        for choice in ("auto", "on", "off"):
            self.assertContains(response, f'data-motion-choice="{choice}"')

    def test_own_css_and_js_carry_a_version_so_updates_are_never_stale(self):
        response = self.client.get(reverse("accounts:login"))
        for name in ("css/sis.css?v=", "js/sis.js?v=", "js/searchselect.js?v="):
            self.assertContains(response, name)

    def test_animation_switch_is_in_the_theme_menu(self):
        self.assertContains(self.client.get(reverse("accounts:login")), 'data-motion-choice="off"')
        self.client.login(username="owner", password=PASSWORD)
        self.assertContains(self.client.get(reverse("core:dashboard")), 'data-motion-choice="on"')
