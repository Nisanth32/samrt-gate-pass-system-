"""URL routing for staff endpoints."""
from django.urls import path

from apps.staff.views import StaffListCreateView, StaffProfileView

urlpatterns = [
    path("", StaffListCreateView.as_view(), name="staff-list-create"),
    path("profile/", StaffProfileView.as_view(), name="staff-profile"),
]
