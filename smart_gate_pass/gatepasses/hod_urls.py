from django.urls import path
from gatepasses.views import (
    HODApproveApplicationView,
    HODApprovedApplicationListView,
    HODDashboardView,
    HODPendingApplicationListView,
    HODRejectApplicationView,
    HODRejectedApplicationListView,
)
from reports.views import (
    HODAnalyticsView,
    HODExportDailyCSVView,
    HODExportExitCSVView,
    HODExportMonthlyCSVView,
    HODExportReturnCSVView,
    HODExportStudentHistoryCSVView,
)
from security.views import (
    HODExitRecordListView,
    HODReturnRecordListView,
    HODStudentsOutsideView,
)
from students.views import HODStudentDetailUpdateView, HODStudentListCreateView

app_name = 'hod_api'

urlpatterns = [
    path('dashboard/', HODDashboardView.as_view(), name='hod-dashboard'),
    path('students/', HODStudentListCreateView.as_view(), name='hod-students'),
    path('students/<int:pk>/', HODStudentDetailUpdateView.as_view(), name='hod-student-detail'),
    path('applications/pending/', HODPendingApplicationListView.as_view(), name='hod-pending-apps'),
    path('applications/<int:pk>/approve/', HODApproveApplicationView.as_view(), name='hod-approve-app'),
    path('applications/<int:pk>/reject/', HODRejectApplicationView.as_view(), name='hod-reject-app'),
    path('applications/approved/', HODApprovedApplicationListView.as_view(), name='hod-approved-apps'),
    path('applications/rejected/', HODRejectedApplicationListView.as_view(), name='hod-rejected-apps'),
    path('exit-records/', HODExitRecordListView.as_view(), name='hod-exit-records'),
    path('return-records/', HODReturnRecordListView.as_view(), name='hod-return-records'),
    path('students-outside/', HODStudentsOutsideView.as_view(), name='hod-students-outside'),
    path('analytics/', HODAnalyticsView.as_view(), name='hod-analytics'),
    path('export/exit-csv/', HODExportExitCSVView.as_view(), name='hod-export-exit-csv'),
    path('export/return-csv/', HODExportReturnCSVView.as_view(), name='hod-export-return-csv'),
    path('export/student-history-csv/', HODExportStudentHistoryCSVView.as_view(), name='hod-export-student-history-csv'),
    path('export/daily-csv/', HODExportDailyCSVView.as_view(), name='hod-export-daily-csv'),
    path('export/monthly-csv/', HODExportMonthlyCSVView.as_view(), name='hod-export-monthly-csv'),
]
