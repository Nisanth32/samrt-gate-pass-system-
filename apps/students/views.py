"""Student directory, HOD provisioning, and self-profile views."""
from __future__ import annotations

from typing import Any

from rest_framework.views import APIView

from apps.accounts.permissions import IsHOD, IsHODOrPrincipal, IsStudent
from apps.accounts.serializers import StudentRegistrationSerializer
from apps.accounts.services import create_student_by_hod
from apps.audit.services import record_audit_event
from apps.students.serializers import StudentProfileUpdateSerializer
from common.exceptions import NotFoundError
from common.responses import created_response, paginated_response, success_response
from common.utils import parse_pagination_params, serialize_mongo_doc, utc_now
from database.repositories.student_repository import StudentRepository


class StudentListCreateView(APIView):
    """GET (HOD/Principal): list student profiles. POST (HOD only): create student account & ID."""

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsHOD()]
        return [IsHODOrPrincipal()]

    def get(self, request):
        page, page_size = parse_pagination_params(request.query_params)
        filters: dict[str, Any] = {}
        department = (request.query_params.get("department") or "").strip()
        if department:
            filters["department"] = department
        student_code = (request.query_params.get("student_code") or "").strip()
        if student_code:
            filters["student_code"] = student_code

        docs, total = StudentRepository.list_paginated(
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
            message="Students fetched.",
        )

    def post(self, request):
        serializer = StudentRegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = create_student_by_hod(
            request.user,
            serializer.validated_data,
            request=request,
        )
        return created_response(result, message="Student account and ID created by HOD.")


class StudentProfileView(APIView):
    permission_classes = [IsStudent]

    def get(self, request):
        profile = StudentRepository.find_by_user_id(request.user.id)
        if not profile:
            raise NotFoundError("Student profile not found.")
        return success_response(
            {
                "user": request.user.to_dict(),
                "student_profile": serialize_mongo_doc(profile),
            },
            message="Student profile fetched.",
        )

    def patch(self, request):
        serializer = StudentProfileUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = StudentRepository.update_by_user_id(
            request.user.id,
            serializer.validated_data,
            utc_now(),
        )
        if not updated:
            raise NotFoundError("Student profile not found.")

        record_audit_event(
            actor_user_id=request.user.id,
            actor_role=request.user.role,
            action="STUDENT_PROFILE_UPDATED",
            target_type="student",
            target_id=updated["_id"],
            metadata={"updated_fields": sorted(serializer.validated_data.keys())},
            request=request,
        )
        return success_response(
            {
                "user": request.user.to_dict(),
                "student_profile": serialize_mongo_doc(updated),
            },
            message="Student profile updated.",
        )
