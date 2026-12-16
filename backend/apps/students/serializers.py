"""DRF serializers for student profile endpoints."""
from __future__ import annotations

from rest_framework import serializers


class StudentProfileUpdateSerializer(serializers.Serializer):
    student_code = serializers.CharField(
        max_length=64, required=False, allow_blank=True, allow_null=True
    )
    department = serializers.CharField(
        max_length=100, required=False, allow_blank=True, allow_null=True
    )
    academic_year = serializers.CharField(
        max_length=40, required=False, allow_blank=True, allow_null=True
    )
    phone = serializers.CharField(
        max_length=32, required=False, allow_blank=True, allow_null=True
    )
    hostel_or_residence = serializers.CharField(
        max_length=120, required=False, allow_blank=True, allow_null=True
    )
    guardian_contact = serializers.CharField(
        max_length=64, required=False, allow_blank=True, allow_null=True
    )
    gender = serializers.CharField(
        max_length=32, required=False, allow_blank=True, allow_null=True
    )
