"""DRF serializers for HOD and Principal approval decisions."""
from __future__ import annotations

from rest_framework import serializers


class ApproveDecisionSerializer(serializers.Serializer):
    comment = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class RejectDecisionSerializer(serializers.Serializer):
    reason = serializers.CharField(min_length=3, max_length=500)

    def validate_reason(self, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise serializers.ValidationError("Rejection reason must be at least 3 characters.")
        return cleaned
