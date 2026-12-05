"""Student and HOD gate pass application views."""
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsHOD, IsStudent
from accounts.services import get_client_ip
from students.models import StudentProfile
from .models import GatePassApplication
from .serializers import (
    GatePassApplicationSerializer,
    GatePassCreateSerializer,
    RejectApplicationSerializer,
)
from .services import (
    approve_application,
    get_hod_dashboard_stats,
    reject_application,
    submit_gate_pass_application,
)


def _base_application_queryset():
    return (
        GatePassApplication.objects.select_related(
            "student",
            "student__user",
            "approved_by",
            "exit_record",
            "exit_record__security_user",
            "return_record",
            "return_record__security_user",
        )
        .prefetch_related("qr_passes")
    )


@extend_schema(tags=["Student"])
class StudentApplicationListCreateView(generics.ListCreateAPIView):
    """List own gate pass applications or submit a new gate pass application."""

    permission_classes = [IsStudent]
    filterset_fields = ["status", "departure_date"]
    search_fields = ["application_number", "reason"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return GatePassApplication.objects.none()
        return _base_application_queryset().filter(student__user=self.request.user)

    def get_serializer_class(self):
        if self.request.method == "POST":
            return GatePassCreateSerializer
        return GatePassApplicationSerializer

    def create(self, request, *args, **kwargs):
        student = generics.get_object_or_404(
            StudentProfile.objects.select_related("user"),
            user=request.user,
        )
        serializer = GatePassCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        application = submit_gate_pass_application(
            student=student,
            validated_data=serializer.validated_data,
            ip_address=get_client_ip(request),
        )
        output = GatePassApplicationSerializer(application, context={"request": request}).data
        return Response(output, status=status.HTTP_201_CREATED)


@extend_schema(tags=["Student"])
class StudentApplicationDetailView(generics.RetrieveAPIView):
    """Retrieve a single gate pass application owned by the authenticated student."""

    permission_classes = [IsStudent]
    serializer_class = GatePassApplicationSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return GatePassApplication.objects.none()
        return _base_application_queryset().filter(student__user=self.request.user)


@extend_schema(tags=["HOD - Dashboard"], responses={200: dict})
class HODDashboardView(APIView):
    """Return real-time MySQL dashboard statistics for HOD."""

    permission_classes = [IsHOD]

    def get(self, request):
        return Response(get_hod_dashboard_stats(), status=status.HTTP_200_OK)


@extend_schema(tags=["HOD - Applications"])
class HODPendingApplicationListView(generics.ListAPIView):
    """List all pending gate pass applications."""

    permission_classes = [IsHOD]
    serializer_class = GatePassApplicationSerializer
    filterset_fields = ["departure_date", "student__department", "student__section", "student__academic_year"]
    search_fields = ["application_number", "student__full_name", "student__register_number", "reason"]

    def get_queryset(self):
        return _base_application_queryset().filter(status=GatePassApplication.Status.PENDING)


@extend_schema(tags=["HOD - Applications"])
class HODApprovedApplicationListView(generics.ListAPIView):
    """List approved (including completed) applications with QR and gate status."""

    permission_classes = [IsHOD]
    serializer_class = GatePassApplicationSerializer
    filterset_fields = ["status", "departure_date", "student__department", "student__section"]
    search_fields = ["application_number", "student__full_name", "student__register_number", "reason"]

    def get_queryset(self):
        return _base_application_queryset().filter(
            status__in=[
                GatePassApplication.Status.APPROVED,
                GatePassApplication.Status.COMPLETED,
            ]
        )


@extend_schema(tags=["HOD - Applications"])
class HODRejectedApplicationListView(generics.ListAPIView):
    """List rejected gate pass applications and rejection reasons."""

    permission_classes = [IsHOD]
    serializer_class = GatePassApplicationSerializer
    filterset_fields = ["departure_date", "student__department", "student__section"]
    search_fields = ["application_number", "student__full_name", "student__register_number", "reason"]

    def get_queryset(self):
        return _base_application_queryset().filter(status=GatePassApplication.Status.REJECTED)


@extend_schema(tags=["HOD - Applications"], request=None, responses={200: GatePassApplicationSerializer})
class HODApproveApplicationView(APIView):
    """Atomically approve a pending gate pass application and generate QR passes."""

    permission_classes = [IsHOD]

    def post(self, request, pk: int):
        application = approve_application(
            application_id=pk,
            hod_user=request.user,
            ip_address=get_client_ip(request),
        )
        return Response(
            GatePassApplicationSerializer(application, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )


@extend_schema(tags=["HOD - Applications"], request=RejectApplicationSerializer, responses={200: GatePassApplicationSerializer})
class HODRejectApplicationView(APIView):
    """Atomically reject a pending gate pass application with a mandatory reason."""

    permission_classes = [IsHOD]

    def post(self, request, pk: int):
        serializer = RejectApplicationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        application = reject_application(
            application_id=pk,
            hod_user=request.user,
            rejection_reason=serializer.validated_data["rejection_reason"],
            ip_address=get_client_ip(request),
        )
        return Response(
            GatePassApplicationSerializer(application, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )
