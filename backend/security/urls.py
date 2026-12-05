"""Security module URL routes (mounted at /api/security/)."""
from django.urls import path

from .views import (
    SecurityDashboardView,
    SecurityManualReturnView,
    SecurityScanHistoryView,
    SecurityScanInView,
    SecurityScanOutView,
    SecurityStudentsOutsideListView,
)

urlpatterns = [
    path("dashboard/", SecurityDashboardView.as_view(), name="security-dashboard"),
    path("scan-out/", SecurityScanOutView.as_view(), name="security-scan-out"),
    path("scan-in/", SecurityScanInView.as_view(), name="security-scan-in"),
    path("students-outside/", SecurityStudentsOutsideListView.as_view(), name="security-students-outside"),
    path("manual-return/", SecurityManualReturnView.as_view(), name="security-manual-return"),
    path("scan-history/", SecurityScanHistoryView.as_view(), name="security-scan-history"),
]
