"""Views for issued gate pass inspection and QR code generation."""
from __future__ import annotations

from django.http import HttpResponse
from rest_framework.views import APIView

from apps.accounts.constants import ROLE_STUDENT
from apps.accounts.permissions import IsActiveAuthenticated, IsStudent
from apps.gatepass.constants import (
    PASS_STATE_ACTIVE,
    PASS_STATE_EXITED,
    STATUS_APPROVED,
    STATUS_EXPIRED,
)
from apps.gatepass.services import sanitize_gate_pass_doc
from apps.gatepass.state_machine import sync_expiry_if_elapsed
from apps.security.qr_service import (
    derive_qr_token,
    derive_return_qr_token,
    hash_qr_token,
    render_qr_png_bytes,
)
from common.exceptions import InvalidTransitionError, NotFoundError, PermissionDeniedError
from common.responses import success_response
from common.utils import format_datetime, parse_object_id
from database.repositories.gatepass_repository import GatePassRepository


class IssuedPassDetailView(APIView):
    """Return issued pass details to the student owner or authorized staff."""

    permission_classes = [IsActiveAuthenticated]

    def get(self, request, pass_id: str):
        oid = parse_object_id(pass_id, field_name="pass_id")
        doc = GatePassRepository.find_by_id(oid)
        if not doc:
            raise NotFoundError("Gate pass not found.")

        if request.user.role == ROLE_STUDENT and doc["student_user_id"] != request.user.id:
            raise PermissionDeniedError("You may only access your own gate passes.")

        doc = sync_expiry_if_elapsed(doc)
        if doc.get("status") not in (STATUS_APPROVED, STATUS_EXPIRED) or not doc.get("pass_code"):
            raise InvalidTransitionError("Pass has not been issued for this application.")

        return success_response(sanitize_gate_pass_doc(doc), message="Gate pass details fetched.")


class IssuedPassQRView(APIView):
    """Return an in-memory PNG QR code (or JSON payload with ?output=json) to the pass owner."""

    permission_classes = [IsStudent]

    def get(self, request, pass_id: str):
        oid = parse_object_id(pass_id, field_name="pass_id")
        doc = GatePassRepository.find_by_id(oid)
        if not doc:
            raise NotFoundError("Gate pass not found.")

        if doc["student_user_id"] != request.user.id:
            raise PermissionDeniedError("You may only access the QR code for your own gate pass.")

        doc = sync_expiry_if_elapsed(doc)
        if doc.get("status") == STATUS_EXPIRED or doc.get("pass_state") == "EXPIRED":
            raise InvalidTransitionError("Cannot retrieve QR code for an expired pass.")
        if doc.get("status") != STATUS_APPROVED or not doc.get("pass_nonce"):
            raise InvalidTransitionError("QR code is only available after HOD approval.")
        if doc.get("pass_state") not in (PASS_STATE_ACTIVE, PASS_STATE_EXITED):
            raise InvalidTransitionError(
                f"QR code is unavailable when pass state is '{doc.get('pass_state')}'."
            )

        qr_token = derive_qr_token(pass_id=doc["_id"], pass_nonce=doc["pass_nonce"])
        is_two_way = doc.get("pass_mode") == "TWO_WAY" or bool(doc.get("expected_return_time"))
        return_qr_token = None
        if is_two_way:
            return_qr_token = derive_return_qr_token(pass_id=doc["_id"], pass_nonce=doc["pass_nonce"])
            if not doc.get("return_token_hash"):
                GatePassRepository.atomic_transition(
                    pass_id=doc["_id"],
                    expected_filter={},
                    update_fields={"return_token_hash": hash_qr_token(return_qr_token)},
                )

        output_mode = (request.query_params.get("output") or "").strip().lower()
        if output_mode == "json":
            return success_response(
                {
                    "pass_id": str(doc["_id"]),
                    "pass_code": doc["pass_code"],
                    "pass_state": doc["pass_state"],
                    "pass_mode": "TWO_WAY" if is_two_way else "ONE_WAY",
                    "qr_token": qr_token,
                    "exit_qr_token": qr_token,
                    "return_qr_token": return_qr_token,
                    "valid_from": format_datetime(doc.get("valid_from")),
                    "expires_at": format_datetime(doc.get("expires_at")),
                },
                message="QR pass payload generated.",
            )

        png_bytes = render_qr_png_bytes(qr_token)
        response = HttpResponse(png_bytes, content_type="image/png")
        response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response["Pragma"] = "no-cache"
        return response
