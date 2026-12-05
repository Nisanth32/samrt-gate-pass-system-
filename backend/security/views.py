"""Security and HOD gate-record API views."""
import django_filters
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsHOD, IsSecurity
from accounts.services import get_client_ip
from .models import GateExitRecord, GateReturnRecord
from .serializers import (
    GateExitRecordSerializer,
    GateReturnRecordSerializer,
    ManualReturnSerializer,
    QRScanSerializer,
)
from .services import (
    get_security_dashboard_stats,
    get_students_outside_queryset,
    record_manual_return,
    scan_in_qr,
    scan_out_qr,
)


class GateExitFilter(django_filters.FilterSet):
    date_from = django_filters.DateFilter(field_name="actual_exit_datetime", lookup_expr="date__gte")
    date_to = django_filters.DateFilter(field_name="actual_exit_datetime", lookup_expr="date__lte")

    class Meta:
        model = GateExitRecord
        fields = ["student", "student__department", "student__section", "date_from", "date_to"]


class GateReturnFilter(django_filters.FilterSet):
    date_from = django_filters.DateFilter(field_name="actual_return_datetime", lookup_expr="date__gte")
    date_to = django_filters.DateFilter(field_name="actual_return_datetime", lookup_expr="date__lte")

    class Meta:
        model = GateReturnRecord
        fields = [
            "student",
            "student__department",
            "student__section",
            "return_method",
            "is_late",
            "date_from",
            "date_to",
        ]


@extend_schema(tags=["Security"], responses={200: dict})
class SecurityDashboardView(APIView):
    """Return real-time Security dashboard statistics."""

    permission_classes = [IsSecurity]

    def get(self, request):
        return Response(get_security_dashboard_stats(), status=status.HTTP_200_OK)


@extend_schema(tags=["Security"], request=QRScanSerializer, responses={200: GateExitRecordSerializer})
class SecurityScanOutView(APIView):
    """Validate and consume an OUT QR pass at the college gate."""

    permission_classes = [IsSecurity]
    throttle_scope = "qr_scan"

    def post(self, request):
        serializer = QRScanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        exit_record = scan_out_qr(
            raw_token=serializer.validated_data["token"],
            security_user=request.user,
            ip_address=get_client_ip(request),
        )
        return Response(
            {
                "detail": "Gate exit recorded successfully.",
                "gate_status": "OUTSIDE",
                "record": GateExitRecordSerializer(exit_record, context={"request": request}).data,
            },
            status=status.HTTP_200_OK,
        )


@extend_schema(tags=["Security"], request=QRScanSerializer, responses={200: GateReturnRecordSerializer})
class SecurityScanInView(APIView):
    """Validate and consume an IN QR pass upon student return."""

    permission_classes = [IsSecurity]
    throttle_scope = "qr_scan"

    def post(self, request):
        serializer = QRScanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return_record = scan_in_qr(
            raw_token=serializer.validated_data["token"],
            security_user=request.user,
            ip_address=get_client_ip(request),
        )
        return Response(
            {
                "detail": "Gate return recorded successfully.",
                "gate_status": "RETURNED",
                "record": GateReturnRecordSerializer(return_record, context={"request": request}).data,
            },
            status=status.HTTP_200_OK,
        )


@extend_schema(tags=["Security"])
class SecurityStudentsOutsideListView(generics.ListAPIView):
    """List students currently outside campus (Security)."""

    permission_classes = [IsSecurity]
    serializer_class = GateExitRecordSerializer
    search_fields = ["student__full_name", "student__register_number", "application__application_number"]
    filterset_fields = ["student__department", "student__section", "student__academic_year"]

    def get_queryset(self):
        return get_students_outside_queryset()


@extend_schema(tags=["Security"], request=ManualReturnSerializer, responses={200: GateReturnRecordSerializer})
class SecurityManualReturnView(APIView):
    """Record a manual return for an unreturned gate exit."""

    permission_classes = [IsSecurity]

    def post(self, request):
        serializer = ManualReturnSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return_record = record_manual_return(
            application_id=serializer.validated_data["application_id"],
            security_user=request.user,
            ip_address=get_client_ip(request),
        )
        return Response(
            {
                "detail": "Manual return recorded successfully.",
                "gate_status": "RETURNED",
                "record": GateReturnRecordSerializer(return_record, context={"request": request}).data,
            },
            status=status.HTTP_200_OK,
        )


@extend_schema(tags=["Security"], responses={200: dict})
class SecurityScanHistoryView(APIView):
    """Combined gate exit and return scanning history for Security."""

    permission_classes = [IsSecurity]

    def get(self, request):
        exits = GateExitRecordSerializer(
            GateExitRecord.objects.select_related("application", "student", "security_user")[:50],
            many=True,
            context={"request": request},
        ).data
        returns = GateReturnRecordSerializer(
            GateReturnRecord.objects.select_related("application", "student", "security_user")[:50],
            many=True,
            context={"request": request},
        ).data
        return Response({"exits": exits, "returns": returns}, status=status.HTTP_200_OK)


@extend_schema(tags=["HOD - Gate Records"])
class HODExitRecordListView(generics.ListAPIView):
    """List all gate exit records with student/date filtering (HOD)."""

    permission_classes = [IsHOD]
    serializer_class = GateExitRecordSerializer
    filterset_class = GateExitFilter
    search_fields = ["student__full_name", "student__register_number", "application__application_number"]

    def get_queryset(self):
        return GateExitRecord.objects.select_related("application", "student", "security_user").all()


@extend_schema(tags=["HOD - Gate Records"])
class HODReturnRecordListView(generics.ListAPIView):
    """List all gate return records with late/method/date filtering (HOD)."""

    permission_classes = [IsHOD]
    serializer_class = GateReturnRecordSerializer
    filterset_class = GateReturnFilter
    search_fields = ["student__full_name", "student__register_number", "application__application_number"]

    def get_queryset(self):
        return GateReturnRecord.objects.select_related("application", "student", "security_user").all()


@extend_schema(tags=["HOD - Gate Records"])
class HODStudentsOutsideListView(generics.ListAPIView):
    """List students currently outside campus (HOD)."""

    permission_classes = [IsHOD]
    serializer_class = GateExitRecordSerializer
    search_fields = ["student__full_name", "student__register_number", "application__application_number"]

    def get_queryset(self):
        return get_students_outside_queryset()
