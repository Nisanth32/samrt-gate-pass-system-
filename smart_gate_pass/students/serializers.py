from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from accounts.models import User
from students.models import StudentProfile
from students.services import validate_uploaded_photo


class StudentProfileSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source='user.email', read_only=True)
    is_active = serializers.BooleanField(source='user.is_active', read_only=True)
    profile_photo_url = serializers.SerializerMethodField()

    class Meta:
        model = StudentProfile
        fields = (
            'id',
            'user_id',
            'email',
            'is_active',
            'full_name',
            'register_number',
            'department',
            'section',
            'academic_year',
            'residence_type',
            'phone_number',
            'profile_photo',
            'profile_photo_url',
            'created_at',
            'updated_at',
        )
        read_only_fields = fields

    def get_profile_photo_url(self, obj) -> str | None:
        if not obj.profile_photo:
            return None
        request = self.context.get('request')
        return request.build_absolute_uri(obj.profile_photo.url) if request else obj.profile_photo.url


class HODStudentCreateSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    is_active = serializers.BooleanField(required=False, default=True)
    full_name = serializers.CharField(max_length=150)
    register_number = serializers.CharField(max_length=50)
    department = serializers.CharField(max_length=100)
    section = serializers.CharField(max_length=20)
    academic_year = serializers.ChoiceField(choices=StudentProfile.AcademicYear.choices)
    residence_type = serializers.ChoiceField(choices=StudentProfile.ResidenceType.choices)
    phone_number = serializers.CharField(max_length=20)
    profile_photo = serializers.ImageField(required=False, allow_null=True)

    def validate_email(self, value):
        cleaned = value.strip().lower()
        if User.objects.filter(email=cleaned).exists():
            raise serializers.ValidationError('A user with this email already exists.')
        return cleaned

    def validate_register_number(self, value):
        cleaned = value.strip().upper()
        if StudentProfile.objects.filter(register_number=cleaned).exists():
            raise serializers.ValidationError('A student with this register number already exists.')
        return cleaned

    def validate_phone_number(self, value):
        cleaned = value.strip()
        for validator in StudentProfile._meta.get_field('phone_number').validators:
            validator(cleaned)
        return cleaned

    def validate_profile_photo(self, value):
        if value is None:
            return None
        try:
            return validate_uploaded_photo(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages)


class HODStudentUpdateSerializer(serializers.Serializer):
    email = serializers.EmailField(required=False)
    is_active = serializers.BooleanField(required=False)
    full_name = serializers.CharField(max_length=150, required=False)
    register_number = serializers.CharField(max_length=50, required=False)
    department = serializers.CharField(max_length=100, required=False)
    section = serializers.CharField(max_length=20, required=False)
    academic_year = serializers.ChoiceField(choices=StudentProfile.AcademicYear.choices, required=False)
    residence_type = serializers.ChoiceField(choices=StudentProfile.ResidenceType.choices, required=False)
    phone_number = serializers.CharField(max_length=20, required=False)
    profile_photo = serializers.ImageField(required=False, allow_null=True)

    def validate_email(self, value):
        cleaned = value.strip().lower()
        student = self.context['student']
        if User.objects.filter(email=cleaned).exclude(pk=student.user_id).exists():
            raise serializers.ValidationError('A user with this email already exists.')
        return cleaned

    def validate_register_number(self, value):
        cleaned = value.strip().upper()
        student = self.context['student']
        if StudentProfile.objects.filter(register_number=cleaned).exclude(pk=student.pk).exists():
            raise serializers.ValidationError('A student with this register number already exists.')
        return cleaned

    def validate_phone_number(self, value):
        cleaned = value.strip()
        for validator in StudentProfile._meta.get_field('phone_number').validators:
            validator(cleaned)
        return cleaned

    def validate_profile_photo(self, value):
        if value is None:
            return None
        try:
            return validate_uploaded_photo(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages)
