from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import AuditLog
from accounts.permissions import IsHOD, IsStudent
from gatepasses.models import GatePassApplication
from gatepasses.serializers import (
    GatePassApplicationSerializer,
    GatePassCreateSerializer,
    HODRejectSerializer,
)
from gatepasses.services import (
    approve_gate_pass_application,
    reject_gate_pass_application,
    submit_gate_pass_application,
)
from notifications.models import Notification
from qrpasses.models import QRPass
from security.models import GateExitRecord, GateReturnRecord
from security.services import get_ist_day_bounds
from students.models import StudentProfile


class StudentDashboardView(APIView):
    permission_classes = [IsStudent]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        student = get_object_or_404(StudentProfile, user=request.user)
        apps = GatePassApplication.objects.filter(student=student)
        active_qr_count = QRPass.objects.filter(
            application__student=student,
            status=QRPass.Status.ACTIVE,
        ).count()
        unread_notifications = Notification.objects.filter(
            recipient=request.user,
            is_read=False,
        ).count()
        is_outside = GateExitRecord.objects.filter(
            student=student,
            application__return_record__isnull=True,
        ).exists()

        recent_apps = apps.select_related(
            'student', 'student__user', 'approved_by', 'exit_record', 'return_record'
        ).prefetch_related('qr_passes')[:5]

        return Response(
            {
                'total_applications': apps.count(),
                'pending_applications': apps.filter(status=GatePassApplication.Status.PENDING).count(),
                'approved_applications': apps.filter(status=GatePassApplication.Status.APPROVED).count(),
                'rejected_applications': apps.filter(status=GatePassApplication.Status.REJECTED).count(),
                'completed_applications': apps.filter(status=GatePassApplication.Status.COMPLETED).count(),
                'active_qr_passes': active_qr_count,
                'unread_notifications': unread_notifications,
                'current_gate_status': 'OUTSIDE' if is_outside else 'INSIDE',
                'recent_applications': GatePassApplicationSerializer(
                    recent_apps, many=True, context={'request': request}
                ).data,
            }
        )


class StudentApplicationListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsStudent]
    filterset_fields = ['status', 'departure_date']
    search_fields = ['application_number', 'reason']

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return GatePassApplication.objects.none()
        return (
            GatePassApplication.objects.filter(student__user=self.request.user)
            .select_related(
                'student',
                'student__user',
                'approved_by',
                'exit_record',
                'exit_record__security_user',
                'return_record',
                'return_record__security_user',
            )
            .prefetch_related('qr_passes')
        )

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return GatePassCreateSerializer
        return GatePassApplicationSerializer

    @extend_schema(request=GatePassCreateSerializer, responses={201: GatePassApplicationSerializer})
    def create(self, request, *args, **kwargs):
        student = get_object_or_404(StudentProfile.objects.select_related('user'), user=request.user)
        serializer = GatePassCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        application = submit_gate_pass_application(
            student=student,
            validated_data=serializer.validated_data,
            request=request,
        )
        output = GatePassApplicationSerializer(application, context={'request': request}).data
        return Response(output, status=status.HTTP_201_CREATED)


class StudentApplicationDetailView(generics.RetrieveAPIView):
    permission_classes = [IsStudent]
    serializer_class = GatePassApplicationSerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return GatePassApplication.objects.none()
        return (
            GatePassApplication.objects.filter(student__user=self.request.user)
            .select_related(
                'student',
                'student__user',
                'approved_by',
                'exit_record',
                'exit_record__security_user',
                'return_record',
                'return_record__security_user',
            )
            .prefetch_related('qr_passes')
        )


