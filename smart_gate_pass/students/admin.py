from django.contrib import admin
from students.models import StudentProfile


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ('register_number', 'full_name', 'department', 'academic_year', 'section', 'residence_type')
    list_filter = ('department', 'academic_year', 'section', 'residence_type')
    search_fields = ('register_number', 'full_name', 'user__email')
