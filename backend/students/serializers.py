"""Student profile serializers."""
from rest_framework import serializers

from accounts.models import User
from .models import StudentProfile, validate_profile_photo


class StudentProfileSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email", read_only=True)
    is_active = serializers.BooleanField(source="user.is_active", read_only=True)
    profile_photo_url = serializers.SerializerMethodField()

    class Meta:
        model = StudentProfile
        fields = [
            "id",
            "email",
            "is_active",
            "full_name",
            "register_number",
            "department",
            "section",
            "academic_year",
            "residence_type",
            "phone_number",
            "profile_photo",
            "profile_photo_url",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_profile_photo_url(self, obj: StudentProfile) -> str | None:
        if not obj.profile_photo:
            return None
        request = self.context.get("request")
        return request.build_absolute_uri(obj.profile_photo.url) if request else obj.profile_photo.url


class HODStudentCreateSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(write_only=True)
    is_active = serializers.BooleanField(default=True, required=False)
    profile_photo = serializers.ImageField(
        required=False,
        allow_null=True,
        validators=[validate_profile_photo],
    )

    class Meta:
        model = StudentProfile
        fields = [
            "email",
            "is_active",
            "full_name",
            "register_number",
            "department",
            "section",
            "academic_year",
            "residence_type",
            "phone_number",
            "profile_photo",
        ]

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        if User.objects.filter(email=normalized).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return normalized

    def validate_register_number(self, value: str) -> str:
        normalized = value.strip().upper()
        if StudentProfile.objects.filter(register_number=normalized).exists():
            raise serializers.ValidationError("A student with this register number already exists.")
        return normalized


class HODStudentUpdateSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(required=False)
    is_active = serializers.BooleanField(required=False)
    profile_photo = serializers.ImageField(
        required=False,
        allow_null=True,
        validators=[validate_profile_photo],
    )

    class Meta:
        model = StudentProfile
        fields = [
            "email",
            "is_active",
            "full_name",
            "register_number",
            "department",
            "section",
            "academic_year",
            "residence_type",
            "phone_number",
            "profile_photo",
        ]
        extra_kwargs = {
            "full_name": {"required": False},
            "register_number": {"required": False},
            "department": {"required": False},
            "section": {"required": False},
            "academic_year": {"required": False},
            "residence_type": {"required": False},
            "phone_number": {"required": False},
        }

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        student = self.instance
        if User.objects.filter(email=normalized).exclude(pk=student.user_id).exists():
            raise serializers.ValidationError("Another user already uses this email.")
        return normalized

    def validate_register_number(self, value: str) -> str:
        normalized = value.strip().upper()
        student = self.instance
        if StudentProfile.objects.filter(register_number=normalized).exclude(pk=student.pk).exists():
            raise serializers.ValidationError("Another student already uses this register number.")
        return normalized
