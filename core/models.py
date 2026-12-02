from django.conf import settings
from django.db import models


class ShopSettings(models.Model):
    """One row only: shop name, currency, receipt footer."""

    shop_name = models.CharField(max_length=120, default="My Shop")
    address = models.CharField(max_length=200, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    currency_symbol = models.CharField(max_length=8, default="K")
    receipt_footer = models.CharField(max_length=200, default="Thank you for shopping with us!")
    expiry_warning_days = models.PositiveIntegerField(default=30)
    # Owner password recovery (the code itself is never stored, only its hash).
    recovery_code_hash = models.CharField(max_length=128, blank=True, default="")
    recovery_failed_attempts = models.PositiveIntegerField(default=0)
    recovery_locked_until = models.DateTimeField(null=True, blank=True)
    # Lockout for the "create an account" page, which asks for an owner's password.
    register_failed_attempts = models.PositiveIntegerField(default=0)
    register_locked_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Shop settings"
        verbose_name_plural = "Shop settings"

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return self.shop_name


class ActivityLog(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="activities"
    )
    action = models.CharField(max_length=60)
    details = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.action}"
