from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsStudent
from qrpasses.models import QRPass
from qrpasses.serializers import QRPassSerializer
from qrpasses.services import get_qr_image_bytes


class StudentQRPassListView(generics.ListAPIView):
    serializer_class = QRPassSerializer
    permission_classes = [IsStudent]
    filterset_fields = ['qr_type', 'status', 'application']

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return QRPass.objects.none()
        return QRPass.objects.filter(
            application__student__user=self.request.user
        ).select_related('application')


class StudentQRPassImageView(APIView):
    permission_classes = [IsStudent]

    @extend_schema(responses={200: OpenApiTypes.BINARY})
    def get(self, request, pk):
        qr_pass = get_object_or_404(
            QRPass.objects.select_related('application__student__user'),
            pk=pk,
            application__student__user=request.user,
        )
        png_bytes = get_qr_image_bytes(qr_pass)
        if not png_bytes:
            return Response(
                {'detail': 'QR image is unavailable because the pass is no longer active.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        return HttpResponse(png_bytes, content_type='image/png')
