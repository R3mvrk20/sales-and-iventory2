"""Sidebar sections and the tabs inside each section.

Every screen belongs to one section; the base template draws the sidebar and the
section's tabs from this table, so adding a page only needs a line here.
Roles listed on a tab are in addition to the owner, who can always see everything.
"""
from django.urls import reverse

ALL = ("sales", "store")
SALES = ("sales",)
STORE = ("store",)
OWNER_ONLY = ()

SECTIONS = [
    {"key": "dashboard", "label": "Dashboard", "icon": "home", "tabs": [
        ("core:dashboard", "Dashboard", ALL),
    ]},
    {"key": "sales", "label": "Sales", "icon": "cart", "tabs": [
        ("sales:pos", "New sale", SALES),
        ("sales:sale_list", "History", SALES),
        ("sales:customer_list", "Customers", SALES),
    ]},
    {"key": "stock", "label": "Stock", "icon": "box", "tabs": [
        ("inventory:product_list", "Products", ALL),
        ("inventory:stock_receive", "Stock in", STORE),
        ("inventory:stock_adjust", "Adjust", STORE),
        ("inventory:movement_list", "History", STORE),
        ("inventory:category_list", "Categories", STORE),
        ("inventory:supplier_list", "Suppliers", STORE),
    ]},
    {"key": "reports", "label": "Reports", "icon": "chart", "tabs": [
        ("reports:sales", "Sales", OWNER_ONLY),
        ("reports:stock", "Stock", OWNER_ONLY),
        ("reports:credit", "Credit", OWNER_ONLY),
    ]},
    {"key": "manage", "label": "Manage", "icon": "sliders", "tabs": [
        ("accounts:user_list", "Users", OWNER_ONLY),
        ("sales:expense_list", "Expenses", OWNER_ONLY),
        ("core:activity_log", "Activity", OWNER_ONLY),
        ("core:backup", "Backup", OWNER_ONLY),
        ("core:settings", "Settings", OWNER_ONLY),
    ]},
]

# Detail and form pages that belong under a tab.
BELONGS_TO = {
    "inventory:product_add": "inventory:product_list",
    "inventory:product_edit": "inventory:product_list",
    "sales:sale_detail": "sales:sale_list",
    "sales:customer_add": "sales:customer_list",
    "sales:customer_detail": "sales:customer_list",
    "accounts:user_add": "accounts:user_list",
    "accounts:user_edit": "accounts:user_list",
    "accounts:user_set_password": "accounts:user_list",
}


def allowed(user, roles):
    return user.is_owner or user.role in roles


def build_navigation(user, view_name):
    """Return (sidebar_items, current_section, tabs, current_tab_label)."""
    current = BELONGS_TO.get(view_name, view_name)
    sidebar, section, tabs, tab_label = [], None, [], ""
    for sec in SECTIONS:
        visible = [t for t in sec["tabs"] if allowed(user, t[2])]
        if not visible:
            continue
        is_active = any(name == current for name, _label, _roles in visible)
        item = {"key": sec["key"], "label": sec["label"], "icon": sec["icon"],
                "url": reverse(visible[0][0]), "active": is_active}
        sidebar.append(item)
        if is_active:
            section = item
            tabs = [{"label": label, "url": reverse(name), "active": name == current}
                    for name, label, _roles in visible]
            tab_label = next(t["label"] for t in tabs if t["active"])
    return sidebar, section, tabs, tab_label
