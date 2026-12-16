"""REST API views for authentication and current-user profile."""
from __future__ import annotations

from django.conf import settings
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.accounts import services
from apps.accounts.permissions import IsActiveAuthenticated
from apps.accounts.serializers import (
    ChangePasswordSerializer,
    LoginSerializer,
    LogoutSerializer,
    OtpRequestSerializer,
    OtpVerifyResetSerializer,
    RefreshTokenSerializer,
    StudentRegistrationSerializer,
    UpdateMeSerializer,
)
from common.exceptions import PermissionDeniedError
from common.responses import created_response, success_response


class RegisterStudentView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        if not getattr(settings, "ALLOW_PUBLIC_STUDENT_REGISTRATION", True):
            raise PermissionDeniedError(
                "Public student registration is disabled. Contact your HOD to create a student account."
            )
        serializer = StudentRegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = services.register_student(serializer.validated_data, request=request)
        return created_response(result, message="Student account registered successfully.")


class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = services.login_user(serializer.validated_data, request=request)
        return success_response(result, message="Login successful.")


class RefreshTokenView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RefreshTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = services.refresh_tokens(serializer.validated_data["refresh_token"])
        return success_response(result, message="Token refreshed successfully.")


class LogoutView(APIView):
    permission_classes = [IsActiveAuthenticated]

    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.logout_user(
            request.user,
            serializer.validated_data["refresh_token"],
            request=request,
        )
        return success_response(None, message="Logged out successfully.")


class ChangePasswordView(APIView):
    permission_classes = [IsActiveAuthenticated]

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.change_password(
            request.user,
            current_password=serializer.validated_data["current_password"],
            new_password=serializer.validated_data["new_password"],
            request=request,
        )
        return success_response(
            None,
            message="Password updated successfully. Active sessions have been revoked.",
        )


class MeView(APIView):
    permission_classes = [IsActiveAuthenticated]

    def get(self, request):
        data = services.get_current_user_details(request.user)
        return success_response(data, message="Current user profile fetched.")

    def patch(self, request):
        serializer = UpdateMeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = services.update_current_user_details(
            request.user,
            serializer.validated_data["full_name"],
        )
        return success_response(data, message="Account details updated.")


class OtpRequestView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = OtpRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = services.request_password_otp(
            serializer.validated_data["email"],
            request=request,
        )
        return success_response(result, message="If the email exists, an OTP has been generated.")


class OtpVerifyResetView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = OtpVerifyResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.verify_otp_and_reset_password(
            serializer.validated_data["email"],
            serializer.validated_data["otp"],
            serializer.validated_data["new_password"],
            request=request,
        )
        return success_response(None, message="Password reset successfully via OTP.")
