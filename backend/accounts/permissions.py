"""Role-based DRF permission classes."""
from rest_framework.permissions import BasePermission

from .models import User


class IsStudent(BasePermission):
    message = "Student role required."

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_active
            and request.user.role == User.Role.STUDENT
        )


class IsHOD(BasePermission):
    message = "HOD role required."

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_active
            and request.user.role == User.Role.HOD
        )


class IsSecurity(BasePermission):
    message = "Security role required."

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_active
            and request.user.role == User.Role.SECURITY
        )


class IsHODOrSecurity(BasePermission):
    message = "HOD or Security role required."

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_active
            and request.user.role in {User.Role.HOD, User.Role.SECURITY}
        )
