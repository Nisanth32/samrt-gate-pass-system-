"""DRF serializers for gate pass applications."""
from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from rest_framework import serializers

from apps.gatepass.constants import PASS_CATEGORIES
from common.utils import ensure_utc, utc_now


class GatePassCreateSerializer(serializers.Serializer):
    reason = serializers.CharField(min_length=5, max_length=500)
    destination = serializers.CharField(min_length=2, max_length=200)
    category = serializers.ChoiceField(choices=PASS_CATEGORIES, default="OTHER", required=False)
    departure_time = serializers.DateTimeField()
    expected_return_time = serializers.DateTimeField(required=False, allow_null=True, default=None)

    def validate_reason(self, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 5:
            raise serializers.ValidationError("Reason must be at least 5 characters.")
        return cleaned

    def validate_destination(self, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise serializers.ValidationError("Destination must be at least 2 characters.")
        return cleaned

    def validate(self, attrs: dict) -> dict:
        now = utc_now()
        departure = ensure_utc(attrs["departure_time"])
        raw_return = attrs.get("expected_return_time")
        expected_return = ensure_utc(raw_return) if raw_return is not None else None

        if departure < now - timedelta(minutes=5):
            raise serializers.ValidationError(
                {"departure_time": "Departure time cannot be in the past."}
            )
        if expected_return is not None:
            if expected_return <= departure:
                raise serializers.ValidationError(
                    {"expected_return_time": "Expected return time must be after departure time."}
                )

            max_hours = getattr(settings, "PASS_MAX_DURATION_HOURS", 72)
            if (expected_return - departure) > timedelta(hours=max_hours):
                raise serializers.ValidationError(
                    {
                        "expected_return_time": (
                            f"Gate pass duration cannot exceed {max_hours} hours."
                        )
                    }
                )

        attrs["departure_time"] = departure
        attrs["expected_return_time"] = expected_return
        return attrs


class GatePassCancelSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
