"""DRF serializers for authentication, registration, and current-user endpoints."""
from __future__ import annotations

import re

from rest_framework import serializers


def validate_password_strength(value: str) -> str:
    if len(value) < 8:
        raise serializers.ValidationError("Password must be at least 8 characters long.")
    if len(value) > 128:
        raise serializers.ValidationError("Password must not exceed 128 characters.")
    if not re.search(r"[A-Za-z]", value) or not re.search(r"\d", value):
        raise serializers.ValidationError(
            "Password must contain at least one letter and one digit."
        )
    return value


class StudentRegistrationSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, min_length=8, max_length=128)
    full_name = serializers.CharField(max_length=120)
    student_code = serializers.CharField(max_length=64, required=False, allow_blank=True, allow_null=True)
    department = serializers.CharField(max_length=100, required=False, allow_blank=True, allow_null=True)
    academic_year = serializers.CharField(max_length=40, required=False, allow_blank=True, allow_null=True)
    phone = serializers.CharField(max_length=32, required=False, allow_blank=True, allow_null=True)
    hostel_or_residence = serializers.CharField(
        max_length=120, required=False, allow_blank=True, allow_null=True
    )
    guardian_contact = serializers.CharField(
        max_length=64, required=False, allow_blank=True, allow_null=True
    )
    gender = serializers.CharField(
        max_length=32, required=False, allow_blank=True, allow_null=True
    )
    photo_url = serializers.CharField(
        max_length=500000, required=False, allow_blank=True, allow_null=True
    )

    def validate_password(self, value: str) -> str:
        return validate_password_strength(value)

    def validate_full_name(self, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise serializers.ValidationError("Full name must be at least 2 characters.")
        return cleaned


class OtpRequestSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)


class OtpVerifyResetSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    otp = serializers.CharField(min_length=6, max_length=6)
    new_password = serializers.CharField(write_only=True, min_length=8, max_length=128)

    def validate_new_password(self, value: str) -> str:
        return validate_password_strength(value)


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, min_length=1, max_length=128)


class RefreshTokenSerializer(serializers.Serializer):
    refresh_token = serializers.CharField(write_only=True, min_length=10, max_length=2048)


class LogoutSerializer(serializers.Serializer):
    refresh_token = serializers.CharField(write_only=True, min_length=10, max_length=2048)


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, min_length=1, max_length=128)
    new_password = serializers.CharField(write_only=True, min_length=8, max_length=128)

    def validate_new_password(self, value: str) -> str:
        return validate_password_strength(value)


class UpdateMeSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=120)

    def validate_full_name(self, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise serializers.ValidationError("Full name must be at least 2 characters.")
        return cleaned


class OtpRequestSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)


class OtpVerifyResetSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    otp = serializers.CharField(min_length=6, max_length=6)
    new_password = serializers.CharField(write_only=True, min_length=8, max_length=128)

    def validate_new_password(self, value: str) -> str:
        return validate_password_strength(value)
