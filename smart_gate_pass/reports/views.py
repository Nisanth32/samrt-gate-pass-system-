from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsHOD
from reports.services import (
    build_hod_analytics,
    export_daily_report_csv,
    export_exit_records_csv,
    export_monthly_report_csv,
    export_return_records_csv,
    export_student_history_csv,
)


class HODAnalyticsView(APIView):
    permission_classes = [IsHOD]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        data = build_hod_analytics(request.query_params)
        return Response(data)


class HODExportExitCSVView(APIView):
    permission_classes = [IsHOD]

    @extend_schema(responses={200: OpenApiTypes.STR})
    def get(self, request):
        return export_exit_records_csv(request.query_params)


class HODExportReturnCSVView(APIView):
    permission_classes = [IsHOD]

    @extend_schema(responses={200: OpenApiTypes.STR})
    def get(self, request):
        return export_return_records_csv(request.query_params)


class HODExportStudentHistoryCSVView(APIView):
    permission_classes = [IsHOD]

    @extend_schema(responses={200: OpenApiTypes.STR})
    def get(self, request):
        return export_student_history_csv(request.query_params)


class HODExportDailyCSVView(APIView):
    permission_classes = [IsHOD]

    @extend_schema(responses={200: OpenApiTypes.STR})
    def get(self, request):
        return export_daily_report_csv(request.query_params)


class HODExportMonthlyCSVView(APIView):
    permission_classes = [IsHOD]

    @extend_schema(responses={200: OpenApiTypes.STR})
    def get(self, request):
        return export_monthly_report_csv(request.query_params)
