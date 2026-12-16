"""URL routing for issued pass and QR endpoints."""
from django.urls import path

from apps.gatepass.views_passes import IssuedPassDetailView, IssuedPassQRView

urlpatterns = [
    path("<str:pass_id>/", IssuedPassDetailView.as_view(), name="issued-pass-detail"),
    path("<str:pass_id>/qr/", IssuedPassQRView.as_view(), name="issued-pass-qr"),
]
