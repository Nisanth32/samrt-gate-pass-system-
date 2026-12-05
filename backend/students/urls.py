"""Student module URL routes (mounted at /api/student/)."""
from django.urls import path

from gatepasses.views import StudentApplicationDetailView, StudentApplicationListCreateView
from notifications.views import NotificationListView
from qrpasses.views import StudentQRPassImageView, StudentQRPassListView
from .views import StudentDashboardView, StudentOwnProfileView

urlpatterns = [
    path("dashboard/", StudentDashboardView.as_view(), name="student-dashboard"),
    path("profile/", StudentOwnProfileView.as_view(), name="student-profile"),
    path("applications/", StudentApplicationListCreateView.as_view(), name="student-application-list-create"),
    path("applications/<int:pk>/", StudentApplicationDetailView.as_view(), name="student-application-detail"),
    path("qr-passes/", StudentQRPassListView.as_view(), name="student-qr-pass-list"),
    path("qr-passes/<int:pk>/image/", StudentQRPassImageView.as_view(), name="student-qr-pass-image"),
    path("notifications/", NotificationListView.as_view(), name="student-notifications"),
]
