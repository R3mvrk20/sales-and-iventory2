import tempfile
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.db.models import F, Sum
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.permissions import owner_required
from inventory.models import Product
from sales.models import Customer, Sale

from . import backup
from .forms import ShopSettingsForm
from .models import ActivityLog, ShopSettings
from .services import log_activity


@login_required
def dashboard(request):
    today = timezone.localdate()
    shop = ShopSettings.get()
    products = Product.objects.filter(is_active=True)
    todays_sales = Sale.objects.filter(status=Sale.COMPLETED, created_at__date=today)
    expiry_limit = today + timedelta(days=shop.expiry_warning_days)

    context = {
        "today_total": todays_sales.aggregate(t=Sum("total"))["t"] or Decimal("0"),
        "today_count": todays_sales.count(),
        "low_stock_count": products.filter(quantity__lte=F("reorder_level")).count(),
        "low_stock_items": products.filter(quantity__lte=F("reorder_level")).order_by("quantity")[:8],
        "expiring_count": products.filter(
            expiry_date__isnull=False, expiry_date__lte=expiry_limit, quantity__gt=0
        ).count(),
        "expiring_items": products.filter(
            expiry_date__isnull=False, expiry_date__lte=expiry_limit, quantity__gt=0
        ).order_by("expiry_date")[:8],
        "credit_owed": Customer.objects.aggregate(t=Sum("balance"))["t"] or Decimal("0"),
    }
    return render(request, "core/dashboard.html", context)


@owner_required
def settings_page(request):
    form = ShopSettingsForm(request.POST or None, instance=ShopSettings.get())
    if request.method == "POST" and form.is_valid():
        form.save()
        log_activity(request.user, "Settings changed", ", ".join(form.changed_data))
        messages.success(request, "Shop settings saved.")
        return redirect("core:settings")
    return render(request, "form_page.html", {
        "title": "Shop settings", "subtitle": "These appear on receipts and across the system.",
        "form": form, "submit_label": "Save settings", "back_url": "core:dashboard",
    })


@owner_required
def activity_log(request):
    entries = ActivityLog.objects.select_related("user")
    action = request.GET.get("action", "")
    query = request.GET.get("q", "").strip()
    if action:
        entries = entries.filter(action=action)
    if query:
        entries = entries.filter(details__icontains=query)
    actions = ActivityLog.objects.order_by("action").values_list("action", flat=True).distinct()
    return render(request, "core/activity_log.html", {
        "entries": entries[:300], "actions": actions, "action": action, "q": query,
    })


@owner_required
def backup_page(request):
    try:
        backup.db_path()
        problem = ""
    except backup.BackupError as error:
        problem = str(error)
    return render(request, "core/backup.html", {
        "problem": problem, "backups": [] if problem else backup.list_backups(),
        "backup_folder": backup.backup_dir(),
    })


@owner_required
@require_POST
def backup_download(request):
    try:
        with tempfile.TemporaryDirectory(dir=settings.DATA_DIR) as folder:
            data = backup.make_backup(Path(folder) / "backup.sqlite3").read_bytes()
    except backup.BackupError as error:
        messages.error(request, str(error))
        return redirect("core:backup")
    log_activity(request.user, "Backup downloaded", "")
    response = HttpResponse(data, content_type="application/octet-stream")
    response["Content-Disposition"] = f'attachment; filename="{backup.timestamp_name()}"'
    return response


@owner_required
@require_POST
def backup_save(request):
    try:
        path = backup.save_backup_to_folder()
    except backup.BackupError as error:
        messages.error(request, str(error))
    else:
        log_activity(request.user, "Backup saved", path.name)
        messages.success(request, f"Backup saved as {path.name} in the backups folder.")
    return redirect("core:backup")


@owner_required
@require_POST
def backup_restore(request):
    upload = request.FILES.get("backup_file")
    if request.POST.get("confirm", "").strip() != "RESTORE":
        messages.error(request, "Type RESTORE in capital letters to confirm.")
        return redirect("core:backup")
    if upload is None:
        messages.error(request, "Choose a backup file first.")
        return redirect("core:backup")
    try:
        with tempfile.TemporaryDirectory(dir=settings.DATA_DIR) as folder:
            temp_file = Path(folder) / "upload.sqlite3"
            with open(temp_file, "wb") as handle:
                for chunk in upload.chunks():
                    handle.write(chunk)
            safety = backup.restore_backup(temp_file)
    except backup.BackupError as error:
        messages.error(request, str(error))
        return redirect("core:backup")
    logout(request)
    messages.success(
        request, f"Backup restored. A copy of the previous data was saved as {safety.name}. Please log in again."
    )
    return redirect("accounts:login")
