"""URL routing for gate pass application endpoints."""
from django.urls import path

from apps.gatepass.views import (
    GatePassCancelView,
    GatePassDetailView,
    GatePassListCreateView,
)

urlpatterns = [
    path("", GatePassListCreateView.as_view(), name="gatepass-list-create"),
    path("<str:pass_id>/", GatePassDetailView.as_view(), name="gatepass-detail"),
    path("<str:pass_id>/cancel/", GatePassCancelView.as_view(), name="gatepass-cancel"),
]
