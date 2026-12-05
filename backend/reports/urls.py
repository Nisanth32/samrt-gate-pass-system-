"""Reports URL configuration (re-exported via gatepasses/urls.py under /api/hod/export/)."""
from django.urls import path

from .views import (
    HODAnalyticsView,
    HODDailyReportCSVView,
    HODExitRecordsCSVView,
    HODMonthlyReportCSVView,
    HODReturnRecordsCSVView,
    HODStudentHistoryCSVView,
)

urlpatterns = [
    path("analytics/", HODAnalyticsView.as_view(), name="reports-analytics"),
    path("export/exit-csv/", HODExitRecordsCSVView.as_view(), name="reports-exit-csv"),
    path("export/return-csv/", HODReturnRecordsCSVView.as_view(), name="reports-return-csv"),
    path("export/student-history-csv/", HODStudentHistoryCSVView.as_view(), name="reports-student-history-csv"),
    path("export/daily-csv/", HODDailyReportCSVView.as_view(), name="reports-daily-csv"),
    path("export/monthly-csv/", HODMonthlyReportCSVView.as_view(), name="reports-monthly-csv"),
]
