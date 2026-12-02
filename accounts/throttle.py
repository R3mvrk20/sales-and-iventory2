"""Simple lockout: five failures lock a form for 15 minutes.

State lives on ShopSettings as `<prefix>_failed_attempts` and `<prefix>_locked_until`,
so it survives restarts and is part of backups.
"""
from datetime import timedelta

from django.utils import timezone

from core.models import ShopSettings

MAX_ATTEMPTS = 5
LOCK_MINUTES = 15


def _fields(prefix):
    return f"{prefix}_failed_attempts", f"{prefix}_locked_until"


def is_locked(prefix):
    _attempts, until = _fields(prefix)
    locked_until = getattr(ShopSettings.get(), until)
    return bool(locked_until and locked_until > timezone.now())


def register_failure(prefix):
    attempts_field, until_field = _fields(prefix)
    shop = ShopSettings.get()
    attempts = getattr(shop, attempts_field) + 1
    if attempts >= MAX_ATTEMPTS:
        setattr(shop, until_field, timezone.now() + timedelta(minutes=LOCK_MINUTES))
        attempts = 0
    setattr(shop, attempts_field, attempts)
    shop.save(update_fields=[attempts_field, until_field])


def clear(prefix):
    attempts_field, until_field = _fields(prefix)
    shop = ShopSettings.get()
    setattr(shop, attempts_field, 0)
    setattr(shop, until_field, None)
    shop.save(update_fields=[attempts_field, until_field])
