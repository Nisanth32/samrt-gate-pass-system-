"""Authentication API views with HttpOnly refresh cookies and CSRF protection."""
from django.conf import settings
from django.middleware.csrf import CsrfViewMiddleware
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from .models import User
from .serializers import (
    ChangePasswordSerializer,
    ForgotPasswordSerializer,
    LoginSerializer,
    LogoutSerializer,
    ResetPasswordSerializer,
    TokenRefreshSerializer,
    UserProfileSerializer,
)
from .services import (
    authenticate_user,
    change_user_password,
    get_client_ip,
    log_audit_event,
    request_password_reset,
    reset_password_with_token,
)


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    max_age = int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds())
    response.set_cookie(
        key=settings.JWT_REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=max_age,
        httponly=True,
        secure=settings.JWT_COOKIE_SECURE,
        samesite=settings.JWT_COOKIE_SAMESITE,
        path="/api/auth/",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=settings.JWT_REFRESH_COOKIE_NAME,
        path="/api/auth/",
        samesite=settings.JWT_COOKIE_SAMESITE,
    )


def _enforce_csrf_for_cookie(request) -> None:
    """Enforce Django CSRF validation when refresh token is read from an HttpOnly cookie."""
    raw_request = getattr(request, "_request", request)
    if getattr(raw_request, "_dont_enforce_csrf_checks", False):
        return
    reason = CsrfViewMiddleware(lambda req: None).process_view(raw_request, None, (), {})
    if reason:
        raise PermissionDenied(f"CSRF Failed: {reason}")


@extend_schema(tags=["Authentication"], request=LoginSerializer, responses={200: UserProfileSerializer})
@method_decorator(ensure_csrf_cookie, name="dispatch")
class LoginView(APIView):
    """Email + password login issuing short-lived access JWT and HttpOnly refresh cookie."""

    permission_classes = [AllowAny]
    throttle_scope = "login"

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user, refresh = authenticate_user(
            email=serializer.validated_data["email"],
            password=serializer.validated_data["password"],
            request=request,
        )
        user_data = UserProfileSerializer(user, context={"request": request}).data
        response = Response(
            {
                "access": str(refresh.access_token),
                "user": user_data,
            },
            status=status.HTTP_200_OK,
        )
        _set_refresh_cookie(response, str(refresh))
        return response


@extend_schema(tags=["Authentication"], request=TokenRefreshSerializer, responses={200: dict})
class TokenRefreshCookieView(APIView):
    """Rotate refresh token from HttpOnly cookie (or body fallback) and issue new access JWT."""

    permission_classes = [AllowAny]

    def post(self, request):
        cookie_token = request.COOKIES.get(settings.JWT_REFRESH_COOKIE_NAME)
        body_token = request.data.get("refresh") if isinstance(request.data, dict) else None

        if cookie_token:
            _enforce_csrf_for_cookie(request)
            raw_refresh = cookie_token
        elif body_token:
            raw_refresh = body_token
        else:
            raise AuthenticationFailed("Refresh token not provided.")

        try:
            old_refresh = RefreshToken(raw_refresh)
            user_id = old_refresh.get(settings.SIMPLE_JWT["USER_ID_CLAIM"])
            user = User.objects.filter(pk=user_id, is_active=True).first()
            if not user:
                raise AuthenticationFailed("User account is inactive or does not exist.")

            access_token = str(old_refresh.access_token)

            if settings.SIMPLE_JWT.get("ROTATE_REFRESH_TOKENS"):
                if settings.SIMPLE_JWT.get("BLACKLIST_AFTER_ROTATION"):
                    try:
                        old_refresh.blacklist()
                    except AttributeError:
                        pass
                new_refresh = RefreshToken.for_user(user)
                access_token = str(new_refresh.access_token)
                response = Response({"access": access_token}, status=status.HTTP_200_OK)
                _set_refresh_cookie(response, str(new_refresh))
                return response

            return Response({"access": access_token}, status=status.HTTP_200_OK)
        except TokenError as exc:
            raise AuthenticationFailed("Invalid or expired refresh token.") from exc


@extend_schema(tags=["Authentication"], request=LogoutSerializer, responses={200: dict})
class LogoutView(APIView):
    """Blacklist refresh token and clear HttpOnly refresh cookie."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        cookie_token = request.COOKIES.get(settings.JWT_REFRESH_COOKIE_NAME)
        body_token = request.data.get("refresh") if isinstance(request.data, dict) else None
        if cookie_token:
            _enforce_csrf_for_cookie(request)
        raw_refresh = cookie_token or body_token

        if raw_refresh:
            try:
                token = RefreshToken(raw_refresh)
                token.blacklist()
            except TokenError:
                pass

        log_audit_event(
            user=request.user,
            action="LOGOUT",
            description=f"User {request.user.email} logged out.",
            related_object_type="User",
            related_object_id=request.user.id,
            ip_address=get_client_ip(request),
        )
        response = Response({"detail": "Successfully logged out."}, status=status.HTTP_200_OK)
        _clear_refresh_cookie(response)
        return response


@extend_schema(tags=["Authentication"], responses={200: UserProfileSerializer})
@method_decorator(ensure_csrf_cookie, name="dispatch")
class CurrentProfileView(APIView):
    """Return authenticated user profile details."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = UserProfileSerializer(request.user, context={"request": request})
        return Response(serializer.data, status=status.HTTP_200_OK)


@extend_schema(tags=["Authentication"], request=ChangePasswordSerializer, responses={200: dict})
class ChangePasswordView(APIView):
    """Change password for the currently authenticated user."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"user": request.user})
        serializer.is_valid(raise_exception=True)
        change_user_password(
            user=request.user,
            current_password=serializer.validated_data["current_password"],
            new_password=serializer.validated_data["new_password"],
            ip_address=get_client_ip(request),
        )
        return Response({"detail": "Password changed successfully."}, status=status.HTTP_200_OK)


@extend_schema(tags=["Authentication"], request=ForgotPasswordSerializer, responses={200: dict})
class ForgotPasswordView(APIView):
    """Request a password reset email."""

    permission_classes = [AllowAny]
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        request_password_reset(
            email=serializer.validated_data["email"],
            ip_address=get_client_ip(request),
        )
        return Response(
            {"detail": "If an account with that email exists, a password reset link has been sent."},
            status=status.HTTP_200_OK,
        )


@extend_schema(tags=["Authentication"], request=ResetPasswordSerializer, responses={200: dict})
class ResetPasswordView(APIView):
    """Confirm password reset using uid and token from email."""

    permission_classes = [AllowAny]
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reset_password_with_token(
            uid=serializer.validated_data["uid"],
            token=serializer.validated_data["token"],
            new_password=serializer.validated_data["new_password"],
            ip_address=get_client_ip(request),
        )
        return Response({"detail": "Password has been reset successfully."}, status=status.HTTP_200_OK)
