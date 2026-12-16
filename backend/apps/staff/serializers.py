"""DRF serializers for staff creation and staff profile endpoints."""
from __future__ import annotations

from rest_framework import serializers

from apps.accounts.constants import STAFF_ROLES
from apps.accounts.serializers import validate_password_strength


class StaffCreateSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(write_only=True, min_length=8, max_length=128)
    full_name = serializers.CharField(max_length=120)
    role = serializers.ChoiceField(choices=STAFF_ROLES)
    staff_code = serializers.CharField(
        max_length=64, required=False, allow_blank=True, allow_null=True
    )
    department = serializers.CharField(
        max_length=100, required=False, allow_blank=True, allow_null=True
    )
    designation = serializers.CharField(
        max_length=100, required=False, allow_blank=True, allow_null=True
    )
    phone = serializers.CharField(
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


class StaffProfileUpdateSerializer(serializers.Serializer):
    staff_code = serializers.CharField(
        max_length=64, required=False, allow_blank=True, allow_null=True
    )
    department = serializers.CharField(
        max_length=100, required=False, allow_blank=True, allow_null=True
    )
    designation = serializers.CharField(
        max_length=100, required=False, allow_blank=True, allow_null=True
    )
    phone = serializers.CharField(
        max_length=32, required=False, allow_blank=True, allow_null=True
    )
    photo_url = serializers.CharField(
        max_length=500000, required=False, allow_blank=True, allow_null=True
    )
