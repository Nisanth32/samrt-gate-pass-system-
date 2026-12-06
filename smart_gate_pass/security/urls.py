from django.urls import path
from security.views import (
    SecurityDashboardView,
    SecurityManualReturnView,
    SecurityScanHistoryView,
    SecurityScanInView,
    SecurityScanOutView,
    SecurityStudentsOutsideView,
)

app_name = 'security'

urlpatterns = [
    path('dashboard/', SecurityDashboardView.as_view(), name='dashboard'),
    path('scan-out/', SecurityScanOutView.as_view(), name='scan-out'),
    path('scan-in/', SecurityScanInView.as_view(), name='scan-in'),
    path('students-outside/', SecurityStudentsOutsideView.as_view(), name='students-outside'),
    path('manual-return/', SecurityManualReturnView.as_view(), name='manual-return'),
    path('scan-history/', SecurityScanHistoryView.as_view(), name='scan-history'),
]
