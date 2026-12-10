"""Role-based DRF permission classes for MongoUser principals."""
from __future__ import annotations

from rest_framework.permissions import BasePermission

from apps.accounts.constants import (
    APPROVER_ROLES,
    ROLE_HOD,
    ROLE_PRINCIPAL,
    ROLE_SECURITY,
    ROLE_STUDENT,
    STAFF_ROLES,
)


class IsActiveAuthenticated(BasePermission):
    """Requires an authenticated, active MongoUser."""

    message = "Active authenticated account required."

    def has_permission(self, request, view) -> bool:
        user = getattr(request, "user", None)
        return bool(user and getattr(user, "is_authenticated", False) and getattr(user, "is_active", False))


class BaseRolePermission(IsActiveAuthenticated):
    allowed_roles: tuple[str, ...] = ()
    message = "You do not have the required role to access this resource."

    def has_permission(self, request, view) -> bool:
        if not super().has_permission(request, view):
            return False
        return getattr(request.user, "role", None) in self.allowed_roles


class IsStudent(BaseRolePermission):
    allowed_roles = (ROLE_STUDENT,)
    message = "Only students may perform this action."


class IsHOD(BaseRolePermission):
    allowed_roles = (ROLE_HOD,)
    message = "Only HOD accounts may perform this action."


class IsPrincipal(BaseRolePermission):
    allowed_roles = (ROLE_PRINCIPAL,)
    message = "Only Principal accounts may perform this action."


class IsSecurity(BaseRolePermission):
    allowed_roles = (ROLE_SECURITY,)
    message = "Only Security accounts may perform this action."


class IsStaff(BaseRolePermission):
    allowed_roles = STAFF_ROLES
    message = "Only staff accounts may perform this action."


class IsHODOrPrincipal(BaseRolePermission):
    allowed_roles = APPROVER_ROLES
    message = "Only HOD or Principal accounts may access this resource."
