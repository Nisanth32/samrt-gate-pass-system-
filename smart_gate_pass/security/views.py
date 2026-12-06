import django_filters
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsHOD, IsSecurity
from qrpasses.services import QRValidationError
from security.models import GateExitRecord, GateReturnRecord
from security.serializers import (
    GateExitRecordSerializer,
    GateReturnRecordSerializer,
    ManualReturnSerializer,
    QRScanSerializer,
    StudentOutsideSerializer,
)
from security.services import (
    get_ist_day_bounds,
    process_manual_return,
    process_scan_in,
    process_scan_out,
)


class ExitRecordFilter(django_filters.FilterSet):
    start_date = django_filters.DateFilter(method='filter_start_date')
    end_date = django_filters.DateFilter(method='filter_end_date')
    student_id = django_filters.NumberFilter(field_name='student_id')
    register_number = django_filters.CharFilter(field_name='student__register_number', lookup_expr='iexact')
    department = django_filters.CharFilter(field_name='student__department', lookup_expr='iexact')
    section = django_filters.CharFilter(field_name='student__section', lookup_expr='iexact')
    academic_year = django_filters.NumberFilter(field_name='student__academic_year')

    def filter_start_date(self, queryset, name, value):
        day_start, _ = get_ist_day_bounds(value)
        return queryset.filter(actual_exit_datetime__gte=day_start)

    def filter_end_date(self, queryset, name, value):
        _, day_end = get_ist_day_bounds(value)
        return queryset.filter(actual_exit_datetime__lt=day_end)

    class Meta:
        model = GateExitRecord
        fields = ['start_date', 'end_date', 'student_id', 'register_number', 'department', 'section', 'academic_year']


class ReturnRecordFilter(django_filters.FilterSet):
    start_date = django_filters.DateFilter(method='filter_start_date')
    end_date = django_filters.DateFilter(method='filter_end_date')
    student_id = django_filters.NumberFilter(field_name='student_id')
    register_number = django_filters.CharFilter(field_name='student__register_number', lookup_expr='iexact')
    department = django_filters.CharFilter(field_name='student__department', lookup_expr='iexact')
    section = django_filters.CharFilter(field_name='student__section', lookup_expr='iexact')
    academic_year = django_filters.NumberFilter(field_name='student__academic_year')

    def filter_start_date(self, queryset, name, value):
        day_start, _ = get_ist_day_bounds(value)
        return queryset.filter(actual_return_datetime__gte=day_start)

    def filter_end_date(self, queryset, name, value):
        _, day_end = get_ist_day_bounds(value)
        return queryset.filter(actual_return_datetime__lt=day_end)

    class Meta:
        model = GateReturnRecord
        fields = [
            'start_date',
            'end_date',
            'student_id',
            'register_number',
            'department',
            'section',
            'academic_year',
            'return_method',
            'is_late',
        ]


class SecurityDashboardView(APIView):
    permission_classes = [IsSecurity]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        day_start, day_end = get_ist_day_bounds()
        recent_exits = (
            GateExitRecord.objects.select_related('application', 'student', 'student__user', 'security_user')
            .order_by('-actual_exit_datetime')[:5]
        )
        recent_returns = (
            GateReturnRecord.objects.select_related(
                'application', 'application__exit_record', 'student', 'student__user', 'security_user'
            )
            .order_by('-actual_return_datetime')[:5]
        )
        return Response(
            {
                'todays_exits': GateExitRecord.objects.filter(
                    actual_exit_datetime__gte=day_start,
                    actual_exit_datetime__lt=day_end,
                ).count(),
                'todays_returns': GateReturnRecord.objects.filter(
                    actual_return_datetime__gte=day_start,
                    actual_return_datetime__lt=day_end,
                ).count(),
                'students_currently_outside': GateExitRecord.objects.filter(
                    application__return_record__isnull=True
                ).count(),
                'recent_exits': GateExitRecordSerializer(
                    recent_exits, many=True, context={'request': request}
                ).data,
                'recent_returns': GateReturnRecordSerializer(
                    recent_returns, many=True, context={'request': request}
                ).data,
            }
        )


class SecurityScanOutView(APIView):
    permission_classes = [IsSecurity]
    throttle_scope = 'qr_scan'

    @extend_schema(request=QRScanSerializer, responses={200: GateExitRecordSerializer})
    def post(self, request):
        serializer = QRScanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            exit_record = process_scan_out(
                raw_token=serializer.validated_data['token'],
                security_user=request.user,
                request=request,
            )
        except QRValidationError as exc:
            return Response(
                {'success': False, 'error': exc.code, 'detail': exc.message},
                status=exc.status_code,
            )

        return Response(
            {
                'success': True,
                'message': 'OUT QR verified. Student exit recorded successfully.',
                'gate_status': 'OUTSIDE',
                'exit_record': GateExitRecordSerializer(exit_record, context={'request': request}).data,
            },
            status=status.HTTP_200_OK,
        )


