"""QR Pass serializers."""
from rest_framework import serializers

from .models import QRPass
from .services import get_qr_data_uri


class StudentQRPassSerializer(serializers.ModelSerializer):
    application_number = serializers.CharField(source="application.application_number", read_only=True)
    application_status = serializers.CharField(source="application.status", read_only=True)
    departure_date = serializers.DateField(source="application.departure_date", read_only=True)
    departure_time = serializers.TimeField(source="application.departure_time", read_only=True)
    expected_return_time = serializers.TimeField(source="application.expected_return_time", read_only=True)
    qr_image = serializers.SerializerMethodField()
    qr_image_url = serializers.SerializerMethodField()

    class Meta:
        model = QRPass
        fields = [
            "id",
            "application_id",
            "application_number",
            "application_status",
            "qr_type",
            "status",
            "departure_date",
            "departure_time",
            "expected_return_time",
            "expires_at",
            "used_at",
            "created_at",
            "qr_image",
            "qr_image_url",
        ]
        read_only_fields = fields

    def get_qr_image(self, obj: QRPass) -> str | None:
        return get_qr_data_uri(obj)

    def get_qr_image_url(self, obj: QRPass) -> str | None:
        if obj.status != QRPass.Status.ACTIVE:
            return None
        request = self.context.get("request")
        path = f"/api/student/qr-passes/{obj.id}/image/"
        return request.build_absolute_uri(path) if request else path
