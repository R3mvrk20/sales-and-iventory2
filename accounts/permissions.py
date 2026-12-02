from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def role_required(*roles):
    """Allow only users whose role is in `roles`. The owner is always allowed."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            user = request.user
            if user.is_owner or user.role in roles:
                return view(request, *args, **kwargs)
            raise PermissionDenied

        return login_required(wrapper)

    return decorator


owner_required = role_required()  # owner only