class HODDashboardView(APIView):
    permission_classes = [IsHOD]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        day_start, day_end = get_ist_day_bounds()
        recent_logs = AuditLog.objects.select_related('user').order_by('-timestamp')[:10]
        return Response(
            {
                'total_students': StudentProfile.objects.count(),
                'active_students': StudentProfile.objects.filter(user__is_active=True).count(),
                'total_pending_applications': GatePassApplication.objects.filter(
                    status=GatePassApplication.Status.PENDING
                ).count(),
                'total_approved_applications': GatePassApplication.objects.filter(
                    status__in=[GatePassApplication.Status.APPROVED, GatePassApplication.Status.COMPLETED]
                ).count(),
                'total_rejected_applications': GatePassApplication.objects.filter(
                    status=GatePassApplication.Status.REJECTED
                ).count(),
                'students_currently_outside': GateExitRecord.objects.filter(
                    application__return_record__isnull=True
                ).count(),
                'todays_exits': GateExitRecord.objects.filter(
                    actual_exit_datetime__gte=day_start,
                    actual_exit_datetime__lt=day_end,
                ).count(),
                'todays_returns': GateReturnRecord.objects.filter(
                    actual_return_datetime__gte=day_start,
                    actual_return_datetime__lt=day_end,
                ).count(),
                'recent_activities': [
                    {
                        'id': log.id,
                        'action': log.action,
                        'description': log.description,
                        'actor': log.user.email if log.user else None,
                        'timestamp': log.timestamp,
                    }
                    for log in recent_logs
                ],
            }
        )


class HODPendingApplicationListView(generics.ListAPIView):
    permission_classes = [IsHOD]
    serializer_class = GatePassApplicationSerializer
    search_fields = ['application_number', 'student__full_name', 'student__register_number', 'reason']
    filterset_fields = ['departure_date', 'student__department', 'student__section', 'student__academic_year']

    def get_queryset(self):
        return (
            GatePassApplication.objects.filter(status=GatePassApplication.Status.PENDING)
            .select_related('student', 'student__user', 'approved_by')
            .prefetch_related('qr_passes')
            .order_by('created_at')
        )


class HODApproveApplicationView(APIView):
    permission_classes = [IsHOD]

    @extend_schema(request=None, responses={200: GatePassApplicationSerializer})
    def post(self, request, pk):
        application, generated_passes = approve_gate_pass_application(
            application_id=pk,
            hod_user=request.user,
            request=request,
        )
        data = GatePassApplicationSerializer(application, context={'request': request}).data
        data['generated_qr_types'] = [item['qr_pass'].qr_type for item in generated_passes]
        return Response(data, status=status.HTTP_200_OK)


class HODRejectApplicationView(APIView):
    permission_classes = [IsHOD]

    @extend_schema(request=HODRejectSerializer, responses={200: GatePassApplicationSerializer})
    def post(self, request, pk):
        serializer = HODRejectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        application = reject_gate_pass_application(
            application_id=pk,
            hod_user=request.user,
            rejection_reason=serializer.validated_data['rejection_reason'],
            request=request,
        )
        return Response(
            GatePassApplicationSerializer(application, context={'request': request}).data,
            status=status.HTTP_200_OK,
        )


class HODApprovedApplicationListView(generics.ListAPIView):
    permission_classes = [IsHOD]
    serializer_class = GatePassApplicationSerializer
    search_fields = ['application_number', 'student__full_name', 'student__register_number']
    filterset_fields = ['status', 'departure_date', 'student__department', 'student__section', 'student__academic_year']

    def get_queryset(self):
        return (
            GatePassApplication.objects.filter(
                status__in=[GatePassApplication.Status.APPROVED, GatePassApplication.Status.COMPLETED]
            )
            .select_related(
                'student',
                'student__user',
                'approved_by',
                'exit_record',
                'exit_record__security_user',
                'return_record',
                'return_record__security_user',
            )
            .prefetch_related('qr_passes')
        )


class HODRejectedApplicationListView(generics.ListAPIView):
    permission_classes = [IsHOD]
    serializer_class = GatePassApplicationSerializer
    search_fields = ['application_number', 'student__full_name', 'student__register_number']
    filterset_fields = ['departure_date', 'student__department', 'student__section', 'student__academic_year']

    def get_queryset(self):
        return (
            GatePassApplication.objects.filter(status=GatePassApplication.Status.REJECTED)
            .select_related('student', 'student__user', 'approved_by')
            .prefetch_related('qr_passes')
        )
