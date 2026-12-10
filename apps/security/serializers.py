"""DRF serializers for security QR verification and gate exit/return events."""
from __future__ import annotations

from rest_framework import serializers


class SecurityPassLookupSerializer(serializers.Serializer):
    qr_token = serializers.CharField(max_length=256, required=False, allow_blank=True)
    pass_code = serializers.CharField(max_length=64, required=False, allow_blank=True)
    gate_name = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    notes = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")

    def validate(self, attrs: dict) -> dict:
        qr_token = (attrs.get("qr_token") or "").strip()
        pass_code = (attrs.get("pass_code") or "").strip()
        if not qr_token and not pass_code:
            raise serializers.ValidationError(
                "Either 'qr_token' or 'pass_code' must be provided."
            )
        attrs["qr_token"] = qr_token
        attrs["pass_code"] = pass_code.upper() if pass_code else ""
        attrs["gate_name"] = (attrs.get("gate_name") or "").strip() or None
        attrs["notes"] = (attrs.get("notes") or "").strip() or None
        return attrs
