from rest_framework import serializers
from security.models import GateExitRecord, GateReturnRecord
from students.serializers import StudentProfileSerializer


class QRScanSerializer(serializers.Serializer):
    token = serializers.CharField(trim_whitespace=True)


class ManualReturnSerializer(serializers.Serializer):
    application_id = serializers.IntegerField(required=False)
    application_number = serializers.CharField(required=False, allow_blank=False)
    register_number = serializers.CharField(required=False, allow_blank=False)

    def validate(self, attrs):
        if not any(attrs.get(k) for k in ('application_id', 'application_number', 'register_number')):
            raise serializers.ValidationError(
                'Provide at least one of application_id, application_number, or register_number.'
            )
        return attrs


class GateExitRecordSerializer(serializers.ModelSerializer):
    application_number = serializers.CharField(source='application.application_number', read_only=True)
    reason = serializers.CharField(source='application.reason', read_only=True)
    expected_return_time = serializers.TimeField(source='application.expected_return_time', read_only=True)
    security_email = serializers.EmailField(source='security_user.email', read_only=True)
    student_details = StudentProfileSerializer(source='student', read_only=True)
    is_returned = serializers.SerializerMethodField()

    class Meta:
        model = GateExitRecord
        fields = (
            'id',
            'application',
            'application_number',
            'reason',
            'expected_return_time',
            'student',
            'student_details',
            'security_user',
            'security_email',
            'actual_exit_datetime',
            'is_returned',
            'created_at',
        )
        read_only_fields = fields

    def get_is_returned(self, obj) -> bool:
        return hasattr(obj.application, 'return_record')


class GateReturnRecordSerializer(serializers.ModelSerializer):
    application_number = serializers.CharField(source='application.application_number', read_only=True)
    reason = serializers.CharField(source='application.reason', read_only=True)
    expected_return_time = serializers.TimeField(source='application.expected_return_time', read_only=True)
    actual_exit_datetime = serializers.DateTimeField(
        source='application.exit_record.actual_exit_datetime',
        read_only=True,
        default=None,
    )
    security_email = serializers.EmailField(source='security_user.email', read_only=True)
    student_details = StudentProfileSerializer(source='student', read_only=True)

    class Meta:
        model = GateReturnRecord
        fields = (
            'id',
            'application',
            'application_number',
            'reason',
            'expected_return_time',
            'actual_exit_datetime',
            'student',
            'student_details',
            'security_user',
            'security_email',
            'actual_return_datetime',
            'return_method',
            'is_late',
            'created_at',
        )
        read_only_fields = fields


class StudentOutsideSerializer(serializers.ModelSerializer):
    application_id = serializers.IntegerField(source='application.id', read_only=True)
    application_number = serializers.CharField(source='application.application_number', read_only=True)
    reason = serializers.CharField(source='application.reason', read_only=True)
    expected_return_time = serializers.TimeField(source='application.expected_return_time', read_only=True)
    has_return_qr = serializers.SerializerMethodField()
    student_name = serializers.CharField(source='student.full_name', read_only=True)
    register_number = serializers.CharField(source='student.register_number', read_only=True)
    department = serializers.CharField(source='student.department', read_only=True)
    section = serializers.CharField(source='student.section', read_only=True)
    academic_year = serializers.IntegerField(source='student.academic_year', read_only=True)
    residence_type = serializers.CharField(source='student.residence_type', read_only=True)
    phone_number = serializers.CharField(source='student.phone_number', read_only=True)
    profile_photo = serializers.SerializerMethodField()

    class Meta:
        model = GateExitRecord
        fields = (
            'id',
            'application_id',
            'application_number',
            'reason',
            'student_id',
            'student_name',
            'register_number',
            'department',
            'section',
            'academic_year',
            'residence_type',
            'phone_number',
            'profile_photo',
            'actual_exit_datetime',
            'expected_return_time',
            'has_return_qr',
        )
        read_only_fields = fields

    def get_has_return_qr(self, obj) -> bool:
        return obj.application.expected_return_time is not None

    def get_profile_photo(self, obj) -> str | None:
        if not obj.student.profile_photo:
            return None
        request = self.context.get('request')
        url = obj.student.profile_photo.url
        return request.build_absolute_uri(url) if request else url
