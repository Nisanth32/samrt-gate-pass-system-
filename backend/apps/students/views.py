"""Student directory, HOD provisioning, and self-profile views."""
from __future__ import annotations

from typing import Any

from rest_framework.views import APIView

from apps.accounts.permissions import IsHOD, IsHODOrPrincipal, IsStudent
from apps.accounts.serializers import StudentRegistrationSerializer
from apps.accounts.services import create_student_by_hod
from apps.audit.services import record_audit_event
from apps.students.serializers import StudentProfileUpdateSerializer
from common.exceptions import BadRequestError, NotFoundError
from common.responses import created_response, paginated_response, success_response
from common.utils import parse_pagination_params, serialize_mongo_doc, utc_now
from database.indexes import COLLECTION_USERS
from database.mongodb import get_collection
from database.repositories.staff_repository import StaffRepository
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
        if request.user.role == "HOD":
            staff_profile = StaffRepository.find_by_user_id(request.user.id)
            hod_dept = (staff_profile or {}).get("department")
            if hod_dept:
                department = hod_dept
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
        user_ids = [d["user_id"] for d in docs if d.get("user_id")]
        user_map: dict[Any, dict[str, Any]] = {}
        if user_ids:
            for u in get_collection(COLLECTION_USERS).find(
                {"_id": {"$in": user_ids}},
                {"full_name": 1, "email": 1},
            ):
                user_map[u["_id"]] = u

        items = []
        for d in docs:
            item = serialize_mongo_doc(d)
            user_doc = user_map.get(d.get("user_id"))
            if user_doc:
                item["full_name"] = user_doc.get("full_name")
                item["email"] = user_doc.get("email")
            items.append(item)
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


class StudentBulkImportView(APIView):
    """POST (HOD only): bulk-create students from parsed Excel/CSV rows."""

    permission_classes = [IsHOD]

    def post(self, request):
        rows = request.data.get("rows")
        if not isinstance(rows, list) or not rows:
            raise BadRequestError("Provide a non-empty 'rows' array of student records.")
        if len(rows) > 500:
            raise BadRequestError("Maximum 500 students per bulk import batch.")

        staff_profile = StaffRepository.find_by_user_id(request.user.id)
        hod_dept = (staff_profile or {}).get("department")

        created: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []

        for idx, raw_row in enumerate(rows, start=1):
            if not isinstance(raw_row, dict):
                errors.append({"row": idx, "error": "Invalid row format."})
                continue
            row = {
                "email": (raw_row.get("email") or "").strip(),
                "full_name": (raw_row.get("full_name") or "").strip(),
                "password": raw_row.get("password") or "Student@123",
                "student_code": (raw_row.get("register_number") or raw_row.get("student_code") or "").strip() or None,
                "department": (raw_row.get("department") or hod_dept or "").strip() or None,
                "academic_year": (raw_row.get("year") or raw_row.get("academic_year") or "").strip() or None,
                "gender": (raw_row.get("gender") or "").strip() or None,
                "hostel_or_residence": (raw_row.get("residence_type") or raw_row.get("hostel_or_residence") or "").strip() or None,
                "phone": (raw_row.get("phone") or "").strip() or None,
                "guardian_contact": (raw_row.get("guardian_contact") or "").strip() or None,
                "photo_url": (raw_row.get("photo_url") or "").strip() or None,
            }
            serializer = StudentRegistrationSerializer(data=row)
            if not serializer.is_valid():
                errors.append({"row": idx, "email": row["email"], "error": serializer.errors})
                continue
            try:
                res = create_student_by_hod(request.user, serializer.validated_data, request=request)
                created.append(res)
            except Exception as exc:
                errors.append({"row": idx, "email": row["email"], "error": getattr(exc, "message", str(exc))})

        return success_response(
            {"created_count": len(created), "error_count": len(errors), "errors": errors[:50]},
            message=f"Imported {len(created)} student(s) with {len(errors)} error(s).",
        )
