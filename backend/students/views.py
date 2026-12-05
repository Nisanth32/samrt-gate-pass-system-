"""Student & HOD student-management views."""
import django_filters
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsHOD, IsStudent
from accounts.services import get_client_ip
from .models import StudentProfile
from .serializers import (
    HODStudentCreateSerializer,
    HODStudentUpdateSerializer,
    StudentProfileSerializer,
)
from .services import (
    create_student_account,
    get_student_dashboard_stats,
    update_student_account,
)


class StudentFilter(django_filters.FilterSet):
    is_active = django_filters.BooleanFilter(field_name="user__is_active")

    class Meta:
        model = StudentProfile
        fields = ["section", "academic_year", "department", "residence_type", "is_active"]


@extend_schema(tags=["Student"], responses={200: StudentProfileSerializer})
class StudentOwnProfileView(APIView):
    """Return the authenticated student's own profile."""

    permission_classes = [IsStudent]

    def get(self, request):
        profile = generics.get_object_or_404(
            StudentProfile.objects.select_related("user"),
            user=request.user,
        )
        return Response(
            StudentProfileSerializer(profile, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )


@extend_schema(tags=["Student"], responses={200: dict})
class StudentDashboardView(APIView):
    """Return dashboard statistics for the authenticated student."""

    permission_classes = [IsStudent]

    def get(self, request):
        profile = generics.get_object_or_404(
            StudentProfile.objects.select_related("user"),
            user=request.user,
        )
        stats = get_student_dashboard_stats(profile)
        return Response(stats, status=status.HTTP_200_OK)


@extend_schema(tags=["HOD - Students"])
class HODStudentListCreateView(generics.ListCreateAPIView):
    """List/search/filter students or add a new student account (HOD only)."""

    permission_classes = [IsHOD]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    filterset_class = StudentFilter
    search_fields = ["full_name", "register_number", "user__email"]
    ordering_fields = ["register_number", "full_name", "academic_year", "created_at"]

    def get_queryset(self):
        return StudentProfile.objects.select_related("user").all()

    def get_serializer_class(self):
        if self.request.method == "POST":
            return HODStudentCreateSerializer
        return StudentProfileSerializer

    def create(self, request, *args, **kwargs):
        serializer = HODStudentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = create_student_account(
            hod_user=request.user,
            validated_data=serializer.validated_data,
            ip_address=get_client_ip(request),
        )
        output = StudentProfileSerializer(profile, context={"request": request}).data
        return Response(output, status=status.HTTP_201_CREATED)


@extend_schema(tags=["HOD - Students"])
class HODStudentDetailUpdateView(generics.RetrieveUpdateAPIView):
    """Retrieve or update an individual student profile and account status (HOD only)."""

    permission_classes = [IsHOD]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        return StudentProfile.objects.select_related("user").all()

    def get_serializer_class(self):
        if self.request.method == "PATCH":
            return HODStudentUpdateSerializer
        return StudentProfileSerializer

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = HODStudentUpdateSerializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated = update_student_account(
            hod_user=request.user,
            profile=instance,
            validated_data=serializer.validated_data,
            ip_address=get_client_ip(request),
        )
        return Response(
            StudentProfileSerializer(updated, context={"request": request}).data,
            status=status.HTTP_200_OK,
        )
