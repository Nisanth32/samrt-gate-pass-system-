"""URL routing for HOD and Principal approval endpoints."""
from django.urls import path

from apps.approvals.views import (
    HodApproveView,
    HodPendingListView,
    HodRejectView,
    HodReviewDetailView,
    PrincipalApproveView,
    PrincipalPendingListView,
    PrincipalRejectView,
    PrincipalReviewDetailView,
)

urlpatterns = [
    path("hod/pending/", HodPendingListView.as_view(), name="hod-pending-list"),
    path("hod/<str:pass_id>/", HodReviewDetailView.as_view(), name="hod-review-detail"),
    path("hod/<str:pass_id>/approve/", HodApproveView.as_view(), name="hod-approve"),
    path("hod/<str:pass_id>/reject/", HodRejectView.as_view(), name="hod-reject"),
    path("principal/pending/", PrincipalPendingListView.as_view(), name="principal-pending-list"),
    path("principal/<str:pass_id>/", PrincipalReviewDetailView.as_view(), name="principal-review-detail"),
    path("principal/<str:pass_id>/approve/", PrincipalApproveView.as_view(), name="principal-approve"),
    path("principal/<str:pass_id>/reject/", PrincipalRejectView.as_view(), name="principal-reject"),
]
