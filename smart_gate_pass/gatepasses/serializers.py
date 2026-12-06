from django.utils import timezone
from rest_framework import serializers
from gatepasses.models import GatePassApplication
from students.serializers import StudentProfileSerializer


class GatePassCreateSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255)
    additional_description = serializers.CharField(required=False, allow_blank=True, default='')
    departure_date = serializers.DateField()
    departure_time = serializers.TimeField()
    expected_return_time = serializers.TimeField(required=False, allow_null=True)

    def validate_reason(self, value):
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError('Reason is required.')
        return cleaned

    def validate_departure_date(self, value):
        today = timezone.localdate()
        if value < today:
            raise serializers.ValidationError('Departure date cannot be in the past.')
        return value

    def validate(self, attrs):
        dep_time = attrs.get('departure_time')
        ret_time = attrs.get('expected_return_time')
        if ret_time is not None and dep_time is not None and ret_time <= dep_time:
            raise serializers.ValidationError(
                {'expected_return_time': 'Expected return time must be later than departure time.'}
            )
        return attrs


class GatePassApplicationSerializer(serializers.ModelSerializer):
    student_details = StudentProfileSerializer(source='student', read_only=True)
    approved_by_email = serializers.EmailField(source='approved_by.email', read_only=True, default=None)
    qr_passes_summary = serializers.SerializerMethodField()
    exit_status = serializers.SerializerMethodField()
    return_status = serializers.SerializerMethodField()

    class Meta:
        model = GatePassApplication
        fields = (
            'id',
            'application_number',
            'student',
            'student_details',
            'reason',
            'additional_description',
            'departure_date',
            'departure_time',
            'expected_return_time',
            'status',
            'approved_by',
            'approved_by_email',
            'approved_at',
            'rejection_reason',
            'qr_passes_summary',
            'exit_status',
            'return_status',
            'created_at',
            'updated_at',
        )
        read_only_fields = fields

    def get_qr_passes_summary(self, obj) -> list[dict]:
        return [
            {
                'id': qr.id,
                'qr_type': qr.qr_type,
                'status': qr.status,
                'expires_at': qr.expires_at,
                'used_at': qr.used_at,
            }
            for qr in obj.qr_passes.all()
        ]

    def get_exit_status(self, obj) -> dict:
        exit_rec = getattr(obj, 'exit_record', None)
        if exit_rec is None:
            return {'exited': False, 'actual_exit_datetime': None}
        return {
            'exited': True,
            'actual_exit_datetime': exit_rec.actual_exit_datetime,
            'recorded_by': exit_rec.security_user.email,
        }

    def get_return_status(self, obj) -> dict:
        ret_rec = getattr(obj, 'return_record', None)
        if ret_rec is None:
            return {'returned': False, 'actual_return_datetime': None, 'return_method': None, 'is_late': False}
        return {
            'returned': True,
            'actual_return_datetime': ret_rec.actual_return_datetime,
            'return_method': ret_rec.return_method,
            'is_late': ret_rec.is_late,
            'recorded_by': ret_rec.security_user.email,
        }


class HODRejectSerializer(serializers.Serializer):
    rejection_reason = serializers.CharField(min_length=3, max_length=1000)
