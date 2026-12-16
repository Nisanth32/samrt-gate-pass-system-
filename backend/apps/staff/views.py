"""Staff directory, HOD/Principal provisioning, and staff self-profile views."""
from __future__ import annotations

from typing import Any

from rest_framework.views import APIView

from apps.accounts.constants import STAFF_ROLES
from apps.accounts.permissions import IsHODOrPrincipal, IsStaff
from apps.accounts.services import create_staff_by_admin
from apps.audit.services import record_audit_event
from apps.staff.serializers import StaffCreateSerializer, StaffProfileUpdateSerializer
from common.exceptions import BadRequestError, NotFoundError
from common.responses import created_response, paginated_response, success_response
from common.utils import parse_pagination_params, serialize_mongo_doc, utc_now
from database.repositories.staff_repository import StaffRepository


class StaffListCreateView(APIView):
    """GET/POST (HOD or Principal): list staff or create staff accounts."""

    permission_classes = [IsHODOrPrincipal]

    def get(self, request):
        page, page_size = parse_pagination_params(request.query_params)
        filters: dict[str, Any] = {}
        role = (request.query_params.get("role") or "").strip().upper()
        if role:
            if role not in STAFF_ROLES:
                raise BadRequestError(f"Invalid role filter '{role}'.")
            filters["role"] = role
        department = (request.query_params.get("department") or "").strip()
        if department:
            filters["department"] = department

        docs, total = StaffRepository.list_paginated(
            filters=filters,
            page=page,
            page_size=page_size,
        )
        items = [serialize_mongo_doc(d) for d in docs]
        return paginated_response(
            items,
            page=page,
            page_size=page_size,
            total=total,
            message="Staff accounts fetched.",
        )

    def post(self, request):
        serializer = StaffCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = create_staff_by_admin(
            request.user,
            serializer.validated_data,
            request=request,
        )
        return created_response(result, message="Staff account created successfully.")


class StaffProfileView(APIView):
    permission_classes = [IsStaff]

    def get(self, request):
        profile = StaffRepository.find_by_user_id(request.user.id)
        if not profile:
            raise NotFoundError("Staff profile not found.")
        return success_response(
            {
                "user": request.user.to_dict(),
                "staff_profile": serialize_mongo_doc(profile),
            },
            message="Staff profile fetched.",
        )

    def patch(self, request):
        serializer = StaffProfileUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = StaffRepository.update_by_user_id(
            request.user.id,
            serializer.validated_data,
            utc_now(),
        )
        if not updated:
            raise NotFoundError("Staff profile not found.")

        record_audit_event(
            actor_user_id=request.user.id,
            actor_role=request.user.role,
            action="STAFF_PROFILE_UPDATED",
            target_type="staff",
            target_id=updated["_id"],
            metadata={"updated_fields": sorted(serializer.validated_data.keys())},
            request=request,
        )
        return success_response(
            {
                "user": request.user.to_dict(),
                "staff_profile": serialize_mongo_doc(updated),
            },
            message="Staff profile updated.",
        )
