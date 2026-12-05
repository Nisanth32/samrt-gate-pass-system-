"""Authenticated student QR pass views."""
from django.http import HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsStudent
from .models import QRPass
from .serializers import StudentQRPassSerializer
from .services import get_qr_png_bytes


@extend_schema(tags=["Student"])
class StudentQRPassListView(generics.ListAPIView):
    """List QR passes for the authenticated student's approved/completed applications."""

    permission_classes = [IsStudent]
    serializer_class = StudentQRPassSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return QRPass.objects.none()
        return (
            QRPass.objects.select_related("application", "application__student")
            .filter(application__student__user=self.request.user)
            .order_by("-created_at")
        )


@extend_schema(tags=["Student"], responses={200: bytes})
class StudentQRPassImageView(APIView):
    """Stream the private PNG image for an active QR pass owned by the student."""

    permission_classes = [IsStudent]

    def get(self, request, pk: int):
        qr_pass = generics.get_object_or_404(
            QRPass.objects.select_related("application__student"),
            pk=pk,
            application__student__user=request.user,
        )
        png_bytes = get_qr_png_bytes(qr_pass)
        if not png_bytes:
            return Response(
                {"detail": "QR pass image is unavailable (used, revoked, or expired)."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return HttpResponse(png_bytes, content_type="image/png")
