"""Health check endpoint reporting application and MongoDB status safely."""
from __future__ import annotations

from django.core.exceptions import ImproperlyConfigured
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from common.exceptions import DatabaseUnavailableError
from common.utils import format_datetime, utc_now
from database.mongodb import ping_database


class HealthCheckView(APIView):
    """Public health check endpoint without leaking configuration secrets."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        db_status = "connected"
        http_status = status.HTTP_200_OK
        overall = "ok"

        try:
            if not ping_database():
                db_status = "unavailable"
                overall = "degraded"
                http_status = status.HTTP_503_SERVICE_UNAVAILABLE
        except (DatabaseUnavailableError, ImproperlyConfigured):
            db_status = "unavailable"
            overall = "degraded"
            http_status = status.HTTP_503_SERVICE_UNAVAILABLE

        return Response(
            {
                "success": http_status == status.HTTP_200_OK,
                "message": "Service health status",
                "data": {
                    "status": overall,
                    "service": "smart-gate-pass-backend",
                    "database": db_status,
                    "timestamp": format_datetime(utc_now()),
                },
            },
            status=http_status,
        )


class ApiRootView(APIView):
    """Unified JSON API directory for the Smart Gate Pass backend."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        base = request.build_absolute_uri("/").rstrip("/")
        return Response(
            {
                "success": True,
                "message": "Smart Gate Pass System Backend API (v1)",
                "data": {
                    "base_url": base,
                    "health": f"{base}/api/v1/health/",
                    "endpoints": {
                        "auth": {
                            "login": f"POST {base}/api/v1/auth/login/",
                            "refresh": f"POST {base}/api/v1/auth/refresh/",
                            "logout": f"POST {base}/api/v1/auth/logout/",
                            "change_password": f"POST {base}/api/v1/auth/change-password/",
                            "me": f"GET|PATCH {base}/api/v1/auth/me/",
                            "register_student_public": f"POST {base}/api/v1/auth/register/ (disabled by default)",
                        },
                        "provisioning_and_profiles": {
                            "students_list_or_create_by_hod": f"GET|POST {base}/api/v1/students/",
                            "student_own_profile": f"GET|PATCH {base}/api/v1/students/profile/",
                            "staff_list_or_create_by_admin": f"GET|POST {base}/api/v1/staff/",
                            "staff_own_profile": f"GET|PATCH {base}/api/v1/staff/profile/",
                        },
                        "gate_passes": {
                            "list_or_submit": f"GET|POST {base}/api/v1/gate-passes/",
                            "detail": f"GET {base}/api/v1/gate-passes/<pass_id>/",
                            "cancel": f"POST {base}/api/v1/gate-passes/<pass_id>/cancel/",
                        },
                        "approvals": {
                            "hod_pending": f"GET {base}/api/v1/approvals/hod/pending/",
                            "hod_detail": f"GET {base}/api/v1/approvals/hod/<pass_id>/",
                            "hod_approve": f"POST {base}/api/v1/approvals/hod/<pass_id>/approve/",
                            "hod_reject": f"POST {base}/api/v1/approvals/hod/<pass_id>/reject/",
                            "principal_pending": f"GET {base}/api/v1/approvals/principal/pending/",
                            "principal_detail": f"GET {base}/api/v1/approvals/principal/<pass_id>/",
                            "principal_approve": f"POST {base}/api/v1/approvals/principal/<pass_id>/approve/",
                            "principal_reject": f"POST {base}/api/v1/approvals/principal/<pass_id>/reject/",
                        },
                        "passes_and_qr": {
                            "issued_pass_detail": f"GET {base}/api/v1/passes/<pass_id>/",
                            "qr_png_or_json": f"GET {base}/api/v1/passes/<pass_id>/qr/ (?output=json)",
                        },
                        "security": {
                            "verify": f"POST {base}/api/v1/security/verify/",
                            "exit": f"POST {base}/api/v1/security/exit/",
                            "return": f"POST {base}/api/v1/security/return/",
                            "events": f"GET {base}/api/v1/security/events/",
                        },
                        "notifications": {
                            "list": f"GET {base}/api/v1/notifications/",
                            "mark_read": f"POST {base}/api/v1/notifications/<notification_id>/read/",
                            "mark_all_read": f"POST {base}/api/v1/notifications/read-all/",
                        },
                        "audit": {
                            "logs": f"GET {base}/api/v1/audit/logs/",
                        },
                    },
                },
            },
            status=status.HTTP_200_OK,
        )
