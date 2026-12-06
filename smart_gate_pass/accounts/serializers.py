from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from rest_framework import serializers
from accounts.models import User


class UserProfileSerializer(serializers.ModelSerializer):
    student_profile = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            'id',
            'email',
            'role',
            'is_active',
            'date_joined',
            'last_login',
            'student_profile',
        )
        read_only_fields = fields

    def get_student_profile(self, obj) -> dict | None:
        if obj.role != User.Role.STUDENT:
            return None
        profile = getattr(obj, 'student_profile', None)
        if profile is None:
            return None
        request = self.context.get('request')
        photo_url = None
        if profile.profile_photo:
            photo_url = (
                request.build_absolute_uri(profile.profile_photo.url)
                if request
                else profile.profile_photo.url
            )
        return {
            'id': profile.id,
            'full_name': profile.full_name,
            'register_number': profile.register_number,
            'department': profile.department,
            'section': profile.section,
            'academic_year': profile.academic_year,
            'residence_type': profile.residence_type,
            'phone_number': profile.phone_number,
            'profile_photo': photo_url,
        }


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate(self, attrs):
        email = attrs.get('email', '').strip().lower()
        password = attrs.get('password', '')

        try:
            existing_user = User.objects.get(email=email)
        except User.DoesNotExist:
            existing_user = None

        if existing_user is not None and not existing_user.is_active:
            raise serializers.ValidationError('This account has been deactivated. Please contact the HOD.')

        user = authenticate(
            request=self.context.get('request'),
            email=email,
            password=password,
        )
        if user is None:
            raise serializers.ValidationError('Invalid email or password.')
        if not user.is_active:
            raise serializers.ValidationError('This account is inactive.')

        attrs['user'] = user
        return attrs


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirm_password = serializers.CharField(write_only=True, trim_whitespace=False, required=False)

    def validate_old_password(self, value):
        user = self.context['request'].user
        if not user.check_password(value):
            raise serializers.ValidationError('Current password is incorrect.')
        return value

    def validate(self, attrs):
        new_password = attrs['new_password']
        confirm_password = attrs.get('confirm_password')
        if confirm_password is not None and new_password != confirm_password:
            raise serializers.ValidationError({'confirm_password': 'New passwords do not match.'})
        if attrs['old_password'] == new_password:
            raise serializers.ValidationError({'new_password': 'New password must differ from current password.'})
        validate_password(new_password, user=self.context['request'].user)
        return attrs


class ForgotPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField()


class ResetPasswordSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirm_password = serializers.CharField(write_only=True, trim_whitespace=False, required=False)

    def validate(self, attrs):
        try:
            user_id = force_str(urlsafe_base64_decode(attrs['uid']))
            user = User.objects.get(pk=user_id)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            raise serializers.ValidationError({'uid': 'Invalid password reset link.'})

        if not default_token_generator.check_token(user, attrs['token']):
            raise serializers.ValidationError({'token': 'Invalid or expired password reset token.'})

        new_password = attrs['new_password']
        confirm_password = attrs.get('confirm_password')
        if confirm_password is not None and new_password != confirm_password:
            raise serializers.ValidationError({'confirm_password': 'Passwords do not match.'})

        validate_password(new_password, user=user)
        attrs['user'] = user
        return attrs


class TokenRefreshInputSerializer(serializers.Serializer):
    refresh = serializers.CharField(required=False, allow_blank=False)


class LogoutInputSerializer(serializers.Serializer):
    refresh = serializers.CharField(required=False, allow_blank=True)
