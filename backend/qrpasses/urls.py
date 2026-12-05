"""QR pass routes (student-scoped endpoints are mounted under /api/student/qr-passes/)."""
from django.urls import path

from .views import StudentQRPassImageView, StudentQRPassListView

urlpatterns = [
    path("", StudentQRPassListView.as_view(), name="student-qr-pass-list"),
    path("<int:pk>/image/", StudentQRPassImageView.as_view(), name="student-qr-pass-image"),
]
