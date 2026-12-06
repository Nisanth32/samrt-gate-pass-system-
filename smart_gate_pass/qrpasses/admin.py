from django.contrib import admin
from qrpasses.models import QRPass


@admin.register(QRPass)
class QRPassAdmin(admin.ModelAdmin):
    list_display = ('application', 'qr_type', 'status', 'expires_at', 'used_at')
    list_filter = ('qr_type', 'status')
    search_fields = ('application__application_number',)
    readonly_fields = ('token_hash',)
