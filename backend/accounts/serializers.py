"""Authentication serializers."""
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from .models import User


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class TokenRefreshSerializer(serializers.Serializer):
    refresh = serializers.CharField(required=False, allow_blank=False)


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField(required=False, allow_blank=True)


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirm_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": "New passwords do not match."})
        validate_password(attrs["new_password"], user=self.context.get("user"))
        return attrs


class ForgotPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField()


class ResetPasswordSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirm_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        if attrs["new_password"] != attrs["confirm_password"]:
            raise serializers.ValidationError({"confirm_password": "Passwords do not match."})
        return attrs


class UserProfileSerializer(serializers.ModelSerializer):
    student_profile = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "role",
            "is_active",
            "date_joined",
            "last_login",
            "student_profile",
        ]
        read_only_fields = fields

    def get_student_profile(self, obj) -> dict | None:
        if obj.role != User.Role.STUDENT:
            return None
        profile = getattr(obj, "student_profile", None)
        if not profile:
            return None
        request = self.context.get("request")
        photo_url = None
        if profile.profile_photo:
            photo_url = (
                request.build_absolute_uri(profile.profile_photo.url)
                if request
                else profile.profile_photo.url
            )
        return {
            "id": profile.id,
            "full_name": profile.full_name,
            "register_number": profile.register_number,
            "department": profile.department,
            "section": profile.section,
            "academic_year": profile.academic_year,
            "residence_type": profile.residence_type,
            "phone_number": profile.phone_number,
            "profile_photo": photo_url,
        }
