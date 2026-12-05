from django.contrib import admin

from .models import GatePassApplication


@admin.register(GatePassApplication)
class GatePassApplicationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "application_number",
        "student",
        "departure_date",
        "departure_time",
        "expected_return_time",
        "status",
        "approved_by",
        "created_at",
    )
    list_filter = ("status", "departure_date")
    search_fields = ("application_number", "student__register_number", "student__full_name", "reason")
