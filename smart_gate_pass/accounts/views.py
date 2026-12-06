from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import User
from accounts.serializers import (
    ChangePasswordSerializer,
    ForgotPasswordSerializer,
    LoginSerializer,
    LogoutInputSerializer,
    ResetPasswordSerializer,
    TokenRefreshInputSerializer,
    UserProfileSerializer,
)
from accounts.services import log_audit_event


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    max_age = int(settings.SIMPLE_JWT['REFRESH_TOKEN_LIFETIME'].total_seconds())
    response.set_cookie(
        key=settings.JWT_REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=max_age,
        httponly=True,
        secure=settings.JWT_REFRESH_COOKIE_SECURE,
        samesite=settings.JWT_REFRESH_COOKIE_SAMESITE,
        path='/api/auth/',
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=settings.JWT_REFRESH_COOKIE_NAME,
        path='/api/auth/',
        samesite=settings.JWT_REFRESH_COOKIE_SAMESITE,
    )


class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = 'login'

    @extend_schema(request=LoginSerializer, responses={200: UserProfileSerializer})
    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={'request': request})
        if not serializer.is_valid():
            log_audit_event(
                user=None,
                action='LOGIN_FAILED',
                description=f"Failed login attempt for email '{request.data.get('email', '')}'",
                request=request,
            )
            return Response(serializer.errors, status=status.HTTP_401_UNAUTHORIZED)

        user = serializer.validated_data['user']
        user.last_login = timezone.now()
        user.save(update_fields=['last_login'])

        refresh = RefreshToken.for_user(user)
        access_token = str(refresh.access_token)
        refresh_token = str(refresh)

        log_audit_event(
            user=user,
            action='LOGIN_SUCCESS',
            description=f'User {user.email} logged in as {user.role}.',
            related_object_type='User',
            related_object_id=user.id,
            request=request,
        )

        user_data = UserProfileSerializer(user, context={'request': request}).data
        response = Response(
            {
                'access': access_token,
                'user': user_data,
            },
            status=status.HTTP_200_OK,
        )
        _set_refresh_cookie(response, refresh_token)
        return response


class CookieTokenRefreshView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(request=TokenRefreshInputSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        raw_refresh = request.COOKIES.get(settings.JWT_REFRESH_COOKIE_NAME) or request.data.get('refresh')
        if not raw_refresh:
            return Response(
                {'detail': 'Refresh token is missing.'},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        serializer = TokenRefreshSerializer(data={'refresh': raw_refresh})
        try:
            serializer.is_valid(raise_exception=True)
        except TokenError as exc:
            response = Response({'detail': str(exc)}, status=status.HTTP_401_UNAUTHORIZED)
            _clear_refresh_cookie(response)
            return response

        validated = serializer.validated_data
        response = Response({'access': validated['access']}, status=status.HTTP_200_OK)
        if 'refresh' in validated:
            _set_refresh_cookie(response, validated['refresh'])
        return response


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=LogoutInputSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        raw_refresh = request.COOKIES.get(settings.JWT_REFRESH_COOKIE_NAME) or request.data.get('refresh')
        if raw_refresh:
            try:
                token = RefreshToken(raw_refresh)
                token.blacklist()
            except TokenError:
                pass

        log_audit_event(
            user=request.user,
            action='LOGOUT',
            description=f'User {request.user.email} logged out.',
            related_object_type='User',
            related_object_id=request.user.id,
            request=request,
        )

        response = Response({'detail': 'Successfully logged out.'}, status=status.HTTP_200_OK)
        _clear_refresh_cookie(response)
        return response


class AuthProfileView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: UserProfileSerializer})
    def get(self, request):
        serializer = UserProfileSerializer(request.user, context={'request': request})
        return Response(serializer.data, status=status.HTTP_200_OK)


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=ChangePasswordSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)

        user = request.user
        user.set_password(serializer.validated_data['new_password'])
        user.save(update_fields=['password'])

        log_audit_event(
            user=user,
            action='PASSWORD_CHANGED',
            description=f'User {user.email} changed their password.',
            related_object_type='User',
            related_object_id=user.id,
            request=request,
        )

        return Response({'detail': 'Password updated successfully.'}, status=status.HTTP_200_OK)


class ForgotPasswordView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = 'password_reset'

    @extend_schema(request=ForgotPasswordSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data['email'].strip().lower()

        user = User.objects.filter(email=email, is_active=True).first()
        if user is not None:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            from notifications.services import send_password_reset_email

            send_password_reset_email(user=user, uid=uid, token=token)
            log_audit_event(
                user=user,
                action='PASSWORD_RESET_REQUESTED',
                description=f'Password reset requested for {user.email}.',
                related_object_type='User',
                related_object_id=user.id,
                request=request,
            )

        return Response(
            {'detail': 'If an active account exists for this email, a password reset link has been sent.'},
            status=status.HTTP_200_OK,
        )


class ResetPasswordView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = 'password_reset'

    @extend_schema(request=ResetPasswordSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = serializer.validated_data['user']
        user.set_password(serializer.validated_data['new_password'])
        user.save(update_fields=['password'])

        log_audit_event(
            user=user,
            action='PASSWORD_RESET_COMPLETED',
            description=f'Password reset completed for {user.email}.',
            related_object_type='User',
            related_object_id=user.id,
            request=request,
        )

        return Response(
            {'detail': 'Password has been reset successfully. You may now log in.'},
            status=status.HTTP_200_OK,
        )
