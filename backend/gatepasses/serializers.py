"""Gate pass serializers."""
from django.utils import timezone
from rest_framework import serializers

from .models import GatePassApplication


class GatePassCreateSerializer(serializers.ModelSerializer):
    """Serializer for student gate pass submission with strict server-side validation."""

    class Meta:
        model = GatePassApplication
        fields = [
            "reason",
            "additional_description",
            "departure_date",
            "departure_time",
            "expected_return_time",
        ]

    def validate_reason(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Reason is required.")
        return cleaned

    def validate_departure_date(self, value):
        if value < timezone.localdate():
            raise serializers.ValidationError("Departure date cannot be in the past.")
        return value

    def validate(self, attrs):
        departure_time = attrs.get("departure_time")
        expected_return_time = attrs.get("expected_return_time")
        if expected_return_time is not None and departure_time is not None:
            if expected_return_time <= departure_time:
                raise serializers.ValidationError(
                    {"expected_return_time": "Expected return time must be later than departure time."}
                )
        return attrs


class GatePassApplicationSerializer(serializers.ModelSerializer):
    student_id = serializers.IntegerField(source="student.id", read_only=True)
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    register_number = serializers.CharField(source="student.register_number", read_only=True)
    department = serializers.CharField(source="student.department", read_only=True)
    section = serializers.CharField(source="student.section", read_only=True)
    academic_year = serializers.IntegerField(source="student.academic_year", read_only=True)
    residence_type = serializers.CharField(source="student.residence_type", read_only=True)
    student_photo = serializers.SerializerMethodField()
    approved_by_email = serializers.EmailField(source="approved_by.email", read_only=True, allow_null=True)
    qr_passes_summary = serializers.SerializerMethodField()
    exit_record = serializers.SerializerMethodField()
    return_record = serializers.SerializerMethodField()

    class Meta:
        model = GatePassApplication
        fields = [
            "id",
            "application_number",
            "student_id",
            "student_name",
            "register_number",
            "department",
            "section",
            "academic_year",
            "residence_type",
            "student_photo",
            "reason",
            "additional_description",
            "departure_date",
            "departure_time",
            "expected_return_time",
            "status",
            "approved_by_email",
            "approved_at",
            "rejection_reason",
            "qr_passes_summary",
            "exit_record",
            "return_record",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_student_photo(self, obj: GatePassApplication) -> str | None:
        photo = obj.student.profile_photo
        if not photo:
            return None
        request = self.context.get("request")
        return request.build_absolute_uri(photo.url) if request else photo.url

    def get_qr_passes_summary(self, obj: GatePassApplication) -> list[dict]:
        return [
            {
                "id": qr.id,
                "qr_type": qr.qr_type,
                "status": qr.status,
                "expires_at": qr.expires_at,
                "used_at": qr.used_at,
            }
            for qr in obj.qr_passes.all()
        ]

    def get_exit_record(self, obj: GatePassApplication) -> dict | None:
        exit_rec = getattr(obj, "exit_record", None)
        if not exit_rec:
            return None
        return {
            "id": exit_rec.id,
            "actual_exit_datetime": exit_rec.actual_exit_datetime,
            "security_user_email": exit_rec.security_user.email,
        }

    def get_return_record(self, obj: GatePassApplication) -> dict | None:
        ret_rec = getattr(obj, "return_record", None)
        if not ret_rec:
            return None
        return {
            "id": ret_rec.id,
            "actual_return_datetime": ret_rec.actual_return_datetime,
            "return_method": ret_rec.return_method,
            "is_late": ret_rec.is_late,
            "security_user_email": ret_rec.security_user.email,
        }


class RejectApplicationSerializer(serializers.Serializer):
    rejection_reason = serializers.CharField(required=True, allow_blank=False)
