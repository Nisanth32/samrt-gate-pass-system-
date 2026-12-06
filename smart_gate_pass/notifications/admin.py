from django.contrib import admin
from notifications.models import EmailDeliveryLog, Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('recipient', 'title', 'notification_type', 'is_read', 'created_at')
    list_filter = ('notification_type', 'is_read')
    search_fields = ('recipient__email', 'title', 'message')


@admin.register(EmailDeliveryLog)
class EmailDeliveryLogAdmin(admin.ModelAdmin):
    list_display = ('event_type', 'recipient_email', 'status', 'created_at', 'sent_at')
    list_filter = ('status', 'event_type')
    search_fields = ('recipient_email', 'subject')
