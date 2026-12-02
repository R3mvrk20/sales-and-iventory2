"""Owner password recovery code.

The code is shown once, kept only as a hash, and can reset an owner's password.
After five wrong tries the recovery page locks for 15 minutes.
"""
import secrets
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.utils import timezone

from core.models import ShopSettings

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I to avoid mix-ups
MAX_ATTEMPTS = 5
LOCK_MINUTES = 15

OK, NONE, LOCKED, INVALID = "ok", "none", "locked", "invalid"


def generate_code():
    raw = "".join(secrets.choice(ALPHABET) for _ in range(16))
    return "-".join(raw[i:i + 4] for i in range(0, 16, 4))


def normalize(code):
    return "".join(ch for ch in (code or "").upper() if ch.isalnum())


def set_new_code():
    """Create a new code, replacing the old one. Returns the code to show once."""
    shop = ShopSettings.get()
    code = generate_code()
    shop.recovery_code_hash = make_password(normalize(code))
    shop.recovery_failed_attempts = 0
    shop.recovery_locked_until = None
    shop.save(update_fields=["recovery_code_hash", "recovery_failed_attempts", "recovery_locked_until"])
    return code


def check_code(code, allowed=True):
    """Check a code. `allowed` is False when the username was not an active owner."""
    shop = ShopSettings.get()
    if not shop.recovery_code_hash:
        return NONE
    if shop.recovery_locked_until and shop.recovery_locked_until > timezone.now():
        return LOCKED
    if allowed and check_password(normalize(code), shop.recovery_code_hash):
        shop.recovery_failed_attempts = 0
        shop.recovery_locked_until = None
        shop.save(update_fields=["recovery_failed_attempts", "recovery_locked_until"])
        return OK
    shop.recovery_failed_attempts += 1
    if shop.recovery_failed_attempts >= MAX_ATTEMPTS:
        shop.recovery_locked_until = timezone.now() + timedelta(minutes=LOCK_MINUTES)
        shop.recovery_failed_attempts = 0
    shop.save(update_fields=["recovery_failed_attempts", "recovery_locked_until"])
    return INVALID
