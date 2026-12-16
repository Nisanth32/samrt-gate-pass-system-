"""URL routing for read-only audit endpoints."""
from django.urls import path

from apps.audit.views import AuditLogListView

urlpatterns = [
    path("logs/", AuditLogListView.as_view(), name="audit-log-list"),
]
