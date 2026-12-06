from rest_framework.permissions import BasePermission
from accounts.models import User


class IsStudent(BasePermission):
    """Allow access only to authenticated active students."""

    message = 'Student role access required.'

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.role == User.Role.STUDENT
        )


class IsHOD(BasePermission):
    """Allow access only to authenticated active HOD users."""

    message = 'HOD role access required.'

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.role == User.Role.HOD
        )


class IsSecurity(BasePermission):
    """Allow access only to authenticated active Security users."""

    message = 'Security role access required.'

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.role == User.Role.SECURITY
        )


class IsHODOrSecurity(BasePermission):
    """Allow access to authenticated active HOD or Security users."""

    message = 'HOD or Security role access required.'

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and user.is_active
            and user.role in (User.Role.HOD, User.Role.SECURITY)
        )
