"""Security module serializers."""
from rest_framework import serializers

from .models import GateExitRecord, GateReturnRecord


class QRScanSerializer(serializers.Serializer):
    token = serializers.CharField(required=True, allow_blank=False, trim_whitespace=True)


class ManualReturnSerializer(serializers.Serializer):
    application_id = serializers.IntegerField(required=True)


class GateExitRecordSerializer(serializers.ModelSerializer):
    application_id = serializers.IntegerField(source="application.id", read_only=True)
    application_number = serializers.CharField(source="application.application_number", read_only=True)
    reason = serializers.CharField(source="application.reason", read_only=True)
    expected_return_time = serializers.TimeField(source="application.expected_return_time", read_only=True)
    student_id = serializers.IntegerField(source="student.id", read_only=True)
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    register_number = serializers.CharField(source="student.register_number", read_only=True)
    department = serializers.CharField(source="student.department", read_only=True)
    section = serializers.CharField(source="student.section", read_only=True)
    academic_year = serializers.IntegerField(source="student.academic_year", read_only=True)
    student_photo = serializers.SerializerMethodField()
    security_user_email = serializers.EmailField(source="security_user.email", read_only=True)

    class Meta:
        model = GateExitRecord
        fields = [
            "id",
            "application_id",
            "application_number",
            "reason",
            "expected_return_time",
            "student_id",
            "student_name",
            "register_number",
            "department",
            "section",
            "academic_year",
            "student_photo",
            "security_user_email",
            "actual_exit_datetime",
            "created_at",
        ]
        read_only_fields = fields

    def get_student_photo(self, obj: GateExitRecord) -> str | None:
        photo = obj.student.profile_photo
        if not photo:
            return None
        request = self.context.get("request")
        return request.build_absolute_uri(photo.url) if request else photo.url


class GateReturnRecordSerializer(serializers.ModelSerializer):
    application_id = serializers.IntegerField(source="application.id", read_only=True)
    application_number = serializers.CharField(source="application.application_number", read_only=True)
    reason = serializers.CharField(source="application.reason", read_only=True)
    expected_return_time = serializers.TimeField(source="application.expected_return_time", read_only=True)
    student_id = serializers.IntegerField(source="student.id", read_only=True)
    student_name = serializers.CharField(source="student.full_name", read_only=True)
    register_number = serializers.CharField(source="student.register_number", read_only=True)
    department = serializers.CharField(source="student.department", read_only=True)
    section = serializers.CharField(source="student.section", read_only=True)
    academic_year = serializers.IntegerField(source="student.academic_year", read_only=True)
    student_photo = serializers.SerializerMethodField()
    security_user_email = serializers.EmailField(source="security_user.email", read_only=True)

    class Meta:
        model = GateReturnRecord
        fields = [
            "id",
            "application_id",
            "application_number",
            "reason",
            "expected_return_time",
            "student_id",
            "student_name",
            "register_number",
            "department",
            "section",
            "academic_year",
            "student_photo",
            "security_user_email",
            "actual_return_datetime",
            "return_method",
            "is_late",
            "created_at",
        ]
        read_only_fields = fields

    def get_student_photo(self, obj: GateReturnRecord) -> str | None:
        photo = obj.student.profile_photo
        if not photo:
            return None
        request = self.context.get("request")
        return request.build_absolute_uri(photo.url) if request else photo.url
