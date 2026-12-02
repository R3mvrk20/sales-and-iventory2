from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class SISUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (("Shop role", {"fields": ("role",)}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("Shop role", {"fields": ("role",)}),)
    list_display = ("username", "first_name", "last_name", "role", "is_active")
    list_filter = ("role", "is_active")
