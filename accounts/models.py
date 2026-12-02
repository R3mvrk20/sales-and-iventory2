from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    OWNER = "owner"
    SALES = "sales"
    STORE = "store"
    ROLE_CHOICES = [
        (OWNER, "Owner/Admin"),
        (SALES, "Sales Staff"),
        (STORE, "Store Keeper"),
    ]
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default=SALES)

    def save(self, *args, **kwargs):
        # Owners can also use the built-in admin site for data fixes.
        if self.role == self.OWNER and not (self.is_staff and self.is_superuser):
            self.is_staff = True
            self.is_superuser = True
            update_fields = kwargs.get("update_fields")
            if update_fields is not None:
                kwargs["update_fields"] = set(update_fields) | {"is_staff", "is_superuser"}
        super().save(*args, **kwargs)

    @property
    def is_owner(self):
        return self.role == self.OWNER or self.is_superuser

    @property
    def is_sales(self):
        return self.role == self.SALES

    @property
    def is_storekeeper(self):
        return self.role == self.STORE

    def __str__(self):
        return self.get_full_name() or self.username
