from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class AccountAdmin(UserAdmin):
    ordering = ["email"]
    list_display = ["email", "name", "teaches", "is_staff"]
    list_filter = ["teaches", "is_staff"]
    search_fields = ["email", "name"]
    fieldsets = [(None, {"fields": ["email", "name", "password"]}), ("Permissions", {"fields": ["teaches", "is_active", "is_staff", "is_superuser"]})]
    add_fieldsets = [(None, {"fields": ["email", "name", "teaches", "password1", "password2"]})]
