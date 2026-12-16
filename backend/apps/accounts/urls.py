"""URL routing for authentication and account endpoints."""
from django.urls import path

from apps.accounts.views import (
    ChangePasswordView,
    LoginView,
    LogoutView,
    MeView,
    OtpRequestView,
    OtpVerifyResetView,
    RefreshTokenView,
    RegisterStudentView,
)

urlpatterns = [
    path("register/", RegisterStudentView.as_view(), name="auth-register"),
    path("login/", LoginView.as_view(), name="auth-login"),
    path("refresh/", RefreshTokenView.as_view(), name="auth-refresh"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("change-password/", ChangePasswordView.as_view(), name="auth-change-password"),
    path("otp/request/", OtpRequestView.as_view(), name="auth-otp-request"),
    path("otp/verify-reset/", OtpVerifyResetView.as_view(), name="auth-otp-verify-reset"),
    path("me/", MeView.as_view(), name="auth-me"),
]
