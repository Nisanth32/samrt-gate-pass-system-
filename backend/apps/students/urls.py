"""URL routing for student endpoints."""
from django.urls import path

from apps.students.views import StudentBulkImportView, StudentListCreateView, StudentProfileView

urlpatterns = [
    path("", StudentListCreateView.as_view(), name="student-list-create"),
    path("bulk-import/", StudentBulkImportView.as_view(), name="student-bulk-import"),
    path("profile/", StudentProfileView.as_view(), name="student-profile"),
]