class SecurityScanInView(APIView):
    permission_classes = [IsSecurity]
    throttle_scope = 'qr_scan'

    @extend_schema(request=QRScanSerializer, responses={200: GateReturnRecordSerializer})
    def post(self, request):
        serializer = QRScanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            return_record = process_scan_in(
                raw_token=serializer.validated_data['token'],
                security_user=request.user,
                request=request,
            )
        except QRValidationError as exc:
            return Response(
                {'success': False, 'error': exc.code, 'detail': exc.message},
                status=exc.status_code,
            )

        return Response(
            {
                'success': True,
                'message': 'IN QR verified. Student return recorded successfully.',
                'gate_status': 'RETURNED',
                'is_late': return_record.is_late,
                'return_record': GateReturnRecordSerializer(return_record, context={'request': request}).data,
            },
            status=status.HTTP_200_OK,
        )


class StudentsOutsideListView(generics.ListAPIView):
    """Shared queryset view for Security and HOD students-currently-outside endpoints."""

    serializer_class = StudentOutsideSerializer
    search_fields = ['student__full_name', 'student__register_number', 'application__application_number']
    filterset_fields = ['student__department', 'student__section', 'student__academic_year']

    def get_queryset(self):
        return (
            GateExitRecord.objects.filter(application__return_record__isnull=True)
            .select_related('application', 'student', 'student__user')
            .order_by('actual_exit_datetime')
        )


class SecurityStudentsOutsideView(StudentsOutsideListView):
    permission_classes = [IsSecurity]


class HODStudentsOutsideView(StudentsOutsideListView):
    permission_classes = [IsHOD]


class SecurityManualReturnView(APIView):
    permission_classes = [IsSecurity]

    @extend_schema(request=ManualReturnSerializer, responses={200: GateReturnRecordSerializer})
    def post(self, request):
        serializer = ManualReturnSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return_record = process_manual_return(
            security_user=request.user,
            application_id=serializer.validated_data.get('application_id'),
            application_number=serializer.validated_data.get('application_number'),
            register_number=serializer.validated_data.get('register_number'),
            request=request,
        )
        return Response(
            {
                'success': True,
                'message': 'Manual return recorded successfully.',
                'gate_status': 'RETURNED',
                'is_late': return_record.is_late,
                'return_record': GateReturnRecordSerializer(return_record, context={'request': request}).data,
            },
            status=status.HTTP_200_OK,
        )


class SecurityScanHistoryView(APIView):
    permission_classes = [IsSecurity]

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        exits = (
            GateExitRecord.objects.select_related(
                'application', 'application__return_record', 'student', 'student__user', 'security_user'
            )
            .order_by('-actual_exit_datetime')[:50]
        )
        returns = (
            GateReturnRecord.objects.select_related(
                'application', 'application__exit_record', 'student', 'student__user', 'security_user'
            )
            .order_by('-actual_return_datetime')[:50]
        )

        combined = []
        for ex in exits:
            combined.append({
                'event_type': 'EXIT',
                'timestamp': ex.actual_exit_datetime,
                'application_number': ex.application.application_number,
                'student_name': ex.student.full_name,
                'register_number': ex.student.register_number,
                'department': ex.student.department,
                'section': ex.student.section,
                'method': 'OUT_QR',
                'is_late': False,
                'security_email': ex.security_user.email,
            })
        for ret in returns:
            combined.append({
                'event_type': 'RETURN',
                'timestamp': ret.actual_return_datetime,
                'application_number': ret.application.application_number,
                'student_name': ret.student.full_name,
                'register_number': ret.student.register_number,
                'department': ret.student.department,
                'section': ret.student.section,
                'method': ret.return_method,
                'is_late': ret.is_late,
                'security_email': ret.security_user.email,
            })

        combined.sort(key=lambda item: item['timestamp'], reverse=True)
        return Response({'results': combined[:50]})


class HODExitRecordListView(generics.ListAPIView):
    permission_classes = [IsHOD]
    serializer_class = GateExitRecordSerializer
    filterset_class = ExitRecordFilter
    search_fields = ['application__application_number', 'student__full_name', 'student__register_number']

    def get_queryset(self):
        return (
            GateExitRecord.objects.select_related(
                'application', 'application__return_record', 'student', 'student__user', 'security_user'
            )
            .order_by('-actual_exit_datetime')
        )


class HODReturnRecordListView(generics.ListAPIView):
    permission_classes = [IsHOD]
    serializer_class = GateReturnRecordSerializer
    filterset_class = ReturnRecordFilter
    search_fields = ['application__application_number', 'student__full_name', 'student__register_number']

    def get_queryset(self):
        return (
            GateReturnRecord.objects.select_related(
                'application', 'application__exit_record', 'student', 'student__user', 'security_user'
            )
            .order_by('-actual_return_datetime')
        )
