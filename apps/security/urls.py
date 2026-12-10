"""URL routing for security verification and gate exit/return endpoints."""
from django.urls import path

from apps.security.views import (
    SecurityEventsListView,
    SecurityExitView,
    SecurityReturnView,
    SecurityVerifyView,
)

urlpatterns = [
    path("verify/", SecurityVerifyView.as_view(), name="security-verify"),
    path("exit/", SecurityExitView.as_view(), name="security-exit"),
    path("return/", SecurityReturnView.as_view(), name="security-return"),
    path("events/", SecurityEventsListView.as_view(), name="security-events"),
]
