from django.contrib import admin
from gatepasses.models import GatePassApplication


@admin.register(GatePassApplication)
class GatePassApplicationAdmin(admin.ModelAdmin):
    list_display = ('application_number', 'student', 'departure_date', 'departure_time', 'expected_return_time', 'status', 'approved_by')
    list_filter = ('status', 'departure_date')
    search_fields = ('application_number', 'student__register_number', 'student__full_name')
