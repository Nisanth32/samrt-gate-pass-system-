"""URL routing for gate pass application endpoints."""
from django.urls import path

from apps.gatepass.views import (
    GatePassAnalyticsView,
    GatePassCancelView,
    GatePassDetailView,
    GatePassExportCsvView,
    GatePassListCreateView,
)

urlpatterns = [
    path("", GatePassListCreateView.as_view(), name="gatepass-list-create"),
    path("analytics/", GatePassAnalyticsView.as_view(), name="gatepass-analytics"),
    path("export/", GatePassExportCsvView.as_view(), name="gatepass-export-csv"),
    path("<str:pass_id>/", GatePassDetailView.as_view(), name="gatepass-detail"),
    path("<str:pass_id>/cancel/", GatePassCancelView.as_view(), name="gatepass-cancel"),
]
