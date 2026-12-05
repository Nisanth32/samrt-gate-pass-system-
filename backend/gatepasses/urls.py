"""Gatepass app routes (HOD routes mounted under /api/hod/)."""
from django.urls import path

from reports.views import (
    HODAnalyticsView,
    HODDailyReportCSVView,
    HODExitRecordsCSVView,
    HODMonthlyReportCSVView,
    HODReturnRecordsCSVView,
    HODStudentHistoryCSVView,
)
from security.views import (
    HODExitRecordListView,
    HODReturnRecordListView,
    HODStudentsOutsideListView,
)
from students.views import HODStudentDetailUpdateView, HODStudentListCreateView
from .views import (
    HODApproveApplicationView,
    HODApprovedApplicationListView,
    HODDashboardView,
    HODPendingApplicationListView,
    HODRejectApplicationView,
    HODRejectedApplicationListView,
)

urlpatterns = [
    path("dashboard/", HODDashboardView.as_view(), name="hod-dashboard"),
    path("students/", HODStudentListCreateView.as_view(), name="hod-student-list-create"),
    path("students/<int:pk>/", HODStudentDetailUpdateView.as_view(), name="hod-student-detail-update"),
    path("applications/pending/", HODPendingApplicationListView.as_view(), name="hod-pending-applications"),
    path("applications/<int:pk>/approve/", HODApproveApplicationView.as_view(), name="hod-approve-application"),
    path("applications/<int:pk>/reject/", HODRejectApplicationView.as_view(), name="hod-reject-application"),
    path("applications/approved/", HODApprovedApplicationListView.as_view(), name="hod-approved-applications"),
    path("applications/rejected/", HODRejectedApplicationListView.as_view(), name="hod-rejected-applications"),
    path("exit-records/", HODExitRecordListView.as_view(), name="hod-exit-records"),
    path("return-records/", HODReturnRecordListView.as_view(), name="hod-return-records"),
    path("students-outside/", HODStudentsOutsideListView.as_view(), name="hod-students-outside"),
    path("analytics/", HODAnalyticsView.as_view(), name="hod-analytics"),
    path("export/exit-csv/", HODExitRecordsCSVView.as_view(), name="hod-export-exit-csv"),
    path("export/return-csv/", HODReturnRecordsCSVView.as_view(), name="hod-export-return-csv"),
    path("export/student-history-csv/", HODStudentHistoryCSVView.as_view(), name="hod-export-student-history-csv"),
    path("export/daily-csv/", HODDailyReportCSVView.as_view(), name="hod-export-daily-csv"),
    path("export/monthly-csv/", HODMonthlyReportCSVView.as_view(), name="hod-export-monthly-csv"),
]
