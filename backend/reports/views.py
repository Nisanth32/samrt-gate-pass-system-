"""HOD analytics and CSV report export views."""
from django.http import HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsHOD
from .services import (
    generate_daily_csv,
    generate_exit_csv,
    generate_monthly_csv,
    generate_return_csv,
    generate_student_history_csv,
    get_hod_analytics,
)


def _csv_response(csv_text: str, filename: str) -> HttpResponse:
    response = HttpResponse(csv_text, content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@extend_schema(tags=["HOD - Reports & Analytics"], responses={200: dict})
class HODAnalyticsView(APIView):
    """Return daily, monthly, section-wise, year-wise, and late-return analytics."""

    permission_classes = [IsHOD]

    def get(self, request):
        data = get_hod_analytics(
            date_from_str=request.query_params.get("date_from"),
            date_to_str=request.query_params.get("date_to"),
        )
        return Response(data, status=status.HTTP_200_OK)


@extend_schema(tags=["HOD - Reports & Analytics"], responses={200: bytes})
class HODExitRecordsCSVView(APIView):
    """Download gate exit records as CSV."""

    permission_classes = [IsHOD]

    def get(self, request):
        csv_text = generate_exit_csv(
            date_from_str=request.query_params.get("date_from"),
            date_to_str=request.query_params.get("date_to"),
        )
        return _csv_response(csv_text, "gate_exit_records.csv")


@extend_schema(tags=["HOD - Reports & Analytics"], responses={200: bytes})
class HODReturnRecordsCSVView(APIView):
    """Download gate return records as CSV."""

    permission_classes = [IsHOD]

    def get(self, request):
        csv_text = generate_return_csv(
            date_from_str=request.query_params.get("date_from"),
            date_to_str=request.query_params.get("date_to"),
        )
        return _csv_response(csv_text, "gate_return_records.csv")


@extend_schema(tags=["HOD - Reports & Analytics"], responses={200: bytes})
class HODStudentHistoryCSVView(APIView):
    """Download student gate pass history as CSV."""

    permission_classes = [IsHOD]

    def get(self, request):
        csv_text = generate_student_history_csv(
            student_id=request.query_params.get("student_id"),
            register_number=request.query_params.get("register_number"),
            date_from_str=request.query_params.get("date_from"),
            date_to_str=request.query_params.get("date_to"),
        )
        return _csv_response(csv_text, "student_gate_pass_history.csv")


@extend_schema(tags=["HOD - Reports & Analytics"], responses={200: bytes})
class HODDailyReportCSVView(APIView):
    """Download daily gate pass report as CSV."""

    permission_classes = [IsHOD]

    def get(self, request):
        csv_text = generate_daily_csv(report_date_str=request.query_params.get("date"))
        return _csv_response(csv_text, "daily_gate_pass_report.csv")


@extend_schema(tags=["HOD - Reports & Analytics"], responses={200: bytes})
class HODMonthlyReportCSVView(APIView):
    """Download monthly gate pass report as CSV."""

    permission_classes = [IsHOD]

    def get(self, request):
        csv_text = generate_monthly_csv(
            year_str=request.query_params.get("year"),
            month_str=request.query_params.get("month"),
        )
        return _csv_response(csv_text, "monthly_gate_pass_report.csv")
