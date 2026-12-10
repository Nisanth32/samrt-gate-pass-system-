"""URL routing for student endpoints."""
from django.urls import path

from apps.students.views import StudentListCreateView, StudentProfileView

urlpatterns = [
    path("", StudentListCreateView.as_view(), name="student-list-create"),
    path("profile/", StudentProfileView.as_view(), name="student-profile"),
]
