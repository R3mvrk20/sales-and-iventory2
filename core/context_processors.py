from django.conf import settings

from .models import ShopSettings
from .navigation import build_navigation

# True once `npm run vendor` has copied Bootstrap into static/vendor (needed to work offline).
_LOCAL_BOOTSTRAP = (settings.BASE_DIR / "static" / "vendor" / "bootstrap" / "css" / "bootstrap.min.css").exists()


def _asset_version():
    """Changes whenever our own CSS/JS change, so the app never shows a stale cached copy."""
    newest = 0
    for pattern in ("css/*.css", "js/*.js"):
        for path in (settings.BASE_DIR / "static").glob(pattern):
            newest = max(newest, int(path.stat().st_mtime))
    return newest


_ASSET_VERSION = _asset_version()


def shop(request):
    return {"shop": ShopSettings.get()}


def assets(request):
    return {"local_assets": _LOCAL_BOOTSTRAP, "asset_version": _ASSET_VERSION}


def navigation(request):
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}
    match = getattr(request, "resolver_match", None)
    sidebar, section, tabs, tab_label = build_navigation(user, match.view_name if match else "")
    return {
        "nav_sections": sidebar,
        "nav_section": section,
        "nav_tabs": tabs if len(tabs) > 1 else [],  # a single tab needs no tab bar
        "nav_tab_label": tab_label,
    }
