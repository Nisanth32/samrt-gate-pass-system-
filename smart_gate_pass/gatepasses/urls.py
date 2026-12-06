from django.urls import path
from gatepasses.views import (
    StudentApplicationDetailView,
    StudentApplicationListCreateView,
    StudentDashboardView,
)
from notifications.views import NotificationListView
from qrpasses.views import StudentQRPassImageView, StudentQRPassListView
from students.views import StudentMeProfileView

app_name = 'student_api'

urlpatterns = [
    path('dashboard/', StudentDashboardView.as_view(), name='student-dashboard'),
    path('profile/', StudentMeProfileView.as_view(), name='student-profile'),
    path('applications/', StudentApplicationListCreateView.as_view(), name='student-applications'),
    path('applications/<int:pk>/', StudentApplicationDetailView.as_view(), name='student-application-detail'),
    path('qr-passes/', StudentQRPassListView.as_view(), name='student-qr-passes'),
    path('qr-passes/<int:pk>/image/', StudentQRPassImageView.as_view(), name='student-qr-pass-image'),
    path('notifications/', NotificationListView.as_view(), name='student-notifications'),
]
