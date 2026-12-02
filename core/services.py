from .models import ActivityLog


def log_activity(user, action, details=""):
    """Record who did what. Never fails the caller for an anonymous user."""
    ActivityLog.objects.create(
        user=user if getattr(user, "is_authenticated", False) else None,
        action=action,
        details=details,
    )
