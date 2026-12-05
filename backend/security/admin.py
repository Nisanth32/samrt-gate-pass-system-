from django.contrib import admin

from .models import GateExitRecord, GateReturnRecord


@admin.register(GateExitRecord)
class GateExitRecordAdmin(admin.ModelAdmin):
    list_display = ("id", "application", "student", "security_user", "actual_exit_datetime")
    search_fields = ("application__application_number", "student__register_number", "student__full_name")


@admin.register(GateReturnRecord)
class GateReturnRecordAdmin(admin.ModelAdmin):
    list_display = ("id", "application", "student", "security_user", "actual_return_datetime", "return_method", "is_late")
    list_filter = ("return_method", "is_late")
    search_fields = ("application__application_number", "student__register_number", "student__full_name")
