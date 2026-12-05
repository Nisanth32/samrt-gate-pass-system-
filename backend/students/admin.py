from django.contrib import admin

from .models import StudentProfile


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "register_number",
        "full_name",
        "department",
        "section",
        "academic_year",
        "residence_type",
        "user",
    )
    list_filter = ("department", "academic_year", "section", "residence_type")
    search_fields = ("register_number", "full_name", "user__email")
