from django.contrib import admin

from .models import QRPass


@admin.register(QRPass)
class QRPassAdmin(admin.ModelAdmin):
    list_display = ("id", "application", "qr_type", "status", "expires_at", "used_at", "created_at")
    list_filter = ("qr_type", "status")
    search_fields = ("application__application_number",)
    readonly_fields = ("token_hash",)
